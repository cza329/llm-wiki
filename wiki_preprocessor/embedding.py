"""
Embedding pipeline + LanceDB vector store.

Faithful Python translation of:
  - llm_wiki/src/lib/embedding.ts (embedding fetch + auto-halve retry)
  - llm_wiki/src-tauri/src/commands/vectorstore.rs (LanceDB v2 per-chunk storage)

Design:
  1. chunk_markdown(content)  (text_chunker.py)
  2. for each chunk: fetch_embedding(title + heading_path + chunk_text) with auto-halve retry
  3. vector_upsert_chunks(page_id, [{chunk_index, chunk_text, heading_path, embedding}, …])

Search:
  1. fetch_embedding(query)
  2. vector_search_chunks(query_emb, topK × 3)
  3. group by page_id, max-pool primary score + weighted tail sum
  4. return top-K pages
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from wiki_preprocessor.text_chunker import chunk_markdown, Chunk, ChunkingOptions

logger = logging.getLogger("wiki_preprocessor.embedding")

# ── Types ─────────────────────────────────────────────────────────────────────

@dataclass
class EmbeddingConfig:
    enabled: bool = False
    endpoint: str = ""
    api_key: str = ""
    model: str = ""
    max_chunk_chars: int = 1000
    overlap_chunk_chars: int = 200


@dataclass
class ChunkUpsertInput:
    chunk_index: int
    chunk_text: str
    heading_path: str
    embedding: List[float]


@dataclass
class ChunkSearchResult:
    chunk_id: str
    page_id: str
    chunk_index: int
    chunk_text: str
    heading_path: str
    score: float


@dataclass
class PageSearchResult:
    id: str
    score: float
    matched_chunks: List[Dict[str, Any]] = field(default_factory=list)


# ── Error tracking ────────────────────────────────────────────────────────────

_last_embedding_error: Optional[str] = None


def get_last_embedding_error() -> Optional[str]:
    return _last_embedding_error


def _looks_like_oversize_error(http_status: int, body: str) -> bool:
    if http_status == 413:
        return True
    lower = body.lower()
    return any(
        s in lower
        for s in [
            "too long", "maximum context", "max_tokens", "max tokens",
            "context length", "token limit", "exceeds", "input length",
        ]
    )


# ── fetch_embedding with auto-halve retry ────────────────────────────────────

def fetch_embedding(
    text: str,
    cfg: EmbeddingConfig,
    max_retries: int = 3,
) -> Optional[List[float]]:
    """POST one embedding request; on oversize rejection, halve the text and retry."""
    global _last_embedding_error

    if not cfg.endpoint:
        return None

    import requests

    endpoint = cfg.endpoint
    headers: Dict[str, str] = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"

    current = text
    attempts = 0
    while attempts <= max_retries:
        attempts += 1
        try:
            resp = requests.post(
                endpoint,
                headers=headers,
                json={"model": cfg.model, "input": current},
                timeout=30,
                verify=False,
            )

            if resp.ok:
                data = resp.json()
                embedding = data.get("data", [{}])[0].get("embedding")
                if embedding and isinstance(embedding, list) and len(embedding) > 0:
                    if all(isinstance(v, (int, float)) and math.isfinite(v) for v in embedding):
                        _last_embedding_error = None
                        return embedding
                _last_embedding_error = f"Embedding response missing data[0].embedding (got {str(data)[:200]})"
                return None

            body_text = resp.text or ""
            if _looks_like_oversize_error(resp.status_code, body_text):
                if len(current) > 64 and attempts <= max_retries:
                    prev = len(current)
                    current = current[: len(current) // 2]
                    logger.warning(
                        f"[Embedding] auto-halving after HTTP {resp.status_code} at {prev} chars "
                        f"→ retrying at {len(current)} chars (attempt {attempts}/{max_retries + 1})"
                    )
                    continue
                _last_embedding_error = (
                    f"Endpoint rejected input even at {len(current)} chars — "
                    f"server context smaller than expected. {body_text[:160]}"
                )
                return None

            _last_embedding_error = f"API {resp.status_code} — {body_text[:200]} at {endpoint}"
            return None

        except Exception as err:
            if isinstance(err, (ConnectionError, TimeoutError)):
                _last_embedding_error = f"Network error reaching {endpoint}. Check endpoint URL and connectivity."
            else:
                _last_embedding_error = str(err)
            return None

    _last_embedding_error = (
        f"Embedding endpoint rejected every size down to {len(current)} chars. "
        f"Lower max_chunk_chars in settings."
    )
    return None


# ── LanceDB vector store (v2 per-chunk) ───────────────────────────────────────

def _db_path(project_path: str) -> str:
    return str(Path(project_path) / ".llm-wiki" / "vectors")


# ── Try LanceDB, fall back to numpy-based store ──────────────────────────────

_USE_LANCEDB = False
try:
    import lancedb
    _USE_LANCEDB = True
except ImportError:
    pass


def _load_numpy_store(project_path: str) -> dict:
    """Load vector store from JSON+numpy files."""
    base = Path(_db_path(project_path))
    meta_path = base / "chunks_meta.json"
    vec_path = base / "chunks_vectors.npy"
    if meta_path.exists() and vec_path.exists():
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        vecs = np.load(str(vec_path))
        return {"meta": meta, "vecs": vecs}
    return {"meta": [], "vecs": np.empty((0, 0), dtype=np.float32)}


def _save_numpy_store(project_path: str, store: dict) -> None:
    """Save vector store to JSON+numpy files."""
    base = Path(_db_path(project_path))
    base.mkdir(parents=True, exist_ok=True)
    with open(base / "chunks_meta.json", "w", encoding="utf-8") as f:
        json.dump(store["meta"], f, ensure_ascii=False, indent=2)
    if len(store["vecs"]) > 0:
        np.save(str(base / "chunks_vectors.npy"), store["vecs"])


def vector_upsert_chunks(
    project_path: str,
    page_id: str,
    chunks: List[ChunkUpsertInput],
) -> None:
    """Delete all existing chunks for page_id, then batch-insert new chunks."""
    if not chunks:
        return

    dim = len(chunks[0].embedding)

    if _USE_LANCEDB:
        import lancedb
        db = lancedb.connect(str(Path(project_path) / ".llm-wiki" / "lancedb"))
        try:
            table = db.open_table("wiki_chunks_v2")
        except Exception:
            import pyarrow as pa
            schema = pa.schema([
                pa.field("chunk_id", pa.utf8()),
                pa.field("page_id", pa.utf8()),
                pa.field("chunk_index", pa.uint32()),
                pa.field("chunk_text", pa.utf8()),
                pa.field("heading_path", pa.utf8()),
                pa.field("vector", pa.list_(pa.float32(), dim)),
            ])
            table = db.create_table("wiki_chunks_v2", schema=schema)
        try:
            table.delete(f'page_id = "{page_id}"')
        except Exception:
            pass
        records = [
            {
                "chunk_id": f"{page_id}#{c.chunk_index}",
                "page_id": page_id,
                "chunk_index": c.chunk_index,
                "chunk_text": c.chunk_text,
                "heading_path": c.heading_path,
                "vector": c.embedding,
            }
            for c in chunks
        ]
        table.add(records)
    else:
        # Numpy fallback
        store = _load_numpy_store(project_path)
        # Remove existing chunks for this page
        new_meta = []
        new_vecs = []
        for i, m in enumerate(store["meta"]):
            if m.get("page_id") != page_id:
                new_meta.append(m)
                if i < len(store["vecs"]):
                    new_vecs.append(store["vecs"][i])
        # Add new chunks
        for c in chunks:
            new_meta.append({
                "chunk_id": f"{page_id}#{c.chunk_index}",
                "page_id": page_id,
                "chunk_index": c.chunk_index,
                "chunk_text": c.chunk_text,
                "heading_path": c.heading_path,
            })
            new_vecs.append(np.array(c.embedding, dtype=np.float32))

        store["meta"] = new_meta
        store["vecs"] = np.array(new_vecs, dtype=np.float32) if new_vecs else np.empty((0, dim), dtype=np.float32)
        _save_numpy_store(project_path, store)


def vector_search_chunks(
    project_path: str,
    query_embedding: List[float],
    top_k: int,
) -> List[ChunkSearchResult]:
    """Vector search on chunks. Returns results sorted by score desc."""
    query_vec = np.array(query_embedding, dtype=np.float32)

    if _USE_LANCEDB:
        import lancedb
        db = lancedb.connect(str(Path(project_path) / ".llm-wiki" / "lancedb"))
        try:
            table = db.open_table("wiki_chunks_v2")
        except Exception:
            return []
        results = table.search(query_vec).limit(top_k).to_pandas()
        out: List[ChunkSearchResult] = []
        for _, row in results.iterrows():
            distance = row.get("_distance", 1.0)
            score = 1.0 / (1.0 + distance)
            out.append(ChunkSearchResult(
                chunk_id=row.get("chunk_id", ""),
                page_id=row.get("page_id", ""),
                chunk_index=int(row.get("chunk_index", 0)),
                chunk_text=row.get("chunk_text", ""),
                heading_path=row.get("heading_path", ""),
                score=score,
            ))
        return out
    else:
        # Numpy fallback: brute-force cosine similarity
        store = _load_numpy_store(project_path)
        if len(store["meta"]) == 0 or len(store["vecs"]) == 0:
            return []

        vecs = store["vecs"]
        # Normalize
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1, norms)
        vecs_normed = vecs / norms
        query_norm = query_vec / (np.linalg.norm(query_vec) + 1e-10)

        similarities = vecs_normed @ query_norm
        # Get top_k indices
        top_indices = np.argsort(similarities)[::-1][:top_k]

        out = []
        for idx in top_indices:
            score = float(similarities[idx])
            if score <= 0:
                continue
            m = store["meta"][idx]
            out.append(ChunkSearchResult(
                chunk_id=m.get("chunk_id", ""),
                page_id=m.get("page_id", ""),
                chunk_index=m.get("chunk_index", 0),
                chunk_text=m.get("chunk_text", ""),
                heading_path=m.get("heading_path", ""),
                score=score,
            ))
        return out


def vector_delete_page(project_path: str, page_id: str) -> None:
    """Delete all chunks for a given page."""
    if _USE_LANCEDB:
        import lancedb
        db = lancedb.connect(str(Path(project_path) / ".llm-wiki" / "lancedb"))
        try:
            table = db.open_table("wiki_chunks_v2")
            table.delete(f'page_id = "{page_id}"')
        except Exception:
            pass
    else:
        store = _load_numpy_store(project_path)
        new_meta = []
        new_vecs = []
        for i, m in enumerate(store["meta"]):
            if m.get("page_id") != page_id:
                new_meta.append(m)
                if i < len(store["vecs"]):
                    new_vecs.append(store["vecs"][i])
        store["meta"] = new_meta
        if new_vecs:
            store["vecs"] = np.array(new_vecs, dtype=np.float32)
        else:
            store["vecs"] = np.empty((0, 0), dtype=np.float32)
        _save_numpy_store(project_path, store)


def vector_count_chunks(project_path: str) -> int:
    """Total chunk count."""
    if _USE_LANCEDB:
        import lancedb
        db = lancedb.connect(str(Path(project_path) / ".llm-wiki" / "lancedb"))
        try:
            table = db.open_table("wiki_chunks_v2")
            return table.count_rows()
        except Exception:
            return 0
    else:
        store = _load_numpy_store(project_path)
        return len(store["meta"])


def vector_clear_chunks(project_path: str) -> None:
    """Drop all vector data."""
    if _USE_LANCEDB:
        import lancedb
        db = lancedb.connect(str(Path(project_path) / ".llm-wiki" / "lancedb"))
        try:
            db.drop_table("wiki_chunks_v2")
        except Exception:
            pass
    else:
        base = Path(_db_path(project_path))
        for f in base.glob("*"):
            f.unlink()
        try:
            base.rmdir()
        except Exception:
            pass


# ── Chunk enrichment ──────────────────────────────────────────────────────────

def _enrich_chunk_for_embedding(page_title: str, chunk: Chunk) -> str:
    """Build the text we embed: page title + heading breadcrumb + chunk content."""
    parts = []
    if page_title.strip():
        parts.append(page_title.strip())
    if chunk.heading_path.strip():
        parts.append(chunk.heading_path.strip())
    parts.append(chunk.text.strip())
    return "\n\n".join(parts)


def _extract_embedding_title(content: str, fallback_id: str) -> str:
    m = re.search(r"^title:\s*[\"']?(.+?)[\"']?\s*$", content, re.MULTILINE)
    return m.group(1).strip() if m else fallback_id


# ── Public API ────────────────────────────────────────────────────────────────

def embed_page(
    project_path: str,
    page_id: str,
    title: str,
    content: str,
    cfg: EmbeddingConfig,
) -> bool:
    """Embed a wiki page: chunk → per-chunk embed → replace in LanceDB."""
    t0 = time.perf_counter()

    chunks = chunk_markdown(content, ChunkingOptions(
        target_chars=cfg.max_chunk_chars,
        overlap_chars=cfg.overlap_chunk_chars,
    ))
    if not chunks:
        return False

    rows: List[ChunkUpsertInput] = []
    failed = 0
    for chunk in chunks:
        embed_text = _enrich_chunk_for_embedding(title, chunk)
        vec = fetch_embedding(embed_text, cfg)
        if vec:
            rows.append(ChunkUpsertInput(
                chunk_index=chunk.index,
                chunk_text=chunk.text,
                heading_path=chunk.heading_path,
                embedding=vec,
            ))
        else:
            failed += 1

    if not rows:
        logger.info(f'[Embedding] Indexed nothing for "{page_id}" — no chunks could be embedded.')
        return False

    vector_upsert_chunks(project_path, page_id, rows)
    elapsed = round((time.perf_counter() - t0) * 1000)
    logger.info(f'[Embedding] Indexed "{page_id}": {len(rows)}/{len(chunks)} chunks ({failed} skipped) in {elapsed}ms')
    return True


def embed_all_pages(
    project_path: str,
    cfg: EmbeddingConfig,
    on_progress=None,
    clear_existing: bool = False,
) -> int:
    """Embed every wiki content page that isn't already indexed (or re-embed all)."""
    if not cfg.enabled or not cfg.model:
        return 0

    wiki_dir = Path(project_path) / "wiki"
    if not wiki_dir.exists():
        return 0

    md_files: List[Tuple[str, Path]] = []
    for f in sorted(wiki_dir.rglob("*.md")):
        if f.is_file() and not f.name.startswith("."):
            stem = f.stem
            if stem not in ("index", "log", "overview", "purpose", "schema"):
                md_files.append((stem, f))

    if clear_existing:
        if md_files:
            prepared_pages = []
            failures = []
            for idx, (file_id, file_path) in enumerate(md_files):
                try:
                    content = file_path.read_text(encoding="utf-8")
                    title = _extract_embedding_title(content, file_id)
                    chunks = chunk_markdown(content, ChunkingOptions(
                        target_chars=cfg.max_chunk_chars,
                        overlap_chars=cfg.overlap_chunk_chars,
                    ))
                    rows = []
                    for chunk in chunks:
                        embed_text = _enrich_chunk_for_embedding(title, chunk)
                        vec = fetch_embedding(embed_text, cfg)
                        if vec:
                            rows.append(ChunkUpsertInput(
                                chunk_index=chunk.index,
                                chunk_text=chunk.text,
                                heading_path=chunk.heading_path,
                                embedding=vec,
                            ))
                    if rows:
                        prepared_pages.append((file_id, rows))
                    elif chunks:
                        failures.append(f"{file_id}: all chunks failed to embed")
                except Exception as e:
                    failures.append(f"{file_id}: {e}")
                if on_progress:
                    on_progress(idx + 1, len(md_files))

            if failures:
                logger.warning(f"[Embedding] {len(failures)} pages failed: {failures[0]}")

        vector_clear_chunks(project_path)

    indexed = 0
    for idx, (file_id, file_path) in enumerate(md_files):
        try:
            content = file_path.read_text(encoding="utf-8")
            title = _extract_embedding_title(content, file_id)
            if embed_page(project_path, file_id, title, content, cfg):
                indexed += 1
        except Exception:
            pass
        if on_progress:
            on_progress(idx + 1, len(md_files))

    return indexed


def search_by_embedding(
    project_path: str,
    query: str,
    cfg: EmbeddingConfig,
    top_k: int = 10,
) -> List[PageSearchResult]:
    """Vector search over v2 chunk store, grouped by page with blended scoring."""
    if not cfg.enabled or not cfg.model:
        return []

    query_emb = fetch_embedding(query, cfg)
    if not query_emb:
        return []

    raw_chunks = vector_search_chunks(project_path, query_emb, max(top_k * 3, 30))
    if not raw_chunks:
        return []

    # Group by page
    by_page: Dict[str, List[ChunkSearchResult]] = {}
    for c in raw_chunks:
        by_page.setdefault(c.page_id, []).append(c)

    ranked: List[PageSearchResult] = []
    for page_id, chunks in by_page.items():
        chunks.sort(key=lambda c: c.score, reverse=True)
        top_score = chunks[0].score
        tail_sum = sum(c.score for c in chunks[1:])
        blended = top_score + min(tail_sum * 0.3, max(0, 1.0 - top_score))
        ranked.append(PageSearchResult(
            id=page_id,
            score=blended,
            matched_chunks=[
                {"text": c.chunk_text, "headingPath": c.heading_path, "score": c.score}
                for c in chunks[:3]
            ],
        ))

    ranked.sort(key=lambda r: r.score, reverse=True)
    return ranked[:top_k]


def remove_page_embedding(project_path: str, page_id: str) -> None:
    """Remove a page's embeddings from the v2 index."""
    try:
        vector_delete_page(project_path, page_id)
    except Exception:
        pass


def get_embedding_count(project_path: str) -> int:
    """Total chunks in the v2 index."""
    try:
        return vector_count_chunks(project_path)
    except Exception:
        return 0
