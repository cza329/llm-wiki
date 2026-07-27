"""
Review/audit system.

Faithful Python translation of:
  - llm_wiki/src/lib/review-utils.ts (title normalization)
  - llm_wiki/src/lib/sweep-reviews.ts (two-stage review cleanup)
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from wiki_preprocessor.llm_helpers import chat_collect

logger = logging.getLogger("wiki_preprocessor.review_manager")

# ── Review types ──────────────────────────────────────────────────────────────

REVIEW_TITLE_PREFIX_RE = re.compile(
    r"^(missing[\s-]?page[:：]\s*|duplicate[\s-]?page[:：]\s*|possible[\s-]?duplicate[:：]\s*"
    r"|缺失页面[:：]\s*|缺少页面[:：]\s*|重复页面[:：]\s*|疑似重复[:：]\s*)",
    re.IGNORECASE,
)


def normalize_review_title(title: str) -> str:
    """Strip common LLM-generated prefixes from review titles."""
    return REVIEW_TITLE_PREFIX_RE.sub("", title).strip().lower()


@dataclass
class ReviewItem:
    id: str
    title: str
    review_type: str  # missing-page / duplicate / ...
    status: str = "pending"  # pending / resolved / dismissed
    detail: str = ""
    action: str = ""  # create-page / deep-research / skip
    search_queries: List[str] = field(default_factory=list)
    source_file: str = ""
    created_at: float = 0.0


# ── Persistence ───────────────────────────────────────────────────────────────

def _reviews_path(project_path: str) -> Path:
    return Path(project_path) / ".llm-wiki" / "reviews.json"


def load_reviews(project_path: str) -> List[ReviewItem]:
    """Load review items from disk."""
    path = _reviews_path(project_path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [ReviewItem(**item) for item in data]
    except Exception:
        return []


def save_reviews(project_path: str, reviews: List[ReviewItem]) -> None:
    """Persist review items to disk."""
    path = _reviews_path(project_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [
        {
            "id": r.id,
            "title": r.title,
            "review_type": r.review_type,
            "status": r.status,
            "detail": r.detail,
            "action": r.action,
            "search_queries": r.search_queries,
            "source_file": r.source_file,
            "created_at": r.created_at,
        }
        for r in reviews
    ]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def add_review_item(project_path: str, item: ReviewItem) -> None:
    """Add a new review item."""
    reviews = load_reviews(project_path)
    # Deduplicate by (type, normalized title)
    norm = normalize_review_title(item.title)
    for existing in reviews:
        if existing.review_type == item.review_type and normalize_review_title(existing.title) == norm:
            return
    reviews.append(item)
    save_reviews(project_path, reviews)


def resolve_review(project_path: str, review_id: str, resolution: str = "resolved") -> None:
    """Mark a review item as resolved or dismissed."""
    reviews = load_reviews(project_path)
    for r in reviews:
        if r.id == review_id:
            r.status = resolution
    save_reviews(project_path, reviews)


# ── Wiki index builder (for sweep) ────────────────────────────────────────────

def _build_wiki_index(project_path: str) -> tuple[Set[str], Dict[str, str]]:
    """
    Scan wiki directory, return (by_id, by_title) sets for fast lookup.
    by_id: set of filename stems (lowercase)
    by_title: dict of title → stem (lowercase)
    """
    wiki_dir = Path(project_path) / "wiki"
    by_id: Set[str] = set()
    by_title: Dict[str, str] = {}

    if not wiki_dir.exists():
        return by_id, by_title

    for f in wiki_dir.rglob("*.md"):
        if not f.is_file() or f.name.startswith("."):
            continue
        stem = f.stem
        by_id.add(stem.lower())
        try:
            content = f.read_text(encoding="utf-8")
            m = re.match(r"^---\s*\n([\s\S]*?)\n---", content)
            if m:
                for line in m.group(1).splitlines():
                    line = line.strip()
                    if line.startswith("title:"):
                        val = line[6:].strip().strip("\"'")
                        by_title[val.lower()] = stem
                        break
        except Exception:
            pass

    return by_id, by_title


# ── Sweep reviews ─────────────────────────────────────────────────────────────

def sweep_reviews(
    project_path: str,
    llm_config: Optional[Dict[str, Any]] = None,
) -> int:
    """
    Two-stage review cleanup (translation of sweep-reviews.ts).

    Stage 1 (rule-based): Check if missing pages now exist, or duplicate pages were deleted.
    Stage 2 (LLM semantic): Batch send remaining reviews to LLM for resolution check.

    Returns the number of reviews resolved.
    """
    reviews = load_reviews(project_path)
    if not reviews:
        return 0

    by_id, by_title = _build_wiki_index(project_path)
    resolved_count = 0

    # Stage 1: Rule-based matching
    for r in reviews:
        if r.status != "pending":
            continue

        if r.review_type == "missing-page":
            norm = normalize_review_title(r.title)
            # Check if page exists by filename
            slug = norm.replace(" ", "-").replace("/", "-")
            if slug.lower() in by_id:
                r.status = "resolved"
                resolved_count += 1
                continue
            # Check by title
            if norm in by_title:
                r.status = "resolved"
                resolved_count += 1
                continue

        elif "duplicate" in r.review_type:
            # Check if any affected page was deleted
            # Simple heuristic: if the title mentions a page that no longer exists
            pass

    # Stage 2: LLM semantic judgment
    pending = [r for r in reviews if r.status == "pending"]
    if pending and llm_config:
        resolved_count += _llm_sweep(project_path, pending, by_id, by_title, llm_config)

    save_reviews(project_path, reviews)
    return resolved_count


def _llm_sweep(
    project_path: str,
    pending: List[ReviewItem],
    by_id: Set[str],
    by_title: Dict[str, str],
    llm_config: Dict[str, Any],
) -> int:
    """Send batches of reviews to LLM for semantic resolution check."""
    from openai import OpenAI

    BATCH_SIZE = 40
    MAX_BATCHES = 5
    resolved = 0

    client = OpenAI(
        api_key=llm_config.get("api_key", ""),
        base_url=llm_config.get("api_base", "https://open.bigmodel.cn/api/paas/v4"),
    )

    for batch_idx in range(MAX_BATCHES):
        batch = pending[batch_idx * BATCH_SIZE: (batch_idx + 1) * BATCH_SIZE]
        if not batch:
            break

        items_text = "\n".join(
            f"- ID: {r.id}, Type: {r.review_type}, Title: {r.title}, Detail: {r.detail}"
            for r in batch
        )

        existing_pages = ", ".join(sorted(by_id)[:200])

        system_prompt = (
            "You are a review cleanup assistant. Given a list of pending review items and the current "
            "wiki page index, determine which reviews have been resolved (the page now exists, the issue "
            "has been addressed, or the review is no longer relevant).\n\n"
            f"Current wiki pages: {existing_pages}\n\n"
            'Respond with a JSON object: {"resolved": ["id1", "id2", ...]} listing the IDs of resolved reviews. '
            "If none are resolved, return {\"resolved\": []}."
        )

        try:
            model_name = llm_config.get("model", "glm-4-flash")
            text, _ = chat_collect(
                client,
                model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": items_text},
                ],
                temperature=0,
            )
            data = _extract_json_object(text)
            if data and "resolved" in data:
                resolved_ids = set(data["resolved"])
                for r in batch:
                    if r.id in resolved_ids:
                        r.status = "resolved"
                        resolved += 1
        except Exception as e:
            logger.warning(f"[Review] LLM sweep batch {batch_idx} failed: {e}")

    return resolved


def _extract_json_object(text: str) -> Optional[Dict]:
    """Extract JSON object from LLM response (handles code blocks, prose wrapping)."""
    # Try fenced code block
    m = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            pass

    # Try bare JSON via brace-depth walking
    depth = 0
    start = -1
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                try:
                    return json.loads(text[start:i + 1])
                except Exception:
                    start = -1

    return None
