
from src.browser import fetch_webpage
from bs4 import BeautifulSoup

# Test the actual AICTE internship listing pages
urls = [
    "https://internship.aicte-india.org/internships?q=AI",
    "https://internship.aicte-india.org/internships?sort=newest"
]

for url in urls:
    print("\n" + "=" * 70)
    print("WEBSITE:", url)
    print("=" * 70)

    try:
        html = fetch_webpage(url)

        if not html:
            print("ERROR: Page could not be fetched.")
            continue

        soup = BeautifulSoup(html, "html.parser")

        # Page title
        print("\nPAGE TITLE:")
        print(
            soup.title.get_text(strip=True)
            if soup.title else "No title found"
        )

        # Headings
        print("\nHEADINGS:")
        for heading in soup.find_all(["h1", "h2", "h3"])[:20]:
            text = heading.get_text(" ", strip=True)
            if text:
                print("-", text)

        # Internship-related links
        print("\nINTERNSHIP LINKS:")
        count = 0

        for a in soup.find_all("a", href=True):
            link_text = a.get_text(" ", strip=True)
            href = a["href"]

            combined = (link_text + " " + href).lower()

            if any(word in combined for word in [
                "intern", "apply", "artificial-intelligence",
                "machine-learning", "data-science", "python"
            ]):
                print("TITLE:", link_text[:200])
                print("LINK:", href)
                print("-" * 40)
                count += 1

            if count >= 30:
                break

        print("TOTAL INTERNSHIP LINKS:", count)

        # Visible page text
        print("\nVISIBLE PAGE TEXT (first 3000 characters):")
        print(soup.get_text(" ", strip=True)[:3000])

        # Structured data
        print("\nJSON-LD SCRIPTS:")
        scripts = soup.find_all(
            "script",
            type="application/ld+json"
        )
        print("COUNT:", len(scripts))

        for script in scripts[:3]:
            print(script.get_text(strip=True)[:1000])

    except Exception as e:
        print("\nERROR:", repr(e))

print("\n" + "=" * 70)
print("DIAGNOSTIC TEST COMPLETED")
print("=" * 70)
