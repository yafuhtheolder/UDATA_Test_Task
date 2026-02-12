import asyncio
import json
from typing import Dict, Set
from starlette.websockets import WebSocket


class Broadcaster:
    def __init__(self):
        self._subs: Dict[int, Set[WebSocket]] = {}
        self._locks: Dict[int, asyncio.Lock] = {}
        self._global_lock = asyncio.Lock()


    async def _ensure_lock(self, lot_id: int):
        async with self._global_lock:
            if lot_id not in self._locks:
                self._locks[lot_id] = asyncio.Lock()


    async def register(self, lot_id: int, ws: WebSocket):
        await self._ensure_lock(lot_id)
        async with self._locks[lot_id]:
            subs = self._subs.get(lot_id)
            if not subs:
                subs = set()
                self._subs[lot_id] = subs
                subs.add(ws)


    async def unregister(self, lot_id: int, ws: WebSocket):
        await self._ensure_lock(lot_id)
        async with self._locks[lot_id]:
            subs = self._subs.get(lot_id)
            if subs and ws in subs:
                subs.remove(ws)


    async def broadcast(self, lot_id: int, message: dict):
        await self._ensure_lock(lot_id)
        async with self._locks[lot_id]:
            subs = list(self._subs.get(lot_id, []))
        if not subs:
            return
        text = json.dumps(message)
        coros = []
        for ws in subs:
            coros.append(ws.send_text(text))
        await asyncio.gather(*coros, return_exceptions=True)