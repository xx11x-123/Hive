"""WebSocket connection manager for broadcasting messages to connected clients."""

import asyncio
import json
import logging
from typing import Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages WebSocket connections and broadcasts messages."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
        logger.info("WebSocket client connected, total=%d", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)
        logger.info("WebSocket client disconnected, total=%d", len(self._connections))

    async def broadcast(self, message: dict) -> None:
        """Send a JSON message to all connected clients."""
        async with self._lock:
            dead = set()
            for ws in self._connections:
                try:
                    if message["type"] == "response":
                        response = message["response"]
                        if isinstance(response, dict) and response.get("result_type") == "tool_call":
                            payload = json.dumps({
                                "type": "response",
                                "task_id": message.get("task_id", "admin"),
                                "response_type": "tool_call",
                                "tool_name": response.get("tool_name", ""),
                                "tool_args": response.get("tool_args", {}),
                                "tool_result": response.get("tool_result", ""),
                            })
                        else:
                            payload = json.dumps({
                                "type": "response",
                                "task_id": message.get("task_id", "admin"),
                                "response": self._parse_agent_response(response),
                            })
                        await ws.send_text(payload)
                    elif message["type"] == "tasks_updated":
                        await ws.send_text(json.dumps(message))
                except Exception as e:
                    logger.warning("Failed to send to WebSocket: %s", e)
                    dead.add(ws)
            for ws in dead:
                self._connections.discard(ws)

    @staticmethod
    def _parse_agent_response(response) -> str:
        if isinstance(response, str):
            return response
        if response.get("result_type") == "answer":
            return response.get("output", "")
        elif response.get("result_type") == "tool_call":
            return f"tool_name: {response.get('tool_name', '')}\ntool_args: {response.get('tool_args', {})}\ntool_result: {str(response.get('tool_result', ''))}"
        else:
            return str(response)