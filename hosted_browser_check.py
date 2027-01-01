"""HTTPS hosted browser flow. CI uses a synthetic invitation and database."""
import os
import secrets
from playwright.sync_api import sync_playwright

URL = "https://127.0.0.1:8443"
USERNAME = "browser_"+secrets.token_hex(4)
PASSWORD = "browser-test-password-only"


def exercise(browser):
    page=browser.new_page(ignore_https_errors=True)
    page.goto(URL)
    page.wait_for_selector(".CodeMirror")
    page.click("#lab > summary")
    assert "def solve" in page.input_value("#left")
    page.fill("#testdata","invalid")
    page.click("#execute")
    assert "Invalid JSON" in page.inner_text("#output")
    page.click("#lab > summary")
    page.click("#go")
    page.wait_for_selector("#report")
    assert "Solution B" in page.inner_text("#summary")
    assert not page.locator("#review").is_visible()
    assert not page.locator("#progress-nav").is_visible()
    page.click("#account")
    page.click("#auth-toggle")
    page.fill("#auth-user",USERNAME)
    page.fill("#auth-password",PASSWORD)
    page.fill("#auth-invite",os.environ["CASEBENCH_INVITE"])
    page.click("#auth-submit")
    page.wait_for_selector("#account:has-text('Sign out')")
    page.wait_for_selector(".CodeMirror")
    page.click("#go")
    page.wait_for_selector("#report")
    assert page.locator("#review").is_visible()
    for i in range(2):
        for criterion in ["correctness","readability","efficiency","adherence","edge_cases","quality"]:
            page.select_option(f"#rating-{i}-{criterion}",value="4")
    page.select_option("#preferred",value="1")
    page.fill("#rationale","B handles the repeated maximum.")
    page.click("#save-review")
    page.wait_for_selector("#review-status:has-text('Review saved')")
    page.reload()
    page.wait_for_selector("#recent option:nth-child(2)",state="attached")
    page.select_option("#recent",index=1)
    page.wait_for_selector("#review-status:has-text('Saved review')")
    assert page.input_value("#rationale")=="B handles the repeated maximum."
    page.screenshot(path=os.getenv("HOSTED_SCREENSHOT","/tmp/casebench-hosted.png"))
    page.click("#account")
    page.wait_for_selector("#account:has-text('Sign in')")
    assert not page.locator("#progress-nav").is_visible()
    page.click("#account")
    page.fill("#auth-user",USERNAME)
    page.fill("#auth-password",PASSWORD)
    page.click("#auth-submit")
    page.wait_for_selector("#account:has-text('Sign out')")
    page.wait_for_selector("#recent option:nth-child(2)",state="attached")
    page.close()


if __name__=="__main__":
    with sync_playwright() as pw:
        kwargs={}
        if os.getenv("TEST_CHROMIUM"):
            kwargs={"executable_path":os.environ["TEST_CHROMIUM"],"args":["--no-sandbox","--disable-gpu"]}
        browser=pw.chromium.launch(**kwargs)
        exercise(browser)
        browser.close()
