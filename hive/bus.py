"""Message bus: asyncio queue(s) and async dispatch loop."""

import asyncio
import logging
from typing import Any

from hive.common import Event


logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class MessageBus:
    """Single async loop consuming from a queue and dispatching by message kind."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=20)
        self._running = False
        self._loop_task: asyncio.Task[Any] | None = None
        self._event_handler = None

    def register_event_handler(self, event_handler):
        self._event_handler = event_handler

    def put_nowait(self, event: Event) -> None:
        """Enqueue a message without awaiting (raises if full)."""
        logger.debug(f"[BUS] Receive {event.type} event from {event.publisher} to {event.processor} with payload {str(event.payload)}")
        self._queue.put_nowait(event)

    async def put(self, event: Event) -> None:
        """Enqueue a message, waiting if queue is full."""
        logger.debug(f"[BUS] Receive {event.type} event from {event.publisher} to {event.processor} with payload {str(event.payload)}")
        await self._queue.put(event)

    def _on_event_done(self, task: asyncio.Task[Any]) -> None:
        """Callback when event handler task finishes: ensure task_done() and log errors."""
        self._queue.task_done()
        try:
            task.result()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.exception("Event handler failed: %s", e)

    async def _dispatch_loop(self) -> None:
        """Long-lived loop: get message, dispatch by kind. Handlers run concurrently (non-blocking)."""
        logger.info("MessageBus: dispatch loop started")
        while self._running:
            try:
                event = await self._queue.get()
            except asyncio.CancelledError:
                break
            task = asyncio.create_task(self._event_handler(event))
            task.add_done_callback(self._on_event_done)
        logger.info("MessageBus: dispatch loop stopped")

    def start(self) -> None:
        """Start the dispatch loop as a background task."""
        if self._running:
            logger.debug("MessageBus: already running, skip start")
            return
        self._running = True
        self._loop_task = asyncio.create_task(self._dispatch_loop())
        logger.info("MessageBus: started")

    async def stop(self) -> None:
        """Stop the dispatch loop and wait for it."""
        self._running = False
        logger.info("MessageBus: stopping")
        if self._loop_task:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
            self._loop_task = None
