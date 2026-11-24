"""Optional real-browser smoke against an already running local lab.

Install .[browser-test] and `python -m playwright install chromium` first.
Does not start/replace any server. Generates a small persisted demo session.
"""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    parser.add_argument("--output", type=Path, default=Path("output/validation/browser"))
    args = parser.parse_args()
    if not args.url.startswith(("http://127.0.0.1:", "http://localhost:")):
        parser.error("browser smoke must target an explicitly local lab URL")
    from playwright.sync_api import sync_playwright
    args.output.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.on("pageerror", lambda error: errors.append(str(error)))
        response = page.goto(args.url, wait_until="networkidle")
        assert response.status == 200
        assert page.title() == "APEX / Optimization Lab"
        assert page.locator("nav button").all_text_contents() == ["Race Viewer", "Analysis", "Full Experiments"]
        page.get_by_role("button", name="Run 3 cars", exact=False).click()
        page.get_by_role("button", name="Pause replay", exact=True).wait_for(timeout=120000)
        assert page.locator("canvas").count() == 1
        box = page.locator("canvas").bounding_box()
        assert box and box["width"] > 1000 and box["height"] > 600
        page.wait_for_timeout(750)
        page.get_by_role("button", name="Pause replay", exact=True).click()
        page.get_by_role("slider", name="Replay position").fill("30")
        page.screenshot(path=str(args.output / "lab.png"), full_page=True)
        page.get_by_role("button", name="Full Experiments", exact=True).click()
        page.get_by_role("button", name="Custom matrix", exact=True).click()
        page.get_by_role("button", name="Preview matrix", exact=False).click()
        page.get_by_text("Plan validated · ready to execute", exact=True).wait_for(timeout=30000)
        page.get_by_role("button", name="Run experiment", exact=False).click()
        page.get_by_role("button", name="Inspect experiment results", exact=False).wait_for(timeout=60000)
        # Wait for actual job termination through the live API, not an arbitrary sleep.
        page.wait_for_function("""async () => {
          const r=await fetch('/api/jobs'); const d=await r.json();
          return d.jobs.filter(j=>j.kind==='experiment').some(j=>j.status==='completed');
        }""", timeout=120000)
        page.get_by_role("button", name="Inspect experiment results", exact=False).click()
        page.get_by_text("Result explorer", exact=True).wait_for(timeout=30000)
        assert page.locator("tbody tr").count() > 0
        page.screenshot(path=str(args.output / "results.png"), full_page=True)
        page.get_by_role("button", name="Race Viewer", exact=True).click()
        page.get_by_role("button", name="Session settings", exact=True).click()
        page.get_by_role("dialog").get_by_role("button", name="Models & maps", exact=True).click()
        page.get_by_role("textbox", name="Search circuits").fill("suzuka")
        assert "Suzuka" in page.locator(".circuit-list").inner_text()
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("nav button").nth(0).click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=str(args.output / "mobile.png"), full_page=True)
        browser.close()
    assert not errors, errors
    (args.output / "report.json").write_text(json.dumps({"url": args.url, "page_errors": errors,
        "checks": ["three-page navigation", "3-car optimization+physics", "large single-camera viewer", "play/pause/seek",
                   "matrix preview+execution", "persisted results", "map search", "mobile width"]}, indent=2))
    print("Browser smoke passed; screenshots and report:", args.output)


if __name__ == "__main__":
    main()
