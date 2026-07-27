"""OKF helper utilities — salvage-parse and frontmatter synthesis.

The wiki is OKF-native (standard markdown links, no `[[]]`). The historical
`project_to_okf` projection has been removed: there is no longer a separate
bundle directory. validator.py / indexer.py / viewer.py now operate directly
on `my_wiki/wiki/`.

What remains here:
  - _salvage_parse: defensive YAML repair for source-side frontmatter that
    contains unquoted metacharacters. Used by indexer / viewer when they
    encounter pages LLM produced with malformed YAML.
  - description / timestamp synthesizers: used by the in-place validator
    when LLM omits these recommended keys, so a single fixup pass can
    backfill them without re-running the LLM.

The wikilink-rewrite machinery (`_rewrite_wikilinks`, `_resolve_wikilink_target`,
`_build_link_index`, `_WIKILINK_RE`, `_slugify`) was removed when the system
went OKF-native — see git history if you need to recover the logic.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import yaml

from wiki_preprocessor.okf.document import OKFDocument, OKFDocumentError


def _salvage_parse(text: str) -> OKFDocument | None:
    """Best-effort repair of frontmatter whose values contain unquoted YAML
    metacharacters (colons, leading/trailing whitespace, etc.).

    Strategy: split the frontmatter block out, quote every line that looks
    like a `key: value` mapping with a non-numeric, non-boolean, non-list
    value, then re-parse. Body is preserved verbatim.

    Returns None if even this salvage fails — caller should fall through to
    raw copy.
    """
    if not text.startswith("---"):
        return None
    lines = text.split("\n")
    close = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            close = i
            break
    if close is None:
        return None

    fm_lines = lines[1:close]
    body_lines = lines[close + 1:]
    while body_lines and body_lines[0] == "":
        body_lines.pop(0)

    safe_lines = []
    for ln in fm_lines:
        m = re.match(r"^([A-Za-z_][\w\-]*)\s*:\s*(.+?)\s*$", ln)
        if not m:
            safe_lines.append(ln)
            continue
        key, val = m.group(1), m.group(2)
        if val.startswith("[") or val.startswith("{"):
            safe_lines.append(ln)
            continue
        if val.lower() in ("true", "false", "null") or re.fullmatch(r"-?\d+(\.\d+)?", val):
            safe_lines.append(ln)
            continue
        safe_lines.append(f'{key}: {val!r}')

    try:
        fm = yaml.safe_load("\n".join(safe_lines)) or {}
    except yaml.YAMLError:
        return None
    if not isinstance(fm, dict):
        return None
    return OKFDocument(frontmatter=fm, body="\n".join(body_lines))


_H1_RE = re.compile(r"^\s*#\s+(.+?)\s*$", re.MULTILINE)
_PARAGRAPH_RE = re.compile(r"\n\s*\n")


@dataclass
class ProjectionStats:
    """Retained for backward compat with callers that constructed one.
    wikilinks_rewritten and unresolvable_links are always empty now —
    there is nothing to rewrite in an OKF-native wiki.
    """
    files_projected: int = 0
    descriptions_synthesized: int = 0
    timestamps_synthesized: int = 0
    wikilinks_rewritten: int = 0
    unresolvable_links: List[str] = field(default_factory=list)


def synthesize_description(doc: OKFDocument, stats: ProjectionStats) -> str:
    """Pull a one-line description from the body.

    Priority: existing frontmatter `description` > first H1's first paragraph
    > first non-empty paragraph > truncated first 140 chars.
    """
    if doc.frontmatter.get("description"):
        return str(doc.frontmatter["description"])

    body = doc.body or ""
    h1_match = _H1_RE.search(body)
    after_h1 = body[h1_match.end():] if h1_match else body

    paragraphs = [p.strip() for p in _PARAGRAPH_RE.split(after_h1) if p.strip()]
    candidate = ""
    for p in paragraphs:
        if p.startswith("#"):
            continue
        candidate = p
        break

    if not candidate:
        candidate = body.strip()[:140]

    flat = re.sub(r"\s+", " ", candidate).strip()
    if len(flat) > 160:
        flat = flat[:157].rstrip() + "..."
    stats.descriptions_synthesized += 1
    return flat


def synthesize_timestamp(doc: OKFDocument, stats: ProjectionStats) -> Optional[str]:
    """OKF timestamp (ISO 8601) — fall back through a list of wiki keys.

    Recognizes: existing `timestamp`, then `updated`/`created`/`date`.
    Bare YYYY-MM-DD is normalized to midnight UTC. Datetime values lacking
    a timezone get a trailing 'Z' appended so they remain valid ISO 8601.
    """
    if doc.frontmatter.get("timestamp"):
        return str(doc.frontmatter["timestamp"])
    for k in ("updated", "created", "date"):
        v = doc.frontmatter.get(k)
        if v:
            s = str(v).strip()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
                stats.timestamps_synthesized += 1
                return f"{s}T00:00:00Z"
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?", s):
                stats.timestamps_synthesized += 1
                return f"{s}Z" if not s.endswith("Z") else s
            stats.timestamps_synthesized += 1
            return s
    return None
