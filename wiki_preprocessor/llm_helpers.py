"""强制启用流式输出 + 深度思考的 LLM 调用包装。

所有 Qwen (dashscope) 与 GLM (bigmodel) 的 chat.completions 调用都通过这里转发，
确保底层 payload 始终带 stream=true 和厂商对应的 thinking 开关。

thinking 永不关闭：即便流式返回空 content，兜底也只切换到非流式调用，
仍然保留 enable_thinking / thinking.type=enabled。
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Iterator, List, Tuple


def is_qwen_model(model: str) -> bool:
    return bool(re.search(r"qwen", model or "", re.IGNORECASE))


def is_glm_model(model: str) -> bool:
    return bool(re.search(r"\bglm\b", model or "", re.IGNORECASE))


def thinking_extra_body(model: str) -> Dict[str, Any]:
    """根据模型名返回厂商对应的深度思考开关。"""
    body: Dict[str, Any] = {}
    if is_qwen_model(model):
        body["enable_thinking"] = True
    if is_glm_model(model):
        body["thinking"] = {"type": "enabled"}
    return body


def _merge_call_kwargs(
    model: str,
    stream: bool,
    extra_body: Dict[str, Any] | None,
    kwargs: Dict[str, Any],
) -> Dict[str, Any]:
    """合并出带 thinking 开关 + 指定 stream 模式的 kwargs。"""
    body = thinking_extra_body(model)
    if extra_body:
        body.update(extra_body)
    final: Dict[str, Any] = {"stream": stream}
    if body:
        final["extra_body"] = body
    final.update(kwargs)
    return final


def forced_stream_kwargs(model: str, extra_body: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """合并出 stream=True + 强制思考的 kwargs，供 client.chat.completions.create 使用。"""
    return _merge_call_kwargs(model, True, extra_body, {})


def _iter_stream(stream: Iterable[Any]) -> Iterator[Any]:
    for chunk in stream:
        if not getattr(chunk, "choices", None):
            continue
        yield chunk


def drain_stream(stream: Iterable[Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """把流式响应拼接成 (content, tool_calls)。

    - content：所有 delta.content 累加
    - tool_calls：按 index 合并 delta.tool_calls，结构与 OpenAI 非流式 message.tool_calls 一致
    """
    content_parts: List[str] = []
    tool_buffers: Dict[int, Dict[str, Any]] = {}

    for chunk in _iter_stream(stream):
        delta = getattr(chunk.choices[0], "delta", None)
        if delta is None:
            continue
        c = getattr(delta, "content", None)
        if c:
            content_parts.append(c)
        tcs = getattr(delta, "tool_calls", None) or []
        for tc in tcs:
            idx = getattr(tc, "index", None)
            idx = 0 if idx is None else int(idx)
            buf = tool_buffers.setdefault(idx, {
                "id": "",
                "type": "function",
                "function": {"name": "", "arguments": ""},
            })
            fn = getattr(tc, "function", None)
            if fn is not None:
                if getattr(fn, "name", None):
                    buf["function"]["name"] += fn.name
                if getattr(fn, "arguments", None):
                    buf["function"]["arguments"] += fn.arguments
            if getattr(tc, "id", None):
                buf["id"] = tc.id
            if getattr(tc, "type", None):
                buf["type"] = tc.type

    tool_calls = [tool_buffers[k] for k in sorted(tool_buffers.keys())]
    return "".join(content_parts), tool_calls


def _non_stream_with_thinking(
    client: Any,
    model: str,
    extra_body: Dict[str, Any] | None,
    kwargs: Dict[str, Any],
) -> Tuple[str, List[Dict[str, Any]]]:
    """非流式调用，thinking 保持启用。返回 (content, tool_calls)。"""
    # stream_options 只在 stream=True 时合法，非流式调用前必须剥离
    kwargs = {k: v for k, v in kwargs.items() if k != "stream_options"}
    final = _merge_call_kwargs(model, False, extra_body, kwargs)
    resp = client.chat.completions.create(model=model, **final)
    msg = resp.choices[0].message
    content = getattr(msg, "content", "") or ""
    tool_calls: List[Dict[str, Any]] = []
    for i, tc in enumerate(getattr(msg, "tool_calls", []) or []):
        fn = getattr(tc, "function", None)
        tool_calls.append({
            "id": getattr(tc, "id", "") or f"call_{i}",
            "type": "function",
            "function": {
                "name": getattr(fn, "name", "") if fn else "",
                "arguments": getattr(fn, "arguments", "") if fn else "",
            },
        })
    return content, tool_calls


def chat_collect(client: Any, model: str, **kwargs: Any) -> Tuple[str, List[Dict[str, Any]]]:
    """强制流式 + 深度思考，并把响应聚合为 (content, tool_calls)。

    等价于一次非流式调用，但底层始终是 stream=true + thinking on。
    若流式 content 为空且没有 tool_calls（模型把答案全放在 reasoning_content），
    用相同 thinking 配置做一次非流式重试——content 字段通常会正常填充。
    tool_calls 非空时是正常的工具调用轮，不重试。
    """
    extra_body = kwargs.pop("extra_body", None)
    kwargs.pop("stream", None)
    final_kwargs = _merge_call_kwargs(model, True, extra_body, kwargs)
    stream = client.chat.completions.create(model=model, **final_kwargs)
    content, tool_calls = drain_stream(stream)
    if not content.strip() and not tool_calls:
        try:
            content, tool_calls = _non_stream_with_thinking(client, model, extra_body, kwargs)
        except Exception:
            pass
    return content, tool_calls


def stream_content_with_fallback(client: Any, model: str, **kwargs: Any) -> Iterator[str]:
    """流式生成 content 字符串。

    - 正常情况：逐 chunk yield delta.content
    - 异常情况：流式全程未产出 content 时（哪怕模型把答案放在 reasoning_content、
      或试图再次触发 tool_calls），用相同 thinking 配置做一次非流式重试，
      并把 content 一次性 yield 给上层

    thinking 永不关闭，兜底走非流式而非关 thinking。仅用于"最终回答"流式，
    不会被用于首轮工具决策——因此 content 为空即视为异常，需要兜底。
    """
    extra_body = kwargs.pop("extra_body", None)
    kwargs.pop("stream", None)
    final_kwargs = _merge_call_kwargs(model, True, extra_body, kwargs)
    has_content = False
    stream = client.chat.completions.create(model=model, **final_kwargs)
    for chunk in _iter_stream(stream):
        delta = getattr(chunk.choices[0], "delta", None)
        if delta is None:
            continue
        c = getattr(delta, "content", None)
        if c:
            has_content = True
            yield c
    if not has_content:
        try:
            content, _ = _non_stream_with_thinking(client, model, extra_body, kwargs)
            if content.strip():
                yield content
        except Exception:
            pass
