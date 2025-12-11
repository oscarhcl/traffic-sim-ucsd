from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Set
import asyncio
import json

router = APIRouter()


class ConnectionManager:
    """Manages WebSocket connections for simulation updates."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.subscriptions: dict[WebSocket, Set[str]] = {}

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        self.subscriptions[websocket] = {"vehicles", "parking", "traffic_density"}

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)
        self.subscriptions.pop(websocket, None)

    async def broadcast(self, message: dict, channel: str = "vehicles"):
        """Broadcast message to all subscribed connections."""
        disconnected = set()
        for connection in self.active_connections:
            if channel in self.subscriptions.get(connection, set()):
                try:
                    await connection.send_json(message)
                except Exception:
                    disconnected.add(connection)

        # Clean up disconnected
        for conn in disconnected:
            self.disconnect(conn)

    async def send_personal(self, websocket: WebSocket, message: dict):
        """Send message to specific connection."""
        try:
            await websocket.send_json(message)
        except Exception:
            self.disconnect(websocket)


manager = ConnectionManager()


@router.websocket("/ws/simulation")
async def simulation_websocket(websocket: WebSocket):
    """WebSocket endpoint for real-time simulation updates."""
    await manager.connect(websocket)

    try:
        while True:
            # Receive and handle client messages
            data = await websocket.receive_text()
            message = json.loads(data)

            if message.get("type") == "subscribe":
                channels = message.get("channels", [])
                manager.subscriptions[websocket] = set(channels)
                await manager.send_personal(
                    websocket,
                    {"type": "subscribed", "channels": channels},
                )

            elif message.get("type") == "unsubscribe":
                channels = message.get("channels", [])
                current = manager.subscriptions.get(websocket, set())
                manager.subscriptions[websocket] = current - set(channels)

            elif message.get("type") == "ping":
                await manager.send_personal(websocket, {"type": "pong"})

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)


def get_connection_manager() -> ConnectionManager:
    """Get the global connection manager instance."""
    return manager
