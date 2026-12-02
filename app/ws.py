from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        self.active: dict[int, set[WebSocket]] = {}
        self.pref_status: dict[int, str] = {}
        self.auto_away: set[int] = set()

    async def connect(self, user_id: int, ws: WebSocket, pref_status: str = "online"):
        await ws.accept()
        self.active.setdefault(user_id, set()).add(ws)
        self.pref_status[user_id] = pref_status
        self.auto_away.discard(user_id)
        await self.broadcast_presence()

    async def disconnect(self, user_id: int, ws: WebSocket):
        if user_id in self.active:
            self.active[user_id].discard(ws)
            if not self.active[user_id]:
                del self.active[user_id]
                self.auto_away.discard(user_id)
        await self.broadcast_presence()

    async def set_pref_status(self, user_id: int, status: str):
        self.pref_status[user_id] = status
        if status != "online":
            self.auto_away.discard(user_id)
        await self.broadcast_presence()

    async def set_auto_away(self, user_id: int, is_away: bool):
        if is_away:
            self.auto_away.add(user_id)
        else:
            self.auto_away.discard(user_id)
        await self.broadcast_presence()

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
        await self.broadcast_all({
            "type": "presence",
            "statuses": self.presence_map(),
        })


manager = ConnectionManager()
