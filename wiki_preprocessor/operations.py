"""共享业务函数 —— web_ui 与 cli_service 都从此导入。

这8个函数原位于 web_ui.py，现抽出以便 CLI 端复用，剥离 gradio 依赖。
特别地，run_dedup_detection 返回 (str, list) 而非 (str, gr.update)；
web_ui 端在调用处自行包装 gr.update(choices=...)。
"""

import logging
import time
from pathlib import Path

import requests as http_requests

from wiki_preprocessor.config import load_config

logger = logging.getLogger("wiki_preprocessor.operations")

CONFIG_PATH = Path("config.yaml")


def _load_runtime_config() -> dict:
    """加载运行时配置。"""
    return load_config(CONFIG_PATH if CONFIG_PATH.exists() else None)


def run_lint(project_path, lint_type):
    """Run structural or semantic lint on compiled wiki pages."""
    config = _load_runtime_config()
    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    project_dir = Path(project_path).resolve()

    try:
        resp = http_requests.post(
            f"{api_base}/api/v1/projects/default/lint/{lint_type}",
            json={"projectPath": str(project_dir)},
            timeout=1800 if lint_type == "semantic" else 30,
        )
        data = resp.json()
        results = data.get("results", [])
        if not results:
            return f"检测完成：未发现问题。"

        lines = [f"检测完成：发现 {len(results)} 个问题\n"]
        for r in results:
            sev = "⚠️" if r.get("severity") == "warning" else "ℹ️"
            lines.append(f"  {sev} [{r.get('type', '?')}] {r.get('page', '?')}")
            lines.append(f"     {r.get('detail', '')}")
            if r.get("affectedPages"):
                lines.append(f"     影响页面: {', '.join(r['affectedPages'])}")
        return "\n".join(lines)
    except Exception as e:
        return f"检测失败: {e}"


def fix_orphan_pages(project_path):
    """Auto-fix orphan pages by adding links to wiki/index.md."""
    config = _load_runtime_config()
    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    project_dir = Path(project_path).resolve()

    try:
        # First run structural lint to get orphans
        resp = http_requests.post(
            f"{api_base}/api/v1/projects/default/lint/structural",
            json={"projectPath": str(project_dir)},
            timeout=30,
        )
        results = resp.json().get("results", [])
        orphans = [r for r in results if r.get("type") == "orphan"]
        if not orphans:
            return "没有孤立页面需要修复。"

        # Read current index.md
        index_path = project_dir / "wiki" / "index.md"
        if not index_path.exists():
            return "wiki/index.md 不存在。"

        content = index_path.read_text(encoding="utf-8")

        # Add orphan page links to index (OKF-native standard markdown links)
        added = []
        for o in orphans:
            page = o.get("page", "")
            slug = page.replace("\\", "/").replace(".md", "")
            parts = slug.split("/")
            type_dir = parts[-2] if len(parts) >= 2 else "entities"
            slug_only = parts[-1]
            url = f"/wiki/{type_dir}/{slug_only}.md"
            link = f"- [{slug_only}]({url})"
            if url not in content and f"]({url})" not in content:
                added.append(link)

        if not added:
            return f"找到 {len(orphans)} 个孤立页面，但所有链接已存在于 index.md 中。"

        # Append links
        content = content.rstrip() + "\n\n## Orphan Pages (auto-linked)\n" + "\n".join(added) + "\n"
        index_path.write_text(content, encoding="utf-8")

        return f"已修复 {len(added)} 个孤立页面：在 wiki/index.md 中添加了链接。\n" + "\n".join(f"  + {a}" for a in added)
    except Exception as e:
        return f"修复失败: {e}"


def run_dedup_detection(project_path):
    """Detect duplicate wiki entities.

    Returns:
        (text, choices): text 是人类可读的汇总，choices 是供 gradio Dropdown 用的 list[str]。
        web_ui.py 的包装器会转为 gr.update(choices=choices)。
    """
    config = _load_runtime_config()
    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    project_dir = Path(project_path).resolve()

    try:
        resp = http_requests.post(
            f"{api_base}/api/v1/projects/default/dedup/detect",
            json={"projectPath": str(project_dir)},
            timeout=300,
        )
        data = resp.json()
        groups = data.get("groups", [])
        if not groups:
            return "未检测到重复实体。", []

        lines = [f"检测到 {len(groups)} 组潜在重复：\n"]
        dedup_choices = []
        for i, g in enumerate(groups):
            slugs = g.get("slugs", [])
            reason = g.get("reason", "")
            confidence = g.get("confidence", "")
            lines.append(f"  组 {i+1}: {', '.join(slugs)}")
            lines.append(f"     原因: {reason} (置信度: {confidence})")
            dedup_choices.append(f"组{i+1}: {','.join(slugs)}")

        return "\n".join(lines), dedup_choices
    except Exception as e:
        return f"检测失败: {e}", []


def confirm_dedup_merge(project_path, group_selection, canonical_slug):
    """Merge a dedup group."""
    if not group_selection or not canonical_slug.strip():
        return "请选择重复组并输入规范 slug。"

    config = _load_runtime_config()
    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    project_dir = Path(project_path).resolve()

    # Parse group selection to get group data
    try:
        # Re-run detection to get group data
        resp = http_requests.post(
            f"{api_base}/api/v1/projects/default/dedup/detect",
            json={"projectPath": str(project_dir)},
            timeout=300,
        )
        groups = resp.json().get("groups", [])

        # Parse "组N: slug1,slug2" format
        group_idx = int(group_selection.split(":")[0].replace("组", "")) - 1
        if group_idx < 0 or group_idx >= len(groups):
            return "无效的组选择。"

        group = groups[group_idx]
        resp = http_requests.post(
            f"{api_base}/api/v1/projects/default/dedup/merge",
            json={
                "projectPath": str(project_dir),
                "group": group,
                "canonicalSlug": canonical_slug.strip(),
            },
            timeout=300,
        )
        data = resp.json()
        result = data.get("result", {})
        removed = len(result.get("removedPaths", []))
        return f"合并完成：{canonical_slug.strip()} 为规范页面，移除 {removed} 个重复页面。"
    except Exception as e:
        return f"合并失败: {e}"


def enrich_wikilinks_all(project_path, progress=None):
    """Enrich wikilinks for all wiki pages, one page at a time.

    Uses the per-page endpoint (/enrich/wikilinks) iteratively rather than the
    bulk /all endpoint, so a single slow page or LLM rate-limit won't time out
    the whole batch. Pages are processed serially (concurrency=1); on a 429
    (DashScope 1M-token/60s limit hit) we sleep 60s and retry once.
    """
    config = _load_runtime_config()
    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    project_dir = Path(project_path).resolve()
    wiki_dir = project_dir / "wiki"

    if not wiki_dir.exists():
        return f"丰富链接失败: {wiki_dir} 不存在"

    pages = [
        p for p in wiki_dir.rglob("*.md")
        if p.name not in ("index.md", "log.md")
    ]
    if not pages:
        return "未找到可丰富链接的页面。"

    if progress is not None:
        try:
            progress(0, desc=f"开始丰富 {len(pages)} 个页面...")
        except Exception:
            pass

    endpoint = f"{api_base}/api/v1/projects/default/enrich/wikilinks"
    processed = 0
    errors = []

    def _post(page_path):
        return http_requests.post(
            endpoint,
            json={"projectPath": str(project_dir), "filePath": str(page_path)},
            timeout=3600,
        )

    for i, page_path in enumerate(pages):
        rel = page_path.relative_to(project_dir)
        if progress is not None:
            try:
                progress(i / len(pages), desc=f"丰富 [{i+1}/{len(pages)}] {rel}")
            except Exception:
                pass
        try:
            resp = _post(page_path)
            if resp.status_code == 429:
                logger.info(f"[enrich] 429 rate-limited on {rel}, sleeping 60s")
                time.sleep(60)
                resp = _post(page_path)
            if resp.status_code != 200:
                errors.append(f"{rel}: HTTP {resp.status_code} {resp.text[:200]}")
            else:
                processed += 1
        except Exception as e:
            errors.append(f"{rel}: {e}")

    if progress is not None:
        try:
            progress(1.0, desc="完成")
        except Exception:
            pass

    msg = f"完成：{processed}/{len(pages)} 个页面已丰富 wiki 链接"
    if errors:
        shown = errors[:10]
        msg += f"，{len(errors)} 个错误：\n" + "\n".join(f"  - {e}" for e in shown)
        if len(errors) > len(shown):
            msg += f"\n  ...（共 {len(errors)} 个）"
    return msg


def build_graph(project_path):
    """Build and return knowledge graph summary."""
    config = _load_runtime_config()
    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    project_dir = Path(project_path).resolve()

    try:
        resp = http_requests.get(
            f"{api_base}/api/v1/projects/default/graph",
            params={"projectPath": str(project_dir)},
            timeout=30,
        )
        data = resp.json()
        nodes = data.get("nodes", [])
        edges = data.get("edges", [])
        communities = data.get("communities", [])

        lines = [f"图谱构建完成：{len(nodes)} 个节点，{len(edges)} 条边，{len(communities)} 个社区\n"]

        if communities:
            lines.append("### 社区分布")
            for c in communities[:10]:
                top = ", ".join(
                    n.get("label", n.get("id", "?")) if isinstance(n, dict) else str(n)
                    for n in c.get("topNodes", [])[:3]
                )
                lines.append(f"  社区 {c.get('id', '?')}: {c.get('nodeCount', 0)} 节点, 凝聚力 {c.get('cohesion', 0):.2f} — {top}")

        # Build nodes dataframe
        node_rows = []
        for n in nodes:
            node_rows.append([n.get("id", ""), n.get("label", ""), n.get("type", ""), n.get("linkCount", 0)])
        import pandas as pd
        df = pd.DataFrame(node_rows, columns=["ID", "名称", "类型", "连接数"])

        return "\n".join(lines), df
    except Exception as e:
        return f"图谱构建失败: {e}", None


def get_graph_insights(project_path):
    """Get knowledge graph insights."""
    config = _load_runtime_config()
    api_base = config.get("llm_wiki", {}).get("api_base", "http://localhost:19828")
    project_dir = Path(project_path).resolve()

    try:
        resp = http_requests.get(
            f"{api_base}/api/v1/projects/default/graph/insights",
            params={"projectPath": str(project_dir)},
            timeout=30,
        )
        data = resp.json()

        lines = []
        connections = data.get("surprisingConnections", [])
        gaps = data.get("knowledgeGaps", [])

        if connections:
            lines.append(f"### 惊喜关联 ({len(connections)})")
            for c in connections[:10]:
                src = c.get("source") or {}
                tgt = c.get("target") or {}
                src_label = src.get("label") or src.get("id") or "?"
                tgt_label = tgt.get("label") or tgt.get("id") or "?"
                reasons = c.get("reasons") or [c.get("reason", "")] or []
                reason_str = "、".join(r for r in reasons if r)
                lines.append(f"  - **{src_label}** ↔ **{tgt_label}**\n      _{reason_str}_")
            lines.append("")

        if gaps:
            lines.append(f"### 知识缺口 ({len(gaps)})")
            for i, g in enumerate(gaps[:10], 1):
                title = g.get("title", "") or g.get("description", "") or "?"
                desc = g.get("description", "")
                parts = [f"  {i}. **{title}**"]
                if desc and desc != title:
                    parts.append(f"      _原因_: {desc}")
                lines.append("\n".join(parts))

        if not connections and not gaps:
            return "未发现明显的惊喜关联或知识缺口。"

        return "\n".join(lines)
    except Exception as e:
        return f"获取洞见失败: {e}"
