"""Live chat delivery: one WebSocket per open tab, grouped by user.

Request handlers are plain (sync) functions running in worker threads, while
the sockets belong to the server's event loop. ``publish`` therefore hands the
send to that loop with ``run_coroutine_threadsafe`` — the old code called
``asyncio.run`` from the worker thread, which used the sockets from the wrong
loop and silently dropped every connection.

This hub lives in one process. With several API workers, run one worker for
chat or put a broker (Redis pub/sub) behind ``publish``; clients also poll as
a fallback, so nothing is lost either way.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable, Optional

from fastapi import WebSocket


class ChatHub:
    def __init__(self) -> None:
        self._sockets: dict[str, set[WebSocket]] = defaultdict(set)
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    # ---- connections (called on the event loop) ----
    def add(self, user_id: str, ws: WebSocket) -> bool:
        """Register a socket; True when this is the user's first one (came online)."""
        self._loop = asyncio.get_running_loop()
        first = not self._sockets.get(user_id)
        self._sockets[user_id].add(ws)
        return first

    def remove(self, user_id: str, ws: WebSocket) -> bool:
        """Unregister; True when the user has no sockets left (went offline)."""
        sockets = self._sockets.get(user_id)
        if not sockets:
            return False
        sockets.discard(ws)
        if not sockets:
            self._sockets.pop(user_id, None)
            return True
        return False

    def online(self, user_id: str) -> bool:
        return bool(self._sockets.get(user_id))

    def online_users(self) -> set[str]:
        return {u for u, s in self._sockets.items() if s}

    async def _send(self, user_ids: Iterable[str], event: dict[str, Any]) -> None:
        for uid in set(user_ids):
            for ws in list(self._sockets.get(uid, ())):
                try:
                    await ws.send_json(event)
                except Exception:
                    self._sockets.get(uid, set()).discard(ws)

    async def send(self, user_ids: Iterable[str], event: dict[str, Any]) -> None:
        await self._send(user_ids, event)

    # ---- from request handlers (any thread) ----
    def publish(self, user_ids: Iterable[str], event: dict[str, Any]) -> None:
        targets = [u for u in set(user_ids) if self._sockets.get(u)]
        loop = self._loop
        if not targets or loop is None or loop.is_closed():
            return
        event = {**event, "at": event.get("at") or datetime.utcnow().isoformat()}
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            loop.create_task(self._send(targets, event))
        else:
            asyncio.run_coroutine_threadsafe(self._send(targets, event), loop)


hub = ChatHub()
