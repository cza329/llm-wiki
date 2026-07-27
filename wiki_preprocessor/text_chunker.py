"""
Markdown-aware recursive text chunker for embedding pipelines.

Faithful Python translation of llm_wiki/src/lib/text-chunker.ts.

Design constraints (identical to the original TypeScript):
  1. Each chunk carries a headingPath breadcrumb.
  2. Split priority: heading sections → paragraphs → lines → sentences → spaces → hard slice.
  3. Never splits inside fenced code blocks or tables.
  4. YAML frontmatter is stripped before chunking.
  5. Overlap between adjacent chunks.
  6. Tiny chunks (< minChars) are merged into neighbours.
  7. Pure & deterministic: same input ⇒ same output.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class ChunkingOptions:
    target_chars: int = 1000
    max_chars: int = 1500
    min_chars: int = 200
    overlap_chars: int = 200


@dataclass
class Chunk:
    index: int
    text: str
    heading_path: str
    char_start: int
    char_end: int
    oversized: bool = False


@dataclass
class _Section:
    text: str
    body_start: int
    heading_path: str


@dataclass
class _Atom:
    text: str
    offset: int
    indivisible: bool
    kind: str  # "code" | "table" | "paragraph" | "blank"


@dataclass
class _Piece:
    text: str
    offset: int


# ── Public API ────────────────────────────────────────────────────────────────

def chunk_markdown(content: str, options: Optional[ChunkingOptions] = None) -> List[Chunk]:
    opts = options or ChunkingOptions()
    if opts.max_chars < opts.target_chars:
        opts.max_chars = opts.target_chars
    if opts.overlap_chars >= opts.target_chars:
        opts.overlap_chars = opts.target_chars // 2

    body, body_offset = _strip_frontmatter(content)
    if not body.strip():
        return []

    sections = _split_into_sections(body, body_offset)
    chunks: List[Chunk] = []
    running_index = 0
    for section in sections:
        section_chunks = _chunk_section(section, opts)
        for c in section_chunks:
            c.index = running_index
            chunks.append(c)
            running_index += 1
    return chunks


# ── Frontmatter handling ──────────────────────────────────────────────────────

def _strip_frontmatter(content: str) -> tuple[str, int]:
    if not (content.startswith("---\n") or content.startswith("---\r\n")):
        return content, 0
    rest = content[4:]
    m = re.search(r"(^|\n)---\s*(\n|$)", rest)
    if m is None:
        return content, 0
    close_rel_idx = m.start()
    after_str = rest[close_rel_idx:]
    after_m = re.match(r"(\n)?---\s*\n?", after_str)
    if after_m is None:
        return content, 0
    body_offset = 4 + close_rel_idx + after_m.end()
    return content[body_offset:], body_offset


# ── Section segmentation ─────────────────────────────────────────────────────

def _split_into_sections(body: str, body_offset: int) -> List[_Section]:
    lines = body.split("\n")
    sections: List[_Section] = []
    headings: dict[int, str] = {}

    current_lines: List[str] = []
    current_start = body_offset
    current_heading = ""
    in_fence = False
    fence_marker = ""
    char_cursor = body_offset

    def flush():
        text = "\n".join(current_lines)
        if text.strip():
            sections.append(_Section(text=text, body_start=current_start, heading_path=current_heading))

    for i, line in enumerate(lines):
        line_len = len(line) + (1 if i < len(lines) - 1 else 0)

        fence_match = re.match(r"^(`{3,}|~{3,})", line)
        if fence_match:
            if not in_fence:
                in_fence = True
                fence_marker = fence_match.group(1)
            elif line.startswith(fence_marker) and line.strip() == fence_marker:
                in_fence = False
            current_lines.append(line)
            char_cursor += line_len
            continue

        h_match = None if in_fence else re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if h_match:
            flush()
            level = len(h_match.group(1))
            title = h_match.group(2).strip()
            headings[level] = title
            for lvl in range(level + 1, 7):
                headings.pop(lvl, None)

            path_parts = []
            for lvl in range(1, 7):
                if lvl in headings:
                    path_parts.append(f"{'#' * lvl} {headings[lvl]}")

            current_lines = [line]
            current_start = char_cursor
            current_heading = " > ".join(path_parts)
            char_cursor += line_len
            continue

        current_lines.append(line)
        char_cursor += line_len

    flush()
    return sections


# ── Section → chunks ─────────────────────────────────────────────────────────

def _chunk_section(section: _Section, opts: ChunkingOptions) -> List[Chunk]:
    text, body_start, heading_path = section.text, section.body_start, section.heading_path

    if len(text) <= opts.target_chars:
        return [Chunk(
            index=0, text=text, heading_path=heading_path,
            char_start=body_start, char_end=body_start + len(text), oversized=False,
        )]

    atoms = _tokenize_atoms(text)
    pieces = _split_atoms_to_pieces(atoms, opts)
    pieces = _size_pieces(pieces, opts)
    pieces = _merge_small(pieces, opts)
    pieces = _apply_overlap(pieces, opts)

    out: List[Chunk] = []
    for p in pieces:
        out.append(Chunk(
            index=0, text=p.text, heading_path=heading_path,
            char_start=body_start + p.offset,
            char_end=body_start + p.offset + len(p.text),
            oversized=len(p.text) > opts.max_chars,
        ))
    return out


# ── Atom tokenization ─────────────────────────────────────────────────────────

def _tokenize_atoms(text: str) -> List[_Atom]:
    atoms: List[_Atom] = []
    lines = text.split("\n")
    cursor = 0
    i = 0

    while i < len(lines):
        line = lines[i]

        # Fenced code block
        fence_match = re.match(r"^(`{3,}|~{3,})", line)
        if fence_match:
            marker = fence_match.group(1)
            start = cursor
            body_lines = [line]
            cursor += len(line) + 1
            j = i + 1
            while j < len(lines):
                body_lines.append(lines[j])
                cursor += len(lines[j]) + 1
                if lines[j].startswith(marker) and lines[j].strip() == marker:
                    j += 1
                    break
                j += 1
            atoms.append(_Atom(text="\n".join(body_lines), offset=start, indivisible=True, kind="code"))
            i = j
            continue

        # Table
        if line.startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            if j - i >= 2:
                start = cursor
                body_lines = lines[i:j]
                content = "\n".join(body_lines)
                cursor += len(content) + (1 if j < len(lines) else 0)
                atoms.append(_Atom(text=content, offset=start, indivisible=True, kind="table"))
                i = j
                continue

        # Blank line
        if line.strip() == "":
            atoms.append(_Atom(text="", offset=cursor, indivisible=False, kind="blank"))
            cursor += len(line) + 1
            i += 1
            continue

        # Regular paragraph
        start = cursor
        body_lines = []
        while (
            i < len(lines)
            and lines[i].strip() != ""
            and not re.match(r"^(`{3,}|~{3,})", lines[i])
        ):
            body_lines.append(lines[i])
            cursor += len(lines[i]) + 1
            i += 1
        content = "\n".join(body_lines)
        atoms.append(_Atom(text=content, offset=start, indivisible=False, kind="paragraph"))

    return [a for a in atoms if a.kind != "blank" or len(a.text) > 0]


# ── Splittable atom → pieces ──────────────────────────────────────────────────

def _split_atoms_to_pieces(atoms: List[_Atom], opts: ChunkingOptions) -> List[_Piece]:
    pieces: List[_Piece] = []
    for atom in atoms:
        if atom.indivisible:
            pieces.append(_Piece(text=atom.text, offset=atom.offset))
            continue
        if atom.kind == "blank":
            continue
        if len(atom.text) <= opts.target_chars:
            pieces.append(_Piece(text=atom.text, offset=atom.offset))
            continue
        pieces.extend(_recursive_split(atom.text, atom.offset, opts.target_chars))
    return pieces


def _recursive_split(text: str, base_offset: int, target_chars: int) -> List[_Piece]:
    para_pieces = _split_keeping_sep(text, re.compile(r"(\n{2,})"))
    out: List[_Piece] = []
    cursor = base_offset

    for chunk in para_pieces:
        if not chunk:
            continue
        if len(chunk) <= target_chars:
            out.append(_Piece(text=chunk, offset=cursor))
            cursor += len(chunk)
            continue

        # Try finer separators
        found = False
        for splitter in [_split_lines, _split_sentences, _split_spaces]:
            subs = splitter(chunk)
            if len(subs) <= 1:
                continue
            if all(len(s) <= target_chars for s in subs):
                sub_cursor = cursor
                for s in subs:
                    if s:
                        out.append(_Piece(text=s, offset=sub_cursor))
                        sub_cursor += len(s)
                cursor += len(chunk)
                found = True
                break

            # Check if all subs fit after removing oversized ones
            any_too_big = any(len(s) > target_chars for s in subs)
            if not any_too_big:
                sub_cursor = cursor
                for s in subs:
                    if s:
                        out.append(_Piece(text=s, offset=sub_cursor))
                        sub_cursor += len(s)
                cursor += len(chunk)
                found = True
                break

        if not found:
            # Hard char slicing
            slice_cursor = cursor
            for si in range(0, len(chunk), target_chars):
                piece = chunk[si:si + target_chars]
                out.append(_Piece(text=piece, offset=slice_cursor))
                slice_cursor += len(piece)
            cursor += len(chunk)

    return out


def _split_keeping_sep(text: str, pattern: re.Pattern) -> List[str]:
    result = []
    last = 0
    for m in pattern.finditer(text):
        end = m.end()
        result.append(text[last:end])
        last = end
    if last < len(text):
        result.append(text[last:])
    return [s for s in result if s]


def _split_lines(text: str) -> List[str]:
    return _split_keeping_sep(text, re.compile(r"(\n+)"))


def _split_sentences(text: str) -> List[str]:
    return _split_keeping_sep(text, re.compile(r"([。！？!?；;]+\s*|(?:\.\s+))"))


def _split_spaces(text: str) -> List[str]:
    return _split_keeping_sep(text, re.compile(r"(\s+)"))


# ── Piece sizing ──────────────────────────────────────────────────────────────

def _size_pieces(pieces: List[_Piece], opts: ChunkingOptions) -> List[_Piece]:
    out: List[_Piece] = []
    buf = ""
    buf_offset: Optional[int] = None

    for p in pieces:
        if not p.text:
            continue
        if len(p.text) > opts.target_chars:
            if buf and buf_offset is not None:
                out.append(_Piece(text=buf, offset=buf_offset))
            out.append(_Piece(text=p.text, offset=p.offset))
            buf = ""
            buf_offset = None
            continue
        if buf and len(buf) + len(p.text) > opts.target_chars:
            out.append(_Piece(text=buf, offset=buf_offset))
            buf = p.text
            buf_offset = p.offset
            continue
        if not buf:
            buf_offset = p.offset
        buf += p.text

    if buf and buf_offset is not None:
        out.append(_Piece(text=buf, offset=buf_offset))
    return out


# ── Small-chunk merge ─────────────────────────────────────────────────────────

def _merge_small(pieces: List[_Piece], opts: ChunkingOptions) -> List[_Piece]:
    if len(pieces) < 2:
        return pieces
    out: List[_Piece] = []
    for p in pieces:
        if out and len(out[-1].text) < opts.min_chars and len(out[-1].text) + len(p.text) <= opts.max_chars:
            out[-1] = _Piece(text=out[-1].text + p.text, offset=out[-1].offset)
        else:
            out.append(p)
    return out


# ── Overlap injection ─────────────────────────────────────────────────────────

def _apply_overlap(pieces: List[_Piece], opts: ChunkingOptions) -> List[_Piece]:
    if opts.overlap_chars <= 0 or len(pieces) < 2:
        return pieces
    out = [pieces[0]]
    for i in range(1, len(pieces)):
        prev = pieces[i - 1]
        curr = pieces[i]
        tail_src = prev.text[-opts.overlap_chars:] if len(prev.text) > opts.overlap_chars else prev.text
        snapped = _snap_overlap_head(tail_src)
        out.append(_Piece(text=snapped + curr.text, offset=curr.offset - len(snapped)))
    return out


def _snap_overlap_head(tail: str) -> str:
    sent_match = re.search(r"[。！？!?.;；][\s]*", tail)
    if sent_match:
        after = sent_match.end()
        if 0 < after < len(tail):
            return tail[after:]
    ws_match = re.search(r"\s", tail)
    if ws_match and ws_match.start() < len(tail) - 1:
        return tail[ws_match.start() + 1:]
    return tail
