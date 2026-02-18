import asyncio
import logging
import os
import uuid

from enum import Enum
from dataclasses import dataclass, field
from typing import Any, List

import yaml
from openjiuwen.core.foundation.tool import LocalFunction, tool

from hive.common import Event, EventPublisher, EventProcessor, EventType
from hive.file_manager import FileManager

logger = logging.getLogger(__name__)


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class Task:
    """Logical unit of work with id, status, workspace/session paths."""

    task_id: str
    status: TaskStatus
    workspace_path: str
    session_path: str
    description: str
    created_at: float = field(default_factory=lambda: __import__("time").time())
    metadata: dict[str, Any] = field(default_factory=dict)

    # Per-task queue for user reply when status is pending
    input_queue: asyncio.Queue[Any] = field(default_factory=asyncio.Queue)


class TaskManager:
    _instance: "TaskManager | None" = None

    def __new__(cls) -> "TaskManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, "_tasks"):
            return
        self._tasks = {}
        self._file_manager = FileManager()
        self._bus = None

    @staticmethod
    def _generate_task_id():
        return f"task_{uuid.uuid4().hex[:12]}"

    def register_bus(self, bus):
        self._bus = bus

    async def create_task(self, demand: str, initial_status: TaskStatus = "running", task_type: Any = None) -> dict[str, Any]:
        """
        Create a task and schedule its executor. Returns immediately with task_id and status.
        Does not wait for the task to complete.

        Args:
            demand:  task demand or description
            initial_status: running or pending
            task_type: task type
        """
        task_id = self._generate_task_id()
        workspace_path, session_path = await self._file_manager.create_for_task(task_id)

        task = Task(
            task_id=task_id,
            status=TaskStatus(initial_status),
            workspace_path=workspace_path,
            session_path=session_path,
            description=demand
        )
        self._tasks[task_id] = task
        event = Event(
            publisher=EventPublisher.TASK_MANAGER,
            processor=EventProcessor.TASK_EXECUTOR,
            task_id=task_id,
            type=EventType.TASK_CREATED,
            payload={"query": task.description, "status": initial_status}
        )
        self._bus.put_nowait(event)
        return {"task_id": task_id, "status": initial_status}

    async def cancel_task(self, task_id: str) -> dict[str, Any]:
        """
        Cancel a task. Returns as soon as the cancel is applied (executor will be canceled).

        Args:
            task_id: task id
        """
        task = self._tasks.get(task_id)
        if task is None:
            logger.debug("cancel_task: task not found task_id=%s", task_id)
            return {"ok": False, "error": f"Task not found: {task_id}"}
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            logger.debug("cancel_task: task already terminal task_id=%s status=%s", task_id, task.status)
            return {"ok": False, "error": f"Task already in terminal state: {task.status}"}
        logger.info("[event] cancel_task: task_id=%s", task_id)
        self._tasks[task_id].status = TaskStatus.CANCELLED
        await self._bus.put(
            Event(
                publisher=EventPublisher.TASK_MANAGER,
                processor=EventProcessor.TASK_EXECUTOR,
                task_id=task_id,
                type=EventType.TASK_CANCELED,
                payload={}
            )
        )
        logger.debug("cancel_task: enqueued TASK_CANCELLED for task_id=%s, returning", task_id)
        return {"ok": True, "task_id": task_id, "status": "cancelled"}

    async def modify_task(self, task_id: str, demand: str) -> dict[str, Any]:
        """
        Update task parameters (merge delta). Returns immediately.
        Only running/pending tasks can be modified.

        Args:
            task_id: task id
            demand: task demand for modification
        """
        task = self._tasks.get(task_id)
        if task is None:
            logger.debug("modify_task: task not found task_id=%s", task_id)
            return {"ok": False, "error": f"Task not found: {task_id}"}
        if task.status not in (TaskStatus.RUNNING, TaskStatus.PENDING):
            logger.debug("modify_task: invalid state task_id=%s status=%s", task_id, task.status)
            return {"ok": False, "error": f"Cannot modify task in state: {task.status}"}
        task.input_queue.put_nowait(demand)
        self._bus.put_nowait(
            Event(
                publisher=EventPublisher.TASK_MANAGER,
                processor=EventProcessor.TASK_EXECUTOR,
                task_id=task_id,
                type=EventType.TASK_MODIFIED,
                payload={}
            )
        )
        return {"ok": True, "task_id": task_id, "description": task.description}

    async def query_task(self, task_id: str) -> dict[str, Any]:
        """
        Return current task info (id, status, params, created_at).

        Args:
            task_id: task id
        """
        logger.debug("query_task called: task_id=%s", task_id)
        task = self._tasks.get(task_id)
        if task is None:
            logger.debug("query_task: task not found task_id=%s", task_id)
            return {"ok": False, "error": f"Task not found: {task_id}"}
        logger.debug(
            "query_task: task_id=%s status=%s description=%s created_at=%s",
            task.task_id, task.status, task.description, task.created_at,
        )
        return {
            "ok": True,
            "task_id": task.task_id,
            "status": task.status.value,
            "description": task.description,
            "created_at": task.created_at,
        }

    async def start_task(self, task_id: str) -> dict[str, Any]:
        """
        Start a pending task and mark it as running. Returns immediately.
        Wakes up the executor if it's waiting for user input.

        Args:
            task_id: task_id
        """
        logger.debug("start_task called: task_id=%s", task_id)
        task = self._tasks.get(task_id)
        if task is None:
            logger.debug("start_task: task not found task_id=%s", task_id)
            return {"ok": False, "error": f"Task not found: {task_id}"}
        if task.status != TaskStatus.PENDING:
            logger.debug("start_task: task not pending task_id=%s status=%s", task_id, task.status)
            return {"ok": False, "error": f"Task is not pending (current status: {task.status.value})"}
        logger.info("[event] start_task: task_id=%s", task_id)
        self._tasks[task_id].status = TaskStatus.RUNNING
        await self._bus.put(
            Event(
                publisher=EventPublisher.TASK_MANAGER,
                processor=EventProcessor.TASK_EXECUTOR,
                task_id=task_id,
                type=EventType.TASK_CREATED,
                payload={"query": task.description, "status": "running"}
            )
        )
        # Put an empty message on the queue to wake up the executor if it's waiting
        logger.debug("start_task: set status to RUNNING and woke executor for task_id=%s, returning", task_id)
        return {"ok": True, "task_id": task_id, "status": "running"}

    async def list_tasks(self, status: str | None = None) -> dict[str, Any]:
        """List tasks, optionally filtered by status."""
        status_enum = TaskStatus(status) if status else None
        task_list = list(self._tasks.values())
        if status_enum is not None:
            task_list = [t for t in task_list if t.status == status_enum]
        logger.debug("list_tasks: returned %d task(s) for status=%s", len(task_list), status)
        return {
            "tasks": [
                {
                    "task_id": t.task_id,
                    "status": t.status.value,
                    "description": t.description,
                    "created_at": t.created_at,
                }
                for t in task_list
            ],
        }

    async def mark_complete(self, task_id: str, result: str) -> dict[str, Any]:
        """
        Mark task as completed.
        Args:
            task_id: task id
            result: task result
        """
        task = self._tasks.get(task_id)
        if task is None:
            logger.debug("mark_complete: task not found task_id=%s", task_id)
            return {"ok": False, "error": f"Task not found: {task_id}"}
        self._tasks[task_id].status = TaskStatus.COMPLETED
        self._tasks[task_id].metadata["result"] = result
        await self._bus.put(
            Event(
                publisher=EventPublisher.TASK_EXECUTOR,
                processor=EventProcessor.TASK_MANAGER,
                task_id=task_id,
                type=EventType.TASK_COMPLETED,
                payload={}
            )
        )
        return {"ok": True, "task_id": task_id, "status": "completed"}

    def get_tool_list(self, is_admin: bool = True) -> List[LocalFunction]:
        """Return a list of tools (LocalFunction) for create_task, cancel_task, modify_task, query_task, start_task, list_tasks, mark_complete."""
        mgr = self

        class StatusEnum(Enum):
            PENDING = "pending"
            RUNNING = "running"

        with open(os.environ.get("CONFIG_FILE", "configs/example.yaml"), "r", encoding="utf-8") as f:
            task_types = yaml.safe_load(f)["task_types"]
        if task_types:
            TaskType = Enum("TaskType", {tp.upper(): tp for tp in task_types})
            @tool
            async def create_task_tool(demand: str, task_type: TaskType, initial_status: StatusEnum = "running"):
                """Create a task and schedule its executor. Pass the user's demand. Returns task_id and status."""
                return await mgr.create_task(demand, TaskStatus(initial_status), task_type)
        else:
            @tool
            async def create_task_tool(demand: str, initial_status: StatusEnum = "running"):
                """Create a task and schedule its executor. Pass the user's demand. Returns task_id and status."""
                return await mgr.create_task(demand, TaskStatus(initial_status))

        @tool
        async def cancel_task_tool(task_id: str):
            """Cancel a task by task_id."""
            return await mgr.cancel_task(task_id)

        @tool
        async def modify_task_tool(task_id: str, demand: str):
            """Update task parameters (e.g. change the demand). Only running/pending tasks can be modified."""
            return await mgr.modify_task(task_id, demand)

        @tool
        async def query_task_tool(task_id: str):
            """Return current task info (id, status, params, created_at)."""
            return await mgr.query_task(task_id)

        @tool
        async def start_task_tool(task_id: str):
            """Start a pending task and mark it as running."""
            return await mgr.start_task(task_id)

        @tool
        async def list_tasks_tool(status: str | None = None):
            """List tasks, optionally filtered by status (pending, running, completed, failed, canceled)."""
            return await mgr.list_tasks(status)

        @tool
        async def mark_complete_tool(task_id: str, result: str):
            """Mark a task as completed with a result summary."""
            return await mgr.mark_complete(task_id, result)

        if is_admin:
            return [
                create_task_tool,
                cancel_task_tool,
                modify_task_tool,
                query_task_tool,
                start_task_tool,
                list_tasks_tool,
            ]
        else:
            return [mark_complete_tool]
