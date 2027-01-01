"""Run against a local Docker-enabled instance in CI."""
import json
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    page.goto("http://127.0.0.1:8000")
    page.fill("#search","Board paths")
    page.click("#list button")
    assert page.inner_text("#heading") == "Board paths"
    assert page.locator(".CodeMirror").count() == 2
    page.select_option("#suite", label="+ Custom problem")
    page.click("#persist")
    page.wait_for_selector("#heading:has-text('Saved')")
    page.click("#go")
    page.wait_for_selector("#report", timeout=60000)
    assert "Solution B leads" in page.inner_text("#summary")
    with page.expect_download() as download:
        page.click("#download")
    report = json.loads(download.value.path().read_text())
    assert report["scores"] == [1, 3]
    assert report["failures"] == [["Mixed", "Negative"], []]
    assert report["mode"] == "docker"
    page.reload()
    page.wait_for_selector("#suite option:has-text('Sum positive numbers')", state="attached")
    page.wait_for_selector("#recent option:nth-child(2)", state="attached")
    assert "Sum positive numbers" in page.inner_text("#recent")
    browser.close()
