"""Per-task folder and session management."""
import asyncio
import os
from pathlib import Path


class FileManager:
    """Workspace + session storage per task."""

    def __init__(self) -> None:
        self._root = Path(os.getcwd()) / "workspace"

    def workspace_path(self, task_id: str) -> Path:
        """Path to task workspace (files produced/used during task)."""
        return self._root / task_id / "workspace"

    def session_path(self, task_id: str) -> Path:
        """Path to task session (conversation history)."""
        return self._root / task_id / "session"

    async def create_for_task(self, task_id: str) -> tuple[str, str]:
        """Create workspace and session dirs for a task. Returns (workspace_path, session_path) as strings."""
        ws = self.workspace_path(task_id)
        sess = self.session_path(task_id)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: ws.mkdir(parents=True, exist_ok=True))
        await loop.run_in_executor(None, lambda: sess.mkdir(parents=True, exist_ok=True))
        return str(ws), str(sess)



