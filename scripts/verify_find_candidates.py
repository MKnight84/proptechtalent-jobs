#!/usr/bin/env python3
"""Headless verification for find-candidates page (desktop + mobile)."""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ART = Path("/opt/cursor/artifacts")
ART.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8765/find-candidates/"
errors = []


def check(cond, msg):
    if not cond:
        errors.append(msg)
        print("FAIL:", msg)
    else:
        print("OK:", msg)


def run_viewport(page, name, size):
    page.set_viewport_size(size)
    console = []
    page_errors = []
    page.on("console", lambda m: console.append(f"{m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)))

    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".candidate-card")
    showing = page.locator("#showing").inner_text()
    hero = page.locator("#hero-candidate-count").inner_text()
    check(hero == "768", f"{name}: hero count 768 (got {hero})")
    check("768" in showing and showing.startswith("Showing"), f"{name}: live count shows 768 ({showing})")

    # Completeness: first cards should be named with resume+active/prefs preferentially
    first_names = page.locator(".candidate-card .cand-name").all_inner_texts()[:5]
    check(len(first_names) >= 5, f"{name}: rendered candidate cards")

    def open_filters():
        if size["width"] < 1024 and not page.locator("#filters.open").count():
            page.locator("#filters-open").click()
            page.wait_for_selector("#filters.open")

    def close_filters():
        if size["width"] < 1024 and page.locator("#filters.open").count():
            page.locator("#filters-apply").click()
            page.wait_for_timeout(150)

    def clear_all():
        open_filters()
        if page.locator("#clear-overlay").is_visible():
            page.locator("#clear-overlay").click()
        elif page.locator("#clear-chips").count() and page.locator("#clear-chips").is_visible():
            page.locator("#clear-chips").click()
        page.wait_for_timeout(150)

    open_filters()

    # Named only
    page.locator('input[data-quick="namedOnly"]').check()
    page.wait_for_timeout(200)
    showing_named = page.locator("#showing").inner_text()
    check("513" in showing_named, f"{name}: Named only → 513 ({showing_named})")

    # Resume on file (with named still on → intersection)
    page.locator('input[data-quick="resumeOnly"]').check()
    page.wait_for_timeout(200)
    # Clear named, keep resume only
    page.locator('input[data-quick="namedOnly"]').uncheck()
    page.wait_for_timeout(200)
    showing_resume = page.locator("#showing").inner_text()
    check("171" in showing_resume, f"{name}: Resume on file → 171 ({showing_resume})")

    # Clear and test job function
    clear_all()
    open_filters()

    # Job Function: Sales & Business Development
    page.locator('.filter-group[data-group="functions"] input[value="Sales & Business Development"]').check()
    page.wait_for_timeout(200)
    sales_count = int(page.locator("#showing").inner_text().split()[1])
    check(sales_count == 98, f"{name}: Job Function Sales → 98 (got {sales_count})")

    # Add Level Mid-senior
    page.locator('.filter-group[data-group="levels"] input[value="Mid-senior level"]').check()
    page.wait_for_timeout(200)
    mid_sales = int(page.locator("#showing").inner_text().split()[1])
    check(mid_sales > 0 and mid_sales <= 98, f"{name}: Level+Function intersection ({mid_sales})")

    clear_all()
    open_filters()

    # Search Status actively looking
    page.locator('.filter-group[data-group="status"] input[value="actively_looking"]').check()
    page.wait_for_timeout(200)
    active_n = int(page.locator("#showing").inner_text().split()[1])
    check(active_n == 194, f"{name}: Actively looking → 194 (got {active_n})")

    # Interests
    clear_all()
    open_filters()
    interests = page.locator('.filter-group[data-group="interests"]')
    if "collapsed" in (interests.get_attribute("class") or ""):
        interests.locator("[data-collapse=interests]").click()
    page.locator('.filter-group[data-group="interests"] input[value="Residential Technology"]').check()
    page.wait_for_timeout(200)
    ind_n = int(page.locator("#showing").inner_text().split()[1])
    check(ind_n == 129, f"{name}: Interest Residential Technology → 129 (got {ind_n})")

    # Location
    clear_all()
    open_filters()
    locs = page.locator('.filter-group[data-group="locations"]')
    if "collapsed" in (locs.get_attribute("class") or ""):
        locs.locator("[data-collapse=locations]").click()
    page.locator("#location-find").fill("New York")
    page.wait_for_timeout(200)
    page.locator('.filter-group[data-group="locations"] input[type="checkbox"][value="New York"]').check()
    page.wait_for_timeout(200)
    ny_n = int(page.locator("#showing").inner_text().split()[1])
    check(ny_n == 63, f"{name}: Location New York → 63 (got {ny_n})")

    # Keyword search
    clear_all()
    close_filters()
    page.locator("#q").fill("Paul Beckwith")
    page.wait_for_timeout(300)
    kw_n = int(page.locator("#showing").inner_text().split()[1])
    check(kw_n >= 1, f"{name}: keyword search finds Paul Beckwith ({kw_n})")

    # Clear search
    page.locator("#q").fill("")
    page.wait_for_timeout(250)
    check("768" in page.locator("#showing").inner_text(), f"{name}: cleared search back to 768")

    if name == "mobile":
        overflow = page.evaluate(
            "() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })"
        )
        check(
            overflow["sw"] <= overflow["iw"],
            f"{name}: zero horizontal overflow (scrollWidth={overflow['sw']} innerWidth={overflow['iw']})",
        )

    # Open drawer on a resume candidate so all CTAs are visible
    open_filters()
    page.locator('input[data-quick="resumeOnly"]').check()
    page.wait_for_timeout(200)
    close_filters()
    page.locator(".candidate-card").first.click()
    page.wait_for_selector("#candidate-drawer.open")
    page.wait_for_timeout(350)  # let slide transition finish

    bounds = page.evaluate(
        """() => {
          const el = document.getElementById('candidate-drawer');
          const r = el.getBoundingClientRect();
          return { right: r.right, left: r.left, top: r.top, width: r.width, height: r.height,
                   iw: window.innerWidth, ih: window.innerHeight };
        }"""
    )
    check(bounds["right"] <= bounds["iw"] + 1, f"{name}: drawer right <= viewport ({bounds})")
    if name == "desktop":
        check(bounds["width"] >= 480, f"{name}: drawer width >= 480 (got {bounds['width']})")
        check(bounds["top"] >= 50, f"{name}: drawer sits below header (top={bounds['top']})")
        check(
            page.locator("#view-linkedin").is_visible()
            and page.locator("#request-resume").is_visible()
            and page.locator("#copy-link").is_visible()
            and page.locator("#drawer-close").is_visible(),
            f"{name}: drawer CTAs + close visible",
        )
        page.screenshot(path=str(ART / "candidates-drawer-desktop.png"), full_page=False)
    if name == "mobile":
        check(
            page.locator("#copy-link-mobile").is_visible()
            and page.locator("#view-linkedin").is_visible()
            and page.locator("#request-resume").is_visible()
            and not page.locator("#copy-link").is_visible(),
            f"{name}: Copy link in top bar; bottom CTA is LinkedIn + resume only",
        )
        # Location on its own line below title/company
        loc_own_line = page.evaluate(
            """() => {
              const card = document.querySelector('.candidate-card');
              if (!card) return false;
              const role = card.querySelector('.cand-role');
              const loc = card.querySelector('.cand-loc');
              if (!role || !loc) return true;
              const rr = role.getBoundingClientRect();
              const lr = loc.getBoundingClientRect();
              return lr.top >= rr.bottom - 1;
            }"""
        )
        check(loc_own_line, f"{name}: location sits on its own line below title/company")
        page.screenshot(path=str(ART / "candidates-mobile-drawer.png"), full_page=False)

    check(page.locator("#candidate-drawer.open").count() == 1, f"{name}: drawer opens")
    check("candidate=" in page.url, f"{name}: URL syncs candidate id")
    linkedin = page.locator("#view-linkedin")
    check(linkedin.count() == 1, f"{name}: View LinkedIn present")
    href = linkedin.get_attribute("href") or ""
    check(href.startswith("https://www.linkedin.com/in/"), f"{name}: LinkedIn URL ok ({href})")

    page.locator("#request-resume").click()
    page.wait_for_selector("#resume-callout:not([hidden])")
    ref = page.locator("#resume-ref").inner_text().strip()
    check(ref.startswith("c_"), f"{name}: resume reference ID shown ({ref})")

    # Arrow navigation
    before = page.url
    page.keyboard.press("ArrowDown")
    page.wait_for_timeout(350)
    after = page.url
    check(before != after, f"{name}: ArrowDown navigates candidates")

    # Esc closes
    page.keyboard.press("Escape")
    page.wait_for_timeout(350)
    check(page.locator("#candidate-drawer.open").count() == 0, f"{name}: Esc closes drawer")
    check("candidate=" not in page.url, f"{name}: Esc clears candidate param")

    # Deep link
    page.goto(BASE + "?candidate=" + ref, wait_until="networkidle")
    page.wait_for_selector("#candidate-drawer.open")
    page.wait_for_timeout(350)
    check(page.locator("#candidate-drawer.open").count() == 1, f"{name}: deep link opens drawer")
    page.keyboard.press("Escape")
    page.wait_for_timeout(250)

    # Reset filters for clean screenshot of list
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".candidate-card")
    if name == "mobile":
        overflow2 = page.evaluate(
            "() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })"
        )
        check(
            overflow2["sw"] <= overflow2["iw"],
            f"{name}: list view zero horizontal overflow ({overflow2})",
        )
    if name == "desktop":
        page.screenshot(path=str(ART / "candidates-desktop.png"), full_page=False)
    if name == "mobile":
        page.screenshot(path=str(ART / "candidates-mobile.png"), full_page=False)

    hard_console = [c for c in console if "favicon" not in c.lower()]
    check(not hard_console, f"{name}: zero console errors ({hard_console})")
    check(not page_errors, f"{name}: zero page errors ({page_errors})")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        run_viewport(page, "desktop", {"width": 1280, "height": 800})
        run_viewport(page, "mobile", {"width": 390, "height": 844})
        browser.close()

    if errors:
        print(f"\n{len(errors)} FAILURES")
        sys.exit(1)
    print("\nALL CHECKS PASSED")
    print("Artifacts:", ART / "candidates-desktop.png", ART / "candidates-drawer-desktop.png", ART / "candidates-mobile.png")


if __name__ == "__main__":
    main()
