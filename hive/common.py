import asyncio
from enum import Enum
from dataclasses import dataclass, field
from typing import Any


class EventPublisher(Enum):
    USER = "user"
    TASK_MANAGER = "task_manager"
    TASK_EXECUTOR = "task_executor"
    ENVIRONMENT = "environment"


class EventProcessor(Enum):
    USER = "user"
    TASK_MANAGER = "task_manager"
    TASK_EXECUTOR = "task_executor"


class EventType(Enum):
    TASK_CREATED = "task_created"
    TASK_CANCELED = "task_canceled"
    TASK_FAILED = "task_failed"
    TASK_COMPLETED = "task_completed"
    TASK_MODIFIED = "task_modified"
    USER_INPUT = "user_input"
    TASK_MANAGER_REPLY = "task_manager_reply"


@dataclass
class Event:
    publisher: EventPublisher
    processor: EventProcessor
    task_id: str
    type: EventType
    payload: Any = None

