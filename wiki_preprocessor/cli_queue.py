"""Per-user asyncio task queue with timeout support."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Awaitable, Optional

logger = logging.getLogger("wiki_preprocessor.cli_queue")


@dataclass
class Task:
    task_id: str
    user_id: str
    steps: list[str]
    arg: Optional[str] = None
    current_step: int = 0
    status: str = "queued"  # queued | running | completed | failed | timeout
    result_messages: list[str] = field(default_factory=list)
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    timeout_seconds: Optional[int] = None  # None = auto-compute from steps
    notify_context: Optional[dict] = None

    def to_dict(self) -> dict:
        # notify_context is intentionally excluded: it may contain non-serializable
        # objects (callables, locks, driver sessions) attached by the notification
        # layer. Only the task's own state should be serialized here.
        return {
            "task_id": self.task_id,
            "user_id": self.user_id,
            "steps": self.steps,
            "current_step": self.current_step,
            "status": self.status,
            "result_messages": self.result_messages,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "arg": self.arg,
        }


DEFAULT_TIMEOUTS = {
    "check": 15 * 60,
    "kg": 30 * 60,
    "fix": 60 * 60,
}


def compute_timeout(steps: list[str]) -> int:
    return sum(DEFAULT_TIMEOUTS.get(s, 15 * 60) for s in steps)


StepHandler = Callable[[Task, dict], Awaitable[str]]
StepCompleteCallback = Callable[[Task, int, str], Awaitable[None]]


class TaskQueue:
    def __init__(self):
        self._user_queues: dict[str, asyncio.Queue] = {}
        self._user_workers: dict[str, asyncio.Task] = {}
        self._tasks: dict[str, Task] = {}
        self._step_handlers: dict[str, StepHandler] = {}
        self._on_complete: Optional[Callable[[Task], Awaitable[None]]] = None
        self._on_step_complete: Optional[StepCompleteCallback] = None

    def register_handler(self, step_name: str, handler: StepHandler) -> None:
        self._step_handlers[step_name] = handler

    def set_completion_callback(self, cb: Callable[[Task], Awaitable[None]]) -> None:
        self._on_complete = cb

    def set_step_callback(self, cb: StepCompleteCallback) -> None:
        self._on_step_complete = cb

    async def enqueue(self, task: Task) -> str:
        if task.timeout_seconds is None:
            task.timeout_seconds = compute_timeout(task.steps)
        self._tasks[task.task_id] = task
        if task.user_id not in self._user_queues:
            q: asyncio.Queue = asyncio.Queue()
            self._user_queues[task.user_id] = q
            worker = asyncio.create_task(self._run_user_worker(task.user_id, q))
            self._user_workers[task.user_id] = worker
        await self._user_queues[task.user_id].put(task)
        return task.task_id

    async def _run_user_worker(self, user_id: str, q: asyncio.Queue) -> None:
        while True:
            task = await q.get()
            try:
                await asyncio.wait_for(self._execute_task(task), timeout=task.timeout_seconds)
            except asyncio.TimeoutError:
                task.status = "timeout"
                task.completed_at = datetime.now()
                logger.warning(f"Task {task.task_id} timed out")
                if self._on_complete:
                    await self._on_complete(task)
            except Exception as e:
                task.status = "failed"
                task.error = str(e)[:1000]
                task.completed_at = datetime.now()
                logger.error(f"Task {task.task_id} failed: {e}", exc_info=True)
                if self._on_complete:
                    await self._on_complete(task)
            else:
                task.status = "completed"
                task.completed_at = datetime.now()
                if self._on_complete:
                    await self._on_complete(task)
            q.task_done()

    async def _execute_task(self, task: Task) -> None:
        task.status = "running"
        task.started_at = datetime.now()
        context = {"project_path": "./my_wiki"}
        for i, step in enumerate(task.steps):
            task.current_step = i
            handler = self._step_handlers.get(step)
            if handler is None:
                raise ValueError(f"No handler registered for step: {step}")
            result = await handler(task, context)
            task.result_messages.append(result)
            if self._on_step_complete:
                await self._on_step_complete(task, i, result)

    def get_task(self, task_id: str) -> Optional[Task]:
        return self._tasks.get(task_id)

    def get_user_tasks(self, user_id: str) -> list[Task]:
        return [t for t in self._tasks.values() if t.user_id == user_id]

    async def shutdown(self) -> None:
        """Cancel all user workers and clear queues. Safe to call multiple times."""
        for worker in self._user_workers.values():
            worker.cancel()
        # Wait for cancellations to complete
        for worker in self._user_workers.values():
            try:
                await worker
            except asyncio.CancelledError:
                pass
        self._user_workers.clear()
        self._user_queues.clear()
