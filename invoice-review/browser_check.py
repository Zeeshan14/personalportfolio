"""Optional browser smoke test. Run beside the two standalone HTML files."""
from pathlib import Path
import shutil

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent


def check(page, width):
    page.set_viewport_size({"width": width, "height": 900})
    page.goto((ROOT / "dashboard.html").as_uri())
    expect(page.locator("summary")).to_have_count(6)
    row = page.locator("details").filter(has_text="Partial delivery")
    row.locator("summary").click()
    expect(row.get_by_text("Quantity: 21", exact=True)).to_be_visible()
    expect(row.locator("strong")).to_have_text("QUANTITY")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=f"batch-{width}.png", full_page=True)

    page.goto((ROOT / "demo.html").as_uri())
    expect(page.locator("#heading")).to_have_text("Hold for review")
    page.locator("#qty").fill("20")
    expect(page.locator("#heading")).to_have_text("Ready for human approval")
    expect(page.locator("#total")).to_have_text("$25.00")
    for label, count in [("One extra unit", 1), ("Price change", 1),
                         ("Exact match", 0), ("Three exceptions", 3)]:
        page.get_by_role("button", name=label).click()
        expect(page.locator("#issues li")).to_have_count(count)
    expect(page.locator("#total")).to_have_text("$28.35")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=f"interactive-{width}.png", full_page=True)
    page.locator("#price").fill("1.255")
    expect(page.locator("#total")).to_have_text("—")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        browser = playwright.chromium.launch(executable_path=chrome)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for width in (390, 1280):
            check(page, width)
        assert not errors, errors
        browser.close()
