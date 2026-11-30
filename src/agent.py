
import csv
import json
import re
from pathlib import Path

from .browser import (
    fetch_multiple_pages,
    search_public_webpages,
    validate_user_urls
)

from .extractor import (
    extract_internships,
    extract_internships_from_json
)

from .validator import prepare_internship_record
from .safety import MAX_PAGES_PER_RUN

from .logger import (
    log_run_started,
    log_run_completed,
    log_error
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_FILE = PROJECT_ROOT / "data" / "results.csv"
NOT_STATED = "Not stated on source"

CSV_FIELDS = [
    "title",
    "company",
    "category",
    "country",
    "location",
    "stipend",
    "duration",
    "eligibility",
    "deadline",
    "fee_status",
    "source_url",
    "verification_status",
    "evidence",
    "match_status",
    "match_notes"
]


def remove_duplicates(internships):
    unique_records = []
    seen = set()

    for internship in internships:
        key = (
            internship.get("title", "").strip().lower(),
            internship.get("company", "").strip().lower()
        )

        if key not in seen:
            seen.add(key)
            unique_records.append(internship)

    return unique_records


def save_results(internships):
    RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)

    with RESULTS_FILE.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=CSV_FIELDS,
            extrasaction="ignore"
        )

        writer.writeheader()

        for internship in internships:
            row = internship.copy()
            evidence = row.get("evidence", {})

            if isinstance(evidence, dict):
                row["evidence"] = json.dumps(
                    evidence,
                    ensure_ascii=False
                )

            writer.writerow(row)


def process_webpages(webpages):
    all_internships = []

    print("\n========== EXTRACTION DIAGNOSTICS ==========")
    print("Pages received:", len(webpages))

    for webpage in webpages:
        url = webpage.get("url", "")

        if not url:
            continue

        print("\nExtracting:", url)

        try:
            # Handle structured JSON feeds.
            if "json_data" in webpage:
                json_data = webpage.get("json_data")

                if json_data is None:
                    print("JSON data is empty.")
                    continue

                extracted = extract_internships_from_json(
                    json_data,
                    url
                )

            # Handle ordinary HTML pages.
            else:
                html = webpage.get("html", "")

                if not html:
                    continue

                extracted = extract_internships(html, url)

            print("Records extracted:", len(extracted))
            all_internships.extend(extracted)

        except Exception as error:
            print("Extraction error:", error)
            log_error(f"Extraction failed for {url}: {error}")

    print("\nTotal extracted:", len(all_internships))

    valid_internships = []

    for internship in all_internships:
        result = prepare_internship_record(internship)

        if result["valid"]:
            valid_internships.append(result["record"])
        else:
            print("Rejected record:", result["errors"])
            log_error(
                "Rejected internship record: "
                + "; ".join(result["errors"])
            )

    valid_internships = remove_duplicates(valid_internships)

    print("Valid unique records:", len(valid_internships))
    print("============================================\n")

    return valid_internships



def domain_matches(internship, domain):
    domain = domain.lower().strip()

    if not domain:
        return True

    title = str(internship.get("title", "")).lower()
    category = str(internship.get("category", "")).lower()
    eligibility = str(internship.get("eligibility", "")).lower()

    evidence = internship.get("evidence", {})
    evidence_text = str(evidence).lower()

    searchable = " ".join([
        title,
        category,
        eligibility,
        evidence_text
    ])

    domain_aliases = {
        "python development": ["python", "software", "backend"],
        "python": ["python"],
        "java development": ["java"],
        "software engineering": ["software", "swe", "engineering"],
        "software development": ["software", "development"],
        "data science": ["data science", "data", "ai/ml", "data_ml"],
        "artificial intelligence": ["artificial intelligence", "ai/ml", "machine learning"],
        "ai/ml": ["ai/ml", "artificial intelligence", "machine learning"],
        "machine learning": ["machine learning", "ai/ml"],
        "cybersecurity": ["cybersecurity", "cyber security", "security"],
        "electronics": ["electronics", "hardware", "silicon"],
        "hardware": ["hardware", "silicon"],
        "cloud computing": ["cloud", "backend", "infra"],
        "product management": ["product management", "product"],
        "product design": ["product design", "product designer"],
        "web development": ["web development", "frontend", "software"],
        "mobile development": ["mobile", "android", "ios"],
        "quality assurance": ["quality assurance", "qa", "testing"],
        "mechanical engineering": ["mechanical"],
        "civil engineering": ["civil"],
        "electrical engineering": ["electrical"],
        "finance": ["finance", "accounting"],
        "marketing": ["marketing"],
        "human resources": ["human resources", "hr"],
        "law": ["legal", "law"],
        "healthcare": ["healthcare", "medical"],
        "research": ["research"]
    }

    aliases = domain_aliases.get(domain, [domain])

    return any(alias in searchable for alias in aliases)


def run_domain_search(domain, max_results=30):
    log_run_started()

    try:
        if not isinstance(domain, str) or not domain.strip():
            save_results([])
            log_error("A valid internship domain was not provided.")
            log_run_completed()
            return []

        domain = domain.strip()

        try:
            max_results = int(max_results)
        except (TypeError, ValueError):
            max_results = 30

        max_results = max(1, min(max_results, 100))

        # Use the JSON feed directly because it is a verified,
        # publicly accessible source.
        json_url = (
            "https://raw.githubusercontent.com/"
            "Sarthzk/internship-tracker/main/data/listings.json"
        )

        print("\n========== SEARCH DIAGNOSTICS ==========")
        print("Search domain:", domain)
        print("Fetching verified JSON internship source...")

        webpages = fetch_multiple_pages([json_url])

        print("Fetched pages:", len(webpages))

        extracted_internships = process_webpages(webpages)

        matching_internships = [
            internship
            for internship in extracted_internships
            if domain_matches(internship, domain)
        ]

        matching_internships = matching_internships[:max_results]

        for internship in matching_internships:
            internship["match_status"] = "Needs review"
            internship["match_notes"] = (
                "At least one domain keyword matched. "
                "Manually verify the internship details."
            )

        print("Domain-matching records:", len(matching_internships))
        print("========================================\n")

        save_results(matching_internships)
        log_run_completed()

        return matching_internships

    except Exception as error:
        log_error(f"Domain-based research failed: {error}")
        print("Search error:", error)
        save_results([])
        log_run_completed()
        return []



def check_preference_match(internship, preferences):
    reasons = []

    duration = preferences.get("duration", "Any duration")
    actual_duration = internship.get("duration", "")

    if (
        duration != "Any duration"
        and actual_duration
        and actual_duration.lower() not in [
            "not specified",
            "not stated on source",
            "unknown"
        ]
        and duration.lower() not in actual_duration.lower()
    ):
        reasons.append("Duration does not match")

    work_mode = preferences.get("work_mode", "Any mode")
    location = internship.get("location", "").lower()

    if work_mode == "Remote / Online":
        if any(word in location for word in [
            "onsite", "on-site", "office", "hybrid"
        ]):
            reasons.append("Work mode does not match")

    stipend_preference = preferences.get("stipend", "Any stipend")
    actual_stipend = internship.get("stipend", "").lower()

    if stipend_preference == "Paid internship":
        if any(word in actual_stipend for word in [
            "unpaid", "no stipend", "without stipend"
        ]):
            reasons.append("Internship is explicitly unpaid")

    if stipend_preference == "Unpaid internship":
        if (
            actual_stipend
            and actual_stipend not in [
                "not specified",
                "not stated on source",
                "unknown"
            ]
            and any(char.isdigit() for char in actual_stipend)
        ):
            reasons.append("Stipend is specified")

    return reasons


def apply_preferences(internships, preferences):
    matching_records = []

    for internship in internships:
        reasons = check_preference_match(internship, preferences)

        if reasons:
            continue

        record = internship.copy()
        record["match_status"] = "Needs review"
        record["match_notes"] = (
            "No clear mismatch found. "
            "Manually verify the internship details."
        )

        if preferences.get("no_fee_required"):
            if record.get("fee_status") != "no fee mentioned":
                record["match_notes"] += (
                    " No-fee status has not been confirmed."
                )

        if preferences.get("certificate") == "Certificate required":
            record["match_notes"] += (
                " Certificate availability needs confirmation."
            )

        matching_records.append(record)

    return matching_records


def run_agent(urls):
    log_run_started()

    try:
        if isinstance(urls, (list, tuple)):
            url_text = "\n".join(str(url) for url in urls)
        elif isinstance(urls, str):
            url_text = urls
        else:
            url_text = ""

        safe_urls = validate_user_urls(url_text)

        if not safe_urls:
            save_results([])
            log_error("No valid public URLs were supplied.")
            log_run_completed()
            return []

        webpages = fetch_multiple_pages(safe_urls)
        internships = process_webpages(webpages)

        save_results(internships)
        log_run_completed()

        return internships

    except Exception as error:
        log_error(f"User URL research failed: {error}")
        save_results([])
        log_run_completed()
        return []


def run_preference_search(preferences):
    log_run_started()

    try:
        discovered_urls = search_public_webpages(
            preferences,
            max_results=MAX_PAGES_PER_RUN
        )

        print("\nPreference search discovered:", len(discovered_urls))

        safe_urls = validate_user_urls("\n".join(discovered_urls))

        webpages = fetch_multiple_pages(safe_urls)
        extracted_internships = process_webpages(webpages)

        matching_internships = apply_preferences(
            extracted_internships,
            preferences
        )

        save_results(matching_internships)
        log_run_completed()

        return matching_internships

    except Exception as error:
        log_error(f"Automatic research failed: {error}")
        save_results([])
        log_run_completed()
        return []
