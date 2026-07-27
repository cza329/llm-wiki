"""
Context budget allocator.

Faithful Python translation of llm_wiki/src/lib/context-budget.ts.

Budget shape (identical to original):
  ┌─────────────────────────────────────────────────────┐
  │              maxCtx (100%)                          │
  ├──────┬───────────────┬──────────────────┬───────────┤
  │ idx  │   pages       │  history + sys   │  resp     │
  │  5%  │    50%        │    ~30%          │   15%     │
  └──────┴───────────────┴──────────────────┴───────────┘
"""
from __future__ import annotations

import math
from dataclasses import dataclass


DEFAULT_MAX_CTX = 204_800  # 200K chars
RESPONSE_RESERVE_FRAC = 0.15
INDEX_BUDGET_FRAC = 0.05
PAGE_BUDGET_FRAC = 0.50
PER_PAGE_FRAC = 0.30
PER_PAGE_FLOOR = 5_000


@dataclass
class ContextBudget:
    max_ctx: int
    response_reserve: int
    index_budget: int
    page_budget: int
    max_page_size: int


def compute_context_budget(max_context_size: int = 0) -> ContextBudget:
    """
    Compute context window budget allocation.

    Translation of context-budget.ts computeContextBudget().
    """
    max_ctx = max_context_size if max_context_size and math.isfinite(max_context_size) else DEFAULT_MAX_CTX
    max_ctx = int(max_ctx)

    response_reserve = int(max_ctx * RESPONSE_RESERVE_FRAC)
    index_budget = int(max_ctx * INDEX_BUDGET_FRAC)
    page_budget = int(max_ctx * PAGE_BUDGET_FRAC)
    max_page_size = min(page_budget, max(PER_PAGE_FLOOR, int(page_budget * PER_PAGE_FRAC)))

    return ContextBudget(
        max_ctx=max_ctx,
        response_reserve=response_reserve,
        index_budget=index_budget,
        page_budget=page_budget,
        max_page_size=max_page_size,
    )


def truncate_pages_to_budget(
    pages: list[dict],
    budget: ContextBudget,
) -> list[dict]:
    """
    Truncate wiki page content to fit within the page budget.
    Each page is truncated to max_page_size chars, and total content
    must not exceed page_budget chars.
    """
    truncated = []
    total_chars = 0

    for page in pages:
        content = page.get("content", "")
        if len(content) > budget.max_page_size:
            content = content[:budget.max_page_size]

        if total_chars + len(content) > budget.page_budget:
            remaining = budget.page_budget - total_chars
            if remaining > 0:
                content = content[:remaining]
                truncated.append({**page, "content": content})
            break

        truncated.append({**page, "content": content})
        total_chars += len(content)

    return truncated
