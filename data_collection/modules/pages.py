import time

from config import GENERAL_PAGE_SEEDS, MAX_GENERAL_PAGES, DELAY_BETWEEN_REQUESTS
from utils import (
    fetch_page, extract_clean_text, get_page_title,
    find_links_on_page, normalize_url, is_cse_url,
    should_skip_url, save_json,
)


MODULE_NAME = "pages"


def run():
    print("MODULE: General Pages Crawler")

    urls_to_visit = set()
    for url in GENERAL_PAGE_SEEDS:
        urls_to_visit.add(normalize_url(url))

    visited = set()
    scraped_pages = []
    all_pdf_links = set()
    error_count = 0

    print(f"Seed URLs: {len(urls_to_visit)}")
    print(f"Max pages: {MAX_GENERAL_PAGES}")

    while len(urls_to_visit) > 0 and len(visited) < MAX_GENERAL_PAGES:

        url = urls_to_visit.pop()

        if url in visited:
            continue

        visited.add(url)

        if should_skip_url(url):
            continue

        if not is_cse_url(url):
            continue

        html = fetch_page(url)

        if html is None:
            error_count = error_count + 1
            continue

        new_links, new_pdfs = find_links_on_page(html, url)
        all_pdf_links.update(new_pdfs)

        for link in new_links:
            if link not in visited:
                if is_cse_url(link) and not should_skip_url(link):
                    urls_to_visit.add(link)

        text = extract_clean_text(html, url)
        title = get_page_title(html)

        if len(text) > 100:
            page = {
                "url": url,
                "title": title,
                "text": text,
                "source_type": "web_page",
                "char_count": len(text),
            }
            scraped_pages.append(page)
            print(f"  [{len(scraped_pages):3d}] {title[:45]:45s} | {len(text):5d} chars")

        time.sleep(DELAY_BETWEEN_REQUESTS)

    save_json(
        {"total": len(scraped_pages), "pages": scraped_pages},
        MODULE_NAME,
        "pages.json"
    )

    save_json(
        {"total": len(all_pdf_links), "links": sorted(all_pdf_links)},
        MODULE_NAME,
        "discovered_pdf_links.json"
    )

    print("-" * 60)
    print(f"Pages scraped:  {len(scraped_pages)}")
    print(f"PDFs found: {len(all_pdf_links)}")
    print(f"Errors: {error_count}")

    return scraped_pages, all_pdf_links
