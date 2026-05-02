import time
from bs4 import BeautifulSoup

from config import RESEARCH_PAGE_URLS, DELAY_BETWEEN_REQUESTS
from utils import fetch_page, extract_clean_text, get_page_title, find_links_on_page, save_json, is_cse_url


MODULE_NAME = "research"


def scrape_research_page(url):
    html = fetch_page(url)

    if html is None:
        return None

    title = get_page_title(html)
    text = extract_clean_text(html, url)

    if text is None or len(text) < 50:
        return None

    soup = BeautifulSoup(html, "html.parser")

    related_links = []
    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"]
        if "research" in href and is_cse_url("https://engineering.buffalo.edu" + href):
            link_text = a_tag.get_text(strip=True)
            if link_text != "" and len(link_text) > 3:
                related_links.append({
                    "text": link_text,
                    "url": href if href.startswith("http") else "https://engineering.buffalo.edu" + href,
                })

    # Remove duplicate links
    seen_urls = set()
    unique_links = []
    for link in related_links:
        if link["url"] not in seen_urls:
            seen_urls.add(link["url"])
            unique_links.append(link)

    page_data = {
        "url": url,
        "title": title,
        "text": text,
        "related_links": unique_links,
        "source_type": "research_page",
        "char_count": len(text),
    }

    return page_data


def run():
    print("MODULE: Research Areas & Labs")

    scraped = []
    visited = set()

    print(f"URLs to scrape: {len(RESEARCH_PAGE_URLS)}")

    for i, url in enumerate(RESEARCH_PAGE_URLS):
        if url in visited:
            continue
        visited.add(url)

        print(f"  [{i+1:2d}/{len(RESEARCH_PAGE_URLS)}] {url.split('/')[-1][:50]}")

        page_data = scrape_research_page(url)

        if page_data is not None:
            scraped.append(page_data)
            print(f"         ✓ {page_data['char_count']} chars")
        else:
            print(f"         ✗ No content")

        time.sleep(DELAY_BETWEEN_REQUESTS)

    new_urls = []
    for page in scraped:
        for link in page.get("related_links", []):
            link_url = link["url"]
            if link_url not in visited and "research" in link_url:
                new_urls.append(link_url)

    if len(new_urls) > 0:
        print(f"\n  Following {len(new_urls)} discovered research links...")

        for i, url in enumerate(new_urls):
            if url in visited:
                continue
            visited.add(url)

            print(f"    [{i+1}/{len(new_urls)}] {url.split('/')[-1][:50]}")

            page_data = scrape_research_page(url)

            if page_data is not None:
                scraped.append(page_data)

            time.sleep(DELAY_BETWEEN_REQUESTS)

    # Save
    save_json(
        {"total": len(scraped), "pages": scraped},
        MODULE_NAME,
        "research.json"
    )

    print(f"\nResults:")
    print(f"Research pages scraped: {len(scraped)}")

    return scraped
