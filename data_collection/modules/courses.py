import time
from bs4 import BeautifulSoup

from config import COURSE_PAGE_URLS, DELAY_BETWEEN_REQUESTS
from utils import fetch_page, extract_clean_text, get_page_title, save_json


MODULE_NAME = "courses"


def scrape_course_page(url):
    html = fetch_page(url)

    if html is None:
        return None

    soup = BeautifulSoup(html, "html.parser")
    title = get_page_title(html)
    text = extract_clean_text(html, url)

    tables = []
    for table in soup.find_all("table"):
        rows = []

        for tr in table.find_all("tr"):
            cells = []
            for td in tr.find_all(["td", "th"]):
                cell_text = td.get_text(strip=True)
                cells.append(cell_text)

            if len(cells) > 0:
                has_content = False
                for cell in cells:
                    if cell != "":
                        has_content = True
                        break
                if has_content:
                    rows.append(cells)

        if len(rows) > 0:
            tables.append(rows)

    course_items = []
    text_divs = soup.find_all("div", class_="text parbase section")

    for div in text_divs:
        for li in div.find_all("li"):
            item_text = li.get_text(strip=True)
            if item_text != "":
                course_items.append(item_text)

    page_data = {
        "url": url,
        "title": title,
        "text": text,
        "tables": tables,
        "course_items": course_items,
        "source_type": "course_page",
        "char_count": len(text) if text else 0,
    }

    return page_data


def run():
    print("MODULE: Course Catalog & Schedules")

    scraped = []

    print(f"URLs to scrape: {len(COURSE_PAGE_URLS)}")

    for i, url in enumerate(COURSE_PAGE_URLS):
        print(f"[{i+1:2d}/{len(COURSE_PAGE_URLS)}] {url.split('/')[-1]}")

        page_data = scrape_course_page(url)

        if page_data is not None:
            if page_data["char_count"] > 50:
                scraped.append(page_data)
                tables_count = len(page_data["tables"])
                items_count = len(page_data["course_items"])
                print(f"{page_data['char_count']} chars, {tables_count} tables, {items_count} items")
            else:
                print(f"No meaningful content")
        else:
            print(f"Failed to fetch")

        time.sleep(DELAY_BETWEEN_REQUESTS)

    save_json(
        {"total": len(scraped), "pages": scraped},
        MODULE_NAME,
        "courses.json"
    )

    print(f"\nResults:")
    print(f"Pages scraped: {len(scraped)}")

    total_tables = 0
    total_items = 0
    for page in scraped:
        total_tables = total_tables + len(page["tables"])
        total_items = total_items + len(page["course_items"])

    print(f"Tables found:  {total_tables}")
    print(f"Course items:  {total_items}")

    return scraped