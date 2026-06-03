import json
import logging
from collections import deque
from typing import Dict, Deque, List

from fastapi import WebSocket

logger = logging.getLogger(__name__)

_HISTORY_LIMIT = 500


class ConnectionManager:
    def __init__(self) -> None:
        self.active: Dict[int, List[WebSocket]] = {}
        self._history: Dict[int, Deque[str]] = {}

    async def connect(self, project_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self.active.setdefault(project_id, []).append(ws)
        # Replay any messages the client missed. Iterate over a SNAPSHOT: send_text
        # awaits (yielding the loop), and a concurrent broadcast() appends to this
        # same deque — iterating the live deque would raise "deque mutated during
        # iteration".
        for text in list(self._history.get(project_id, [])):
            try:
                await ws.send_text(text)
            except Exception:
                break
        logger.info("WS connected project=%s", project_id)

    def disconnect(self, project_id: int, ws: WebSocket) -> None:
        conns = self.active.get(project_id, [])
        try:
            conns.remove(ws)
        except ValueError:
            pass
        if not conns:
            self.active.pop(project_id, None)
        logger.info("WS disconnected project=%s", project_id)

    async def broadcast(self, project_id: int, payload: dict) -> None:
        text = json.dumps(payload)
        # Always store in history regardless of active connections
        hist = self._history.setdefault(project_id, deque(maxlen=_HISTORY_LIMIT))
        hist.append(text)

        conns = self.active.get(project_id, [])
        if not conns:
            return
        dead: List[WebSocket] = []
        # Snapshot: a client may connect/disconnect (mutating this list) while we
        # await send_text on a slow socket.
        for ws in list(conns):
            try:
                await ws.send_text(text)
            except Exception:
                dead.append(ws)
        for ws in dead:
            try:
                conns.remove(ws)
            except ValueError:
                pass


manager = ConnectionManager()
