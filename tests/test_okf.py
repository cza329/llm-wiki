"""Unit tests for the OKF v0.1 sub-package.

Covers edge cases the end-to-end run on my_wiki didn't directly exercise:
  - OKFDocument round-trip preserves CJK + special chars
  - Frontmatter YAML quoting fix (unquoted colons salvaged)
  - Validator: missing-type error, missing-recommended-key warnings, reserved files
  - Formatter: description synthesis, timestamp normalization, wikilink rewrite
  - Viewer: link extraction (absolute + relative), type palette
"""
from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from wiki_preprocessor.okf.document import OKFDocument, OKFDocumentError
from wiki_preprocessor.okf.validator import validate_bundle
from wiki_preprocessor.okf.formatter import (
    _salvage_parse,
    _slugify,
    project_to_okf,
    _resolve_wikilink_target,
)
from wiki_preprocessor.okf.indexer import regenerate_indexes
from wiki_preprocessor.okf.viewer import _extract_links, _TYPE_PALETTE


# ── document.py ─────────────────────────────────────────────────────────────

def test_doc_parse_no_frontmatter():
    doc = OKFDocument.parse("just body text\n")
    assert doc.frontmatter == {}
    assert doc.body == "just body text\n"


def test_doc_roundtrip_cjk_and_special():
    fm = {"type": "Concept", "title": "简推", "tags": ["a", "b"], "x": "with: colon"}
    body = "Body with [[wikilink]] and 中文。\n"
    doc = OKFDocument(frontmatter=fm, body=body)
    serialized = doc.serialize()
    # Re-parse must preserve everything
    parsed = OKFDocument.parse(serialized)
    assert parsed.frontmatter["type"] == "Concept"
    assert parsed.frontmatter["title"] == "简推"
    assert parsed.frontmatter["tags"] == ["a", "b"]
    # Unquoted colon in value MUST be auto-quoted by yaml.safe_dump
    assert "with: colon" not in serialized or "'with: colon'" in serialized
    assert parsed.frontmatter["x"] == "with: colon"
    assert "中文" in parsed.body
    assert "[[wikilink]]" in parsed.body


def test_doc_unterminated_frontmatter_raises():
    with pytest.raises(OKFDocumentError, match="Unterminated"):
        OKFDocument.parse("---\ntitle: broken\nbody still open")


def test_doc_invalid_yaml_raises():
    with pytest.raises(OKFDocumentError, match="Invalid YAML"):
        OKFDocument.parse("---\nkey: : :\n---\n")


def test_doc_validate_spec_mode_requires_only_type():
    OKFDocument(frontmatter={"type": "X"}).validate(strict=False)
    with pytest.raises(OKFDocumentError):
        OKFDocument(frontmatter={}).validate(strict=False)


def test_doc_validate_strict_mode_requires_all():
    with pytest.raises(OKFDocumentError, match="title"):
        OKFDocument(frontmatter={"type": "X"}).validate(strict=True)


# ── formatter._salvage_parse ────────────────────────────────────────────────

def test_salvage_unquoted_colon_title():
    """Reproduces the broken research-*.md YAML in my_wiki."""
    src = dedent("""\
        ---
        title: Deep Research: Elucidating the "Do Not Rank" protocol
        type: query
        tags: [research]
        date: 2026-06-15T19:55:08
        ---

        ## Body
        Text here.
        """)
    doc = _salvage_parse(src)
    assert doc is not None
    assert doc.frontmatter["title"].startswith("Deep Research:")
    assert doc.frontmatter["type"] == "query"
    assert "Body" in doc.body


def test_salvage_returns_none_on_truly_broken():
    # YAML can't be salvaged if structure itself is malformed
    src = "---\n: : :\n---\nbody"
    assert _salvage_parse(src) is None


def test_salvage_preserves_list_values():
    src = dedent("""\
        ---
        title: With colon: in title
        tags: [a, b, c]
        ---
        body
        """)
    doc = _salvage_parse(src)
    assert doc is not None
    assert doc.frontmatter["tags"] == ["a", "b", "c"]


# ── formatter._slugify ──────────────────────────────────────────────────────

def test_slugify_cjk_preserved():
    assert _slugify("简推") == "简推"
    assert _slugify("A 股市场") == "a-股市场"


def test_slugify_ascii_lowercased():
    assert _slugify("Agentic Workflow") == "agentic-workflow"
    assert _slugify("LSTM/TabNet") == "lstm-tabnet"


# ── formatter._resolve_wikilink_target ─────────────────────────────────────

def test_resolve_wikilink_exact_stem():
    idx = {"groq": "entities/groq"}
    assert _resolve_wikilink_target("groq", idx) == "entities/groq"


def test_resolve_wikilink_display_with_spaces():
    """Wiki display titles often have spaces while filenames use dashes."""
    idx = {"agentic-workflow": "concepts/agentic-workflow"}
    assert _resolve_wikilink_target("Agentic Workflow", idx) == "concepts/agentic-workflow"


def test_resolve_wikilink_unresolvable_returns_none():
    assert _resolve_wikilink_target("Nonexistent Concept", {"foo": "bar/foo"}) is None


# ── validator ───────────────────────────────────────────────────────────────

def test_validator_clean_bundle(tmp_path: Path):
    (tmp_path / "concept.md").write_text("---\ntype: Concept\ntitle: X\ndescription: Y\ntimestamp: 2026-01-01T00:00:00Z\ntags: [a]\n---\nbody", encoding="utf-8")
    report = validate_bundle(tmp_path)
    assert report.is_conformant
    assert len(report.errors) == 0
    assert len(report.warnings) == 0


def test_validator_missing_type(tmp_path: Path):
    (tmp_path / "notype.md").write_text("---\ntitle: Missing Type\n---\nbody", encoding="utf-8")
    report = validate_bundle(tmp_path)
    assert not report.is_conformant
    assert any(e.rule == "frontmatter/missing-type" for e in report.errors)


def test_validator_reserved_files_skipped(tmp_path: Path):
    (tmp_path / "index.md").write_text("# Listing only\n* [foo](foo.md)\n", encoding="utf-8")
    (tmp_path / "log.md").write_text("# Log\n## 2026-01-01\n* created\n", encoding="utf-8")
    (tmp_path / "concept.md").write_text("---\ntype: Concept\n---\n", encoding="utf-8")
    report = validate_bundle(tmp_path)
    # No error about missing type on index.md / log.md
    error_files = {e.path for e in report.errors}
    assert "index.md" not in error_files
    assert "log.md" not in error_files


def test_validator_nonexistent_bundle():
    report = validate_bundle(Path("/nonexistent/xyz"))
    assert not report.is_conformant
    assert "not a directory" in report.errors[0].detail.lower()


# ── formatter.project_to_okf ────────────────────────────────────────────────

def test_project_to_okf_minimal(tmp_path: Path):
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "concept.md").write_text(
        "---\ntype: concept\ntitle: My Concept\ncreated: 2026-06-12\n---\n\n# My Concept\n\nFirst paragraph of body.\n",
        encoding="utf-8",
    )

    out = tmp_path / "bundle"
    stats, _ = project_to_okf(wiki, out)

    assert stats.files_projected == 1
    projected = (out / "concept.md").read_text(encoding="utf-8")
    assert "type: Concept" in projected  # type normalized to OKF form
    assert "description:" in projected  # synthesized from first body paragraph
    # PyYAML may quote the timestamp string — both forms are valid OKF
    assert "2026-06-12T00:00:00Z" in projected  # ISO normalized


def test_project_to_okf_wikilink_rewrite(tmp_path: Path):
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "a.md").write_text("---\ntype: concept\ntitle: A\n---\nLink to [[b]].\n", encoding="utf-8")
    (wiki / "b.md").write_text("---\ntype: concept\ntitle: B\n---\nBody.\n", encoding="utf-8")

    out = tmp_path / "bundle"
    stats, _ = project_to_okf(wiki, out)

    assert stats.wikilinks_rewritten == 1
    body_a = (out / "a.md").read_text(encoding="utf-8")
    assert "[b](/b.md)" in body_a
    # Body section (after frontmatter close) must not contain raw wikilink
    body_section = body_a.split("---\n", 2)[2] if body_a.count("---\n") >= 2 else body_a
    assert "[[b]]" not in body_section


def test_project_to_okf_preserves_reserved_files_verbatim(tmp_path: Path):
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    index_md = "# Listing\n\n* [foo](foo.md)\n"
    (wiki / "index.md").write_text(index_md, encoding="utf-8")
    (wiki / "foo.md").write_text("---\ntype: concept\ntitle: Foo\n---\nbody\n", encoding="utf-8")

    out = tmp_path / "bundle"
    project_to_okf(wiki, out)
    assert (out / "index.md").read_text(encoding="utf-8") == index_md


def test_project_to_okf_type_fallback_for_missing_type(tmp_path: Path):
    wiki = tmp_path / "wiki"
    (wiki / "concepts").mkdir(parents=True)
    # overview-like file with no type at all
    (wiki / "concepts" / "overview.md").write_text(
        "---\ntitle: Overview\n---\nbody\n", encoding="utf-8",
    )

    out = tmp_path / "bundle"
    project_to_okf(wiki, out)
    projected = (out / "concepts" / "overview.md").read_text(encoding="utf-8")
    # Parent dir 'concepts' → strip 's' → 'Concept'
    assert "type: Concept" in projected


def test_project_to_okf_preserves_llm_description(tmp_path: Path):
    """When LLM emits a `description` in frontmatter, formatter must use it verbatim
    and NOT synthesize one from the body (descriptions_synthesized stays 0)."""
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    llm_desc = "LLM wrote this one-sentence summary."
    (wiki / "concept.md").write_text(
        "---\n"
        "type: concept\n"
        "title: My Concept\n"
        f'description: "{llm_desc}"\n'
        "timestamp: 2026-06-12\n"
        "---\n\n"
        "# My Concept\n\nFirst paragraph of body that should NOT be used as description.\n",
        encoding="utf-8",
    )

    out = tmp_path / "bundle"
    stats, _ = project_to_okf(wiki, out)

    assert stats.descriptions_synthesized == 0
    projected = (out / "concept.md").read_text(encoding="utf-8")
    assert llm_desc in projected
    assert "First paragraph of body" not in projected.split("---", 2)[1]


def test_project_to_okf_timestamp_from_created_fallback(tmp_path: Path):
    """Old wiki docs that only have `created` (no `timestamp`) must still project
    a valid OKF `timestamp` field via the fallback synthesizer."""
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "concept.md").write_text(
        "---\ntype: concept\ntitle: Legacy\ncreated: 2026-01-15\n---\nbody\n",
        encoding="utf-8",
    )

    out = tmp_path / "bundle"
    stats, _ = project_to_okf(wiki, out)

    assert stats.timestamps_synthesized == 1
    projected = (out / "concept.md").read_text(encoding="utf-8")
    assert "2026-01-15T00:00:00Z" in projected


def test_validator_warns_on_missing_description(tmp_path: Path):
    """Missing `description` is a SOFT warning (recommended), not an error.
    Per OKF SPEC §9, only `type` is hard-required."""
    (tmp_path / "concept.md").write_text(
        "---\ntype: Concept\ntitle: X\ntimestamp: 2026-01-01\ntags: [a]\n---\nbody",
        encoding="utf-8",
    )
    report = validate_bundle(tmp_path)
    assert report.is_conformant  # no errors
    desc_warnings = [w for w in report.warnings if w.rule == "frontmatter/missing-description"]
    assert len(desc_warnings) == 1
    assert "concept.md" == desc_warnings[0].path


# ── indexer ─────────────────────────────────────────────────────────────────

def test_indexer_generates_grouped_listing(tmp_path: Path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text("---\ntype: Concept\ntitle: A Concept\ndescription: First\n---\n", encoding="utf-8")
    (bundle / "b.md").write_text("---\ntype: Entity\ntitle: B Entity\ndescription: Second\n---\n", encoding="utf-8")

    written = regenerate_indexes(bundle)
    assert len(written) == 1
    index = (bundle / "index.md").read_text(encoding="utf-8")
    assert "# Concept" in index
    assert "# Entity" in index
    assert "[A Concept](a.md) - First" in index
    assert "[B Entity](b.md) - Second" in index


def test_indexer_skips_dirs_without_concepts(tmp_path: Path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "empty").mkdir()
    # No markdown anywhere
    written = regenerate_indexes(bundle)
    assert written == []


# ── viewer._extract_links ───────────────────────────────────────────────────

def test_extract_links_absolute_bundle_relative(tmp_path: Path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "src.md").write_text("---\ntype: X\n---\nSee [target](/target.md).\n", encoding="utf-8")
    (bundle / "target.md").write_text("---\ntype: X\n---\n", encoding="utf-8")
    body = (bundle / "src.md").read_text(encoding="utf-8")
    from wiki_preprocessor.okf.document import OKFDocument
    doc = OKFDocument.parse(body)
    links = _extract_links(doc.body, bundle / "src.md", bundle)
    assert "target" in links


def test_extract_links_relative(tmp_path: Path):
    bundle = tmp_path / "bundle"
    (bundle / "sub").mkdir(parents=True)
    (bundle / "sub" / "a.md").write_text("---\ntype: X\n---\nSee [b](./b.md).\n", encoding="utf-8")
    (bundle / "sub" / "b.md").write_text("---\ntype: X\n---\n", encoding="utf-8")
    body = (bundle / "sub" / "a.md").read_text(encoding="utf-8")
    from wiki_preprocessor.okf.document import OKFDocument
    doc = OKFDocument.parse(body)
    # viewer.py calls _extract_links with md_path.parent — mirror that here
    links = _extract_links(doc.body, (bundle / "sub" / "a.md").parent, bundle)
    assert "sub/b" in links


def test_extract_links_external_url_skipped():
    # External http(s) URLs must not be treated as edges
    body = "See [external](https://example.com/page.md).\n"
    from wiki_preprocessor.okf.document import OKFDocument
    doc = OKFDocument.parse(body)
    # doc_dir / bundle_root don't matter since we filter on ://
    links = _extract_links(doc.body, Path("."), Path("."))
    assert links == []


def test_type_palette_has_wiki_types():
    # LLM Wiki extensions must be in palette so viz colors them distinctly
    for t in ("Entity", "Concept", "Source"):
        assert t in _TYPE_PALETTE
