"""
Hybrid search pipeline: keyword + vector + RRF fusion.

Faithful Python translation of llm_wiki/src-tauri/src/commands/search.rs.

Pipeline:
  1. Tokenize query (CJK bigram + English tokenization + stop words)
  2. Walk wiki directory, score each .md file with weighted token matching
  3. Optional vector search (embedding.py)
  4. Merge via Reciprocal Rank Fusion (RRF, K=60)
  5. Return sorted results with mode indicator
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from wiki_preprocessor.embedding import (
    EmbeddingConfig,
    search_by_embedding,
    PageSearchResult,
)

logger = logging.getLogger("wiki_preprocessor.hybrid_search")

# ── Constants (identical to search.rs) ────────────────────────────────────────

DEFAULT_RESULTS = 20
MAX_RESULTS = 50
RRF_K = 60.0
FILENAME_EXACT_BONUS = 200.0
PHRASE_IN_TITLE_BONUS = 50.0
PHRASE_IN_CONTENT_PER_OCC = 20.0
PHRASE_IN_CONTENT_MAX_OCC = 10
TITLE_TOKEN_WEIGHT = 5.0
CONTENT_TOKEN_WEIGHT = 1.0
SNIPPET_CONTEXT = 80
MAX_SEARCH_FILES = 10_000

# ── Stop words (identical to search.rs / search.ts) ───────────────────────────

STOP_WORDS: Set[str] = {
    # English
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "it", "as", "be", "was", "are",
    "been", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "can", "this", "that", "these",
    "those", "not", "no", "if", "then", "than", "so", "just", "about",
    "also", "very", "often", "however", "too", "usually", "really",
    # Chinese
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都",
    "一", "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会",
    "着", "没有", "看", "好", "自己", "这",
}

# ── CJK detection ─────────────────────────────────────────────────────────────

_CJK_RANGES = (
    (0x4E00, 0x9FFF),    # CJK Unified Ideographs
    (0x3400, 0x4DBF),    # CJK Unified Ideographs Extension A
    (0x3000, 0x303F),    # CJK Symbols and Punctuation
    (0xFF00, 0xFFEF),    # Halfwidth and Fullwidth Forms
    (0x2E80, 0x2EFF),    # CJK Radicals Supplement
)


def _is_cjk_char(ch: str) -> bool:
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _CJK_RANGES)


# ── Tokenizer (identical to search.rs tokenize_query) ─────────────────────────

def tokenize_query(query: str) -> List[str]:
    """
    Tokenize search query: lowercase, split on separators, filter stop words,
    generate CJK bigrams for tokens > 2 chars.
    """
    q = query.lower()
    # Split on whitespace, ASCII punctuation, CJK punctuation
    tokens = re.split(r"[\s\-_.,;:!?()[\]{}'\"<>\/\\|@#$%^&*+=~`，。！？、；：""''（）【】《》…—]+", q)
    tokens = [t for t in tokens if t]

    result: List[str] = []
    seen: Set[str] = set()

    for token in tokens:
        if len(token) < 2:
            continue
        if token in STOP_WORDS:
            continue

        if token not in seen:
            result.append(token)
            seen.add(token)

        # CJK bigram generation
        if len(token) > 2 and any(_is_cjk_char(ch) for ch in token):
            # Generate bigrams
            for i in range(len(token) - 1):
                bigram = token[i:i + 2]
                if bigram not in seen:
                    result.append(bigram)
                    seen.add(bigram)
            # Individual characters (non-stop-word)
            for ch in token:
                if ch not in STOP_WORDS and ch not in seen and len(ch) >= 1:
                    # Single CJK chars are meaningful
                    if _is_cjk_char(ch):
                        result.append(ch)
                        seen.add(ch)

    return result


# ── Result types ───────────────────────────────────────────────────────────────

@dataclass
class SearchResult:
    path: str
    title: str
    snippet: str
    title_match: bool
    score: float
    vector_score: Optional[float] = None
    images: List[str] = field(default_factory=list)


@dataclass
class SearchResponse:
    mode: str  # "keyword" | "vector" | "hybrid"
    results: List[SearchResult]
    token_hits: int
    vector_hits: int


# ── Title extraction ──────────────────────────────────────────────────────────

def _extract_title(content: str) -> Optional[str]:
    m = re.match(r"^---\s*\n([\s\S]*?)\n---", content)
    if not m:
        return None
    for line in m.group(1).splitlines():
        line = line.strip()
        if line.startswith("title:"):
            val = line[6:].strip()
            if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                val = val[1:-1]
            return val
    return None


# ── Aggregate / raw-source filtering ─────────────────────────────────────────
# These pages pollute RAG results: log.md / index.md / overview.md mention every
# concept (so every token hits), and wiki/sources/<id>_原文.md are unprocessed
# raw dumps with no canonical title. Exclude them from the retrieval pool.

_AGGREGATE_STEMS = {"log", "index", "overview"}
_AGGREGATE_FILENAMES = {f"{s}.md" for s in _AGGREGATE_STEMS}
_RAW_SOURCE_ID_PATTERN_POSIX = re.compile(
    r"^(?:wiki/)?(?:sources/)?\d+_原文(?:\.md)?$",
    re.IGNORECASE,
)


def is_aggregate_page(rel_path: str) -> bool:
    """log.md / index.md / overview.md at any folder depth (with or without .md)."""
    if not rel_path:
        return False
    name = rel_path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    # Match either `index` or `index.md` — keyword scan keeps the extension,
    # vector store strips it.
    if name in _AGGREGATE_FILENAMES:
        return True
    if name in _AGGREGATE_STEMS:
        return True
    return False


def is_raw_source_id_page(rel_path: str) -> bool:
    """wiki/sources/<digits>_原文.md — unprocessed dumps with no useful title.
    Accepts both `.md` and extension-less forms (vector-store id)."""
    if not rel_path:
        return False
    posix = rel_path.replace("\\", "/")
    return bool(_RAW_SOURCE_ID_PATTERN_POSIX.match(posix))


def is_blacklisted_for_retrieval(rel_path: str) -> bool:
    return is_aggregate_page(rel_path) or is_raw_source_id_page(rel_path)


def _fallback_title(content: str, rel_path: str) -> str:
    """Title fallback chain: frontmatter → first H1 → filename stem."""
    t = _extract_title(content)
    if t and t.strip():
        return t.strip()
    for line in content.splitlines():
        line_s = line.strip()
        if line_s.startswith("# "):
            h1 = line_s[2:].strip()
            if h1:
                return h1
    return Path(rel_path).stem


# ── Keyword scoring (identical to search.rs score_file) ───────────────────────

def _score_file(
    file_path: Path,
    wiki_dir: Path,
    query: str,
    tokens: List[str],
) -> Optional[Tuple[float, str, str, str]]:
    """
    Score a file against the query tokens.
    Returns (score, title, rel_path, snippet) or None if no match.
    """
    try:
        content = file_path.read_text(encoding="utf-8")
    except Exception:
        return None

    rel_path = str(file_path.relative_to(wiki_dir)).replace("\\", "/")
    stem = file_path.stem.lower()
    title = _extract_title(content) or stem
    title_lower = title.lower()
    content_lower = content.lower()

    score = 0.0
    title_match = False

    # Filename exact match
    if query.lower() == stem:
        score += FILENAME_EXACT_BONUS

    # Phrase in title
    if query.lower() in title_lower:
        score += PHRASE_IN_TITLE_BONUS
        title_match = True

    # Phrase in content
    phrase_count = content_lower.count(query.lower())
    if phrase_count > 0:
        score += min(phrase_count, PHRASE_IN_CONTENT_MAX_OCC) * PHRASE_IN_CONTENT_PER_OCC

    # Token matches in title
    for token in tokens:
        if token in title_lower:
            score += TITLE_TOKEN_WEIGHT
            title_match = True

    # Token matches in content
    for token in tokens:
        count = content_lower.count(token)
        if count > 0:
            score += count * CONTENT_TOKEN_WEIGHT

    if score == 0:
        return None

    # Build snippet
    snippet = _build_snippet(content, query.lower(), SNIPPET_CONTEXT)

    return score, title, rel_path, snippet


def _build_snippet(content: str, query_lower: str, context_chars: int) -> str:
    """Extract a snippet around the first match of query in content."""
    body = content
    m = re.match(r"^---\s*\n[\s\S]*?\n---\s*\n", body)
    if m:
        body = body[m.end():]

    idx = body.lower().find(query_lower)
    if idx < 0:
        return body[:context_chars * 2].strip()

    start = max(0, idx - context_chars)
    end = min(len(body), idx + len(query_lower) + context_chars)
    snippet = body[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(body):
        snippet = snippet + "..."
    return snippet


# ── Main search function ──────────────────────────────────────────────────────

def hybrid_search(
    project_path: str,
    query: str,
    embedding_config: Optional[EmbeddingConfig] = None,
    top_k: int = DEFAULT_RESULTS,
) -> SearchResponse:
    """
    Full hybrid search: keyword + optional vector + RRF merge.
    Identical pipeline to search.rs search_project_inner.
    """
    if not query.strip():
        return SearchResponse(mode="keyword", results=[], token_hits=0, vector_hits=0)

    top_k = min(top_k, MAX_RESULTS)
    tokens = tokenize_query(query)
    wiki_dir = Path(project_path) / "wiki"

    # ── Stage 1: Keyword search ───────────────────────────────────────────
    token_results: List[Tuple[float, str, str, str]] = []  # (score, title, rel_path, snippet)

    if wiki_dir.exists():
        md_files = sorted(wiki_dir.rglob("*.md"))[:MAX_SEARCH_FILES]
        for f in md_files:
            if not f.is_file() or f.name.startswith("."):
                continue
            rel = str(f.relative_to(wiki_dir)).replace("\\", "/")
            if is_blacklisted_for_retrieval(rel):
                continue
            result = _score_file(f, wiki_dir, query, tokens)
            if result:
                token_results.append(result)

    # Sort by score descending, assign ranks
    token_results.sort(key=lambda r: r[0], reverse=True)
    token_ranks: Dict[str, int] = {}  # rel_path → 1-based rank
    token_data: Dict[str, Tuple[float, str, str]] = {}  # rel_path → (score, title, snippet)
    for rank, (score, title, rel_path, snippet) in enumerate(token_results, 1):
        token_ranks[rel_path] = rank
        token_data[rel_path] = (score, title, snippet)

    # ── Stage 1.5: Vector search (optional) ───────────────────────────────
    vector_results: List[PageSearchResult] = []
    vector_ranks: Dict[str, int] = {}
    vector_data: Dict[str, float] = {}

    if embedding_config and embedding_config.enabled and embedding_config.model:
        try:
            raw_vec = search_by_embedding(project_path, query, embedding_config, top_k)
            vector_results = []
            for vr in raw_vec:
                if is_blacklisted_for_retrieval(vr.id):
                    continue
                vector_results.append(vr)
            for rank, vr in enumerate(vector_results, 1):
                vector_ranks[vr.id] = rank
                vector_data[vr.id] = vr.score
        except Exception as e:
            logger.warning(f"[HybridSearch] Vector search failed: {e}")

    # ── Determine mode ────────────────────────────────────────────────────
    has_token = len(token_ranks) > 0
    has_vector = len(vector_ranks) > 0

    if has_token and has_vector:
        mode = "hybrid"
    elif has_vector:
        mode = "vector"
    else:
        mode = "keyword"

    # ── Stage 2: Merge via RRF ────────────────────────────────────────────
    all_paths: Set[str] = set(token_ranks.keys()) | set(vector_ranks.keys())
    merged: List[Tuple[float, str]] = []  # (rrf_score, rel_path)

    for path in all_paths:
        rrf_score = 0.0
        if path in token_ranks:
            rrf_score += 1.0 / (RRF_K + token_ranks[path])
        if path in vector_ranks:
            rrf_score += 1.0 / (RRF_K + vector_ranks[path])
        merged.append((rrf_score, path))

    merged.sort(key=lambda x: x[0], reverse=True)

    # ── Build final results ───────────────────────────────────────────────
    results: List[SearchResult] = []
    for rrf_score, rel_path in merged[:top_k]:
        title = ""
        snippet = ""
        title_match = False
        kw_score = 0.0
        vec_score = None

        if rel_path in token_data:
            kw_score, title, snippet = token_data[rel_path]
            title_match = kw_score > 0

        if rel_path in vector_data:
            vec_score = vector_data[rel_path]

        # For vector-only results, read file for title/snippet
        if not title:
            fpath = wiki_dir / rel_path
            if fpath.exists():
                try:
                    content = fpath.read_text(encoding="utf-8")
                    title = _fallback_title(content, rel_path)
                    snippet = content[:300].strip()
                except Exception:
                    title = Path(rel_path).stem
                    snippet = ""

        results.append(SearchResult(
            path=rel_path,
            title=title,
            snippet=snippet,
            title_match=title_match,
            score=rrf_score,
            vector_score=vec_score,
        ))

    return SearchResponse(
        mode=mode,
        results=results,
        token_hits=len(token_ranks),
        vector_hits=len(vector_ranks),
    )
