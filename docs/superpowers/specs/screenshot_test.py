from playwright.sync_api import sync_playwright
import os

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "screenshots")
os.makedirs(OUTPUT_DIR, exist_ok=True)

URL = "http://localhost:8765/casbin-enterprise-acl-design.html"

# All section IDs to screenshot
SECTIONS = [
    ("hero", None),  # hero area - scroll to top
    ("s1", "第一章 权限模型核心"),
    ("s1-1", "1.1 四维度权限控制"),
    ("s1-2", "1.2 四个维度详解"),
    ("s1-3", "1.3 密级定义"),
    ("s1-4", "1.4 概念定义"),
    ("s1-5", "1.5 核心规则"),
    ("s1-6", "1.6 关键不变量"),
    ("s1-7", "1.7 默认密级规则"),
    ("s1-8", "1.8 可见性过滤"),
    ("s1-9", "1.9 密级保护范围"),
    ("s2", "第二章 部门与共享域"),
    ("s2-1", "2.1 部门层级"),
    ("s2-2", "2.2 共享域"),
    ("s2-3", "2.3 部门隔离场景"),
    ("s3", "第三章 Casbin 配置"),
    ("s3-1", "3.1 模型定义"),
    ("s3-2", "3.2 策略定义"),
    ("s4", "第四章 数据模型"),
    ("s4-1", "4.1 数据库表结构"),
    ("s4-2", "4.2 文件元数据"),
    ("s4-3", "4.3 真相源约定"),
    ("s4-4", "4.4 向量嵌入索引"),
    ("s4-5", "4.5 密级变更数据流"),
    ("s4-6", "4.6 共享域变更数据流"),
    ("s4-7", "4.7 维基页面可见规则"),
    ("s5", "第五章 权限判定流程"),
    ("s5-1", "5.1 判定顺序"),
    ("s5-2", "5.2 判定表"),
    ("s6", "第六章 真实场景示例"),
    ("s6-1", "6.1 场景一 新员工入职"),
    ("s6-2", "6.2 场景二 跨部门共享"),
    ("s6-3", "6.3 场景三 机密财务报表"),
    ("s7", "第七章 上传链路"),
    ("s8", "第八章 对话链路"),
    ("s9", "第九章 搜索流程"),
    ("s9-1", "9.1 完整流程"),
    ("s9-2", "9.2 性能"),
    ("s10", "第十章 命令全集"),
    ("s10-1", "10.1 设计原则"),
    ("s10-2", "10.2 全员可用命令"),
    ("s10-3", "10.3 管理员专用命令"),
    ("s10-4", "10.4 全量操作命令"),
    ("s10-5", "10.5 文件名匹配规则"),
    ("s10-6", "10.6 提权安全设计"),
    ("s11", "第十一章 迁移与初始化"),
    ("s11-1", "11.1 启动时自动迁移"),
    ("s11-2", "11.2 现有文档迁移"),
    ("s11-3", "11.3 角色与层级扩展"),
    ("s11-4", "11.4 数据一致性校验"),
    ("s11-5", "11.5 回滚"),
    ("s12", "第十二章 用户生命周期"),
    ("s13", "第十三章 实现改动文件清单"),
    ("s13-1", "13.1 新增文件"),
    ("s13-2", "13.2 修改文件"),
    ("s13-3", "13.3 实现顺序"),
    ("s14", "第十四章 扩展性"),
    ("s14-1", "14.1 项目维度"),
    ("s14-2", "14.2 时间维度"),
    ("s15", "第十五章 风险点"),
    ("s16", "第十六章 参考资料"),
]

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(URL)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(1000)  # wait for fonts to load

        errors = []

        for idx, (section_id, label) in enumerate(SECTIONS):
            safe_label = label if label else "hero"
            safe_name = safe_label.replace(" ", "_").replace("/", "_")
            screenshot_path = os.path.join(OUTPUT_DIR, f"{idx:02d}_{safe_name}.png")

            if section_id is None:
                # Hero: scroll to top
                page.evaluate("window.scrollTo(0, 0)")
            else:
                # Scroll to section
                el = page.locator(f"#{section_id}")
                if el.count() == 0:
                    errors.append(f"Section #{section_id} not found in DOM")
                    continue
                el.scroll_into_view_if_needed()
                page.wait_for_timeout(300)

            # Screenshot the viewport
            page.screenshot(path=screenshot_path)
            print(f"[OK] {safe_label}")

        # Also take a full-page screenshot
        full_path = os.path.join(OUTPUT_DIR, "99_full_page.png")
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(500)
        page.screenshot(path=full_path, full_page=True)
        print(f"[OK] Full page screenshot")

        # Check for obvious layout issues: elements with 0 width/height that should be visible
        bad_elements = page.evaluate("""() => {
            const problems = [];
            // Check all cards have non-zero dimensions
            document.querySelectorAll('.card, .scenario, .rule-box, .dim-card, .flow-step, .risk-item').forEach(el => {
                const rect = el.getBoundingClientRect();
                if (rect.width === 0 || rect.height === 0) {
                    problems.push({
                        tag: el.className,
                        width: rect.width,
                        height: rect.height,
                        text: el.textContent.substring(0, 50)
                    });
                }
            });
            // Check tables have proper width
            document.querySelectorAll('table').forEach(el => {
                const rect = el.getBoundingClientRect();
                if (rect.width < 100) {
                    problems.push({
                        tag: 'table',
                        width: rect.width,
                        height: rect.height,
                        text: el.textContent.substring(0, 50)
                    });
                }
            });
            return problems;
        }""")

        if bad_elements:
            errors.append(f"Layout issues found: {bad_elements}")
        else:
            print("[OK] No zero-dimension or undersized elements found")

        # Check sidebar links all resolve
        sidebar_links = page.evaluate("""() => {
            const links = document.querySelectorAll('aside a');
            const broken = [];
            links.forEach(a => {
                const href = a.getAttribute('href');
                if (href && href.startsWith('#')) {
                    const target = document.querySelector(href);
                    if (!target) {
                        broken.push(href);
                    }
                }
            });
            return broken;
        }""")

        if sidebar_links:
            errors.append(f"Broken sidebar links: {sidebar_links}")
        else:
            print("[OK] All sidebar links resolve to existing elements")

        # Check no overlapping elements in the level bar
        level_overlap = page.evaluate("""() => {
            const items = document.querySelectorAll('.level-item');
            if (items.length !== 5) return `Expected 5 level items, found ${items.length}`;
            const rects = Array.from(items).map(el => el.getBoundingClientRect());
            for (let i = 0; i < rects.length - 1; i++) {
                const gap = rects[i+1].left - rects[i].right;
                if (gap > 2) return `Gap of ${gap}px between level items ${i} and ${i+1}`;
            }
            return null;
        }""")

        if level_overlap:
            errors.append(f"Level bar issue: {level_overlap}")
        else:
            print("[OK] Level bar items properly contiguous")

        browser.close()

    print("\n" + "=" * 60)
    if errors:
        print("ERRORS FOUND:")
        for e in errors:
            print(f"  - {e}")
    else:
        print("ALL CHECKS PASSED - All sections display correctly")
    print(f"Screenshots saved to: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()
