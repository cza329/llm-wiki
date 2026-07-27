import asyncio
import json
import logging
import re
import tempfile
from datetime import datetime
from pathlib import Path

import requests as http_requests
import urllib3
urllib3.disable_warnings()
_orig_send = http_requests.Session.send
def _patched_send(self, request, **kwargs):
    kwargs['verify'] = False
    return _orig_send(self, request, **kwargs)
http_requests.Session.send = _patched_send

import gradio as gr
import yaml
from openai import OpenAI

from wiki_preprocessor.llm_helpers import (
    chat_collect,
    stream_content_with_fallback,
    thinking_extra_body,
)
from wiki_preprocessor.dispatcher import (
    DEFAULT_IMAGE_EXTS,
    DEFAULT_AUDIO_EXTS,
    DEFAULT_VIDEO_EXTS,
    DEFAULT_DOCUMENT_EXTS,
    dispatch_file,
)
from wiki_preprocessor.operations import (
    _load_runtime_config,
    run_lint,
    fix_orphan_pages,
    run_dedup_detection as _run_dedup_detection_raw,
    confirm_dedup_merge,
    enrich_wikilinks_all,
    build_graph,
    get_graph_insights,
)


def run_dedup_detection(project_path):
    """Wraps operations.run_dedup_detection to return gr.update for gradio."""
    text, choices = _run_dedup_detection_raw(project_path)
    return text, gr.update(choices=choices)

SUPPORTED_FILE_EXTS = DEFAULT_IMAGE_EXTS | DEFAULT_AUDIO_EXTS | DEFAULT_VIDEO_EXTS | DEFAULT_DOCUMENT_EXTS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("wiki_preprocessor")

CONFIG_PATH = Path("config.yaml")
WIKI_DIR = Path("./my_wiki/wiki")

# Tool definition for wiki_search
WIKI_SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "wiki_search",
        "description": "在已编译的知识库中搜索 wiki 页面。可搜索实体、概念、源摘要等结构化知识页面。当用户提问关于知识库中已有的项目、技术、概念或人物时，调用此工具查找相关 wiki 页面。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索关键词，如实体名、概念名、项目名等",
                }
            },
            "required": ["query"],
        },
    },
}


def _save_model(model_id: str):
    """Save model_id to config.yaml."""
    cfg = {}
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
    if "llm" not in cfg:
        cfg["llm"] = {}
    cfg["llm"]["compile_model"] = model_id
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(cfg, f, allow_unicode=True, default_flow_style=False)


def _get_openai_client(config: dict) -> OpenAI:
    import httpx
    llm = config.get("llm", {})
    http_client = httpx.Client(verify=False, timeout=120.0)
    return OpenAI(
        api_key=llm.get("api_key", ""),
        base_url=llm.get("api_base", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        http_client=http_client,
    )


def _is_qwen_thinking_model(model: str) -> bool:
    # 已废弃：所有调用都通过 llm_helpers 强制流式 + 深度思考
    return True


def _extract_title(content: str) -> str | None:
    """Extract title from YAML frontmatter."""
    m = re.match(r"^---\s*\n([\s\S]*?)\n---", content)
    if not m:
        return None
    for line in m.group(1).splitlines():
        line = line.strip()
        if line.startswith("title:"):
            val = line[len("title:"):].strip()
            if (val.startswith('"') and val.endswith('"')) or (
                val.startswith("'") and val.endswith("'")
            ):
                val = val[1:-1]
            return val
    return None


def wiki_search(query: str, top_k: int = 5) -> str:
    """Search compiled wiki pages using hybrid search (keyword + optional vector)."""
    if not WIKI_DIR.exists():
        return json.dumps({"error": "Wiki 尚未编译。请先在【知识编译】标签页中编译知识库。"}, ensure_ascii=False)

    config = _load_runtime_config()

    # Try hybrid search if embedding is enabled
    embedding_cfg = config.get("embedding", {})
    if embedding_cfg.get("enabled") and embedding_cfg.get("endpoint"):
        from wiki_preprocessor.embedding import EmbeddingConfig
        from wiki_preprocessor.hybrid_search import hybrid_search

        ecfg = EmbeddingConfig(
            enabled=True,
            endpoint=embedding_cfg.get("endpoint", ""),
            api_key=embedding_cfg.get("api_key", ""),
            model=embedding_cfg.get("model", ""),
            max_chunk_chars=embedding_cfg.get("max_chunk_chars", 1000),
            overlap_chunk_chars=embedding_cfg.get("overlap_chunk_chars", 200),
        )
        project_path = config.get("llm_wiki", {}).get("project_path", "./my_wiki")
        response = hybrid_search(project_path, query, ecfg, top_k=top_k)

        results = []
        for r in response.results:
            # Read full content for cited articles
            fpath = WIKI_DIR / r.path
            content = ""
            try:
                content = fpath.read_text(encoding="utf-8")[:8000]
            except Exception:
                pass
            results.append({
                "path": r.path,
                "title": r.title,
                "content": content or r.snippet,
                "score": r.score,
                "vectorScore": r.vector_score,
            })

        if not results:
            return json.dumps({
                "articles": [],
                "message": f"No wiki pages found for '{query}' (mode: {response.mode}, token: {response.token_hits}, vector: {response.vector_hits})",
            }, ensure_ascii=False)

        # Title safety net: never ship an empty title (breaks WeChat rendering).
        for r in results:
            if not r.get("title"):
                r["title"] = Path(r["path"]).stem

        return json.dumps({"articles": results, "mode": response.mode}, ensure_ascii=False)

    # Fallback: keyword search
    query_lower = query.lower()
    results = []
    seen = set()

    for f in sorted(WIKI_DIR.rglob("*.md")):
        if not f.is_file() or f.name.startswith("."):
            continue

        content = f.read_text(encoding="utf-8")
        rel_path = str(f.relative_to(WIKI_DIR)).replace("\\", "/")
        title = _extract_title(content) or f.stem

        score = 0
        if query_lower in f.stem.lower():
            score = 3
        elif query_lower in title.lower():
            score = 2
        elif query_lower in content.lower():
            score = 1

        if score > 0 and rel_path not in seen:
            seen.add(rel_path)
            results.append({
                "path": rel_path,
                "title": title,
                "content": content[:8000],
                "score": score,
            })

    results.sort(key=lambda x: x["score"], reverse=True)
    results = results[:top_k]

    if not results:
        return json.dumps({"articles": [], "message": f"No wiki pages found for '{query}'"}, ensure_ascii=False)

    return json.dumps({"articles": results}, ensure_ascii=False)


def _execute_tool(tool_call, top_k: int = 5) -> str:
    """Execute a tool call and return the result, with context budget truncation.

    Accepts both OpenAI SDK object (tool_call.function.name) and dict form
    ({'function': {'name': ..., 'arguments': ...}}).
    """
    if isinstance(tool_call, dict):
        fn = tool_call.get("function", {}) or {}
        fn_name = fn.get("name", "")
        raw_args = fn.get("arguments", "{}") or "{}"
    else:
        fn_name = tool_call.function.name
        raw_args = tool_call.function.arguments
    args = json.loads(raw_args)
    if fn_name == "wiki_search":
        result = wiki_search(args.get("query", ""), top_k=top_k)
        # Apply context budget truncation
        try:
            result_data = json.loads(result)
            articles = result_data.get("articles", [])
            if articles:
                config = _load_runtime_config()
                articles = _truncate_wiki_results(articles, config)
                result_data["articles"] = articles
                result = json.dumps(result_data, ensure_ascii=False)
        except Exception:
            pass
        return result
    return json.dumps({"error": f"Unknown tool: {fn_name}"})


def _file_type_label(ext: str) -> str:
    if ext in DEFAULT_IMAGE_EXTS:
        return "IMAGE"
    elif ext in DEFAULT_AUDIO_EXTS:
        return "AUDIO"
    else:
        return "DOC"


def process_files(files, project_path, progress=gr.Progress()):
    if not files:
        return "请上传文件。", None
    if not project_path:
        return "请填写 llm_wiki 项目路径。", None

    config = _load_runtime_config()
    sources_dir = Path(project_path) / "raw" / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)

    results = []
    total = len(files)

    for i, file_info in enumerate(files):
        path = Path(file_info.name) if hasattr(file_info, "name") else Path(file_info)
        ext = path.suffix.lower()
        label = _file_type_label(ext)
        progress((i + 1) / total, desc=f"[{label}] 处理中: {path.name}")

        try:
            out = dispatch_file(path, sources_dir, config)
            results.append(f"  [{label}]  {path.name}  -->  {out.name}")
        except Exception as e:
            results.append(f"  [FAIL]  {path.name}  -->  {e}")
            logger.error(f"Failed: {path.name}: {e}")

    header = f"处理完成：{len(results)} 个文件 --> {sources_dir}\n\n"
    return header + "\n".join(results), str(sources_dir)


def _parse_text_tool_call(text: str) -> tuple[str, str] | None:
    """Parse text-formatted tool call from various LLM output formats."""
    import re

    # Format 1: <wiki_search query="xxx"> or <wiki_search>xxx</wiki_search>
    m = re.search(r'<\s*wiki_search[^>]*>', text, re.DOTALL)
    if m:
        tag = m.group(0)
        qm = re.search(r'query\s*=\s*["\']([^"\']+)["\']', tag)
        if qm:
            return "wiki_search", f'{{"query": "{qm.group(1)}"}}'
        end_m = re.search(r'<\s*wiki_search[^>]*>(.*?)<\/\s*wiki_search\s*>', text, re.DOTALL)
        if end_m:
            return "wiki_search", end_m.group(1).strip()
        qm2 = re.search(r'query["\']?\s*[:=]\s*["\']?([^"\'}\s]+)["\']?', tag)
        if qm2:
            return "wiki_search", f'{{"query": "{qm2.group(1)}"}}'
        return "wiki_search", ""

    # Format 2: [[wiki_search xxx]]
    m = re.search(r'\[\[wiki_search\s*(.*?)\]\]', text, re.DOTALL)
    if m:
        return "wiki_search", m.group(1).strip()

    # Format 3: /wiki_search query="xxx" or /wiki_search("xxx") — slash-command / function-call style
    m = re.search(r'/wiki_search\s+', text)
    if m:
        remainder = text[m.end():].strip()
        # Try: query="xxx" or query="xxx"
        qm = re.search(r'query\s*=\s*["\']([^"\']+)["\']', remainder)
        if qm:
            return "wiki_search", f'{{"query": "{qm.group(1)}"}}'
        # Try: ("xxx") or ("xxx")
        qm = re.search(r'\(\s*["\']([^"\']+)["\']\s*\)', remainder)
        if qm:
            return "wiki_search", f'{{"query": "{qm.group(1)}"}}'
        # Try: bare word after /wiki_search
        qm = re.search(r'^(\S+)', remainder)
        if qm:
            return "wiki_search", f'{{"query": "{qm.group(1)}"}}'

    # Format 4: wiki_search(query="xxx") or wiki_search("xxx") — function-call style without slash
    m = re.search(r'\bwiki_search\s*\(', text)
    if m:
        remainder = text[m.end():].strip()
        qm = re.search(r'query\s*=\s*["\']([^"\']+)["\']', remainder)
        if qm:
            return "wiki_search", f'{{"query": "{qm.group(1)}"}}'
        qm = re.search(r'["\']([^"\']+)["\']', remainder)
        if qm:
            return "wiki_search", f'{{"query": "{qm.group(1)}"}}'

    # Format 5: <tool_call>wiki_search<arg_key>query</arg_key><arg_value>xxx</arg_value></tool_call>
    m = re.search(r'<tool_call>\s*wiki_search\s*<arg_key>\s*query\s*</arg_key>\s*<arg_value>\s*(.*?)\s*</arg_value>', text, re.DOTALL)
    if m:
        return "wiki_search", f'{{"query": "{m.group(1)}"}}'

    return None


def _extract_tool_args(arg_text: str) -> dict:
    """Extract tool arguments from text."""
    import re
    args = {}
    m = re.search(r'query\s*[:=]\s*["\']?([^"\'}\s]+)["\']?', arg_text)
    if m:
        args["query"] = m.group(1)
    m = re.search(r'@"query":\s*"([^"]+)"@', arg_text)
    if m:
        args["query"] = m.group(1)
    try:
        parsed = json.loads(arg_text)
        if isinstance(parsed, dict):
            args.update(parsed)
    except Exception:
        pass
    return args


def _truncate_wiki_results(articles: list, config: dict) -> list:
    """Truncate wiki search results to fit context budget."""
    from wiki_preprocessor.context_budget import compute_context_budget, truncate_pages_to_budget

    max_ctx = config.get("llm", {}).get("max_context_size", 0)
    budget = compute_context_budget(max_ctx)
    pages = [{"content": a.get("content", ""), "path": a.get("path", ""), "title": a.get("title", "")} for a in articles]
    truncated = truncate_pages_to_budget(pages, budget)
    # Merge back
    result = []
    for t_page in truncated:
        for a in articles:
            if a.get("path") == t_page["path"]:
                result.append({**a, "content": t_page["content"]})
                break
    return result


def _chat_simple(message: str, history: list, model_id: str = "", top_k: int = 5) -> dict:
    """Non-streaming RAG chat for API consumers (e.g. WeChat bridge)."""
    config = _load_runtime_config()
    api_key = config.get("vlm", {}).get("api_key", "")
    if not api_key:
        return {"reply": "API Key 未配置。请在 config.yaml 中设置 vlm.api_key。", "cited_articles": []}

    client = _get_openai_client(config)
    model = model_id or config.get("llm", {}).get("compile_model", "qwen3.5-plus")

    messages = [
        {"role": "system", "content": (
            "你是一个知识库助手。当用户提问时，你必须先调用 wiki_search 工具搜索知识库中的相关页面，"
            "然后基于搜索结果回答问题。回答时请使用标准 Markdown 链接格式（[页面标题](/wiki/<type>/<slug>.md)）引用相关 wiki 页面；不要使用 [[wikilink]] 语法。"
            "如果搜索结果为空，可以结合自身知识回答，但需说明知识库中暂无相关内容。"
            "请用简洁自然的中文回复。"
        )},
    ]
    for h in history:
        messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": message})

    # Transient network errors (ECONNRESET, read timeout, 502 from upstream)
    # deserve one retry beyond OpenAI SDK's built-in attempts. DashScope has
    # been observed returning 502 intermittently; one more try usually clears.
    _TRANSIENT_HINTS = ("econnreset", "connection reset", "read timeout",
                        "502", "503", "504", "bad gateway")
    last_err = None
    for attempt in range(2):  # 1 retry
        try:
            reply, tool_calls = chat_collect(
                client,
                model,
                messages=messages,
                tools=[WIKI_SEARCH_TOOL],
                tool_choice="auto",
            )
            break
        except Exception as e:
            last_err = e
            err_text = str(e).lower()
            if attempt == 0 and any(h in err_text for h in _TRANSIENT_HINTS):
                import time
                time.sleep(1.5)
                continue
            return {"reply": f"LLM 调用失败: {e}", "cited_articles": []}
    else:
        return {"reply": f"LLM 调用失败: {last_err}", "cited_articles": []}

    cited_articles = []
    if tool_calls:
        # OpenAI tool_calls 元数据补全（部分模型不返回 id/type）
        for tc in tool_calls:
            if not tc.get("id"):
                tc["id"] = "call_" + (tc.get("function", {}).get("name", "anon") or "anon")
            if not tc.get("type"):
                tc["type"] = "function"
        messages.append({
            "role": "assistant",
            "content": reply or "",
            "tool_calls": tool_calls,
        })

        for tool_call in tool_calls:
            tool_result = _execute_tool(tool_call, top_k=top_k)
            messages.append({
                "role": "tool",
                "content": tool_result,
                "tool_call_id": tool_call.get("id"),
            })
            try:
                result_data = json.loads(tool_result)
                for art in result_data.get("articles", []):
                    cited_articles.append({
                        "path": art.get("path", ""),
                        "title": art.get("title", art.get("path", "")),
                        "content": art.get("content", ""),
                    })
            except Exception:
                pass

        try:
            reply, _ = chat_collect(client, model, messages=messages)
        except Exception as e:
            reply = f"生成回答失败: {e}"
    else:
        # Handle text-formatted tool call (GLM may output this format)
        text_tool = _parse_text_tool_call(reply)
        if text_tool:
            tool_name, arg_text = text_tool
            args = _extract_tool_args(arg_text)
            if tool_name == "wiki_search" and args.get("query"):
                tool_result = wiki_search(args["query"], top_k=top_k)
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content": f"工具调用结果：\n{tool_result}\n\n请基于上述搜索结果回答用户问题。"})

                try:
                    result_data = json.loads(tool_result)
                    for art in result_data.get("articles", []):
                        cited_articles.append({
                            "path": art.get("path", ""),
                            "title": art.get("title", art.get("path", "")),
                            "content": art.get("content", ""),
                        })
                except Exception:
                    pass

                try:
                    reply, _ = chat_collect(client, model, messages=messages)
                except Exception as e:
                    reply = f"生成回答失败: {e}"

    # Empty-reply safety net: model sometimes returns blank content with thinking
    # fully in reasoning_content. Without this guard the user gets an empty message
    # plus a confusing citation block.
    if not (reply or "").strip():
        if cited_articles:
            reply = "(模型未返回正文，已为您检索到下列知识库页面，请基于引用重试或换种问法。)"
        else:
            reply = "(模型未返回正文，请稍后重试或换种问法。)"

    return {"reply": reply, "cited_articles": cited_articles}


def chat_respond_stream(message, history, model_id):
    """Streaming chat with tool calling for wiki page citation."""
    if not message.strip():
        yield history
        return

    config = _load_runtime_config()
    api_key = config.get("vlm", {}).get("api_key", "")
    if not api_key:
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": "API Key 未配置。请在 config.yaml 中设置 vlm.api_key。"})
        yield history
        return

    client = _get_openai_client(config)
    model = model_id or config.get("llm", {}).get("compile_model", "qwen3.5-plus")

    # Build messages from history
    messages = [
        {"role": "system", "content": (
            "你是一个知识库助手。当用户提问时，你必须先调用 wiki_search 工具搜索知识库中的相关页面，"
            "然后基于搜索结果回答问题。不要凭自身知识回答，务必使用 wiki_search 工具获取信息。"
            "回答时请使用 OKF v0.1 标准 Markdown 链接格式（[页面标题](/wiki/<type>/<slug>.md)）引用相关 wiki 页面；"
            "禁止使用 [[wikilink]] 语法——OKF 不支持。"
        )},
    ]
    for h in history:
        messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": message})

    # Add user message to history
    history.append({"role": "user", "content": message})

    # First call: check if model wants to call tools (强制流式 + 深度思考)
    try:
        first_reply, tool_calls = chat_collect(
            client,
            model,
            messages=messages,
            tools=[WIKI_SEARCH_TOOL],
            tool_choice="auto",
        )
    except Exception as e:
        history.append({"role": "assistant", "content": f"LLM 调用失败: {e}"})
        yield history
        return

    # If tool calls, execute them and get final response with streaming
    cited_articles = []
    if tool_calls:
        for tc in tool_calls:
            if not tc.get("id"):
                tc["id"] = "call_" + (tc.get("function", {}).get("name", "anon") or "anon")
            if not tc.get("type"):
                tc["type"] = "function"
        messages.append({
            "role": "assistant",
            "content": first_reply or "",
            "tool_calls": tool_calls,
        })

        for tool_call in tool_calls:
            tool_result = _execute_tool(tool_call)
            messages.append({
                "role": "tool",
                "content": tool_result,
                "tool_call_id": tool_call.get("id"),
            })
            # Collect cited articles for display
            try:
                result_data = json.loads(tool_result)
                for art in result_data.get("articles", []):
                    cited_articles.append({
                        "path": art.get("path", ""),
                        "title": art.get("title", art.get("path", "")),
                        "content": art.get("content", ""),
                    })
            except:
                pass

        # Now stream the final response
        history.append({"role": "assistant", "content": ""})
        yield history

        try:
            for c in stream_content_with_fallback(
                client,
                model,
                messages=messages,
                stream_options={"include_usage": True},
            ):
                history[-1]["content"] += c
                yield history
        except Exception as e:
            history[-1]["content"] += f"\n\n[流式响应错误: {e}]"
            yield history
    else:
        # No tool calls - stream the direct response
        history.append({"role": "assistant", "content": ""})
        yield history

        try:
            for c in stream_content_with_fallback(
                client,
                model,
                messages=messages,
                stream_options={"include_usage": True},
            ):
                history[-1]["content"] += c
                yield history
        except Exception as e:
            history[-1]["content"] += f"\n\n[流式响应错误: {e}]"
            yield history

        # After streaming completes, check if the accumulated text contains a tool call
        accumulated = history[-1]["content"]
        text_tool = _parse_text_tool_call(accumulated)
        if text_tool:
            tool_name, arg_text = text_tool
            args = _extract_tool_args(arg_text)
            if tool_name == "wiki_search" and args.get("query"):
                tool_result = wiki_search(args["query"], top_k=top_k)
                # Replace the tool-call text with the actual response
                messages.append({"role": "assistant", "content": accumulated})
                messages.append({"role": "user", "content": f"工具调用结果：\n{tool_result}\n\n请基于上述搜索结果回答用户问题。"})

                try:
                    result_data = json.loads(tool_result)
                    for art in result_data.get("articles", []):
                        cited_articles.append({
                            "path": art.get("path", ""),
                            "title": art.get("title", art.get("path", "")),
                            "content": art.get("content", ""),
                        })
                except Exception:
                    pass

                # Replace the tool-call text with the actual response
                history[-1]["content"] = ""
                yield history
                try:
                    for c in stream_content_with_fallback(
                        client,
                        model,
                        messages=messages,
                        stream_options={"include_usage": True},
                    ):
                        history[-1]["content"] += c
                        yield history
                except Exception as e:
                    history[-1]["content"] += f"\n\n[流式响应错误: {e}]"
                    yield history

    # After main response, add citation message if articles were found
    if cited_articles:
        # Empty-reply safety net: if the model returned only thinking content
        # (no delta.content), the assistant slot is empty. Sub in a clear note so
        # the citation block isn't the only thing the user sees.
        last_content = (history[-1].get("content") or "").strip() if history else ""
        if not last_content:
            history[-1]["content"] = "(模型未返回正文，已为您检索到下列知识库页面，请基于引用重试或换种问法。)"
            yield history

        citation_lines = ["**知识库引用页面：**"]
        for art in cited_articles:
            title = art.get("title") or Path(art.get("path", "")).stem or art["path"]
            path = art["path"]
            preview = (art.get("content") or "")[:500]
            citation_lines.append(f"\n### {title} (`{path}`)\n\n{preview}\n")
        citation_text = "\n".join(citation_lines)
        history.append({"role": "assistant", "content": citation_text})
        yield history


# ---------------------------------------------------------------------------
# 注：以下函数已迁移到 wiki_preprocessor/operations.py：
#   _load_runtime_config, run_lint, fix_orphan_pages, run_dedup_detection,
#   confirm_dedup_merge, enrich_wikilinks_all, build_graph, get_graph_insights
# 顶部已 import。run_dedup_detection 在本文件中包装为返回 gr.update。
# ---------------------------------------------------------------------------


def save_model(model_id):
    """Save model selection to config."""
    if model_id.strip():
        _save_model(model_id.strip())
        return f"模型已切换为: {model_id.strip()}"
    return "模型名称不能为空"


# ---------------------------------------------------------------------------
# Auto source watcher + vector index status helpers
# ---------------------------------------------------------------------------

def _get_watcher_store() -> dict:
    """Return (creating if needed) the module-level watcher store."""
    import wiki_preprocessor.web_ui as _self
    if not hasattr(_self, "_watcher"):
        _self._watcher = {}
    return _self._watcher


def _build_watcher_callbacks(project_path: str, config: dict):
    """Build on_ingest / on_delete callbacks for raw/ originals.

    on_ingest(original_path):
        dispatcher(original → raw/sources/<stem>.md)  →  llm_wiki ingest  →  auto-embed.
    on_delete(original_path):
        compute corresponding raw/sources/ products, ask llm_wiki to drop them,
        then unlink local files (incl. media/<stem>/).
    """
    import requests as http_requests
    import shutil
    from wiki_preprocessor.dispatcher import dispatch_file

    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    derive_dir = Path(project_path) / "raw" / "sources"
    derive_dir.mkdir(parents=True, exist_ok=True)

    def _derived_candidates(stem: str) -> list:
        return [
            derive_dir / f"{stem}.md",
            derive_dir / f"{stem}.transcript.md",
            derive_dir / f"{stem}.caption.md",
        ]

    def on_ingest(file_path):
        # Step 1 — preprocess original → raw/sources/<stem>.md
        try:
            out_md = dispatch_file(Path(file_path), derive_dir, config)
        except Exception as e:
            logger.error(f"[SourceWatch] Dispatch failed for {file_path}: {e}")
            return
        if not out_md or not Path(out_md).exists():
            logger.error(f"[SourceWatch] Dispatch produced no output: {file_path}")
            return

        # Step 2 — ingest derived md into llm_wiki
        try:
            resp = http_requests.post(
                f"{api_base}/api/v1/projects/default/sources/ingest",
                json={"projectPath": str(Path(project_path).resolve()), "sourcePath": str(out_md)},
                timeout=600,
            )
            data = resp.json() if resp.ok else {}
        except Exception as e:
            logger.error(f"[SourceWatch] Ingest failed: {e}")
            return

        # Step 3 — auto-embed newly written wiki pages
        embedding_cfg = config.get("embedding", {})
        files_written = data.get("filesWritten", []) or []
        if embedding_cfg.get("enabled") and embedding_cfg.get("endpoint") and files_written:
            try:
                from wiki_preprocessor.embedding import EmbeddingConfig, embed_page
                ecfg = EmbeddingConfig(
                    enabled=True,
                    endpoint=embedding_cfg.get("endpoint", ""),
                    api_key=embedding_cfg.get("api_key", ""),
                    model=embedding_cfg.get("model", ""),
                    max_chunk_chars=embedding_cfg.get("max_chunk_chars", 1000),
                    overlap_chunk_chars=embedding_cfg.get("overlap_chunk_chars", 200),
                )
                for wiki_file in files_written:
                    page_path = Path(project_path) / wiki_file
                    if not page_path.exists() or page_path.suffix.lower() != ".md":
                        continue
                    content = page_path.read_text(encoding="utf-8")
                    title = _extract_embedding_title_local(content, page_path.stem)
                    embed_page(str(Path(project_path).resolve()), page_path.stem, title, content, ecfg)
            except Exception as e:
                logger.warning(f"[SourceWatch] Auto-embed failed: {e}")

    def on_delete(file_path):
        # Tell llm_wiki to drop pages derived from this original, then remove
        # the local derived files (md + media subtree).
        stem = Path(file_path).stem
        candidates = [p for p in _derived_candidates(stem) if p.exists()]
        media_dir = derive_dir / "media" / stem

        if candidates:
            try:
                http_requests.post(
                    f"{api_base}/api/v1/projects/default/sources/delete",
                    json={
                        "projectPath": str(Path(project_path).resolve()),
                        "sourcePaths": [str(p) for p in candidates],
                    },
                    timeout=60,
                )
            except Exception as e:
                logger.error(f"[SourceWatch] Delete failed: {e}")

        for p in candidates:
            try:
                p.unlink()
            except Exception:
                pass
        if media_dir.exists() and media_dir.is_dir():
            shutil.rmtree(media_dir, ignore_errors=True)

    return on_ingest, on_delete


def _extract_embedding_title_local(content: str, fallback_id: str) -> str:
    """Local copy of embedding title extractor to avoid circular import."""
    m = re.search(r"^title:\s*[\"']?(.+?)[\"']?\s*$", content, re.MULTILINE)
    return m.group(1).strip() if m else fallback_id


def ensure_watcher_running(project_path: str) -> str:
    """Idempotent: ensure a watcher is running for project_path. Returns status text."""
    if not project_path or not project_path.strip():
        return "未配置项目路径"

    config = _load_runtime_config()
    if not config.get("source_watch", {}).get("enabled", True):
        return "已禁用（config.yaml: source_watch.enabled = false）"

    store = _get_watcher_store()
    if project_path in store:
        watcher = store[project_path]
        try:
            status = watcher.get_queue_status()
            return (
                f"运行中 | 监听: raw/ (原始文件) | "
                f"队列 待处理 {status['pending']} / 处理中 {status['processing']} / "
                f"完成 {status['done']} / 失败 {status['failed']}"
            )
        except Exception as e:
            return f"运行中（状态查询失败: {e}）"

    # Start new watcher
    from wiki_preprocessor.source_watcher import SourceWatcher
    on_ingest, on_delete = _build_watcher_callbacks(project_path, config)
    try:
        watcher = SourceWatcher(project_path, on_ingest=on_ingest, on_delete=on_delete)
        watcher.start()
        store[project_path] = watcher
        return f"已启动 | 监听: {Path(project_path) / 'raw'} (扔原始文件到此目录)"
    except Exception as e:
        return f"启动失败: {e}"


def get_embed_status(project_path: str) -> str:
    """Return vector index status string for the compile page status box."""
    if not project_path or not project_path.strip():
        return "未配置项目路径"

    config = _load_runtime_config()
    embedding_cfg = config.get("embedding", {})
    if not embedding_cfg.get("enabled") or not embedding_cfg.get("endpoint"):
        return "未启用（config.yaml: embedding.enabled = false）"

    try:
        from wiki_preprocessor.embedding import get_embedding_count
        count = get_embedding_count(project_path)
        return f"自动嵌入: 开 | 已索引 {count} 个 chunk"
    except Exception as e:
        return f"查询失败: {e}"


def get_compile_status_boxes(project_path: str):
    """Refresh both status boxes for the compile tab."""
    return get_embed_status(project_path), ensure_watcher_running(project_path)


# ---------------------------------------------------------------------------
# Knowledge-graph gap → deep research bridge
# ---------------------------------------------------------------------------

def get_graph_insights_with_gaps(project_path: str):
    """Return (text, gaps_list, button_update)."""
    import requests as http_requests

    config = _load_runtime_config()
    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    project_dir = Path(project_path).resolve()

    try:
        resp = http_requests.get(
            f"{api_base}/api/v1/projects/default/graph/insights",
            params={"projectPath": str(project_dir)},
            timeout=30,
        )
        data = resp.json()
    except Exception as e:
        return f"获取洞见失败: {e}", [], gr.update(interactive=False)

    connections = data.get("surprisingConnections", []) or []
    gaps = data.get("knowledgeGaps", []) or []

    simplified_gaps = []
    for g in gaps:
        node_ids = g.get("nodeIds", []) or []
        title = g.get("title", "") or g.get("description", "")
        simplified_gaps.append({
            "description": title,
            "reason": g.get("description", ""),
            "suggestion": g.get("suggestion", ""),
            "nodeId": node_ids[0] if node_ids else "",
            "nodeIds": node_ids,
            "type": g.get("type", ""),
        })

    lines = []
    if connections:
        lines.append(f"### 惊喜关联 ({len(connections)})")
        for c in connections[:10]:
            src = c.get("source") or {}
            tgt = c.get("target") or {}
            src_label = src.get("label") or src.get("id") or "?"
            tgt_label = tgt.get("label") or tgt.get("id") or "?"
            reasons = c.get("reasons") or [c.get("reason", "")] or []
            reason_str = "、".join(r for r in reasons if r)
            lines.append(f"  - **{src_label}** ↔ **{tgt_label}**\n      _{reason_str}_")
        lines.append("")

    if gaps:
        lines.append(f"### 知识缺口 ({len(gaps)})")
        for i, g in enumerate(gaps[:10], 1):
            title = g.get("title", "") or g.get("description", "") or "?"
            desc = g.get("description", "")
            sugg = g.get("suggestion", "")
            parts = [f"  {i}. **{title}**"]
            if desc:
                parts.append(f"      _原因_: {desc}")
            if sugg:
                parts.append(f"      _建议_: {sugg}")
            lines.append("\n".join(parts))
    else:
        lines.append("未发现明显的知识缺口。")

    text = "\n".join(lines)
    button_update = gr.update(interactive=len(simplified_gaps) > 0)
    return text, simplified_gaps, button_update


def fill_gaps_with_research(project_path: str, gaps: list):
    """Generator: sequentially run deep research for each knowledge gap."""
    if not gaps:
        yield "没有需要填补的缺口。"
        return

    config = _load_runtime_config()
    search_cfg_raw = config.get("search", {})
    if search_cfg_raw.get("provider", "none") == "none":
        yield "❌ 未配置搜索服务。请在 config.yaml 中配置 search.provider 后再填补缺口。"
        return

    from wiki_preprocessor.web_search import SearchApiConfig
    from wiki_preprocessor.deep_research import (
        queue_research, get_research_task, optimize_research_topic,
    )

    search_cfg = SearchApiConfig(
        provider=search_cfg_raw.get("provider", "none"),
        api_key=search_cfg_raw.get("api_key", ""),
        serpapi_engine=search_cfg_raw.get("serpapi_engine", "google"),
        searxng_url=search_cfg_raw.get("searxng_url", ""),
        searxng_categories=search_cfg_raw.get("searxng_categories", ["general"]),
        searchcans_endpoint=search_cfg_raw.get(
            "searchcans_endpoint", "https://searchcans.youxikuang.cn/api/search"
        ),
        searchcans_engine=search_cfg_raw.get("searchcans_engine", "bing"),
        searchcans_timeout_ms=search_cfg_raw.get("searchcans_timeout_ms", 10000),
    )

    llm_config = {
        "api_key": config.get("vlm", {}).get("api_key", ""),
        "api_base": config.get("llm", {}).get(
            "api_base", "https://dashscope.aliyuncs.com/compatible-mode/v1"
        ),
        "model": config.get("llm", {}).get("compile_model", "qwen3.5-plus"),
        "llm_wiki_api_base": config.get("llm_wiki", {}).get("api_base", "http://localhost:19828"),
    }

    # Load wiki purpose/overview for topic optimizer context
    purpose = ""
    overview = ""
    project_dir = Path(project_path)
    for fname, target in (("purpose.md", "purpose"), ("overview.md", "overview")):
        candidate = project_dir / "wiki" / fname
        if candidate.exists():
            try:
                txt = candidate.read_text(encoding="utf-8")[:1500]
                if target == "purpose":
                    purpose = txt
                else:
                    overview = txt
            except Exception:
                pass

    total = len(gaps)
    yield f"开始填补 {total} 个知识缺口（每个约 1-3 分钟，请耐心等待）...\n"

    results = []
    import time
    for i, gap in enumerate(gaps, 1):
        gap_desc = gap.get("description") or gap.get("nodeId") or f"缺口 {i}"
        gap_reason = gap.get("reason", "")
        header = f"\n[{i}/{total}] 缺口: {gap_desc}\n  原因: {gap_reason}\n"
        yield "\n".join(results) + header + "  → 优化研究主题中..."

        try:
            optimized = optimize_research_topic(
                llm_config=llm_config,
                gap_title=gap_desc,
                gap_description=gap_reason,
                gap_type="missing-knowledge",
                overview=overview,
                purpose=purpose,
            )
        except Exception as e:
            results.append(f"{header}  ❌ 主题优化失败: {e}")
            yield "\n".join(results)
            continue

        results.append(
            f"{header}  → 主题: {optimized.topic}\n  → 查询: {', '.join(optimized.search_queries)}\n  → 搜索中..."
        )
        yield "\n".join(results)

        task_id = queue_research(
            project_path=project_path,
            topic=optimized.topic,
            llm_config=llm_config,
            search_config=search_cfg,
            search_queries=optimized.search_queries,
        )

        # Poll until done (max 3 minutes per gap)
        done = False
        for _ in range(180):
            time.sleep(1)
            task = get_research_task(task_id)
            if task and task.status in ("done", "failed"):
                done = True
                break

        task = get_research_task(task_id)
        if task and task.status == "done":
            n_sources = len(task.web_results)
            results[-1] = (
                f"{header}  ✅ 完成 | 主题: {optimized.topic}\n"
                f"     来源: {n_sources} 篇 | 已写入 wiki/queries/ 并自动入库"
            )
        else:
            err = task.error if task else "任务超时未完成"
            results[-1] = f"{header}  ❌ 失败: {err}"

        yield "\n".join(results)

    yield "\n".join(results) + f"\n\n=== 全部 {total} 个缺口处理完毕 ==="


# ---------------------------------------------------------------------------
# WeChat connection helpers
# ---------------------------------------------------------------------------

CONNECT_API = "http://localhost:19829"
_QR_TMP_DIR = Path(tempfile.gettempdir()) / "wiki_wechat_qr"


def _fetch_qr_image(qrcode_image_url, qrcode_id):
    """Fetch QR image from connect API and save to temp file. Returns file path."""
    import requests as http_requests
    full_url = f"http://localhost:19829{qrcode_image_url}" if qrcode_image_url else None
    if not full_url:
        return None
    img_resp = http_requests.get(full_url, timeout=15)
    if img_resp.status_code != 200:
        return None
    _QR_TMP_DIR.mkdir(parents=True, exist_ok=True)
    img_path = _QR_TMP_DIR / f"qr_{qrcode_id}.png"
    img_path.write_bytes(img_resp.content)
    return str(img_path)


def wechat_get_qr():
    """Request QR code for reconnecting the default channel."""
    import requests as http_requests
    try:
        resp = http_requests.post(f"{CONNECT_API}/api/wechat/reconnect", timeout=30)
        data = resp.json()
        qrcode_id = data.get("qrcodeId", "")
        qrcode_image_url = data.get("qrcodeImageUrl", "")
        if not qrcode_id:
            return None, "", "获取二维码失败"
        img_path = _fetch_qr_image(qrcode_image_url, qrcode_id)
        if not img_path:
            return None, qrcode_id, "获取二维码图片失败"
        return img_path, qrcode_id, "请用微信扫描二维码"
    except Exception as e:
        return None, "", f"连接服务未启动或请求失败: {e}"


def wechat_add_user():
    """Request QR code for adding a new user channel."""
    import requests as http_requests
    try:
        resp = http_requests.post(f"{CONNECT_API}/api/wechat/add", timeout=30)
        data = resp.json()
        qrcode_id = data.get("qrcodeId", "")
        qrcode_image_url = data.get("qrcodeImageUrl", "")
        if not qrcode_id:
            return None, "", "获取二维码失败"
        img_path = _fetch_qr_image(qrcode_image_url, qrcode_id)
        if not img_path:
            return None, qrcode_id, "获取二维码图片失败"
        return img_path, qrcode_id, "请用微信扫描二维码（新用户）"
    except Exception as e:
        return None, "", f"连接服务未启动或请求失败: {e}"


def wechat_poll_status(qrcode_id, status_text):
    """Poll QR code scan status."""
    import requests as http_requests
    if not qrcode_id:
        return None, status_text
    try:
        resp = http_requests.get(
            f"{CONNECT_API}/api/wechat/qr/status",
            params={"qrcodeId": qrcode_id},
            timeout=10,
        )
        data = resp.json()
        status = data.get("status", "error")
        if status == "confirmed":
            return None, "微信已连接！可以开始对话了。"
        elif status == "expired":
            return None, "二维码已过期，请重新获取。"
        else:
            return qrcode_id, "等待扫码中..."
    except Exception as e:
        return qrcode_id, f"查询状态失败: {e}"


def wechat_check_status():
    """Check current wechat connection status."""
    import requests as http_requests
    try:
        resp = http_requests.get(f"{CONNECT_API}/api/wechat/status", timeout=5)
        data = resp.json()
        daemon_running = data.get("daemonRunning", False)
        accounts = data.get("accounts", [])
        if not accounts:
            return "未连接微信。点击「获取二维码」扫码绑定。", []
        if not daemon_running:
            return "对话服务未启动。请启动 connect 服务。", []
        account_ids = [a.get("accountId", "?") for a in accounts]
        status = f"已连接 {len(accounts)} 个用户：" + "、".join(account_ids)
        return status, account_ids
    except Exception:
        return "连接服务未启动。请先启动 connect 服务。", []


def wechat_start_service():
    """Spawn the connect daemon in the background. Returns (status_text, user_rows).

    Idempotent: if daemon is already running, just reports current status.
    """
    import subprocess
    import sys
    from pathlib import Path

    # Re-check first — maybe it just came online between button press and call.
    status, account_ids = wechat_check_status()
    if "未启动" not in status and "connect 服务" not in status:
        rows = [[aid] for aid in account_ids] if account_ids else []
        return f"连接服务已在运行。{status}", rows

    repo_root = Path(__file__).resolve().parent.parent
    connect_dir = repo_root / "connect"
    main_js = connect_dir / "dist" / "main.js"
    if not main_js.is_file():
        return (
            f"connect 服务未构建：找不到 {main_js}（请先在 connect/ 目录运行 `npm install && npm run build`）。",
            [],
        )

    try:
        node_exe = "node"
        DETACHED = (
            subprocess.CREATE_NEW_PROCESS_GROUP
            if sys.platform == "win32"
            else 0
        )
        subprocess.Popen(
            [node_exe, "dist/main.js", "start"],
            cwd=str(connect_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=DETACHED,
            close_fds=True,
        )
    except Exception as e:
        return f"启动失败：{e}", []

    import time as _time
    import requests as http_requests
    last_err = None
    for _ in range(10):
        _time.sleep(1)
        try:
            r = http_requests.get(f"{CONNECT_API}/api/wechat/status", timeout=3)
            data = r.json()
            daemon_running = data.get("daemonRunning", False)
            accounts = data.get("accounts", [])
            if daemon_running:
                if not accounts:
                    return "连接服务已启动。未连接微信，点击「添加用户」扫码绑定。", []
                account_ids = [a.get("accountId", "?") for a in accounts]
                rows = [[aid] for aid in account_ids]
                return f"连接服务已启动。已连接 {len(accounts)} 个用户：" + "、".join(account_ids), rows
        except Exception as e:
            last_err = e
    return f"启动进程已发出，但服务 10 秒内未响应（{last_err}）。请稍后点「刷新状态」。", []


def wechat_remove_user(account_id):
    """Remove a user channel."""
    import requests as http_requests
    if not account_id:
        return "请选择要移除的用户。"
    try:
        resp = http_requests.delete(
            f"{CONNECT_API}/api/wechat/channels",
            params={"channelId": account_id},
            timeout=10,
        )
        data = resp.json()
        if data.get("ok"):
            return f"用户 {account_id} 已移除。"
        return f"移除失败: {data.get('error', '未知错误')}"
    except Exception as e:
        return f"移除失败: {e}"


INGESTABLE_EXTS = {
    ".md", ".mdx", ".txt", ".pdf", ".doc", ".docx", ".pptx", ".xlsx",
    ".odt", ".odp", ".ods", ".xls", ".csv", ".json", ".html", ".htm",
    ".rtf", ".xml", ".yaml", ".yml",
}


def compile_wiki(project_path, progress=gr.Progress()):
    """Trigger knowledge compilation via the Node.js llm_wiki server."""
    import requests as http_requests

    config = _load_runtime_config()
    project_dir = Path(project_path)

    if not project_dir.exists():
        return "项目目录不存在。"

    sources_dir = project_dir / "raw" / "sources"
    if not sources_dir.exists() or not any(sources_dir.iterdir()):
        return "没有源文件可编译。请先在【文件预处理】中上传文件。"

    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")

    all_files = sorted(
        f for f in sources_dir.iterdir() if f.is_file() and not f.name.startswith(".")
    )
    if not all_files:
        return "没有源文件可编译。"

    # Filter to ingestable extensions only
    source_files = [f for f in all_files if f.suffix.lower() in INGESTABLE_EXTS]
    skipped = [f for f in all_files if f.suffix.lower() not in INGESTABLE_EXTS]

    # Step 1: Check cache — find which files are already compiled
    cached_files = set()
    new_files = []
    cache_data = {}
    try:
        resp = http_requests.post(
            f"{api_base}/api/v1/projects/default/sources/cache-check",
            json={
                "projectPath": str(project_dir.resolve()),
                "sourceFiles": [f.name for f in source_files],
            },
            timeout=30,
        )
        cache_data = resp.json().get("results", {})
        for fname, info in cache_data.items():
            if info.get("cached"):
                cached_files.add(fname)
            if not info.get("cached") and not info.get("skipped"):
                new_files.append(fname)
    except Exception as e:
        logger.warning(f"Cache check failed, will compile all files: {e}")
        new_files = [f.name for f in source_files]

    results = []
    for f in skipped:
        results.append(f"  [SKIP]  {f.name}  -->  非编译类型({f.suffix})")
    for fname in sorted(cached_files):
        info = cache_data.get(fname, {})
        results.append(f"  [CACHED]  {fname}  -->  {len(info.get('filesWritten', []))} wiki pages (未变动)")

    if not new_files:
        progress(1.0, desc="编译完成（无新文件）")
        return f"编译完成：{len(all_files)} 个文件，{len(cached_files)} 已缓存，0 新编译，{len(skipped)} 跳过\n\n" + "\n".join(results)

    # Step 2: Compile only new/changed files
    total = len(new_files)
    ok_count = 0
    CONCURRENCY = 400

    def _ingest_one(fname, project_dir, sources_dir, api_base):
        source_file = sources_dir / fname
        try:
            resp = http_requests.post(
                f"{api_base}/api/v1/projects/default/sources/ingest",
                json={
                    "projectPath": str(project_dir.resolve()),
                    "sourcePath": str(source_file.resolve()),
                },
                timeout=600,
            )
            data = resp.json()
            files_written = data.get("filesWritten", [])
            error = data.get("error")
            if data.get("skipped"):
                return fname, "skip", data.get("reason", "非编译类型"), 0
            elif error:
                return fname, "fail", error[:100], 0
            elif data.get("wasCached"):
                return fname, "cached", "", len(files_written)
            else:
                return fname, "ok", "", len(files_written)
        except http_requests.exceptions.Timeout:
            return fname, "timeout", "超时(600s)", 0
        except Exception as e:
            logger.error(f"Ingest failed: {fname}: {e}")
            return fname, "fail", str(e), 0

    from concurrent.futures import ThreadPoolExecutor, as_completed
    done_count = 0
    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        futures = {pool.submit(_ingest_one, fname, project_dir, sources_dir, api_base): fname for fname in new_files}
        for future in as_completed(futures):
            done_count += 1
            progress(done_count / total, desc=f"[{done_count}/{total}] 编译中...")
            fname, status, detail, pages = future.result()
            if status == "skip":
                results.append(f"  [SKIP]  {fname}  -->  {detail}")
            elif status == "fail":
                results.append(f"  [FAIL]  {fname}  -->  {detail}")
            elif status == "timeout":
                results.append(f"  [TIMEOUT]  {fname}  -->  {detail}")
            elif status == "cached":
                results.append(f"  [CACHED]  {fname}  -->  {pages} wiki pages (未变动)")
            else:
                results.append(f"  [OK]  {fname}  -->  {pages} wiki pages")
                ok_count += 1

    progress(1.0, desc="编译完成")

    summary = f"编译完成：{len(all_files)} 个文件，{len(cached_files)} 已缓存，{ok_count}/{total} 新编译，{len(skipped)} 跳过"

    # Auto-embed newly compiled pages if embedding is enabled
    embedding_cfg = config.get("embedding", {})
    if ok_count > 0 and embedding_cfg.get("enabled") and embedding_cfg.get("endpoint"):
        try:
            from wiki_preprocessor.embedding import EmbeddingConfig, embed_page
            from wiki_preprocessor.text_chunker import ChunkingOptions
            import re as _re

            ecfg = EmbeddingConfig(
                enabled=True,
                endpoint=embedding_cfg.get("endpoint", ""),
                api_key=embedding_cfg.get("api_key", ""),
                model=embedding_cfg.get("model", ""),
                max_chunk_chars=embedding_cfg.get("max_chunk_chars", 1000),
                overlap_chunk_chars=embedding_cfg.get("overlap_chunk_chars", 200),
            )
            wiki_dir = project_dir / "wiki"
            md_files = sorted(f for f in wiki_dir.rglob("*.md") if f.is_file() and not f.name.startswith("."))
            embedded_count = 0
            for idx, f in enumerate(md_files):
                progress(0.5 + 0.4 * idx / max(len(md_files), 1), desc=f"向量化: {f.name}")
                content = f.read_text(encoding="utf-8")
                title_m = _re.search(r"^title:\s*[\"']?(.+?)[\"']?\s*$", content, _re.MULTILINE)
                title = title_m.group(1).strip() if title_m else f.stem
                page_id = f.stem
                if embed_page(str(project_dir.resolve()), page_id, title, content, ecfg):
                    embedded_count += 1
            summary += f"\n\n向量化完成：{embedded_count}/{len(md_files)} 页面已索引"
        except Exception as e:
            summary += f"\n\n向量化失败: {e}"
            logger.warning(f"Auto-embed after compile failed: {e}")

    # Trigger review sweep if any pages were compiled
    if ok_count > 0:
        try:
            from wiki_preprocessor.review_manager import sweep_reviews
            sweep_cfg = config.get("llm", {})
            resolved = sweep_reviews(str(project_dir.resolve()), sweep_cfg)
            if resolved > 0:
                summary += f"\n审核清理：{resolved} 项自动解决"
        except Exception as e:
            logger.warning(f"Review sweep after compile failed: {e}")

    return summary + "\n\n" + "\n".join(results)


def build_ui():
    config = _load_runtime_config()
    current_model = config.get("llm", {}).get("compile_model", "qwen3.5-plus")

    with gr.Blocks(
        title="Wiki Preprocessor",
        theme=gr.themes.Soft(),
    ) as app:
        gr.Markdown("# Wiki Preprocessor")

        with gr.Tabs():
            with gr.Tab("文件预处理"):
                gr.Markdown(
                    "上传文件（图片/音频/文档），自动预处理后送入知识编译引擎。\n"
                    "- **图片** (.png/.jpg/...) --> VLM 描述 --> .caption.md\n"
                    "- **音频** (.mp3/.wav/...) --> FunASR 转录 --> .transcript.md\n"
                    "- **文档** (.pdf/.pptx/.docx/...) --> markitdown 转换 + 图片提取 --> .md\n"
                )

                with gr.Row():
                    project_path = gr.Textbox(
                        label="项目路径",
                        placeholder="例如：./my_wiki",
                        value="./my_wiki",
                        scale=3,
                    )

                file_input = gr.File(
                    label="拖拽或点击上传文件",
                    file_count="multiple",
                    file_types=[
                        ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff",
                        ".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac",
                        ".pdf", ".pptx", ".docx", ".doc", ".xlsx", ".xls",
                        ".odt", ".odp", ".ods", ".csv",
                        ".md", ".txt", ".html", ".htm", ".xml", ".yaml", ".yml", ".json",
                    ],
                )

                run_btn = gr.Button("开始处理", variant="primary", size="lg")

                output_log = gr.Textbox(label="处理结果", lines=12, interactive=False)
                output_dir = gr.Textbox(label="输出目录", interactive=False)

                run_btn.click(
                    fn=process_files,
                    inputs=[file_input, project_path],
                    outputs=[output_log, output_dir],
                )

            with gr.Tab("知识编译"):
                gr.Markdown(
                    "将预处理后的源文件编译为结构化知识库页面。\n\n"
                    "编译过程使用两步 LLM 流水线：\n"
                    "1. **分析**：LLM 理解源文件核心内容（实体、概念、论点）\n"
                    "2. **生成**：LLM 决定分类/链接/组织策略，生成 wiki 页面\n\n"
                    "输出：实体页面、概念页面、源摘要、索引、概览。\n\n"
                    "**自动化**：编译完成后会自动向量化新页面；往 `raw/` 扔原始文件（PDF/DOCX/MP3/MP4…）"
                    "会被自动预处理成 `raw/sources/<stem>.md` 并摄入；删除原始文件会级联删除派生文件、wiki 页面与向量索引——下方两个状态框实时反映运行情况。"
                )

                with gr.Row():
                    compile_project_path = gr.Textbox(
                        label="项目路径",
                        value="./my_wiki",
                        scale=3,
                    )

                compile_btn = gr.Button("开始编译", variant="primary", size="lg")
                compile_output = gr.Textbox(label="编译结果", lines=15, interactive=False)

                # ── 自动化状态监控（替代原独立 Tab）─────────────────────
                gr.Markdown("### 自动化状态")
                with gr.Row():
                    embed_status_box = gr.Textbox(
                        label="向量索引状态",
                        interactive=False,
                        scale=1,
                        value=get_embed_status("./my_wiki"),
                    )
                    watch_status_box = gr.Textbox(
                        label="源文件监听状态",
                        interactive=False,
                        scale=1,
                        value=ensure_watcher_running("./my_wiki"),
                    )

                # 启动一次自检 + 后续每 5 秒刷新
                _compile_status_timer = gr.Timer(value=5, active=True)
                _compile_status_timer.tick(
                    fn=get_compile_status_boxes,
                    inputs=[compile_project_path],
                    outputs=[embed_status_box, watch_status_box],
                )

                compile_btn.click(
                    fn=compile_wiki,
                    inputs=[compile_project_path],
                    outputs=[compile_output],
                )

            with gr.Tab("质量检测"):
                with gr.Tabs():
                    with gr.Tab("Lint 检测"):
                        gr.Markdown(
                            "检测知识库质量问题。\n"
                            "- **结构检测**：快速，无 LLM 调用，检测孤立页面、损坏链接\n"
                            "- **语义检测**：LLM 驱动，检测矛盾信息、过时内容、缺失页面"
                        )
                        lint_project_path = gr.Textbox(
                            label="项目路径", value="./my_wiki", scale=3,
                        )
                        with gr.Row():
                            structural_btn = gr.Button("结构检测", variant="secondary")
                            semantic_btn = gr.Button("语义检测", variant="primary")
                            fix_orphan_btn = gr.Button("修复孤立页面", variant="stop")
                        lint_output = gr.Textbox(label="检测结果", lines=15, interactive=False)

                        structural_btn.click(
                            fn=lambda p: run_lint(p, "structural"),
                            inputs=[lint_project_path],
                            outputs=[lint_output],
                        )
                        semantic_btn.click(
                            fn=lambda p: run_lint(p, "semantic"),
                            inputs=[lint_project_path],
                            outputs=[lint_output],
                        )
                        fix_orphan_btn.click(
                            fn=fix_orphan_pages,
                            inputs=[lint_project_path],
                            outputs=[lint_output],
                        )

                    with gr.Tab("实体去重"):
                        gr.Markdown(
                            "检测并合并知识库中的重复实体（同名/近义）。\n"
                            "检测后选择要合并的组和规范 slug。"
                        )
                        dedup_project_path = gr.Textbox(
                            label="项目路径", value="./my_wiki", scale=3,
                        )
                        dedup_detect_btn = gr.Button("扫描重复", variant="primary")
                        dedup_output = gr.Textbox(label="检测结果", lines=10, interactive=False)
                        with gr.Row():
                            dedup_group_select = gr.Dropdown(label="选择重复组", choices=[], scale=3)
                            dedup_canonical = gr.Textbox(label="规范 slug", placeholder="保留哪个？", scale=2)
                        dedup_merge_btn = gr.Button("合并", variant="primary")
                        dedup_merge_output = gr.Textbox(label="合并结果", interactive=False)

                        dedup_detect_btn.click(
                            fn=run_dedup_detection,
                            inputs=[dedup_project_path],
                            outputs=[dedup_output, dedup_group_select],
                        )
                        dedup_merge_btn.click(
                            fn=confirm_dedup_merge,
                            inputs=[dedup_project_path, dedup_group_select, dedup_canonical],
                            outputs=[dedup_merge_output],
                        )

                    with gr.Tab("链接丰富"):
                        gr.Markdown(
                            "使用 LLM 自动为 wiki 页面中的术语添加标准 Markdown 链接（OKF-native: `[text](/wiki/<type>/<slug>.md)`）。\n"
                            "建议在编译完成后运行此步骤。"
                        )
                        enrich_project_path = gr.Textbox(
                            label="项目路径", value="./my_wiki", scale=3,
                        )
                        enrich_btn = gr.Button("丰富所有页面链接", variant="primary")
                        enrich_output = gr.Textbox(label="结果", interactive=False)

                        enrich_btn.click(
                            fn=enrich_wikilinks_all,
                            inputs=[enrich_project_path],
                            outputs=[enrich_output],
                        )

            with gr.Tab("知识图谱"):
                gr.Markdown(
                    "可视化知识库的实体关系图谱。\n"
                    "基于 wiki 页面间的标准 Markdown 链接（`[text](/wiki/<type>/<slug>.md)`）构建图谱，使用 Louvain 算法进行社区检测。"
                )
                graph_project_path = gr.Textbox(
                    label="项目路径", value="./my_wiki", scale=3,
                )
                with gr.Row():
                    graph_build_btn = gr.Button("构建图谱", variant="primary")
                    graph_insights_btn = gr.Button("获取洞见", variant="secondary")
                graph_output = gr.Textbox(label="图谱概览", lines=10, interactive=False)
                graph_df = gr.Dataframe(
                    label="节点列表",
                    value=[],
                    headers=["ID", "名称", "类型", "连接数"],
                    datatype=["str", "str", "str", "number"],
                )
                graph_insights_output = gr.Textbox(label="知识洞见", lines=10, interactive=False)

                graph_build_btn.click(
                    fn=build_graph,
                    inputs=[graph_project_path],
                    outputs=[graph_output, graph_df],
                )

                # ── 填补缺口：自动接入深度研究 ─────────────────────────────
                gaps_state = gr.State([])
                gr.Markdown(
                    "### 填补知识缺口\n"
                    "当上方「知识洞见」中检测到知识缺口时，下方按钮将自动激活。点击后系统会：\n"
                    "1. 调用 LLM 把每个缺口优化为研究主题 + 3 个搜索查询\n"
                    "2. 用已配置的搜索引擎（SearchCans / Tavily / SerpApi / SearXNG）抓取网络资料\n"
                    "3. LLM 综合多来源生成新的 wiki 页面，保存到 `wiki/queries/` 并自动入库\n"
                    "4. 新页面会同时触发向量化，纳入混合搜索索引"
                )
                fill_gap_btn = gr.Button(
                    "调用深度研究填补缺口",
                    variant="primary",
                    interactive=False,
                )
                fill_gap_output = gr.Textbox(
                    label="填补进度", lines=12, interactive=False,
                    placeholder="点击「获取洞见」检测缺口，然后点击上方按钮自动填补。",
                )

                graph_insights_btn.click(
                    fn=get_graph_insights_with_gaps,
                    inputs=[graph_project_path],
                    outputs=[graph_insights_output, gaps_state, fill_gap_btn],
                )
                fill_gap_btn.click(
                    fn=fill_gaps_with_research,
                    inputs=[graph_project_path, gaps_state],
                    outputs=[fill_gap_output],
                )

            with gr.Tab("深度研究"):
                gr.Markdown(
                    "当知识库出现知识缺口时，使用深度研究从互联网搜索相关资料。\n"
                    "系统会自动生成搜索主题，收集搜索结果，LLM 综合生成 wiki 页面。\n\n"
                    "需要在 config.yaml 中配置 search provider (tavily/serpapi/searxng)。"
                )
                research_project_path = gr.Textbox(
                    label="项目路径", value="./my_wiki", scale=3,
                )
                with gr.Row():
                    research_topic = gr.Textbox(
                        label="研究主题", placeholder="例如：量子计算在金融领域的应用",
                        scale=3,
                    )
                    research_btn = gr.Button("开始研究", variant="primary")
                research_queries = gr.Textbox(
                    label="搜索查询（可选，每行一个，留空自动生成）",
                    lines=3, placeholder="query 1\nquery 2\nquery 3",
                )
                research_output = gr.Textbox(label="研究状态", lines=15, interactive=False)

                def run_deep_research(topic, queries_text, project_path):
                    if not topic.strip():
                        return "请输入研究主题。"

                    config = _load_runtime_config()
                    search_cfg_raw = config.get("search", {})
                    if search_cfg_raw.get("provider", "none") == "none":
                        return "未配置搜索服务。请在 config.yaml 的 search 段配置 provider 和 api_key。"

                    from wiki_preprocessor.web_search import SearchApiConfig
                    from wiki_preprocessor.deep_research import queue_research, get_research_task

                    search_cfg = SearchApiConfig(
                        provider=search_cfg_raw.get("provider", "none"),
                        api_key=search_cfg_raw.get("api_key", ""),
                        serpapi_engine=search_cfg_raw.get("serpapi_engine", "google"),
                        searxng_url=search_cfg_raw.get("searxng_url", ""),
                        searxng_categories=search_cfg_raw.get("searxng_categories", ["general"]),
                        searchcans_endpoint=search_cfg_raw.get(
                            "searchcans_endpoint",
                            "https://searchcans.youxikuang.cn/api/search",
                        ),
                        searchcans_engine=search_cfg_raw.get("searchcans_engine", "bing"),
                        searchcans_timeout_ms=search_cfg_raw.get("searchcans_timeout_ms", 10000),
                    )

                    queries = [q.strip() for q in queries_text.strip().splitlines() if q.strip()] if queries_text.strip() else None

                    llm_config = {
                        "api_key": config.get("vlm", {}).get("api_key", ""),
                        "api_base": config.get("llm", {}).get("api_base", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
                        "model": config.get("llm", {}).get("compile_model", "qwen3.5-plus"),
                        "llm_wiki_api_base": config.get("llm_wiki", {}).get("api_base", "http://localhost:19828"),
                    }

                    task_id = queue_research(
                        project_path=project_path,
                        topic=topic.strip(),
                        llm_config=llm_config,
                        search_config=search_cfg,
                        search_queries=queries,
                    )

                    # Wait for completion (simple polling)
                    import time
                    for _ in range(120):  # max 2 minutes
                        time.sleep(1)
                        task = get_research_task(task_id)
                        if task and task.status in ("done", "failed"):
                            break

                    task = get_research_task(task_id)
                    if not task:
                        return "任务未找到。"

                    if task.status == "failed":
                        return f"研究失败: {task.error}"

                    results_summary = "\n".join(
                        f"  - [{r.title}]({r.url})" for r in task.web_results[:10]
                    )
                    return (
                        f"研究完成！\n\n"
                        f"主题: {task.topic}\n"
                        f"搜索查询: {', '.join(task.search_queries)}\n"
                        f"找到 {len(task.web_results)} 个来源\n\n"
                        f"### 来源:\n{results_summary}\n\n"
                        f"### 综合结果:\n{task.synthesis[:2000]}"
                    )

                research_btn.click(
                    fn=run_deep_research,
                    inputs=[research_topic, research_queries, research_project_path],
                    outputs=[research_output],
                )

            with gr.Tab("CLI"):
                gr.Markdown(
                    "企业知识库 CLI Playground。\n"
                    "输入命令（如 `/check` 或 `/ls/kg/fix`），点击执行。\n\n"
                    "支持命令：/help、/ls、/check、/kg、/fix、/status、/quote"
                )
                cli_input = gr.Textbox(
                    label="命令输入",
                    placeholder="输入命令，如 /check",
                    scale=3,
                )
                cli_run_btn = gr.Button("执行", variant="primary")
                cli_task_refresh_btn = gr.Button("刷新任务列表", variant="secondary")

                gr.Markdown("### 任务列表")
                cli_task_list = gr.Textbox(
                    label="当前任务",
                    lines=8,
                    interactive=False,
                    value="（加载中...）",
                )

                gr.Markdown("### 输出")
                cli_output = gr.Textbox(
                    label="输出",
                    lines=15,
                    interactive=False,
                    placeholder="命令输出将显示在此处",
                )

                def cli_execute(command: str):
                    try:
                        resp = http_requests.post(
                            "http://localhost:7860/api/cli/dispatch",
                            json={
                                "user_id": "web-admin",
                                "raw_text": command,
                                "notify_context": {},
                            },
                            timeout=30,
                        )
                        data = resp.json()
                        if resp.status_code != 200:
                            return f"错误: {data.get('detail', resp.text)}"
                        if data.get("status") == "completed":
                            return data.get("result", "")
                        elif data.get("status") == "queued":
                            return f"任务 #{data.get('task_id')} 已提交，使用 /status 或刷新查看进度"
                        else:
                            return f"未知响应: {data}"
                    except Exception as e:
                        return f"执行失败: {e}"

                def cli_refresh_tasks():
                    try:
                        resp = http_requests.get(
                            "http://localhost:7860/api/cli/tasks",
                            params={"user_id": "web-admin"},
                            timeout=10,
                        )
                        data = resp.json()
                        tasks = data.get("tasks", [])
                        if not tasks:
                            return "无任务。"
                        lines = []
                        for t in tasks[-10:]:  # 最近10条
                            status = t.get("status", "?")
                            cmds = "/" + "/".join(t.get("steps", []))
                            lines.append(f"  #{t.get('task_id')}  [{cmds}]  {status}")
                        return "\n".join(lines)
                    except Exception as e:
                        return f"加载失败: {e}"

                cli_timer = gr.Timer(value=5, active=False)
                cli_timer.tick(
                    fn=cli_refresh_tasks,
                    inputs=[],
                    outputs=[cli_task_list],
                )

                def cli_execute_with_timer(command: str):
                    result = cli_execute(command)
                    return result, gr.Timer(active=True)

                cli_run_btn.click(
                    fn=cli_execute_with_timer,
                    inputs=[cli_input],
                    outputs=[cli_output, cli_timer],
                )
                cli_task_refresh_btn.click(
                    fn=cli_refresh_tasks,
                    inputs=[],
                    outputs=[cli_task_list],
                )

            with gr.Tab("LLM 聊天"):
                gr.Markdown("与知识库 LLM 对话，支持自动检索已编译的 wiki 页面并引用。")

                with gr.Row():
                    model_input = gr.Textbox(
                        label="模型 ID",
                        value=current_model,
                        scale=3,
                    )
                    model_save_btn = gr.Button("切换模型", variant="secondary")
                    model_status = gr.Textbox(label="", show_label=False, interactive=False)

                model_save_btn.click(
                    fn=save_model,
                    inputs=[model_input],
                    outputs=[model_status],
                )

                chatbot = gr.Chatbot(height=400)
                with gr.Row():
                    chat_input = gr.Textbox(
                        placeholder="输入消息...",
                        show_label=False,
                        scale=4,
                    )
                    chat_btn = gr.Button("发送", variant="primary")

                chat_btn.click(
                    fn=chat_respond_stream,
                    inputs=[chat_input, chatbot, model_input],
                    outputs=[chatbot],
                ).then(
                    fn=lambda: "",
                    inputs=[],
                    outputs=[chat_input],
                )
                chat_input.submit(
                    fn=chat_respond_stream,
                    inputs=[chat_input, chatbot, model_input],
                    outputs=[chatbot],
                ).then(
                    fn=lambda: "",
                    inputs=[],
                    outputs=[chat_input],
                )

            with gr.Tab("审核队列"):
                gr.Markdown(
                    "LLM 在摄入过程中会标记需要人工判断的项目。\n"
                    "此处可查看和处理待审核项，也可运行「清理」自动检查已解决的审核项。"
                )
                review_project_path = gr.Textbox(
                    label="项目路径", value="./my_wiki", scale=3,
                )
                with gr.Row():
                    review_load_btn = gr.Button("加载审核队列", variant="primary")
                    review_sweep_btn = gr.Button("自动清理", variant="secondary")
                review_output = gr.Textbox(label="审核结果", lines=15, interactive=False)
                review_items_state = gr.State([])

                def load_reviews_ui(project_path):
                    from wiki_preprocessor.review_manager import load_reviews
                    reviews = load_reviews(project_path)
                    if not reviews:
                        return "没有待审核项。", []
                    pending = [r for r in reviews if r.status == "pending"]
                    resolved = [r for r in reviews if r.status == "resolved"]
                    lines = [f"待审核: {len(pending)} 项，已解决: {len(resolved)} 项\n"]
                    for r in pending[:20]:
                        lines.append(f"  [{r.review_type}] {r.title}")
                        if r.detail:
                            lines.append(f"    {r.detail[:100]}")
                        if r.action:
                            lines.append(f"    建议: {r.action}")
                    return "\n".join(lines), [r.id for r in pending]

                def sweep_reviews_ui(project_path):
                    config = _load_runtime_config()
                    llm_cfg = {
                        "api_key": config.get("vlm", {}).get("api_key", ""),
                        "api_base": config.get("llm", {}).get("api_base", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
                        "model": config.get("llm", {}).get("compile_model", "qwen3.5-plus"),
                    }
                    from wiki_preprocessor.review_manager import sweep_reviews
                    count = sweep_reviews(project_path, llm_cfg)
                    result_text, _ = load_reviews_ui(project_path)
                    return f"自动清理完成，解决了 {count} 个审核项。\n\n{result_text}"

                review_load_btn.click(
                    fn=load_reviews_ui,
                    inputs=[review_project_path],
                    outputs=[review_output, review_items_state],
                )
                review_sweep_btn.click(
                    fn=sweep_reviews_ui,
                    inputs=[review_project_path],
                    outputs=[review_output],
                )

            with gr.Tab("连接微信"):
                gr.Markdown(
                    "扫码连接微信后，用户在微信上发送的消息将通过知识库 LLM 回复。\n"
                    "支持同时连接多个用户，各用户聊天记录完全隔离，共用同一套知识库。"
                )

                wechat_status = gr.Textbox(
                    label="连接状态", interactive=False,
                    value=wechat_check_status()[0],
                )
                wechat_start_btn = gr.Button("启动服务", variant="primary")
                with gr.Row():
                    wechat_qr_btn = gr.Button("全部终止", variant="stop")
                    wechat_add_btn = gr.Button("添加用户", variant="primary")
                    wechat_check_btn = gr.Button("刷新状态", variant="secondary")

                wechat_qr_image = gr.Image(label="微信二维码", height=400, visible=True)
                wechat_qr_id = gr.Textbox(visible=False)
                wechat_qr_status = gr.Textbox(label="", show_label=False, interactive=False)

                qr_timer = gr.Timer(value=3, active=False)

                def qr_auto_poll(qrcode_id, status_text):
                    """Auto-poll QR status. Stop timer when done."""
                    if not qrcode_id:
                        return gr.update(), qrcode_id, status_text, gr.Timer(active=False)
                    result_id, result_status = wechat_poll_status(qrcode_id, status_text)
                    if result_id is None:
                        # Confirmed or expired — stop polling, refresh user list
                        status, account_ids = wechat_check_status()
                        rows = [[aid] for aid in account_ids] if account_ids else []
                        return gr.update(value=None), result_id, result_status, gr.Timer(active=False), status, rows
                    # Still waiting — keep polling
                    return gr.update(), result_id, result_status, gr.Timer(active=True), gr.update(), gr.update()

                def start_qr_poll(qr_img, qr_id, qr_status):
                    """After getting QR, activate the timer for auto-polling."""
                    if qr_id:
                        return qr_img, qr_id, qr_status, gr.Timer(active=True)
                    return qr_img, qr_id, qr_status, gr.Timer(active=False)

                gr.Markdown("### 已连接用户")
                wechat_user_list = gr.Dataframe(
                    headers=["账号 ID"],
                    datatype=["str"],
                    value=[],
                    interactive=False,
                )
                with gr.Row():
                    wechat_remove_select = gr.Textbox(label="要移除的账号 ID", scale=3)
                    wechat_remove_btn = gr.Button("移除用户", variant="stop")
                wechat_remove_status = gr.Textbox(label="", show_label=False, interactive=False)

                def refresh_user_list():
                    status, account_ids = wechat_check_status()
                    rows = [[aid] for aid in account_ids] if account_ids else []
                    return status, rows

                wechat_qr_btn.click(
                    fn=wechat_get_qr,
                    inputs=[],
                    outputs=[wechat_qr_image, wechat_qr_id, wechat_qr_status],
                ).then(
                    fn=start_qr_poll,
                    inputs=[wechat_qr_image, wechat_qr_id, wechat_qr_status],
                    outputs=[wechat_qr_image, wechat_qr_id, wechat_qr_status, qr_timer],
                )
                wechat_start_btn.click(
                    fn=wechat_start_service,
                    inputs=[],
                    outputs=[wechat_status, wechat_user_list],
                )
                wechat_add_btn.click(
                    fn=wechat_add_user,
                    inputs=[],
                    outputs=[wechat_qr_image, wechat_qr_id, wechat_qr_status],
                ).then(
                    fn=start_qr_poll,
                    inputs=[wechat_qr_image, wechat_qr_id, wechat_qr_status],
                    outputs=[wechat_qr_image, wechat_qr_id, wechat_qr_status, qr_timer],
                )
                qr_timer.tick(
                    fn=qr_auto_poll,
                    inputs=[wechat_qr_id, wechat_qr_status],
                    outputs=[wechat_qr_image, wechat_qr_id, wechat_qr_status, qr_timer, wechat_status, wechat_user_list],
                )
                wechat_check_btn.click(
                    fn=refresh_user_list,
                    inputs=[],
                    outputs=[wechat_status, wechat_user_list],
                )
                wechat_remove_btn.click(
                    fn=wechat_remove_user,
                    inputs=[wechat_remove_select],
                    outputs=[wechat_remove_status],
                ).then(
                    fn=refresh_user_list,
                    inputs=[],
                    outputs=[wechat_status, wechat_user_list],
                )

    return app


def main():
    import uvicorn
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    gradio_app = build_ui()
    fastapi_app = FastAPI()

    @fastapi_app.post("/api/chat")
    async def chat_endpoint(request: Request):
        data = await request.json()
        # Resolve per-user top_k (from /top command). Falls back to default
        # when user_id absent or /top never called.
        from . import cli_tasks as _cli_tasks
        user_id = data.get("user_id", "")
        top_k = _cli_tasks.get_top_k(user_id) if user_id else 5
        # _chat_simple is synchronous (blocking OpenAI client + httpx call to
        # DashScope). Run it in a threadpool so the FastAPI event loop stays
        # free to handle other requests (chat_log forwards, CLI, Gradio, etc.)
        # while we wait for the LLM.
        result = await asyncio.to_thread(
            _chat_simple,
            message=data.get("message", ""),
            history=data.get("history", []),
            model_id=data.get("model_id", ""),
            top_k=top_k,
        )
        return JSONResponse(result)

    @fastapi_app.post("/api/process-file")
    async def process_file_endpoint(request: Request):
        import shutil
        import requests as http_requests

        data = await request.json()
        file_path = data.get("file_path", "")
        original_filename = data.get("original_filename", "")

        if not file_path or not Path(file_path).exists():
            return JSONResponse({"success": False, "message": f"{original_filename}文件不存在"})

        ext = Path(file_path).suffix.lower()
        if ext not in SUPPORTED_FILE_EXTS:
            return JSONResponse({"success": False, "message": f"{original_filename}文件格式不支持"})

        try:
            config = _load_runtime_config()
            project_dir = Path("./my_wiki")
            sources_dir = project_dir / "raw" / "sources"
            sources_dir.mkdir(parents=True, exist_ok=True)

            dest = sources_dir / original_filename
            shutil.copy2(file_path, dest)

            # Step 1: Parse/Dispatch
            out = dispatch_file(dest, sources_dir, config)
            if not out:
                return JSONResponse({"success": False, "message": f"{original_filename}解析失败"})

            # Step 2: Compile/Ingest
            api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
            resp = http_requests.post(
                f"{api_base}/api/v1/projects/default/sources/ingest",
                json={
                    "projectPath": str(project_dir.resolve()),
                    "sourcePath": str(out.resolve()),
                },
                timeout=600,
            )
            ingest_data = resp.json()
            if ingest_data.get("error"):
                return JSONResponse({"success": False, "message": f"{original_filename}编译失败: {ingest_data['error']}"})

            used_fast = bool(ingest_data.get("usedFastMode"))
            suffix = "（用的是快速模式）" if used_fast else ""
            return JSONResponse({"success": True, "message": f"{original_filename}已入库{suffix}"})
        except Exception as e:
            logger.error(f"File processing failed: {original_filename}: {e}")
            return JSONResponse({"success": False, "message": f"{original_filename}处理失败: {e}"})

    @fastapi_app.post("/api/embedding/remove")
    async def embedding_remove_endpoint(request: Request):
        data = await request.json()
        project_path = data.get("projectPath", "")
        page_id = data.get("pageId", "")
        try:
            from wiki_preprocessor.embedding import remove_page_embedding
            remove_page_embedding(project_path, page_id)
            return JSONResponse({"ok": True})
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e)})

    @fastapi_app.get("/api/embedding/count")
    async def embedding_count_endpoint(projectPath: str = ""):
        try:
            from wiki_preprocessor.embedding import get_embedding_count
            count = get_embedding_count(projectPath)
            return JSONResponse({"count": count})
        except Exception as e:
            return JSONResponse({"count": 0, "error": str(e)})

    # CLI service endpoints (dispatch, tasks, task detail, quote toggle)
    from wiki_preprocessor.cli_service import register_cli_endpoints, CLIService
    cli_service = CLIService()
    register_cli_endpoints(fastapi_app, cli_service)

    # Chat logging: per-user MD files + daily auto-archive to wiki
    from wiki_preprocessor.chat_logger import ChatLogger
    from pydantic import BaseModel as _BM
    chat_logger = ChatLogger()

    class _ChatLogPayload(_BM):
        user_id: str = ""
        user_text: str = ""
        reply: str = ""

    @fastapi_app.post("/api/chat/log")
    async def chat_log_endpoint(payload: _ChatLogPayload):
        """Receive a chat turn from connect daemon and buffer it for logging."""
        try:
            chat_logger.record(payload.user_id, payload.user_text, payload.reply)
        except Exception as e:
            logger.warning(f"chat_log_endpoint failed: {e}", exc_info=True)
        return {"ok": True}

    gr.mount_gradio_app(fastapi_app, gradio_app, path="/")

    import webbrowser
    webbrowser.open("http://localhost:7860")
    uvicorn.run(fastapi_app, host="0.0.0.0", port=7860)


if __name__ == "__main__":
    main()
