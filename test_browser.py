
from playwright.sync_api import sync_playwright

print("Testing Playwright...")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto("https://example.com")

    print("SUCCESS! Browser is working.")
    print("Website title:", page.title())

    browser.close()
