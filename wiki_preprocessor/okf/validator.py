"""OKF v0.1 bundle validator — scans a wiki tree for conformance gaps.

Reports per-file issues against the OKF spec (SPEC.md §9 Conformance):
  - REQUIRED: parseable YAML frontmatter on every non-reserved .md
  - REQUIRED: non-empty `type` field
  - REQUIRED: body must not contain `[[wikilink]]` syntax (SPEC.md §5)
  - SOFT (recommended but not enforced): title / description / tags / timestamp
  - Reserved filename misuse (index.md / log.md must follow §6 / §7)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from wiki_preprocessor.okf.document import OKFDocument, OKFDocumentError

RESERVED_FILENAMES = {"index.md", "log.md"}

# OKF §5: standard markdown links only. `[[wikilink]]` is non-conformant.
# Also catches the generator-bug nested form `[[slug|[[display]]]]`.
WIKILINK_RE = re.compile(r"\[\[[^\]]*\]\]")


@dataclass
class FileIssue:
    path: str
    severity: str  # "error" | "warning"
    rule: str
    detail: str


@dataclass
class ValidationReport:
    bundle_root: str
    total_files: int = 0
    errors: List[FileIssue] = field(default_factory=list)
    warnings: List[FileIssue] = field(default_factory=list)

    @property
    def is_conformant(self) -> bool:
        return len(self.errors) == 0

    def to_text(self) -> str:
        lines = [
            f"OKF v0.1 validation: {self.bundle_root}",
            f"  scanned: {self.total_files} files",
            f"  errors: {len(self.errors)}  warnings: {len(self.warnings)}",
            f"  conformant: {'YES' if self.is_conformant else 'NO'}",
            "",
        ]
        if self.errors:
            lines.append("=== Errors (spec violations) ===")
            for e in self.errors:
                lines.append(f"  [E] {e.path}  ({e.rule})  {e.detail}")
            lines.append("")
        if self.warnings:
            lines.append("=== Warnings (recommended keys missing) ===")
            for w in self.warnings:
                lines.append(f"  [W] {w.path}  ({w.rule})  {w.detail}")
        return "\n".join(lines)


def validate_bundle(bundle_root: Path) -> ValidationReport:
    """Walk bundle_root and produce a ValidationReport.

    OKF conformance per SPEC.md §9:
      1. Every non-reserved .md file has parseable YAML frontmatter
      2. Every frontmatter has non-empty `type`
      3. Reserved filenames follow §6 (index.md) / §7 (log.md) format
    """
    bundle_root = Path(bundle_root)
    report = ValidationReport(bundle_root=str(bundle_root))

    if not bundle_root.is_dir():
        report.errors.append(FileIssue(
            path=str(bundle_root), severity="error", rule="bundle/missing",
            detail="Bundle root is not a directory",
        ))
        return report

    for md_path in sorted(bundle_root.rglob("*.md")):
        rel = md_path.relative_to(bundle_root).as_posix()
        report.total_files += 1

        try:
            text = md_path.read_text(encoding="utf-8")
        except Exception as e:
            report.errors.append(FileIssue(
                path=rel, severity="error", rule="file/unreadable",
                detail=f"read failed: {e}",
            ))
            continue

        # Reserved filename checks
        if md_path.name in RESERVED_FILENAMES:
            # index.md / log.md: no frontmatter expected per §6 / §7
            if text.lstrip().startswith("---"):
                report.warnings.append(FileIssue(
                    path=rel, severity="warning", rule="reserved/frontmatter",
                    detail=f"{md_path.name} should not have frontmatter per OKF §6/§7",
                ))
            continue

        # Parse frontmatter
        try:
            doc = OKFDocument.parse(text)
        except OKFDocumentError as e:
            report.errors.append(FileIssue(
                path=rel, severity="error", rule="frontmatter/parse",
                detail=str(e),
            ))
            continue

        # Rule: type required
        if not doc.frontmatter.get("type"):
            report.errors.append(FileIssue(
                path=rel, severity="error", rule="frontmatter/missing-type",
                detail="`type` is the only hard-required OKF key (SPEC.md §4.1)",
            ))

        # Rule: body must not contain [[wikilink]] syntax (SPEC.md §5)
        wikilink_hits = WIKILINK_RE.findall(doc.body)
        if wikilink_hits:
            sample = wikilink_hits[0]
            report.errors.append(FileIssue(
                path=rel, severity="error", rule="body/no-wikilink",
                detail=(
                    f"OKF §5 violation: {len(wikilink_hits)} [[wikilink]] occurrence(s) "
                    f"in body (first: {sample!r}); use [text](/wiki/<type>/<slug>.md) instead"
                ),
            ))

        # Soft recommended keys
        for key in ("title", "description", "tags", "timestamp"):
            if not doc.frontmatter.get(key):
                report.warnings.append(FileIssue(
                    path=rel, severity="warning", rule=f"frontmatter/missing-{key}",
                    detail=f"`{key}` recommended but absent",
                ))

    return report
