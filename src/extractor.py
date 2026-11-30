
import json
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup


NOT_STATED = "Not stated on source"

UNKNOWN_VALUES = {
    "", "unknown", "not specified", "n/a",
    "na", "none", "null", "not available"
}


def clean_text(value):
    if value is None or isinstance(value, (dict, list)):
        return ""

    text = BeautifulSoup(
        str(value), "html.parser"
    ).get_text(" ", strip=True)

    return re.sub(r"\s+", " ", text).strip()


def normalize_value(value):
    cleaned = clean_text(value)

    if cleaned.lower() in UNKNOWN_VALUES:
        return NOT_STATED

    return cleaned


def is_individual_listing_url(source_url):
    try:
        path = urlparse(source_url).path.lower().strip("/")
    except Exception:
        return False

    if not path:
        return False

    last_part = path.split("/")[-1]

    generic_pages = {
        "internships", "jobs", "job", "careers", "career",
        "opportunities", "internship-opportunities",
        "latest-internships"
    }

    if last_part in generic_pages:
        return False

    category_patterns = [
        r"^internship-in-[a-z-]+$",
        r"^internships-in-[a-z-]+$",
        r"^jobs-in-[a-z-]+$",
        r"^internships-for-[a-z-]+$"
    ]

    if any(
        re.match(pattern, last_part)
        for pattern in category_patterns
    ):
        return False

    return True


def make_evidence(value, source, excerpt=None):
    if value == NOT_STATED or not value:
        return {
            "source": "Not available",
            "excerpt": ""
        }

    return {
        "source": source,
        "excerpt": clean_text(excerpt or value)[:500]
    }

def make_record(
    title,
    company,
    location,
    stipend,
    duration,
    eligibility,
    fee_status,
    source_url,
    evidence,
    deadline=NOT_STATED,
    category=NOT_STATED,
    country=NOT_STATED
):
    values = {
        "title": normalize_value(title),
        "company": normalize_value(company),
        "location": normalize_value(location),
        "stipend": normalize_value(stipend),
        "duration": normalize_value(duration),
        "eligibility": normalize_value(eligibility),
        "deadline": normalize_value(deadline),
        "category": normalize_value(category),
        "country": {
    "us": "United States",
    "eu": "Europe",
    "ca": "Canada",
    "uk": "United Kingdom",
    "in": "India",
    "remote": "Remote"
}.get(
    normalize_value(country).lower(),
    normalize_value(country)
)
    }

    return {
        **values,
        "fee_status": fee_status,
        "source_url": source_url,
        "evidence": evidence,
        "verification_status": "Needs review"
    }


# --------------------------------------------------
# JSON-LD EXTRACTION
# --------------------------------------------------

def find_job_postings(data):
    found = []

    if isinstance(data, list):
        for item in data:
            found.extend(find_job_postings(item))

    elif isinstance(data, dict):
        job_type = data.get("@type", [])

        if isinstance(job_type, str):
            job_type = [job_type]

        normalized_types = [
            str(item).split("/")[-1].split("#")[-1]
            for item in job_type
        ]

        if "JobPosting" in normalized_types:
            found.append(data)

        for key, value in data.items():
            if key != "@type":
                found.extend(find_job_postings(value))

    return found


def get_company(job):
    organization = job.get("hiringOrganization", {})

    if isinstance(organization, dict):
        return normalize_value(organization.get("name"))

    if isinstance(organization, str):
        return normalize_value(organization)

    return NOT_STATED


def get_location(job):
    if str(job.get("jobLocationType", "")).upper() == "TELECOMMUTE":
        return "Remote"

    locations = job.get("jobLocation", [])

    if isinstance(locations, dict):
        locations = [locations]

    if not isinstance(locations, list):
        return NOT_STATED

    found = []

    for item in locations:
        if not isinstance(item, dict):
            continue

        address = item.get("address", {})

        if isinstance(address, str):
            if clean_text(address):
                found.append(clean_text(address))
            continue

        if not isinstance(address, dict):
            continue

        parts = [
            address.get("addressLocality"),
            address.get("addressRegion"),
            address.get("addressCountry")
        ]

        value = ", ".join(
            clean_text(part)
            for part in parts
            if clean_text(part)
        )

        if value:
            found.append(value)

    return (
        "; ".join(dict.fromkeys(found))
        if found else NOT_STATED
    )


def get_salary(job):
    salary = job.get("baseSalary")

    if not salary:
        return NOT_STATED

    if isinstance(salary, (str, int, float)):
        return clean_text(salary)

    if not isinstance(salary, dict):
        return NOT_STATED

    currency = clean_text(salary.get("currency", ""))
    value = salary.get("value", "")

    if isinstance(value, dict):
        minimum = value.get("minValue")
        maximum = value.get("maxValue")
        amount = value.get("value")
        unit = clean_text(value.get("unitText", ""))

        if minimum is not None and maximum is not None:
            amount = f"{minimum} - {maximum}"

        if amount is not None:
            return clean_text(
                f"{currency} {amount} {unit}"
            )

    elif value:
        return clean_text(f"{currency} {value}")

    return NOT_STATED


def extract_fee_status(text):
    text = clean_text(text).lower()

    free_phrases = [
        "no application fee",
        "no registration fee",
        "application is free",
        "registration is free",
        "no fee required",
        "there is no fee"
    ]

    if any(phrase in text for phrase in free_phrases):
        return "No application fee (explicitly stated)"

    fee_patterns = [
        r"application fee",
        r"registration fee",
        r"processing fee",
        r"application charges"
    ]

    if any(
        re.search(pattern, text)
        for pattern in fee_patterns
    ):
        return "Fee mentioned - review required"

    return NOT_STATED


def extract_jsonld_internships(soup, source_url):
    records = []

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):
        content = script.string or script.get_text()

        if not content.strip():
            continue

        try:
            data = json.loads(content)
        except (json.JSONDecodeError, TypeError):
            continue

        for job in find_job_postings(data):
            title = normalize_value(job.get("title"))

            if title == NOT_STATED:
                continue

            company = get_company(job)
            location = get_location(job)
            stipend = get_salary(job)

            qualifications = clean_text(
                job.get("qualifications")
            )
            education = clean_text(
                job.get("educationRequirements")
            )
            experience = clean_text(
                job.get("experienceRequirements")
            )

            eligibility_parts = [
                part for part in [
                    qualifications,
                    education,
                    experience
                ] if part
            ]

            eligibility = " | ".join(eligibility_parts)
            duration = NOT_STATED
            deadline = clean_text(job.get("validThrough"))
            description = clean_text(job.get("description"))

            fee_status = extract_fee_status(description)

            evidence = {
                "title": make_evidence(
                    title, "JSON-LD JobPosting"
                ),
                "company": make_evidence(
                    company, "JSON-LD JobPosting"
                ),
                "location": make_evidence(
                    location, "JSON-LD JobPosting"
                ),
                "stipend": make_evidence(
                    stipend, "JSON-LD JobPosting"
                ),
                "duration": make_evidence(
                    duration, "Not available"
                ),
                "eligibility": make_evidence(
                    eligibility, "JSON-LD JobPosting"
                ),
                "deadline": make_evidence(
                    deadline, "JSON-LD JobPosting"
                ),
                "fee_status": make_evidence(
                    fee_status,
                    "Job description",
                    description
                )
            }

            records.append(make_record(
                title,
                company,
                location,
                stipend,
                duration,
                eligibility,
                fee_status,
                source_url,
                evidence,
                deadline
            ))

    return records


# --------------------------------------------------
# PUBLIC JSON INTERNSHIP TRACKER EXTRACTION
# --------------------------------------------------

def extract_tracker_json(data, source_url):
    """
    Extract internships from the public JSON tracker.

    Only records explicitly marked as open are included.
    """

    is_active_jobs_feed = False

    if isinstance(data, dict):
        is_active_jobs_feed = (
            "jobs" in data
            and isinstance(data.get("jobs"), list)
        )

        listings = data.get(
            "jobs",
            data.get(
                "listings",
                data.get("data", [])
            )
        )

    elif isinstance(data, list):
        listings = data

    else:
        return []

    

    if not isinstance(listings, list):
        return []

    records = []

    for item in listings:
        if not isinstance(item, dict):
            continue
        status = clean_text(
            item.get("status", "")
        ).lower()

        if status:
            if status != "open":
                continue
        elif not is_active_jobs_feed:
            continue
        title = normalize_value(item.get("title"))
        company = normalize_value(item.get("company"))
        category = normalize_value(item.get("category"))

        if title == NOT_STATED or company == NOT_STATED:
            continue

        # Use the actual application URL from the listing.
        application_url = (
            item.get("url")
            or item.get("application_url")
            or item.get("apply_url")
        )

        if not isinstance(application_url, str):
            continue

        application_url = application_url.strip()

        if not application_url.startswith("https://"):
            continue

        enrichment = item.get("enrichment", {})

        if not isinstance(enrichment, dict):
            enrichment = {}

        locations = item.get("locations", [])

        if isinstance(locations, list):
            location = ", ".join(
                clean_text(value)
                for value in locations
                if clean_text(value)
            )
        else:
            location = clean_text(locations)

        if item.get("is_remote") is True:
            location = "Remote"

        stipend = (
            item.get("stipend")
            or enrichment.get("stipend")
        )

        duration = (
            item.get("duration")
            or enrichment.get("duration")
        )

        if (
            not duration
            and enrichment.get("duration_months") is not None
        ):
            months = enrichment["duration_months"]
            duration = f"{months} months"

        eligibility_parts = [
            clean_text(enrichment.get("degree")),
            clean_text(enrichment.get("eligible_batches"))
        ]

        eligibility = " | ".join(
            value
            for value in eligibility_parts
            if value
        )

        deadline = (
            item.get("deadline")
            or item.get("application_deadline")
        )

        description = clean_text(
            item.get("description")
        )

        fee_status = extract_fee_status(description)

        evidence = {
            "title": make_evidence(
                title,
                "Public internship JSON feed"
            ),
            "company": make_evidence(
                company,
                "Public internship JSON feed"
            ),
            "location": make_evidence(
                location,
                "Public internship JSON feed"
            ),
            "stipend": make_evidence(
                stipend,
                "JSON enrichment"
            ),
            "duration": make_evidence(
                duration,
                "JSON enrichment"
            ),
            "eligibility": make_evidence(
                eligibility,
                "JSON enrichment"
            ),
            "deadline": make_evidence(
                deadline,
                "Public internship JSON feed"
            ),
            "fee_status": make_evidence(
                fee_status,
                "JSON description",
                description
            )
        }
        records.append(make_record(
            title=title,
            company=company,
            location=location,
            stipend=stipend,
            duration=duration,
            eligibility=eligibility,
            fee_status=fee_status,
            source_url=application_url,
            evidence=evidence,
            deadline=deadline,
            category=category,
             country=item.get("country", NOT_STATED)
        ))

    return records


# --------------------------------------------------
# HTML DETAIL PAGE EXTRACTION
# --------------------------------------------------

def get_labeled_value(text, labels):
    for label in labels:
        pattern = (
            rf"(?:^|\|\s*){re.escape(label)}\s*[:\-]\s*"
            rf"([^|]+)"
        )

        match = re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        if match:
            value = match.group(1).strip()

            if value:
                return value

    return ""


def find_text_by_selectors(soup, selectors):
    for selector in selectors:
        element = soup.select_one(selector)

        if element:
            value = clean_text(
                element.get_text(" ", strip=True)
            )

            if value:
                return value

    return ""


def extract_detail_page(soup, source_url):
    if not is_individual_listing_url(source_url):
        return []

    heading = soup.find("h1")

    if not heading:
        return []

    title = clean_text(
        heading.get_text(" ", strip=True)
    )

    if not re.search(
        r"\b(intern|internship|trainee)\b",
        title,
        flags=re.IGNORECASE
    ):
        return []

    page_text = soup.get_text(" | ", strip=True)

    company = find_text_by_selectors(
        soup,
        [
            "[itemprop='hiringOrganization']",
            ".company-name",
            ".company_name",
            ".company"
        ]
    )

    if not company:
        company = get_labeled_value(
            page_text,
            ["company", "organization", "employer"]
        )

    location = get_labeled_value(
        page_text,
        ["location", "work location", "work mode"]
    )

    stipend = get_labeled_value(
        page_text,
        ["stipend", "salary", "pay"]
    )

    duration = get_labeled_value(
        page_text,
        ["duration", "period"]
    )

    eligibility = get_labeled_value(
        page_text,
        ["eligibility", "qualification", "requirements"]
    )

    deadline = get_labeled_value(
        page_text,
        ["application deadline", "last date", "deadline"]
    )

    additional_details = [
        company,
        location,
        stipend,
        duration,
        eligibility,
        deadline
    ]

    if not any(
        value.strip()
        for value in additional_details
        if isinstance(value, str)
    ):
        return []

    fee_status = extract_fee_status(page_text)

    evidence = {
        "title": make_evidence(
            title, "Individual listing page heading"
        ),
        "company": make_evidence(
            company, "Individual listing page"
        ),
        "location": make_evidence(
            location, "Explicit field label"
        ),
        "stipend": make_evidence(
            stipend, "Explicit field label"
        ),
        "duration": make_evidence(
            duration, "Explicit field label"
        ),
        "eligibility": make_evidence(
            eligibility, "Explicit field label"
        ),
        "deadline": make_evidence(
            deadline, "Explicit field label"
        ),
        "fee_status": make_evidence(
            fee_status, "Individual listing page"
        )
    }

    return [make_record(
        title,
        company,
        location,
        stipend,
        duration,
        eligibility,
        fee_status,
        source_url,
        evidence,
        deadline
    )]


# --------------------------------------------------
# MAIN EXTRACTION FUNCTIONS
# --------------------------------------------------

def extract_internships(html, source_url):
    """Extract internships from an HTML page."""

    if not isinstance(html, str) or not html.strip():
        return []

    if not is_individual_listing_url(source_url):
        return []

    soup = BeautifulSoup(html, "html.parser")

    records = extract_jsonld_internships(
        soup,
        source_url
    )

    if records:
        return records

    return extract_detail_page(
        soup,
        source_url
    )


def extract_internships_from_json(data, source_url):
    """Extract internships from a structured JSON feed."""

    return extract_tracker_json(
        data,
        source_url
    )
