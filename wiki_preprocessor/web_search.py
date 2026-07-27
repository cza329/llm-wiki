"""
Web search providers: Tavily, SerpApi, SearXNG.

Faithful Python translation of llm_wiki/src/lib/web-search.ts.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urlencode, urlparse

import requests

logger = logging.getLogger("wiki_preprocessor.web_search")


@dataclass
class WebSearchResult:
    title: str
    url: str
    snippet: str
    source: str


@dataclass
class SearchApiConfig:
    provider: str = "none"  # tavily / serpapi / searxng / searchcans / none
    api_key: str = ""
    serpapi_engine: str = "google"
    searxng_url: str = ""
    searxng_categories: List[str] = field(default_factory=lambda: ["general"])
    searchcans_endpoint: str = "https://searchcans.youxikuang.cn/api/search"
    searchcans_engine: str = "bing"  # 中文站仅支持 bing
    searchcans_timeout_ms: int = 10000  # 接口最大等待时间（毫秒）


def _hostname_from_url(url: str) -> str:
    try:
        return urlparse(url).hostname.replace("www.", "")
    except Exception:
        return ""


def has_configured_search_provider(config: SearchApiConfig) -> bool:
    if config.provider == "none":
        return False
    if config.provider == "searxng":
        return bool(config.searxng_url.strip())
    return bool(config.api_key.strip())


def web_search(
    query: str,
    config: SearchApiConfig,
    max_results: int = 10,
) -> List[WebSearchResult]:
    """Search the web using the configured provider."""
    if config.provider == "none":
        raise ValueError("Web search not configured. Select a search provider in config.yaml.")

    if config.provider == "tavily":
        return _tavily_search(query, config.api_key, max_results)
    elif config.provider == "serpapi":
        return _serpapi_search(query, config.api_key, max_results, config.serpapi_engine)
    elif config.provider == "searxng":
        return _searxng_search(query, config.searxng_url, max_results, config.searxng_categories)
    elif config.provider == "searchcans":
        return _searchcans_search(
            query=query,
            api_key=config.api_key,
            endpoint=config.searchcans_endpoint,
            engine=config.searchcans_engine,
            timeout_ms=config.searchcans_timeout_ms,
            max_results=max_results,
        )
    else:
        raise ValueError(f"Unknown search provider: {config.provider}")


# ── Tavily ────────────────────────────────────────────────────────────────────

def _tavily_search(query: str, api_key: str, max_results: int) -> List[WebSearchResult]:
    resp = requests.post(
        "https://api.tavily.com/search",
        headers={"Content-Type": "application/json"},
        json={
            "api_key": api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": "advanced",
            "include_answer": False,
        },
        timeout=30,
    )
    if not resp.ok:
        raise ValueError(f"Tavily search failed ({resp.status_code}): {resp.text[:200]}")

    data = resp.json()
    results = []
    for r in data.get("results", []):
        url = r.get("url", "")
        results.append(WebSearchResult(
            title=r.get("title", "Untitled"),
            url=url,
            snippet=r.get("content", ""),
            source=_hostname_from_url(url),
        ))
    return results


# ── SerpApi ───────────────────────────────────────────────────────────────────

SERPAPI_ENGINE_OPTIONS = [
    ("google", "Google Web"),
    ("google_news", "Google News"),
    ("google_scholar", "Google Scholar"),
    ("google_patents", "Google Patents"),
    ("bing", "Bing"),
    ("duckduckgo", "DuckDuckGo"),
    ("google_images", "Google Images"),
    ("google_videos", "Google Videos"),
    ("youtube", "YouTube"),
]


def _serpapi_search(
    query: str,
    api_key: str,
    max_results: int,
    engine: str = "google",
) -> List[WebSearchResult]:
    params = urlencode({
        "engine": engine,
        "q": query,
        "api_key": api_key,
        "num": str(max_results),
    })
    resp = requests.get(
        f"https://serpapi.com/search?{params}",
        headers={"Accept": "application/json"},
        timeout=30,
    )
    if not resp.ok:
        raise ValueError(f"SerpApi search failed ({resp.status_code}): {resp.text[:200]}")

    data = resp.json()
    if isinstance(data.get("error"), str) and data["error"].strip():
        raise ValueError(f"SerpApi search failed: {data['error']}")

    raw_results = (
        data.get("organic_results")
        or data.get("news_results")
        or data.get("images_results")
        or data.get("video_results")
        or data.get("videos_results")
        or data.get("shopping_results")
        or []
    )

    results = []
    for item in raw_results[:max_results]:
        url = item.get("link") or item.get("url") or item.get("original") or item.get("thumbnail") or ""
        results.append(WebSearchResult(
            title=item.get("title", "Untitled"),
            url=url,
            snippet=item.get("snippet") or item.get("summary") or item.get("description") or "",
            source=_hostname_from_url(url) or item.get("source") or item.get("displayed_link") or "",
        ))
    return results


# ── SearXNG ───────────────────────────────────────────────────────────────────

SEARXNG_CATEGORY_OPTIONS = [
    ("general", "General"), ("news", "News"), ("science", "Science"),
    ("it", "IT"), ("images", "Images"), ("videos", "Videos"),
    ("files", "Files"), ("map", "Map"), ("music", "Music"),
    ("social media", "Social"),
]


def _searxng_search(
    query: str,
    instance_url: str,
    max_results: int,
    categories: List[str],
) -> List[WebSearchResult]:
    url = instance_url.strip()
    if not url.startswith("http"):
        url = f"https://{url}"
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    if not path.endswith("/search"):
        path = f"{path}/search"
    endpoint = f"{parsed.scheme}://{parsed.netloc}{path}"

    params = {
        "q": query,
        "format": "json",
        "categories": ",".join(categories if categories else ["general"]),
    }
    resp = requests.get(
        endpoint,
        params=params,
        headers={"Accept": "application/json"},
        timeout=30,
    )
    if not resp.ok:
        raise ValueError(f"SearXNG search failed ({resp.status_code}): {resp.text[:200]}")

    data = resp.json()
    results = []
    for item in data.get("results", [])[:max_results]:
        url_val = item.get("url", "")
        if not url_val:
            continue
        results.append(WebSearchResult(
            title=item.get("title", "Untitled"),
            url=url_val,
            snippet=item.get("content", ""),
            source=_hostname_from_url(url_val) or item.get("engine") or item.get("category") or "",
        ))
    return results


# ── SearchCans ────────────────────────────────────────────────────────────────
#
# 文档：doc/SearchCansAPI文档.md
# - POST {endpoint}  Content-Type: application/json
# - Authorization: Bearer <api_key>
# - Body: {"s": query, "t": "bing", "p": page, "d": timeout_ms}
# - 响应：{"code": 0, "msg": "成功", "data": [{"title", "url", "content"}]}
#   注意：API 文档自相矛盾（顶部说 code=200，示例说 code=0）。两种都接受。


SEARCHCANS_ENGINE_OPTIONS = [
    ("bing", "Bing (中文站默认)"),
]


def _searchcans_search(
    query: str,
    api_key: str,
    endpoint: str,
    engine: str,
    timeout_ms: int,
    max_results: int,
) -> List[WebSearchResult]:
    """Search via SearchCans SERP API (Bing-backed)."""
    if not api_key or not api_key.strip():
        raise ValueError("SearchCans api_key is empty.")

    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    payload = {
        "s": query,
        "t": engine or "bing",
        "d": int(timeout_ms) if timeout_ms else 10000,
        "p": 1,
    }

    # 客户端超时略大于 d（按官方推荐：timeout > d）
    client_timeout = max(15, int(payload["d"] / 1000) + 5)
    resp = requests.post(endpoint, headers=headers, json=payload, timeout=client_timeout)
    if not resp.ok:
        raise ValueError(f"SearchCans search failed ({resp.status_code}): {resp.text[:200]}")

    data = resp.json()
    code = data.get("code")
    # API 文档同时出现 code=0 和 code=200 两种描述，两者都视为成功
    if code not in (0, 200):
        raise ValueError(f"SearchCans search failed: code={code} msg={data.get('msg', '')}")

    raw = data.get("data") or []
    if isinstance(raw, str):
        # 某些情况下 data 是 JSON 字符串
        try:
            raw = json.loads(raw)
        except Exception:
            raw = []

    results: List[WebSearchResult] = []
    for item in raw[:max_results]:
        if not isinstance(item, dict):
            continue
        url_val = item.get("url", "") or ""
        if not url_val:
            continue
        results.append(WebSearchResult(
            title=item.get("title", "Untitled"),
            url=url_val,
            snippet=item.get("content", ""),
            source=_hostname_from_url(url_val),
        ))
    return results
