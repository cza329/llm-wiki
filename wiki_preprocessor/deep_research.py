"""
Deep research pipeline.

Faithful Python translation of:
  - llm_wiki/src/lib/deep-research.ts (task queue + execution)
  - llm_wiki/src/lib/optimize-research-topic.ts (LLM topic optimization)

Pipeline:
  1. Collect web search results for queries
  2. LLM synthesis → wiki page with [[wikilinks]]
  3. Save to wiki/queries/research-{topic}-{date}.md
  4. Auto-ingest to extract entities/concepts
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from queue import Queue

from wiki_preprocessor.web_search import web_search, WebSearchResult, SearchApiConfig
from wiki_preprocessor.llm_helpers import chat_collect, forced_stream_kwargs

logger = logging.getLogger("wiki_preprocessor.deep_research")

MAX_RESEARCH_SOURCES = 20
MAX_CONCURRENT = 400


# ── Types ─────────────────────────────────────────────────────────────────────

@dataclass
class ResearchTask:
    id: str
    topic: str
    status: str = "queued"  # queued / searching / synthesizing / saving / done / failed
    search_queries: List[str] = field(default_factory=list)
    web_results: List[WebSearchResult] = field(default_factory=list)
    synthesis: str = ""
    error: str = ""
    created_at: float = 0.0

    def __post_init__(self):
        if not self.created_at:
            self.created_at = time.time()
        if not self.search_queries:
            self.search_queries = [self.topic]


@dataclass
class OptimizedTopic:
    topic: str
    search_queries: List[str]


# ── Task queue ────────────────────────────────────────────────────────────────

_tasks: Dict[str, ResearchTask] = {}
_task_queue: Queue[str] = Queue()
_active_count = 0
_lock = threading.Lock()


def queue_research(
    project_path: str,
    topic: str,
    llm_config: Dict[str, Any],
    search_config: SearchApiConfig,
    search_queries: Optional[List[str]] = None,
) -> str:
    """Add a research task to the queue and return task ID."""
    import uuid

    task_id = str(uuid.uuid4())[:8]
    task = ResearchTask(
        id=task_id,
        topic=topic,
        search_queries=search_queries or [topic],
    )
    with _lock:
        _tasks[task_id] = task
        _task_queue.put(task_id)

    # Start processing in background thread
    t = threading.Thread(
        target=_process_queue,
        args=(project_path, llm_config, search_config),
        daemon=True,
    )
    t.start()

    return task_id


def get_research_tasks() -> List[Dict[str, Any]]:
    """Get all research tasks."""
    with _lock:
        return [
            {
                "id": t.id,
                "topic": t.topic,
                "status": t.status,
                "searchQueries": t.search_queries,
                "webResults": [
                    {"title": r.title, "url": r.url, "snippet": r.snippet, "source": r.source}
                    for r in t.web_results
                ],
                "synthesis": t.synthesis,
                "error": t.error,
                "createdAt": t.created_at,
            }
            for t in _tasks.values()
        ]


def get_research_task(task_id: str) -> Optional[ResearchTask]:
    return _tasks.get(task_id)


# ── Source collection ─────────────────────────────────────────────────────────

def collect_research_sources(
    queries: List[str],
    search_config: SearchApiConfig,
) -> tuple[List[WebSearchResult], List[str]]:
    """
    Gather web search results for all queries.
    Deduplicates by URL+title+snippet. Caps at MAX_RESEARCH_SOURCES.
    """
    all_results: List[WebSearchResult] = []
    errors: List[str] = []
    seen_keys: set[str] = set()

    for query in queries:
        try:
            results = web_search(query, search_config, max_results=5)
            for r in results:
                key = f"{r.url}|{r.title}|{r.snippet[:100]}"
                if key not in seen_keys:
                    seen_keys.add(key)
                    all_results.append(r)
        except Exception as e:
            errors.append(f"Query '{query}' failed: {e}")

    # Cap at MAX_RESEARCH_SOURCES
    if len(all_results) > MAX_RESEARCH_SOURCES:
        all_results = all_results[:MAX_RESEARCH_SOURCES]

    return all_results, errors


# ── Queue processing ──────────────────────────────────────────────────────────

def _process_queue(
    project_path: str,
    llm_config: Dict[str, Any],
    search_config: SearchApiConfig,
):
    """Process queued research tasks (max MAX_CONCURRENT parallel)."""
    global _active_count

    while True:
        try:
            task_id = _task_queue.get(timeout=1)
        except Exception:
            break

        with _lock:
            if _active_count >= MAX_CONCURRENT:
                _task_queue.put(task_id)
                time.sleep(0.5)
                continue
            _active_count += 1

        try:
            _execute_research(project_path, task_id, llm_config, search_config)
        except Exception as e:
            logger.error(f"[DeepResearch] Task {task_id} failed: {e}")
            if task_id in _tasks:
                _tasks[task_id].status = "failed"
                _tasks[task_id].error = str(e)
        finally:
            with _lock:
                _active_count -= 1


def _execute_research(
    project_path: str,
    task_id: str,
    llm_config: Dict[str, Any],
    search_config: SearchApiConfig,
):
    """Execute a single research task: search → synthesize → save → ingest."""
    from openai import OpenAI

    task = _tasks.get(task_id)
    if not task:
        return

    # Step 1: Search
    task.status = "searching"
    results, errors = collect_research_sources(task.search_queries, search_config)
    task.web_results = results
    if errors:
        logger.warning(f"[DeepResearch] Search errors: {errors}")
    if not results:
        task.status = "failed"
        task.error = "No search results found. " + "; ".join(errors)
        return

    # Step 2: LLM Synthesis
    task.status = "synthesizing"

    # Read existing index for cross-reference context
    index_content = ""
    index_path = Path(project_path) / "wiki" / "index.md"
    if index_path.exists():
        try:
            index_content = index_path.read_text(encoding="utf-8")[:4000]
        except Exception:
            pass

    # Build search context
    search_context = ""
    for i, r in enumerate(results, 1):
        search_context += f"\n### Source {i}: {r.title}\nURL: {r.url}\nSource: {r.source}\n{r.snippet}\n"

    system_prompt = (
        "You are a research assistant. Synthesize the following search results into a comprehensive wiki page. "
        "Use [[wikilinks]] to cross-reference related topics that may already exist in the wiki. "
        "Include all key findings, insights, and connections between sources. "
        "Write in a clear, structured format with sections and subsections.\n\n"
    )
    if index_content:
        system_prompt += f"Current wiki index for cross-referencing:\n{index_content[:2000]}\n\n"

    user_prompt = f"Research topic: {task.topic}\n\nSearch results:\n{search_context}"

    client = OpenAI(
        api_key=llm_config.get("api_key", ""),
        base_url=llm_config.get("api_base", "https://open.bigmodel.cn/api/paas/v4"),
    )

    model_name = llm_config.get("model", "glm-4-flash")
    try:
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            stream_options={"include_usage": True},
            **forced_stream_kwargs(model_name),
        )

        synthesis = ""
        for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                synthesis += chunk.choices[0].delta.content
                task.synthesis = synthesis
    except Exception as e:
        task.status = "failed"
        task.error = f"LLM synthesis failed: {e}"
        return

    # Strip thinking blocks
    synthesis = re.sub(r"<think[^>]*>[\s\S]*?</think[^>]*>", "", synthesis)
    synthesis = re.sub(r"<thinking[^>]*>[\s\S]*?</thinking[^>]*>", "", synthesis)

    # Step 3: Save to wiki/queries/
    task.status = "saving"
    now = datetime.now()
    safe_topic = re.sub(r"[^\w\s-]", "", task.topic)[:50].strip().replace(" ", "-")
    file_name = f"research-{safe_topic}-{now.strftime('%Y%m%d-%H%M%S')}.md"

    safe_topic_fm = task.topic.replace('"', "'")
    frontmatter = (
        "---\n"
        f'title: "Deep Research: {safe_topic_fm}"\n'
        "type: query\n"
        f'description: "Deep research synthesis on {safe_topic_fm}."\n'
        "origin: deep-research\n"
        "tags: [research]\n"
        f"timestamp: {now.strftime('%Y-%m-%d')}\n"
        "---\n\n"
    )

    queries_section = "## Search Queries\n" + "\n".join(f"- {q}" for q in task.search_queries) + "\n\n"
    sources_section = "## Sources\n" + "\n".join(
        f"- [{r.title}]({r.url}) — {r.source}" for r in results
    ) + "\n\n"

    full_content = frontmatter + queries_section + sources_section + synthesis

    queries_dir = Path(project_path) / "wiki" / "queries"
    queries_dir.mkdir(parents=True, exist_ok=True)
    output_path = queries_dir / file_name
    output_path.write_text(full_content, encoding="utf-8")

    task.status = "done"
    logger.info(f"[DeepResearch] Saved: {output_path}")

    # Step 4: Auto-ingest (trigger compile via llm_wiki_server)
    try:
        import requests
        api_base = llm_config.get("llm_wiki_api_base", "http://localhost:19828")
        requests.post(
            f"{api_base}/api/v1/projects/default/sources/ingest",
            json={
                "projectPath": str(Path(project_path).resolve()),
                "sourcePath": str(output_path.resolve()),
            },
            timeout=600,
        )
    except Exception as e:
        logger.warning(f"[DeepResearch] Auto-ingest failed: {e}")


# ── Topic optimization ────────────────────────────────────────────────────────

def optimize_research_topic(
    llm_config: Dict[str, Any],
    gap_title: str,
    gap_description: str,
    gap_type: str,
    overview: str,
    purpose: str,
) -> OptimizedTopic:
    """
    Use LLM to optimize a research topic and generate search queries.
    Translation of optimize-research-topic.ts.
    """
    from openai import OpenAI

    system_prompt = (
        "You are a research topic optimizer. Given a knowledge gap in a wiki, "
        "generate a focused research topic and exactly 3 search queries.\n\n"
        "Output EXACTLY 4 lines:\n"
        "TOPIC: <one sentence describing the research topic>\n"
        "QUERY: <search query 1>\n"
        "QUERY: <search query 2>\n"
        "QUERY: <search query 3>"
    )

    user_prompt = (
        f"Wiki purpose: {purpose[:500]}\n\n"
        f"Wiki overview: {overview[:1000]}\n\n"
        f"Knowledge gap type: {gap_type}\n"
        f"Gap title: {gap_title}\n"
        f"Gap description: {gap_description}\n\n"
        "Generate a research topic and 3 search queries."
    )

    client = OpenAI(
        api_key=llm_config.get("api_key", ""),
        base_url=llm_config.get("api_base", "https://open.bigmodel.cn/api/paas/v4"),
    )

    model_name = llm_config.get("model", "glm-4-flash")
    try:
        text, _ = chat_collect(
            client,
            model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.7,
        )
    except Exception as e:
        logger.warning(f"[DeepResearch] Topic optimization failed: {e}")
        return OptimizedTopic(topic=gap_title, search_queries=[gap_title])

    # Parse response
    topic_match = re.search(r"^TOPIC:\s*(.+)$", text, re.MULTILINE)
    query_matches = re.findall(r"^QUERY:\s*(.+)$", text, re.MULTILINE)

    topic = topic_match.group(1).strip() if topic_match else gap_title
    queries = [q.strip() for q in query_matches] if query_matches else [topic]

    return OptimizedTopic(topic=topic, search_queries=queries)
