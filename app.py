#!/usr/bin/env python3
"""Entry point: run Hive with WebSocket frontend."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from hive.runtime import Runtime
from hive.websocket_manager import WebSocketManager

load_dotenv()

ws_manager = WebSocketManager()
runtime: Runtime | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global runtime
    runtime = Runtime()
    runtime.start()

    async def broadcast(data: dict):
        await ws_manager.broadcast(data)

    runtime.set_broadcast_callback(broadcast)
    yield
    if runtime:
        await runtime.stop()
    runtime = None


app = FastAPI(lifespan=lifespan)


def main():
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    main()


@app.get("/", response_class=HTMLResponse)
async def index():
    with open("frontend/index.html", encoding="utf-8") as f:
        return f.read()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        # Send initial task list
        if runtime:
            tasks_data = await runtime.task_manager.list_tasks()
            await websocket.send_text(
                json.dumps({"type": "tasks_updated", "tasks": tasks_data.get("tasks", [])})
            )

        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                continue

            message = msg.get("message", "")
            task_id = msg.get("task_id")  # None = admin

            if message and runtime:
                runtime.receive_user_message(message, task_id=task_id)
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(websocket)


@app.get("/api/tasks")
async def api_tasks():
    """List current tasks (for initial load or refresh)."""
    if not runtime:
        return {"tasks": []}
    data = await runtime.task_manager.list_tasks()
    return data
