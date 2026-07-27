"""FastAPI endpoints for the CLI service.

Endpoints:
- POST /api/cli/dispatch          submit a command (sync returns result, async queues)
- GET  /api/cli/tasks             list user's tasks
- GET  /api/cli/task/{task_id}    task detail
- POST /api/cli/quote/toggle      toggle quote mode
- POST /api/cli/sync              execute sync command (unused by connect, kept for web)
"""

import logging
import re
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .cli_queue import Task, TaskQueue
from . import cli_tasks

logger = logging.getLogger("wiki_preprocessor.cli_service")

# Easter-egg digits. A standalone /d+ (d repeated) returns a random text from
# that digit's list. In a chain, ddd... normalizes to canonical step "d".
EASTER_DIGITS = ("9", "8", "7", "6")

_PRAISE_TEXTS = [
    "Praise Tzeentch!",
    "礼赞万变之主！",
    "Praise the Changer of Ways!",
    "赞美万变之主！",
    "Praise the Lord of Change and Wisdom!",
    "司掌嬗变与真知之上主，荣光永驻！",
    "Glory to the Architect of Fate!",
    "命运织造者，宏图万古长存！",
    "Hail the Great Conspirator!",
    "至伟阴谋之主，万界皆入彀中！",
    "Blessed be the Crystal Labyrinth!",
    "水晶迷宫，圣域无疆，迷途即归途！",
    "Knowledge is power, and change is eternal!",
    "真知即权柄，嬗变乃永恒！",
]

_BLOOD_TEXTS = [
    "Blood for the Blood God! Skulls for the Skull Throne!",
    "血祭血神，颅献颅座！",
    "Praise Khorne, the Brass King!",
    "礼赞黄铜之主，兵戈之极！",
    "Glory to the Lord of Battles!",
    "荣耀归于战争之王！",
    "Hail the Taker of Skulls!",
    "叩首夺颅之主，死神亦需俯首！",
    "Might is right, and rage is holy!",
    "Khorne cares not from whence the blood flows.",
    "血神不问血出何脉，但求赤潮淹没苍生。",
    "Let the rivers run red, and the earth choke on brass and bone.",
    "愿血河奔流不息，愿厚土窒于铜骨。",
    "In the clash of axes, His voice is heard; in the splitting of skulls, His will is done.",
]

_NURGLE_TEXTS = [
    "Praise Father Nurgle, the Plague God!",
    "颂赞纳垢慈父，疫病之主，万物归朽之恩主！",
    "Glory to Grandfather Nurgle!",
    "礼赞纳垢祖父，赐福绵延，腐生不息！",
    "Hail the Lord of Decay and Rebirth!",
    "叩首衰朽与复苏之主，枯荣同归，生死一梦！",
    "Blessed be the Garden of Nurgle!",
    "福哉纳垢圣园，疫疠繁花，脓血为露！",
    "In His cauldron, all afflictions are brewed with love.",
    "圣釜熬煮万般苦，皆是慈父舐犊情。",
    "From decay comes life, and from despair comes hope.",
    "朽肉生华，疫骸孕灵；绝望之渊，乃见慈恩。",
    "Embrace the rot, for it is the embrace of the Father.",
    "His gifts are many, and His love is endless. We are but vessels for His blessings.",
    "The fly buzzes, the maggot feasts, and in their joy, we find salvation.",
]

_SLAANESH_TEXTS = [
    "Praise Slaanesh, the Prince of Pleasure!",
    "礼赞欢愉王子色孽！",
    "Glory to the Lord of Excess!",
    "荣光归于过剩之主，穷极奢靡，欲壑成圣！",
    "Hail the Dark Prince of Pain and Ecstasy!",
    "叩首暗渊王储，痛楚为弦，狂喜为歌！",
    "Blessed be She Who Thirsts!",
    "In His six circles, perfection is forged through agony.",
    "Pain is but the chisel that sculpts perfection; pleasure is the masterpiece revealed.",
    "痛楚乃雕琢至美之凿，欢愉即神作不朽之瞬；肌理寸裂，方见圣颜。",
    "Deny nothing, experience all. To abstain is the only true sin.",
    "The scream of the dying is the sweetest symphony; let the galaxy sing for Him.",
    "Flesh is but clay, and desire is the fire. Let us burn, and be remade in His image.",
    "A single drop of His nectar is worth an ocean of mortal sorrow.",
]

_EASTER_TEXTS = {
    "9": _PRAISE_TEXTS,
    "8": _BLOOD_TEXTS,
    "7": _NURGLE_TEXTS,
    "6": _SLAANESH_TEXTS,
}

KNOWN_COMMANDS = {"help", "ls", "check", "kg", "fix", "status", "quote", "top"} | set(EASTER_DIGITS)
SYNC_COMMANDS = {"help", "ls", "status", "quote"}


class DispatchRequest(BaseModel):
    user_id: str
    raw_text: str
    notify_context: dict = {}
    arg: Optional[str] = None


class QuoteToggleRequest(BaseModel):
    user_id: str


def _parse_command(raw_text: str) -> dict:
    """Parse raw_text into a command spec.

    Returns:
        {"type": "unknown", "cmd": str} |
        {"type": "easter", "digit": str} |
        {"type": "chain", "commands": list[str], "arg": str | None} |
        {"type": "empty"}  # only "/" or whitespace
    """
    trimmed = raw_text.strip()
    if not trimmed.startswith("/") or trimmed == "/":
        return {"type": "empty"}

    # Standalone easter egg: /d+ where d ∈ EASTER_DIGITS
    if len(trimmed) >= 2 and trimmed[1] in EASTER_DIGITS and re.fullmatch(r"/" + trimmed[1] + r"+", trimmed):
        return {"type": "easter", "digit": trimmed[1]}

    # Split on "/" everywhere. Each segment may be "cmd" or "cmd arg".
    # The chain arg is taken from the last segment that has a space
    # (so "/top 3/ls" → cmds=[top, ls], arg="3";
    #  "/check/kg/fix extra" preserves old behavior with arg="extra").
    body = trimmed[1:]
    raw_segments = body.split("/")
    cmd_names: list[str] = []
    chain_arg: Optional[str] = None
    for seg in raw_segments:
        if not seg:
            continue
        # Easter-egg segment: a single easter digit repeated (e.g. 99, 888)
        if seg[0] in EASTER_DIGITS and re.fullmatch(seg[0] + r"+", seg):
            cmd_names.append(seg[0])
            continue
        parts = seg.split(None, 1)
        cmd_names.append(parts[0].lower())
        if len(parts) > 1:
            chain_arg = parts[1]
    if not cmd_names:
        return {"type": "empty"}

    for c in cmd_names:
        if c not in KNOWN_COMMANDS:
            return {"type": "unknown", "cmd": c}

    return {"type": "chain", "commands": cmd_names, "arg": chain_arg}


class CLIService:
    def __init__(self):
        self.queue = TaskQueue()
        self.queue.register_handler("check", cli_tasks.cmd_check)
        self.queue.register_handler("kg", cli_tasks.cmd_kg)
        self.queue.register_handler("fix", cli_tasks.cmd_fix)
        self.queue.register_handler("top", cli_tasks.cmd_top)
        # Sync commands also need queue handlers so they work inside chains
        # (e.g. /ls/check/kg/fix/ls). Single-command sync invocations bypass
        # the queue via the short-circuit in dispatch().
        for sync_cmd in SYNC_COMMANDS:
            self.queue.register_handler(sync_cmd, self._make_sync_wrapper(sync_cmd))
        # Easter-egg steps (canonical digit); reachable when /d+ appears in a chain.
        for digit in EASTER_DIGITS:
            self.queue.register_handler(digit, _make_easter_handler(digit))
        self.queue.set_step_callback(self._on_step_complete)
        self.queue.set_completion_callback(self._on_task_complete)

    def _make_sync_wrapper(self, cmd: str):
        """Wrap a sync command (_execute_sync) as an async queue handler."""
        async def wrapper(task, context):
            return _execute_sync(cmd, task.user_id, task.arg, self.queue)
        return wrapper

    async def _on_step_complete(self, task: Task, step_idx: int, result: str) -> None:
        """Send each step's result immediately to the user (one message per step)."""
        ctx = task.notify_context or {}
        if not ctx or task.user_id == "web-admin":
            return  # web端不通知
        try:
            import httpx
            async with httpx.AsyncClient() as client:
                await client.post(
                    f"{ctx.get('api_base', '')}/api/internal/cli-notify",
                    json={
                        "userId": ctx.get("from_user_id", task.user_id),
                        "taskId": task.task_id,
                        "status": "running",
                        "message": result,
                        "contextToken": ctx.get("context_token"),
                    },
                    timeout=10,
                )
        except Exception as e:
            logger.warning(f"notify_step failed for task {task.task_id} step {step_idx}: {e}")

    async def _on_task_complete(self, task: Task) -> None:
        """Called when a task finishes. Steps already streamed their own results,
        so on success we send nothing; on failure/timeout we send a short notice.
        """
        ctx = task.notify_context or {}
        if not ctx or task.user_id == "web-admin":
            return
        if task.status not in ("failed", "timeout"):
            return  # success — step callbacks already delivered each result
        try:
            import httpx
            async with httpx.AsyncClient() as client:
                await client.post(
                    f"{ctx.get('api_base', '')}/api/internal/cli-notify",
                    json={
                        "userId": ctx.get("from_user_id", task.user_id),
                        "taskId": task.task_id,
                        "status": task.status,
                        "message": self._format_task_result(task),
                        "contextToken": ctx.get("context_token"),
                    },
                    timeout=10,
                )
        except Exception as e:
            logger.warning(f"notify_complete failed for task {task.task_id}: {e}")

    @staticmethod
    def _format_task_result(task: Task) -> str:
        cmd_str = "/".join(task.steps)
        header = f"[任务 #{task.task_id} 完成] /{cmd_str}"
        if task.status == "failed":
            header = f"[任务 #{task.task_id} 失败] /{cmd_str}\n错误: {task.error}"
        elif task.status == "timeout":
            header = f"[任务 #{task.task_id} 超时] /{cmd_str}"
        body = "\n\n".join(task.result_messages) if task.result_messages else ""
        return f"{header}\n\n{body}" if body else header


def _make_easter_handler(digit: str):
    """Factory: build a queue handler that returns a random text for the given easter digit."""
    async def handler(task, context) -> str:
        import random
        return random.choice(_EASTER_TEXTS[digit])
    return handler


def register_cli_endpoints(app: FastAPI, svc: CLIService) -> None:
    @app.post("/api/cli/dispatch")
    async def dispatch(req: DispatchRequest):
        parsed = _parse_command(req.raw_text)

        if parsed["type"] == "empty":
            raise HTTPException(status_code=400, detail="空命令")
        if parsed["type"] == "unknown":
            raise HTTPException(status_code=400, detail=f"未知命令: /{parsed['cmd']}，发送 /help 查看可用命令")
        if parsed["type"] == "easter":
            # Standalone /d+ fast-path: return inline text without queueing.
            import random
            return {"status": "completed", "task_id": None, "result": random.choice(_EASTER_TEXTS[parsed["digit"]])}

        # chain
        commands = parsed["commands"]
        arg = parsed["arg"]

        # Sync command: execute immediately, no queue
        if len(commands) == 1 and commands[0] in SYNC_COMMANDS:
            task_id = uuid.uuid4().hex[:8]
            result = _execute_sync(commands[0], req.user_id, arg, svc.queue)
            return {"status": "completed", "task_id": task_id, "result": result}

        # Async command or chain: enqueue
        task_id = uuid.uuid4().hex[:8]
        task = Task(
            task_id=task_id,
            user_id=req.user_id,
            steps=commands,
            arg=arg,
            notify_context=req.notify_context,
        )
        await svc.queue.enqueue(task)
        return {"status": "queued", "task_id": task_id, "result": None}

    @app.get("/api/cli/tasks")
    async def list_tasks(user_id: str):
        tasks = svc.queue.get_user_tasks(user_id)
        return {"tasks": [t.to_dict() for t in tasks]}

    @app.get("/api/cli/task/{task_id}")
    async def task_detail(task_id: str, user_id: str = ""):
        t = svc.queue.get_task(task_id)
        if not t or (user_id and t.user_id != user_id):
            raise HTTPException(status_code=404, detail="任务不存在")
        return t.to_dict()

    @app.post("/api/cli/quote/toggle")
    async def quote_toggle(req: QuoteToggleRequest):
        msg = cli_tasks.cmd_quote_toggle(req.user_id)
        return {"message": msg, "enabled": cli_tasks.get_quote_state(req.user_id)}


def _execute_sync(cmd: str, user_id: str, arg: Optional[str], queue: TaskQueue) -> str:
    """Execute a sync command immediately and return result."""
    if cmd == "help":
        return cli_tasks.cmd_help()
    if cmd == "ls":
        return cli_tasks.cmd_ls()
    if cmd == "quote":
        return cli_tasks.cmd_quote_toggle(user_id)
    if cmd == "status":
        return cli_tasks.cmd_status_user(queue, user_id, arg)
    raise ValueError(f"No sync handler for {cmd}")
