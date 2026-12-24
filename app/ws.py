import asyncio
import logging
from fastapi import WebSocket

logger = logging.getLogger("conversations.ws")

# A3 : taille maximale de la file d'envoi par connexion. Au-delà, le client est
# considéré comme lent (slow consumer) et déconnecté (code 1013) au lieu de
# saturer la mémoire du processus via le fan-out des broadcasts.
SEND_QUEUE_MAX = 256


def _incr_metric(key: str, n: int = 1) -> None:
    """Incrémente un compteur de métriques (import tardif : évite les cycles)."""
    try:
        from .services.metrics import incr_metric

        incr_metric(key, n)
    except Exception:  # pragma: no cover - les métriques ne doivent jamais casser le flux
        pass


class _ClientConnection:
    """File d'envoi bornée + tâche d'écriture dédiée par connexion WebSocket.

    Les producteurs (broadcasts, présence) ne bloquent jamais sur un socket
    lent : ils déposent dans la file, en O(1). Si la file déborde, la connexion
    est fermée (slow client) au lieu d'accumuler de la mémoire.
    """

    __slots__ = ("user_id", "ws", "queue", "task", "closing")

    def __init__(self, user_id: int, ws: WebSocket):
        self.user_id = user_id
        self.ws = ws
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=SEND_QUEUE_MAX)
        self.closing = False
        self.task = asyncio.create_task(self._sender())

    async def _sender(self) -> None:
        try:
            while True:
                payload = await self.queue.get()
                if payload is None:
                    return
                await self.ws.send_json(payload)
                _incr_metric("ws_messages_sent_total")
        except asyncio.CancelledError:
            pass
        except Exception:
            # Socket mort ou client trop lent : nettoyage asynchrone.
            _incr_metric("ws_dead_connection_cleanups_total")
            self.closing = True
            asyncio.create_task(manager.disconnect(self.user_id, self.ws))

    def enqueue(self, payload: dict) -> bool:
        """Dépose un message ; False si la file est pleine (client lent)."""
        if self.closing:
            return False
        try:
            self.queue.put_nowait(payload)
            return True
        except asyncio.QueueFull:
            return False

    async def stop(self, final_payload: dict | None = None, code: int = 1001) -> None:
        """Arrête proprement la tâche d'envoi puis ferme le socket."""
        if self.closing:
            return
        self.closing = True
        if final_payload is not None:
            try:
                self.queue.put_nowait(final_payload)
            except asyncio.QueueFull:
                pass
        # None = sentinelle d'arrêt (mise en tête impossible avec Queue :
        # on ferme directement après le dernier message en attente).
        try:
            await asyncio.wait_for(self._drain_and_close(code), timeout=3.0)
        except Exception:
            pass
        if self.task and not self.task.done():
            self.task.cancel()

    async def _drain_and_close(self, code: int) -> None:
        # Vide la file restante (bornée) puis ferme.
        while not self.queue.empty():
            payload = self.queue.get_nowait()
            if payload is None:
                break
            await self.ws.send_json(payload)
        await self.ws.close(code=code)


class ConnectionManager:
    def __init__(self, presence_debounce: float = 1.2):
        self.active: dict[int, set[WebSocket]] = {}
        self.pref_status: dict[int, str] = {}
        self.auto_away: set[int] = set()
        self.presence_debounce = presence_debounce
        self._presence_task: asyncio.Task | None = None
        # Filtre de présence par espace : async (user_id) -> set[int] des IDs visibles.
        # Injecté au démarrage (services.common.presence_scope_for) ; None = pas de filtre.
        self.presence_scope_fn = None
        # A3 : registre des files d'envoi bornées, indexé par socket.
        self._conns: dict[WebSocket, _ClientConnection] = {}

    async def connect(self, user_id: int, ws: WebSocket, pref_status: str = "online"):
        await ws.accept()
        self.active.setdefault(user_id, set()).add(ws)
        self.pref_status[user_id] = pref_status
        self.auto_away.discard(user_id)
        try:
            await ws.send_json({
                "type": "presence",
                "statuses": await self.presence_map_for(user_id),
            })
        except Exception:
            self.active.get(user_id, set()).discard(ws)
            self._conns.pop(ws, None)
            return
        # A3 : la tâche d'envoi démarre après l'envoi initial (présence) pour
        # conserver l'ordre : la présence est toujours le premier message.
        self._conns[ws] = _ClientConnection(user_id, ws)
        self.schedule_presence_broadcast()

    async def disconnect(self, user_id: int, ws: WebSocket):
        conn = self._conns.pop(ws, None)
        if conn:
            conn.closing = True
            if conn.task and not conn.task.done():
                conn.task.cancel()
        if user_id in self.active:
            self.active[user_id].discard(ws)
            if not self.active[user_id]:
                del self.active[user_id]
                self.auto_away.discard(user_id)
        if not self.active:
            if self._presence_task and not self._presence_task.done():
                self._presence_task.cancel()
            self._presence_task = None
            return
        self.schedule_presence_broadcast()

    async def set_pref_status(self, user_id: int, status: str):
        self.pref_status[user_id] = status
        if status != "online":
            self.auto_away.discard(user_id)
        self.schedule_presence_broadcast()

    async def set_auto_away(self, user_id: int, is_away: bool):
        if is_away:
            self.auto_away.add(user_id)
        else:
            self.auto_away.discard(user_id)
        self.schedule_presence_broadcast()

    def schedule_presence_broadcast(self):
        if self.presence_debounce <= 0:
            asyncio.create_task(self.broadcast_presence())
            return
        if self._presence_task is None or self._presence_task.done():
            self._presence_task = asyncio.create_task(self._debounced_presence_worker())

    async def _debounced_presence_worker(self):
        try:
            await asyncio.sleep(self.presence_debounce)
            await self.broadcast_presence()
        except asyncio.CancelledError:
            pass

    def get_effective_status(self, user_id: int) -> str:
        if user_id not in self.active:
            return "offline"
        pref = self.pref_status.get(user_id, "online")
        if pref == "offline":
            return "offline"
        if pref in ("busy", "away"):
            return pref
        return "away" if user_id in self.auto_away else "online"

    def presence_map(self) -> dict[str, str]:
        return {str(uid): self.get_effective_status(uid) for uid in self.active.keys()}

    async def presence_map_for(self, user_id: int) -> dict[str, str]:
        """Présence filtrée : ne révèle que les utilisateurs partageant au moins un espace."""
        statuses = self.presence_map()
        if self.presence_scope_fn is None:
            return statuses
        try:
            allowed = await self.presence_scope_fn(user_id)
        except Exception:
            return statuses
        if allowed is None:
            return statuses
        return {k: v for k, v in statuses.items() if int(k) in allowed}

    def online_user_ids(self) -> list[int]:
        return [uid for uid in self.active.keys() if self.get_effective_status(uid) != "offline"]

    async def send_to_users(self, user_ids: list[int], payload: dict):
        """Diffuse via les files bornées ; un client lent est déconnecté (A3)."""
        dead: list[tuple[int, WebSocket]] = []
        slow: list[tuple[int, WebSocket]] = []
        for uid in user_ids:
            for ws in list(self.active.get(uid, [])):
                conn = self._conns.get(ws)
                if conn is not None:
                    if not conn.enqueue(payload):
                        # Rafale dans un même pas de boucle : donner une chance
                        # à la tâche d'envoi de vider la file avant de déclarer
                        # le client lent.
                        await asyncio.sleep(0)
                        if not conn.enqueue(payload):
                            slow.append((uid, ws))
                else:
                    # Connexion sans file (ex. socket fermé par une route admin) :
                    # envoi direct best-effort, comme avant l'introduction des files.
                    try:
                        await ws.send_json(payload)
                    except Exception:
                        dead.append((uid, ws))
        for uid, ws in slow:
            _incr_metric("ws_slow_client_disconnects_total")
            logger.warning("WS slow client déconnecté (file pleine, user_id=%s)", uid)
            try:
                await ws.close(code=1013)
            except Exception:
                pass
            await self.disconnect(uid, ws)
        for uid, ws in dead:
            await self.disconnect(uid, ws)

    async def broadcast_all(self, payload: dict):
        await self.send_to_users(list(self.active.keys()), payload)

    async def broadcast_presence(self):
        # Présence cloisonnée par espace : chaque utilisateur ne reçoit que
        # les statuts des membres de ses espaces (pas toute l'instance).
        for uid in list(self.active.keys()):
            scoped = await self.presence_map_for(uid)
            await self.send_to_users([uid], {"type": "presence", "statuses": scoped})

    async def shutdown(self):
        """A4 : fermeture gracieuse — prévient les clients, vide les files, ferme."""
        conns = list(self._conns.values())
        self._conns.clear()
        for conn in conns:
            # On annonce l'arrêt pour que les clients basculent immédiatement
            # en reconnexion (backoff) au lieu d'attendre le heartbeat.
            await conn.stop(final_payload={"type": "server_shutdown", "reason": "restart"}, code=1001)
        self.active.clear()
        if self._presence_task and not self._presence_task.done():
            self._presence_task.cancel()
        self._presence_task = None


manager = ConnectionManager()
