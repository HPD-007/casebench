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
    assert page.locator(".CodeMirror").count() == 1
    page.select_option("#suite", label="+ Custom problem")
    page.click("#persist")
    page.wait_for_selector("#heading:has-text('Saved')")
    page.click("#add")
    page.locator(".CodeMirror").nth(2).evaluate("(el) => el.CodeMirror.setValue('def solve(nums): return 0')")
    page.select_option("#practice",value="1")
    page.click("#go")
    page.wait_for_selector("#report", timeout=60000)
    assert "Solution B leads" in page.inner_text("#summary")
    with page.expect_download() as download:
        page.click("#download")
    report = json.loads(download.value.path().read_text())
    assert report["scores"] == [1, 3, 2]
    assert report["failures"] == [["Mixed", "Negative"], [], ["Mixed"]]
    assert report["mode"] == "docker"
    for i in range(3):
        for criterion in ["correctness","readability","efficiency","adherence","edge_cases","quality"]:
            page.select_option(f"#rating-{i}-{criterion}", value="4")
    page.select_option("#preferred",value="1")
    page.fill("#rationale","B passes all positive-sum cases.")
    page.click("#save-review")
    page.wait_for_selector("#review-status:has-text('Review saved')")
    page.click("#progress-nav")
    page.wait_for_selector("#stats .metric")
    assert "Practice runs" in page.inner_text("#stats")
    assert "Sum positive numbers" in page.inner_text("#attempts")
    page.reload()
    page.wait_for_selector("#suite option:has-text('Sum positive numbers')", state="attached")
    page.wait_for_selector("#recent option:nth-child(2)", state="attached")
    assert "Sum positive numbers" in page.inner_text("#recent")
    page.select_option("#recent",index=1)
    page.wait_for_selector("#review-status:has-text('Saved review')")
    assert page.input_value("#rationale") == "B passes all positive-sum cases."
    browser.close()
