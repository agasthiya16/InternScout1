
import json
from urllib.parse import (
    urljoin,
    urlsplit,
    urlencode,
    parse_qs,
    unquote
)

from bs4 import BeautifulSoup

from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError
)

from .safety import is_safe_public_url, MAX_PAGES_PER_RUN
from .logger import log_page_visit, log_error


SEARCH_ENGINE = "https://html.duckduckgo.com/html/"

PUBLIC_INTERNSHIP_SOURCES = {
    "AICTE National Internship Portal":
        "https://internship.aicte-india.org/internships",

    "Internshala":
        "https://internshala.com/internships/",

    "India Tech Internships Tracker JSON":
        "https://raw.githubusercontent.com/Sarthzk/internship-tracker/main/data/listings.json"
}

JSON_INTERNSHIP_SOURCES = {
    "https://raw.githubusercontent.com/Sarthzk/internship-tracker/main/data/listings.json"
}

GENERIC_PAGE_NAMES = {
    "internships",
    "jobs",
    "careers",
    "career",
    "opportunities",
    "opportunity",
    "home",
    "search",
    "login",
    "signup",
    "register",
    "about",
    "contact"
}


def get_selected_source_urls(preferences=None):
    """Return configured public internship sources."""
    return list(PUBLIC_INTERNSHIP_SOURCES.values())


def validate_user_urls(url_text):
    """Validate URLs pasted by the user."""

    if not isinstance(url_text, str):
        return []

    valid_urls = []
    seen = set()

    for line in url_text.splitlines():
        url = line.strip()

        if not url or not is_safe_public_url(url):
            log_error("Rejected an invalid or unsafe URL.")
            continue

        parsed = urlsplit(url)

        if not parsed.hostname or "." not in parsed.hostname:
            log_error("Rejected a URL without a valid public domain.")
            continue

        if url not in seen:
            seen.add(url)
            valid_urls.append(url)

    return valid_urls


def fetch_webpage(url):
    """Open a public webpage and retrieve its HTML."""

    if not is_safe_public_url(url):
        log_error("Blocked an unsafe URL.")
        return None

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

            try:
                page = browser.new_page()
                page.set_default_timeout(15000)

                response = page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=25000
                )

                if response is None or response.status >= 400:
                    log_error("Webpage returned no usable response.")
                    return None

                if not is_safe_public_url(page.url):
                    log_error("Blocked an unsafe redirected webpage.")
                    return None

                page_text = page.locator("body").inner_text().lower()

                blocked_phrases = [
                    "verify you are human",
                    "complete the captcha",
                    "sign in to continue",
                    "log in to continue"
                ]

                if any(phrase in page_text for phrase in blocked_phrases):
                    log_error("Login or verification page encountered.")
                    return None

                html = page.content()
                log_page_visit(page.url)

                return html

            finally:
                browser.close()

    except PlaywrightTimeoutError:
        log_error("The webpage took too long to load.")
        return None

    except Exception as error:
        log_error(f"Browser error: {error}")
        return None


def fetch_json_source(url):
    """
    Fetch a public JSON internship feed.

    JSON is returned separately from HTML so that the extractor
    can process the original structured data without converting it.
    """

    if not is_safe_public_url(url):
        log_error("Blocked an unsafe JSON source URL.")
        return None

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)

            try:
                page = browser.new_page()
                response = page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=30000
                )

                if response is None or response.status >= 400:
                    log_error("JSON source returned no usable response.")
                    return None

                if not is_safe_public_url(page.url):
                    log_error("Blocked an unsafe JSON redirect.")
                    return None

                content_type = response.headers.get(
                    "content-type", ""
                ).lower()

                if "json" not in content_type and not url.lower().endswith(".json"):
                    log_error("The configured JSON source did not return JSON.")
                    return None

                raw_data = response.text()

                data = json.loads(raw_data)

                if not isinstance(data, (list, dict)):
                    log_error("JSON source has an unsupported data structure.")
                    return None

                log_page_visit(page.url)

                return data

            finally:
                browser.close()

    except PlaywrightTimeoutError:
        log_error("The JSON source took too long to load.")
        return None

    except json.JSONDecodeError:
        log_error("The JSON source contains invalid JSON.")
        return None

    except Exception as error:
        log_error(f"JSON source error: {error}")
        return None


def extract_search_result_urls(html):
    """Extract public website URLs from DuckDuckGo search results."""

    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    discovered = []
    seen = set()

    for anchor in soup.select("a.result__a"):
        href = anchor.get("href", "").strip()

        if not href:
            continue

        parsed = urlsplit(href)

        if parsed.hostname and "duckduckgo.com" in parsed.hostname:
            query_values = parse_qs(parsed.query)
            destination = query_values.get("uddg", [])

            if destination:
                href = unquote(destination[0])

        if not href.startswith(("http://", "https://")):
            continue

        if not is_safe_public_url(href):
            continue

        parsed = urlsplit(href)

        if not parsed.hostname:
            continue

        if parsed.hostname.endswith("duckduckgo.com"):
            continue

        blocked_hosts = [
            "google.com",
            "bing.com",
            "facebook.com",
            "instagram.com",
            "linkedin.com",
            "youtube.com"
        ]

        hostname = parsed.hostname.lower()

        if any(
            hostname == blocked or hostname.endswith("." + blocked)
            for blocked in blocked_hosts
        ):
            continue

        clean_url = href.split("#")[0]

        if clean_url not in seen:
            seen.add(clean_url)
            discovered.append(clean_url)

    return discovered


def search_public_webpages(preferences=None, max_results=10):
    """Search public web results and configured internship sources."""

    preferences = preferences or {}
    domain = preferences.get("domain", "")

    if not isinstance(domain, str):
        domain = ""

    domain = domain.strip()

    if domain:
        search_queries = [
            f"{domain} internship opportunities India",
            f"{domain} internships for students India",
            f"{domain} internship stipend India",
            f"{domain} work from home internship India"
        ]
    else:
        search_queries = [
            "student internship opportunities India",
            "paid internships for students India"
        ]

    try:
        max_results = int(max_results)
    except (TypeError, ValueError):
        max_results = 10

    max_results = max(1, min(max_results, 100))

    all_urls = []
    seen = set()

    for query in search_queries:
        if len(all_urls) >= max_results:
            break

        search_url = SEARCH_ENGINE + "?" + urlencode({"q": query})
        html = fetch_webpage(search_url)

        if not html:
            continue

        for url in extract_search_result_urls(html):
            if url not in seen:
                seen.add(url)
                all_urls.append(url)

            if len(all_urls) >= max_results:
                break

    for url in get_selected_source_urls(preferences):
        if url not in seen and len(all_urls) < max_results:
            seen.add(url)
            all_urls.append(url)

    return all_urls


def is_individual_listing_url(url, link_text=""):
    """Identify likely individual internship pages."""

    parsed = urlsplit(url)
    path = parsed.path.lower().strip("/")

    if not path:
        return False

    segments = [segment for segment in path.split("/") if segment]

    if not segments:
        return False

    last_segment = segments[-1]

    if last_segment in GENERIC_PAGE_NAMES:
        return False

    if last_segment.startswith((
        "internship-in-",
        "internships-in-",
        "jobs-in-",
        "internships-for-"
    )):
        return False

    searchable = (path + " " + link_text.lower()).replace("-", " ")

    detail_keywords = [
        "internship",
        "intern",
        "trainee",
        "job",
        "position"
    ]

    return any(keyword in searchable for keyword in detail_keywords)


def discover_internship_links(html, base_url, max_links=10):
    """Discover likely individual internship listing links."""

    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    discovered = []
    seen = set()

    base_hostname = urlsplit(base_url).hostname

    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href", "").strip()

        if not href:
            continue

        if href.startswith(("javascript:", "mailto:", "#")):
            continue

        full_url = urljoin(base_url, href)

        if not is_safe_public_url(full_url):
            continue

        parsed = urlsplit(full_url)

        if parsed.hostname != base_hostname:
            continue

        text = anchor.get_text(" ", strip=True).lower()

        if not is_individual_listing_url(full_url, text):
            continue

        clean_url = full_url.split("#")[0]

        if clean_url not in seen:
            seen.add(clean_url)
            discovered.append(clean_url)

        if len(discovered) >= max_links:
            break

    return discovered


def fetch_multiple_pages(urls):
    """
    Fetch HTML pages and configured JSON feeds.

    Returned HTML pages use the existing html field.
    JSON feeds use a separate json_data field.
    """

    results = []
    visited = set()

    if not isinstance(urls, (list, tuple)):
        return results

    for url in urls:
        if len(visited) >= MAX_PAGES_PER_RUN:
            break

        if not isinstance(url, str):
            continue

        if url in visited:
            continue

        if not is_safe_public_url(url):
            continue

        visited.add(url)

        # Handle known JSON feeds separately.
        if url in JSON_INTERNSHIP_SOURCES:
            json_data = fetch_json_source(url)

            if json_data is not None:
                results.append({
                    "url": url,
                    "json_data": json_data
                })

            continue

        html = fetch_webpage(url)

        if not html:
            continue

        if is_individual_listing_url(url):
            results.append({
                "url": url,
                "html": html
            })

        remaining = MAX_PAGES_PER_RUN - len(visited)

        if remaining <= 0:
            break

        individual_links = discover_internship_links(
            html,
            url,
            max_links=remaining
        )

        for link in individual_links:
            if len(visited) >= MAX_PAGES_PER_RUN:
                break

            if link in visited:
                continue

            visited.add(link)

            detail_html = fetch_webpage(link)

            if not detail_html:
                continue

            results.append({
                "url": link,
                "html": detail_html
            })

    return results
