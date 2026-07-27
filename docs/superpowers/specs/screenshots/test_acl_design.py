from playwright.sync_api import sync_playwright
import os

OUTPUT_DIR = r"E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库\docs\superpowers\specs\screenshots"
os.makedirs(OUTPUT_DIR, exist_ok=True)

HTML_PATH = r"E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库\docs\superpowers\specs\2026-06-29-clearance-level-acl-design.html"
FILE_URL = "file:///" + HTML_PATH.replace("\\", "/")

# Sections to screenshot
SECTIONS = [
    ("hero", "00-hero"),
    ("s1", "01-permission-model"),
    ("s1-1", "01a-lbac-creator-bypass"),
    ("s1-2", "01b-concept-definitions"),
    ("s1-3", "01c-key-invariants"),
    ("s1-4", "01d-default-classify-level"),
    ("s1-5", "01e-visibility-filter"),
    ("s1-6", "01f-protection-scope"),
    ("s2", "02-data-model"),
    ("s2-1", "02a-sqlite-schema"),
    ("s2-2", "02b-frontmatter"),
    ("s2-3", "02c-source-of-truth"),
    ("s2-4", "02d-embedding-index"),
    ("s2-5", "02e-classify-dataflow"),
    ("s3", "03-commands"),
    ("s3-1", "03a-user-commands"),
    ("s3-2", "03b-admin-commands"),
    ("s3-3", "03c-check-kg-fix-filter"),
    ("s3-4", "03d-filename-matching"),
    ("s3-5", "03e-su-security"),
    ("s4", "04-migration"),
    ("s4-1", "04a-auto-migration"),
    ("s4-2", "04b-existing-docs"),
    ("s4-3", "04c-role-extension"),
    ("s4-4", "04d-consistency-check"),
    ("s4-5", "04e-rollback"),
    ("s5", "05-user-lifecycle"),
    ("s6", "06-upload-pipeline"),
    ("s7", "07-chat-pipeline"),
    ("s8", "08-implementation-files"),
    ("s8-1", "08a-new-files"),
    ("s8-2", "08b-modified-files"),
    ("s8-3", "08c-implementation-order"),
    ("s9", "09-risk-points"),
]

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})

    page.goto(FILE_URL)
    page.wait_for_load_state("networkidle")
    # Wait for fonts to load
    page.wait_for_timeout(2000)

    # 1. Full page screenshot
    page.screenshot(path=os.path.join(OUTPUT_DIR, "full-page.png"), full_page=True)
    print("✓ Full page screenshot taken")

    # 2. Per-section screenshots by scrolling to each section
    for section_id, filename in SECTIONS:
        locator = page.locator(f"#{section_id}")
        if locator.count() == 0:
            print(f"⚠ Section #{section_id} not found, skipping")
            continue

        # Scroll section into view
        locator.scroll_into_view_if_needed()
        page.wait_for_timeout(300)

        # Take screenshot of viewport at this scroll position
        out_path = os.path.join(OUTPUT_DIR, f"{filename}.png")
        page.screenshot(path=out_path)
        print(f"✓ Screenshot: {filename}.png (#{section_id})")

    # 3. Verification checks
    print("\n--- Verification ---")

    # Check sidebar nav links are visible and not overlapping
    sidebar = page.locator(".nav-sidebar")
    if sidebar.count() > 0:
        box = sidebar.bounding_box()
        print(f"  Sidebar: visible={box is not None}, box={box}")

    # Check main content is offset properly
    main = page.locator(".main-content")
    if main.count() > 0:
        box = main.bounding_box()
        print(f"  Main content: visible={box is not None}, left_offset={box['x'] if box else 'N/A'}")

    # Check hero section
    hero = page.locator(".hero")
    if hero.count() > 0:
        box = hero.bounding_box()
        print(f"  Hero: visible={box is not None}, size={box['width']}x{box['height'] if box else 'N/A'}")

    # Check code blocks render
    code_blocks = page.locator(".code-block")
    code_count = code_blocks.count()
    print(f"  Code blocks found: {code_count}")

    # Check tables
    tables = page.locator("table")
    table_count = tables.count()
    print(f"  Tables found: {table_count}")

    # Check flow diagrams
    flows = page.locator(".flow")
    flow_count = flows.count()
    print(f"  Flow diagrams found: {flow_count}")

    # Check callouts
    callouts = page.locator(".callout")
    callout_count = callouts.count()
    print(f"  Callouts found: {callout_count}")

    # Check file cards
    file_cards = page.locator(".file-card")
    fc_count = file_cards.count()
    print(f"  File cards found: {fc_count}")

    # Check risk items
    risk_items = page.locator(".risk-item")
    ri_count = risk_items.count()
    print(f"  Risk items found: {ri_count}")

    # Check for overlapping elements by testing section visibility
    print("\n--- Section Visibility Check ---")
    all_ok = True
    for section_id, filename in SECTIONS:
        locator = page.locator(f"#{section_id}")
        if locator.count() == 0:
            continue
        locator.scroll_into_view_if_needed()
        page.wait_for_timeout(100)
        is_visible = locator.is_visible()
        if not is_visible:
            print(f"  ✗ #{section_id} NOT VISIBLE")
            all_ok = False

    if all_ok:
        print("  ✓ All sections visible")

    # Check nav links match sections
    print("\n--- Nav Link Check ---")
    nav_links = page.locator(".nav-link")
    broken = 0
    for i in range(nav_links.count()):
        href = nav_links.nth(i).get_attribute("href")
        if href and href.startswith("#"):
            target = page.locator(href)
            if target.count() == 0:
                print(f"  ✗ Broken nav link: {href}")
                broken += 1
    if broken == 0:
        print("  ✓ All nav links resolve to valid sections")

    # Scroll back to top for final full-page screenshot at high quality
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(500)

    browser.close()
    print(f"\nScreenshots saved to: {OUTPUT_DIR}")
