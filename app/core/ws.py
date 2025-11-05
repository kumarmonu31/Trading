from fastapi import WebSocket
from typing import List
import json

class WSManager:
    def __init__(self):
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, text: str):
        for ws in list(self.active):
            try:
                await ws.send_text(text)
            except Exception:
                self.disconnect(ws)

    async def broadcast_json(self, obj):
        payload = json.dumps(obj)
        await self.broadcast(payload)

ws_manager = WSManager()
