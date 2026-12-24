import asyncio
from fastapi import WebSocket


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
            return
        self.schedule_presence_broadcast()

    async def disconnect(self, user_id: int, ws: WebSocket):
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
        dead: list[tuple[int, WebSocket]] = []
        for uid in user_ids:
            for ws in list(self.active.get(uid, [])):
                try:
                    await ws.send_json(payload)
                except Exception:
                    dead.append((uid, ws))
        for uid, ws in dead:
            self.active.get(uid, set()).discard(ws)

    async def broadcast_all(self, payload: dict):
        await self.send_to_users(list(self.active.keys()), payload)

    async def broadcast_presence(self):
        # Présence cloisonnée par espace : chaque utilisateur ne reçoit que
        # les statuts des membres de ses espaces (pas toute l'instance).
        for uid in list(self.active.keys()):
            scoped = await self.presence_map_for(uid)
            await self.send_to_users([uid], {"type": "presence", "statuses": scoped})


manager = ConnectionManager()
