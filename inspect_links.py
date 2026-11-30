
from src.browser import fetch_webpage
from bs4 import BeautifulSoup

urls = [
    "https://internship.aicte-india.org/dashboards/indianarmy",
    "https://internshala.com/internships/work-from-home-internships/"
]

for url in urls:
    print("\n" + "=" * 70)
    print("WEBSITE:", url)

    html = fetch_webpage(url)

    if not html:
        print("PAGE COULD NOT BE FETCHED")
        continue

    soup = BeautifulSoup(html, "html.parser")

    count = 0

    for a in soup.find_all("a", href=True):
        text = a.get_text(" ", strip=True)
        href = a["href"]

        combined = (text + " " + href).lower()

        if any(word in combined for word in [
            "intern", "machine-learning", "artificial-intelligence",
            "data-science", "python", "apply"
        ]):
            print("TEXT:", text[:150])
            print("LINK:", href)
            print("-" * 40)

            count += 1

        if count >= 25:
            break

    print("TOTAL LINKS DISPLAYED:", count)

print("\nLINK INSPECTION COMPLETE")
