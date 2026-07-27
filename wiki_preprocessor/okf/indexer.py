"""OKF §6 index.md regenerator — progressive-disclosure directory listings.

Walks a bundle, regenerates index.md in every directory that contains
concept files. Each index groups entries by OKF `type` and lists children
with their description, mirroring the upstream Python reference.

For the synthesizer step (LLM-generated one-line directory descriptions),
we substitute a deterministic local rule: derive from child titles. This
keeps OKF output reproducible without an extra model dependency. The
function signature mirrors the upstream so a caller can swap in an
LLM-backed synthesizer if desired.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Callable, List, Tuple

from wiki_preprocessor.okf.document import OKFDocument

_INDEX_FILE = "index.md"


def _load_doc(path: Path) -> OKFDocument | None:
    try:
        return OKFDocument.parse(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _local_synthesize(rel_path: str, children: List[Tuple[str, str]]) -> str:
    """Deterministic one-line directory description from child titles.

    Falls back when no LLM synthesizer is supplied. Mirrors the upstream
    `_fallback` shape ("Contains N entries: t1, t2, ...") for parity.
    """
    titles = [t for t, _ in children if t]
    if not titles:
        return ""
    head = ", ".join(titles[:5])
    more = f" (+{len(titles) - 5} more)" if len(titles) > 5 else ""
    return f"Contains {len(titles)} entries: {head}{more}."


def _build_index_text(entries: List[Tuple[str, str, str, str]]) -> str:
    # entries: (type, title, relative_link, description)
    grouped: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for typ, title, link, desc in entries:
        grouped[typ or "Other"].append((title, link, desc))

    sections: list[str] = []
    for typ in sorted(grouped):
        lines = [f"# {typ}", ""]
        for title, link, desc in sorted(grouped[typ], key=lambda e: e[0].lower()):
            suffix = f" - {desc}" if desc else ""
            lines.append(f"* [{title}]({link}){suffix}")
        sections.append("\n".join(lines))
    return "\n\n".join(sections) + "\n"


def _directories_to_index(bundle_root: Path) -> list[Path]:
    dirs: set[Path] = set()
    for md in bundle_root.rglob("*.md"):
        cur = md.parent
        while True:
            dirs.add(cur)
            if cur == bundle_root:
                break
            if cur.parent == cur:
                break
            cur = cur.parent
    return sorted(dirs)


def regenerate_indexes(
    bundle_root: Path,
    *,
    synthesize: Callable[..., str] = _local_synthesize,
) -> List[Path]:
    """Regenerate index.md at every level of the bundle.

    Args:
        bundle_root: OKF bundle root directory.
        synthesize: callable (rel_path, children) -> str. Default is local
            deterministic; pass an LLM-backed callable to match upstream.

    Returns:
        List of index.md paths that were written.
    """
    bundle_root = Path(bundle_root)
    written: list[Path] = []
    if not bundle_root.exists():
        return written

    directories = sorted(
        _directories_to_index(bundle_root),
        key=lambda p: (-len(p.relative_to(bundle_root).parts), str(p)),
    )

    dir_descriptions: dict[Path, str] = {}

    for directory in directories:
        entries: list[tuple[str, str, str, str]] = []

        for child in sorted(directory.iterdir()):
            if child.name == _INDEX_FILE:
                continue
            if child.is_file() and child.suffix == ".md":
                doc = _load_doc(child)
                if doc is None:
                    continue
                fm = doc.frontmatter
                title = str(fm.get("title") or child.stem)
                desc = str(fm.get("description") or "")
                typ = str(fm.get("type") or "")
                entries.append((typ, title, child.name, desc))
            elif child.is_dir():
                desc = dir_descriptions.get(child, "")
                entries.append(("Subdirectories", child.name, f"{child.name}/{_INDEX_FILE}", desc))

        if not entries:
            continue

        index_path = directory / _INDEX_FILE
        index_path.write_text(_build_index_text(entries), encoding="utf-8")
        written.append(index_path)

        if directory == bundle_root:
            continue

        pairs = [(title, desc) for _, title, _, desc in entries]
        if len(pairs) == 1 and pairs[0][1]:
            dir_descriptions[directory] = pairs[0][1]
        else:
            rel = str(directory.relative_to(bundle_root))
            dir_descriptions[directory] = synthesize(rel, pairs)

    return written
