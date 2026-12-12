"""WebSocket connection manager for ESP32 devices and real-time dashboard clients."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import WebSocket

logger = logging.getLogger("ai_robot_v2.ws")


class ConnectionManager:
    """Manages active device WebSockets and dashboard observer WebSockets."""

    def __init__(self) -> None:
        self.device_connections: dict[str, WebSocket] = {}
        self.dashboard_connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect_device(self, device_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            old = self.device_connections.get(device_id)
            if old and old is not websocket:
                try:
                    await old.close(code=1000, reason="Superseded by new connection")
                except Exception:
                    pass
            self.device_connections[device_id] = websocket
        logger.info("Device WebSocket connected: %s (active=%d)", device_id, len(self.device_connections))

    async def disconnect_device(self, device_id: str, websocket: Optional[WebSocket] = None) -> None:
        async with self._lock:
            current = self.device_connections.get(device_id)
            if current is not None and (websocket is None or current is websocket):
                self.device_connections.pop(device_id, None)
        logger.info("Device WebSocket disconnected: %s", device_id)

    async def connect_dashboard(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.dashboard_connections.add(websocket)
        logger.info("Dashboard WebSocket connected (observers=%d)", len(self.dashboard_connections))

    async def disconnect_dashboard(self, websocket: WebSocket) -> None:
        async with self._lock:
            self.dashboard_connections.discard(websocket)
        logger.info("Dashboard WebSocket disconnected (observers=%d)", len(self.dashboard_connections))

    def is_device_connected(self, device_id: str) -> bool:
        return device_id in self.device_connections

    async def send_json_to_device(self, device_id: str, payload: dict[str, Any]) -> bool:
        ws = self.device_connections.get(device_id)
        if not ws:
            return False
        try:
            await ws.send_json(payload)
            return True
        except Exception as exc:
            logger.warning("Failed sending JSON to device %s: %s", device_id, exc)
            return False

    async def send_bytes_to_device(self, device_id: str, data: bytes) -> bool:
        ws = self.device_connections.get(device_id)
        if not ws:
            return False
        try:
            await ws.send_bytes(data)
            return True
        except Exception as exc:
            logger.warning("Failed sending binary frame to device %s: %s", device_id, exc)
            return False

    async def broadcast_dashboard(
        self,
        event: str,
        data: Optional[dict[str, Any]] = None,
        device_id: Optional[str] = None,
    ) -> None:
        """Broadcast a structured real-time event to all connected dashboard UIs."""
        message = {
            "event": event,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "device_id": device_id,
            "data": data or {},
        }
        async with self._lock:
            targets = list(self.dashboard_connections)

        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                for ws in stale:
                    self.dashboard_connections.discard(ws)


ws_manager = ConnectionManager()
