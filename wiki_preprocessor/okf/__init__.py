"""Open Knowledge Format (OKF) v0.1 — vendor-neutral markdown bundle layer.

The wiki IS already OKF-native (standard markdown links, no `[[]]` wikilinks).
This sub-package consumes / validates / visualizes the wiki in place:

  - document.py    OKFDocument parse/serialize (verbatim from upstream spec)
  - validator.py   Scan a wiki tree, report OKF conformance gaps
  - indexer.py     Generate OKF §6 index.md files (progressive disclosure)
  - viewer.py      Self-contained viz.html (cytoscape force-directed graph)

OKF spec: https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md
"""
from wiki_preprocessor.okf.document import OKFDocument, OKFDocumentError
from wiki_preprocessor.okf.validator import validate_bundle, ValidationReport
from wiki_preprocessor.okf.indexer import regenerate_indexes
from wiki_preprocessor.okf.viewer import generate_visualization

__all__ = [
    "OKFDocument",
    "OKFDocumentError",
    "validate_bundle",
    "ValidationReport",
    "regenerate_indexes",
    "generate_visualization",
]
