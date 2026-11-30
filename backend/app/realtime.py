"""Gerenciador WebSocket em memória para eventos do painel administrativo.

Funciona com uma única instância/processo da API (configuração atual do compose).
Se a aplicação passar a usar múltiplos workers/replicas, trocar por Redis Pub/Sub.
"""

import asyncio
import logging
from fastapi import WebSocket

log = logging.getLogger("delicias.realtime")


class OrderConnectionManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    async def publish(self, event: dict) -> None:
        async with self._lock:
            connections = list(self._connections)
        stale: list[WebSocket] = []
        for websocket in connections:
            try:
                await websocket.send_json(event)
            except Exception:
                stale.append(websocket)
                log.debug("Removendo WebSocket desconectado.", exc_info=True)
        if stale:
            async with self._lock:
                for websocket in stale:
                    self._connections.discard(websocket)


orders_ws = OrderConnectionManager()
