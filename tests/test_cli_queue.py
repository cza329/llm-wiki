import asyncio
from wiki_preprocessor.cli_queue import Task, TaskQueue


def test_task_creation_minimal():
    t = Task(
        task_id="abc",
        user_id="u1",
        steps=["check"],
    )
    assert t.status == "queued"
    assert t.current_step == 0
    # timeout_seconds is None until enqueue auto-computes it
    assert t.timeout_seconds is None


def test_task_queue_enqueue_returns_task_id():
    q = TaskQueue()
    t = Task(task_id="abc", user_id="u1", steps=["check"])
    tid = asyncio.run(q.enqueue(t))
    assert tid == "abc"


def test_task_queue_per_user_isolation():
    """两个用户的任务互不阻塞，同用户串行。"""
    q = TaskQueue()
    order = []

    async def slow_handler(task, context):
        order.append(("start", task.user_id, task.steps[0]))
        await asyncio.sleep(0.05)
        order.append(("end", task.user_id, task.steps[0]))
        return "ok"

    q._step_handlers = {"check": slow_handler, "kg": slow_handler}

    async def run():
        t1 = Task(task_id="t1", user_id="u1", steps=["check"])
        t2 = Task(task_id="t2", user_id="u1", steps=["kg"])  # 同用户，串行
        t3 = Task(task_id="t3", user_id="u2", steps=["check"])  # 异用户，并行
        await q.enqueue(t1)
        await q.enqueue(t2)
        await q.enqueue(t3)
        await asyncio.sleep(0.3)

    asyncio.run(run())
    u1_events = [e for e in order if e[1] == "u1"]
    u1_start_indices = [i for i, e in enumerate(u1_events) if e[0] == "start"]
    u1_end_indices = [i for i, e in enumerate(u1_events) if e[0] == "end"]
    assert u1_start_indices[0] < u1_end_indices[0] < u1_start_indices[1]


def test_chain_executes_steps_in_order():
    """链式任务按顺序执行各步骤。"""
    q = TaskQueue()
    order = []

    async def handler(task, context):
        order.append(task.steps[task.current_step])
        return f"step-{task.steps[task.current_step]}"

    q.register_handler("check", handler)
    q.register_handler("kg", handler)

    async def run():
        t = Task(task_id="chain1", user_id="u1", steps=["check", "kg"])
        await q.enqueue(t)
        await asyncio.sleep(0.2)
        return t

    t = asyncio.run(run())
    assert order == ["check", "kg"]
    assert t.status == "completed"
    assert t.result_messages == ["step-check", "step-kg"]


def test_chain_aborts_on_step_failure():
    """链中某步失败则整链中止。"""
    q = TaskQueue()

    async def failing_handler(task, context):
        raise RuntimeError("boom")

    async def ok_handler(task, context):
        return "ok"

    q.register_handler("check", failing_handler)
    q.register_handler("kg", ok_handler)

    async def run():
        t = Task(task_id="chain2", user_id="u1", steps=["check", "kg"])
        await q.enqueue(t)
        await asyncio.sleep(0.2)
        return t

    t = asyncio.run(run())
    assert t.status == "failed"
    assert "boom" in t.error
    assert len(t.result_messages) == 0


def test_step_callback_fires_per_step():
    """Step callback fires once per step with the step's result string."""
    q = TaskQueue()

    async def handler(task, context):
        return f"result-{task.steps[task.current_step]}"

    q.register_handler("check", handler)
    q.register_handler("kg", handler)

    calls = []

    async def on_step(task, idx, result):
        calls.append((idx, result))

    q.set_step_callback(on_step)

    async def run():
        t = Task(task_id="step1", user_id="u1", steps=["check", "kg"])
        await q.enqueue(t)
        await asyncio.sleep(0.2)
        return t

    t = asyncio.run(run())
    assert t.status == "completed"
    assert calls == [(0, "result-check"), (1, "result-kg")]


def test_step_callback_absent_when_not_set():
    """No step callback registered — execution proceeds normally, no error."""
    q = TaskQueue()

    async def handler(task, context):
        return "ok"

    q.register_handler("check", handler)

    async def run():
        t = Task(task_id="step2", user_id="u1", steps=["check"])
        await q.enqueue(t)
        await asyncio.sleep(0.1)
        return t

    t = asyncio.run(run())
    assert t.status == "completed"
    assert t.result_messages == ["ok"]


def test_task_timeout_status():
    """任务超时被标记为 timeout。"""
    q = TaskQueue()

    async def slow_handler(task, context):
        await asyncio.sleep(10)
        return "done"

    q.register_handler("check", slow_handler)

    async def run():
        t = Task(task_id="t-timeout", user_id="u1", steps=["check"], timeout_seconds=1)
        await q.enqueue(t)
        await asyncio.sleep(2)
        return t

    t = asyncio.run(run())
    assert t.status == "timeout"
