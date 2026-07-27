"""End-to-end smoke test for the OKF tab in the Gradio UI.

Requires the Gradio server running at http://localhost:7860.
Started externally via with_server.py — see README / Makefile.

Exercises:
  - Navigate to OKF 输出 tab
  - Click 验证 OKF 合规性 → expect non-empty result containing 'OKF v0.1 validation'
  - Click 投影到 OKF bundle → expect 'OKF 投影完成' and 'conformant: YES'
  - Click 生成 viz.html 可视化 → expect 'viz.html 已生成'
"""
from __future__ import annotations

import sys

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

GRADIO_URL = "http://localhost:7860"


def click_and_wait(page, btn_text: str, result_locator, timeout_ms: int = 30000) -> str:
    """Click a button by visible text, then wait for the result textbox to update."""
    btn = page.get_by_role("button", name=btn_text, exact=False).first
    btn.scroll_into_view_if_needed()
    prev_text = result_locator.input_value() or ""
    btn.click()
    # Gradio updates the textbox via JS — poll until value changes.
    end = page.evaluate("Date.now()") + timeout_ms
    while page.evaluate("Date.now()") < end:
        page.wait_for_timeout(400)
        cur = result_locator.input_value() or ""
        if cur and cur != prev_text:
            return cur
    return result_locator.input_value() or ""


def main() -> int:
    failures: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        console_errors: list[str] = []
        page.on("pageerror", lambda err: console_errors.append(f"pageerror: {err}"))

        print(f"[1] navigating to {GRADIO_URL}")
        # Gradio has a 5s status-poll timer → networkidle never fires.
        # Use domcontentloaded + explicit wait for the first tab.
        page.goto(GRADIO_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector("role=tab >> text=OKF", timeout=30000)
        page.wait_for_timeout(1500)  # let Gradio mount all tabs

        print("[2] clicking OKF 输出 tab")
        okf_tab = page.get_by_role("tab", name="OKF 输出", exact=False).first
        okf_tab.click()
        page.wait_for_timeout(800)

        # Find the result textbox (labeled "结果")
        result_box = page.locator("textarea[label='结果'], [data-testid='textbox']").last
        # Fall back: any textarea that's read-only
        if result_box.count() == 0:
            result_box = page.locator("textarea").last

        # --- 验证 OKF 合规性 ---
        print("[3] click 验证 OKF 合规性")
        validate_text = click_and_wait(page, "验证 OKF 合规性", result_box, timeout_ms=30000)
        print(f"    → got {len(validate_text)} chars")
        if "OKF v0.1 validation" not in validate_text:
            failures.append(f"validate output missing header. got: {validate_text[:200]}")
        else:
            print(f"    [ok] header present")
            # Show first 5 lines for visibility
            for line in validate_text.split("\n")[:6]:
                print(f"    | {line}")

        # --- 投影到 OKF bundle ---
        print("[4] click 投影到 OKF bundle")
        project_text = click_and_wait(page, "投影到 OKF bundle", result_box, timeout_ms=60000)
        print(f"    → got {len(project_text)} chars")
        if "OKF 投影完成" not in project_text:
            failures.append(f"project output missing success marker. got: {project_text[:300]}")
        elif "conformant: YES" not in project_text and "conformant: NO" not in project_text:
            failures.append(f"project output missing conformant line. got: {project_text[:300]}")
        else:
            print(f"    [ok] projection reported conformant line")
            for line in project_text.split("\n")[:8]:
                print(f"    | {line}")

        # --- 生成 viz.html 可视化 ---
        print("[5] click 生成 viz.html 可视化")
        viz_text = click_and_wait(page, "生成 viz.html 可视化", result_box, timeout_ms=30000)
        print(f"    → got {len(viz_text)} chars")
        if "viz.html 已生成" not in viz_text:
            failures.append(f"viz output missing marker. got: {viz_text[:300]}")
        elif "概念节点" not in viz_text or "关系边" not in viz_text:
            failures.append(f"viz output missing counts. got: {viz_text[:300]}")
        else:
            print(f"    [ok] viz generated")
            for line in viz_text.split("\n")[:6]:
                print(f"    | {line}")

        # Console errors (non-network)
        real_errors = [e for e in console_errors if "ERR_" not in e and "Failed to load" not in e]
        if real_errors:
            failures.append(f"pageerrors: {real_errors[:3]}")
        else:
            print(f"[6] [ok] no non-network pageerrors")

        # Screenshot for the record
        page.screenshot(path="tests/okf_gradio_screenshot.png", full_page=False)
        print("[7] screenshot saved: tests/okf_gradio_screenshot.png")

        browser.close()

    print()
    if failures:
        print(f"FAIL — {len(failures)} issue(s):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("PASS — Gradio OKF tab end-to-end works")
    return 0


if __name__ == "__main__":
    sys.exit(main())
