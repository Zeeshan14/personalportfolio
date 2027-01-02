from pathlib import Path
import shutil
from playwright.sync_api import expect, sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("google-chrome") or shutil.which("chromium"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    for width in (390, 1280):
        page.set_viewport_size({"width": width, "height": 900})
        page.goto(Path(__file__).resolve().with_name("dashboard.html").as_uri())
        total = page.locator("#total")
        expect(total).to_have_text("59")
        expect(page.locator("svg polyline")).to_have_count(3)
        expect(page.locator("#scores")).to_contain_text("3.87%")
        page.screenshot(path=f"forecast-{width}.png", full_page=True)
        page.locator("#late").click()
        expect(total).to_have_text("79")
        page.locator("#stock").press("End")
        expect(total).to_have_text("0")
        page.locator("#reset").click()
        expect(total).to_have_text("59")
        page.locator("summary").click()
        expect(page.locator("#history tr")).to_have_count(12)
        expect(page.locator("#history")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    browser.close()
