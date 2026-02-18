import asyncio
from typing import Awaitable, Callable, Optional

from hive.bus import MessageBus
from hive.common import Event, EventProcessor, EventPublisher, EventType
from hive.task_manager import TaskManager
from hive.agents.agent_factory import get_task_manager, get_task_executor
from openjiuwen.core.runner import Runner


class Runtime:
    def __init__(self):
        self._asyncio_tasks = {}
        self._bus = MessageBus()
        self._task_manager = TaskManager()

        self._task_agent = get_task_manager()
        self._task_executor = get_task_executor()

        self._task_manager.register_bus(self._bus)
        self._bus.register_event_handler(self.process_event)

        self._broadcast_callback: Optional[Callable[[dict], Awaitable[None]]] = None

    @property
    def task_manager(self) -> TaskManager:
        return self._task_manager

    def set_broadcast_callback(self, cb: Callable[[dict], Awaitable[None]]) -> None:
        """Set callback for broadcasting messages to WebSocket clients."""
        self._broadcast_callback = cb

    async def _broadcast(self, message: dict) -> None:
        if self._broadcast_callback:
            await self._broadcast_callback(message)

    async def process_event(self, event: Event):
        if event.processor == EventProcessor.USER:
            await self.process_by_user(event)
        elif event.processor == EventProcessor.TASK_MANAGER:
            await self.process_by_task_manager(event)
        elif event.processor == EventProcessor.TASK_EXECUTOR:
            await self.process_by_executor(event)
        else:
            raise NotImplementedError

        # Broadcast task status changes to frontend
        if event.type in (
            EventType.TASK_CREATED,
            EventType.TASK_CANCELED,
            EventType.TASK_FAILED,
            EventType.TASK_COMPLETED,
            EventType.TASK_MODIFIED,
        ):
            tasks_data = await self._task_manager.list_tasks()
            await self._broadcast({"type": "tasks_updated", "tasks": tasks_data.get("tasks", [])})

    def start(self) -> None:
        self._bus.start()

    async def stop(self) -> None:
        for t in list(self._asyncio_tasks.values()):
            if not t.done():
                t.cancel()
        self._asyncio_tasks.clear()
        await self._bus.stop()

    async def process_by_user(self, event: Event):
        response = event.payload.get("response", "")
        await self._broadcast({
            "type": "response",
            "task_id": event.task_id,
            "response": response,
        })

    async def process_by_task_manager(self, event):
        if event.publisher == EventPublisher.USER:
            async for chunk in Runner.run_agent_streaming(self._task_agent, {"query": event.payload["query"]}):
                self._bus.put_nowait(Event(
                    publisher=EventPublisher.TASK_MANAGER,
                    processor=EventProcessor.USER,
                    task_id="admin",
                    type=EventType.TASK_MANAGER_REPLY,
                    payload={"response": chunk}
                ))
        elif event.publisher == EventPublisher.TASK_EXECUTOR:
            query = ""
            if event.type == EventType.TASK_COMPLETED:
                query += f"Task completed. ID: {event.task_id}"
            async for chunk in Runner.run_agent_streaming(self._task_agent, {"query": query}):
                self._bus.put_nowait(Event(
                    publisher=EventPublisher.TASK_MANAGER,
                    processor=EventProcessor.USER,
                    task_id="admin",
                    type=EventType.TASK_MANAGER_REPLY,
                    payload={"response": chunk}
                ))
        else:
            raise NotImplementedError

    async def process_by_executor(self, event):
        if event.type == EventType.TASK_CREATED:
            task = event.payload["query"]
            if event.payload["status"] == "running":
                inputs = {
                    "conversation_id": event.task_id,
                    "query": f"Tasks: {task}\n Task ID: {event.task_id}",
                }
                t = asyncio.create_task(Runner.run_agent(self._task_executor, inputs))
                self._asyncio_tasks[event.task_id] = t
        elif event.type == EventType.TASK_CANCELED:
            t = self._asyncio_tasks.pop(event.task_id, None)
            if t is not None:
                t.cancel()
        else:
            raise NotImplementedError


    def receive_user_message(self, message: str, task_id: str = None):
        self._bus.put_nowait(Event(
            publisher=EventPublisher.USER,
            processor=EventProcessor.TASK_MANAGER,
            task_id=task_id or "admin",
            type=EventType.USER_INPUT,
            payload={"query": message}
        ))