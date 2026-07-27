"""OKF document parser/serializer — faithful translation of upstream document.py.

Reference: okf/SPEC.md §4 (Concept Documents) and upstream implementation at
okf/src/enrichment_agent/bundle/document.py.

The OKF v0.1 spec mandates only `type` as a required frontmatter key. The
upstream Python reference additionally requires title/description/timestamp
because the agent always produces them; for our use as a *consumer* of
already-authored wiki pages, we relax to spec-level: only `type` is enforced.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml

# Per upstream; relaxed mode for validation is provided separately.
REQUIRED_FRONTMATTER_KEYS_STRICT = ("type", "title", "description", "timestamp")
REQUIRED_FRONTMATTER_KEYS_SPEC = ("type",)

_FRONTMATTER_DELIM = "---"


class OKFDocumentError(ValueError):
    pass


@dataclass
class OKFDocument:
    frontmatter: dict[str, Any] = field(default_factory=dict)
    body: str = ""

    @classmethod
    def parse(cls, text: str) -> "OKFDocument":
        lines = text.splitlines()
        if not lines or lines[0].strip() != _FRONTMATTER_DELIM:
            return cls(frontmatter={}, body=text)

        end_idx = None
        for i in range(1, len(lines)):
            if lines[i].strip() == _FRONTMATTER_DELIM:
                end_idx = i
                break
        if end_idx is None:
            raise OKFDocumentError("Unterminated YAML frontmatter block")

        fm_text = "\n".join(lines[1:end_idx])
        try:
            fm = yaml.safe_load(fm_text) or {}
        except yaml.YAMLError as e:
            raise OKFDocumentError(f"Invalid YAML in frontmatter: {e}") from e
        if not isinstance(fm, dict):
            raise OKFDocumentError("Frontmatter must be a YAML mapping")

        body = "\n".join(lines[end_idx + 1:])
        if body.startswith("\n"):
            body = body[1:]
        return cls(frontmatter=fm, body=body)

    def serialize(self) -> str:
        # default_flow_style=False keeps lists as block sequences; PyYAML
        # auto-quotes strings with leading/trailing whitespace or colons,
        # which is exactly what we need for titles like
        # 'Deep Research: ...' that broke ingestion in the source wiki.
        fm_text = yaml.safe_dump(
            self.frontmatter,
            sort_keys=False,
            allow_unicode=True,
            default_flow_style=False,
        ).rstrip()
        body = self.body if self.body.endswith("\n") else self.body + "\n"
        return f"{_FRONTMATTER_DELIM}\n{fm_text}\n{_FRONTMATTER_DELIM}\n\n{body}"

    def validate(self, strict: bool = False) -> None:
        keys = REQUIRED_FRONTMATTER_KEYS_STRICT if strict else REQUIRED_FRONTMATTER_KEYS_SPEC
        missing = [k for k in keys if not self.frontmatter.get(k)]
        if missing:
            raise OKFDocumentError(
                f"Missing required frontmatter keys: {', '.join(missing)}"
            )
