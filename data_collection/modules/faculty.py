import time
from bs4 import BeautifulSoup

from config import FACULTY_DIRECTORY_URLS, DELAY_BETWEEN_REQUESTS
from utils import fetch_page, save_json, save_csv


MODULE_NAME = "faculty"

def get_faculty_list_from_directory(url):
    print(f"\nFetching directory: {url}")
    html = fetch_page(url)

    if html is None:
        print("ERROR: Could not fetch faculty directory")
        return []

    soup = BeautifulSoup(html, "html.parser")
    faculty_list = []

    cards = soup.find_all("div", class_="profileinfo-teaser")

    if len(cards) == 0:
        cards = soup.find_all("div", class_="profileinfo")

    print(f"  Found {len(cards)} faculty entries")

    for card in cards:
        faculty = {
            "name": "",
            "name_raw": "",
            "title": "",
            "email": "",
            "department": "Computer Science and Engineering",
            "has_phd": False,
            "profile_url": "",
            "research_interests": [],
            "courses_taught": [],
            "office": "",
            "phone": "",
            "bio": "",
            "websites": [],
        }

        name_div = card.find("div", class_="profileinfo-teaser-name")

        if name_div is not None:
            raw_text = name_div.get_text(strip=True)
            faculty["name_raw"] = raw_text

            parts = raw_text.split(",")

            if len(parts) >= 2:
                last_name = parts[0].strip()
                first_name = parts[1].strip()
                faculty["name"] = first_name + " " + last_name
            else:
                faculty["name"] = raw_text

            if len(parts) >= 3:
                faculty["department"] = parts[-1].strip()

            if "PhD" in raw_text or "Ph.D" in raw_text:
                faculty["has_phd"] = True

            link_tag = name_div.find("a", href=True)
            if link_tag is not None:
                href = link_tag["href"]
                if href.startswith("http"):
                    faculty["profile_url"] = href
                else:
                    faculty["profile_url"] = "https://engineering.buffalo.edu" + href

        email_link = card.find("a", href=lambda h: h and h.startswith("mailto:"))
        if email_link is not None:
            faculty["email"] = email_link["href"].replace("mailto:", "")

        title_div = card.find("div", class_="profileinfo-teaser-title")
        if title_div is not None:
            faculty["title"] = title_div.get_text(strip=True)

        faculty_list.append(faculty)

    return faculty_list

def scrape_profile(faculty):
    url = faculty.get("profile_url", "")
    if url == "":
        return faculty

    html = fetch_page(url)
    if html is None:
        return faculty

    soup = BeautifulSoup(html, "html.parser")

    interests = []
    interest_divs = soup.find_all("div", class_="profileinfo-interest")

    for div in interest_divs:
        text = div.get_text(strip=True)

        if ":" in text:
            text = text.split(":", 1)[1].strip()

        items = text.split(";")
        for item in items:
            cleaned = item.strip()
            if cleaned != "":
                interests.append(cleaned)

    faculty["research_interests"] = interests

    contact_divs = soup.find_all("div", class_="profileinfo-contact")
    for div in contact_divs:
        text = div.get_text(strip=True)
        building_keywords = ["Davis", "Bell", "Hall", "Room", "Office"]
        for keyword in building_keywords:
            if keyword in text:
                faculty["office"] = text
                break

    phone_links = soup.find_all("a", href=lambda h: h and h.startswith("tel:"))
    if len(phone_links) > 0:
        faculty["phone"] = phone_links[0]["href"].replace("tel:", "")

    bio_div = soup.find("div", class_="profileinfo-bio")
    if bio_div is not None:
        faculty["bio"] = bio_div.get_text(strip=True)

    websites = []
    skip_domains = [
        "facebook.com", "twitter.com", "linkedin.com",
        "instagram.com", "youtube.com", "google.com",
        "ieee.org", "acm.org", "buffalo.edu",
    ]

    for link in soup.find_all("a", href=True):
        href = link["href"]

        if not href.startswith("http"):
            continue

        should_skip = False
        for domain in skip_domains:
            if domain in href:
                should_skip = True
                break

        if not should_skip:
            if href not in websites:
                websites.append(href)

    for link in soup.find_all("a", href=True):
        href = link["href"]
        if "cse.buffalo.edu/~" in href:
            if href not in websites:
                websites.append(href)

    faculty["websites"] = websites

    return faculty

def scrape_teaching(faculty):
    profile_url = faculty.get("profile_url", "")
    if profile_url == "":
        return faculty

    if ".detail.html" in profile_url:
        teaching_url = profile_url.replace(".detail.html", "") + "/teaching.html"
    elif profile_url.endswith(".html"):
        teaching_url = profile_url[:-5] + "/teaching.html"
    else:
        teaching_url = profile_url + "/teaching.html"

    html = fetch_page(teaching_url)
    if html is None:
        return faculty

    soup = BeautifulSoup(html, "html.parser")

    courses = []

    text_divs = soup.find_all("div", class_="text parbase section")

    for div in text_divs:
        list_items = div.find_all("li")
        for li in list_items:
            course_text = li.get_text(strip=True)
            if course_text != "":
                courses.append(course_text)

    if len(courses) == 0:
        for div in text_divs:
            paragraphs = div.find_all("p")
            for p in paragraphs:
                text = p.get_text(strip=True)
                if "CSE" in text or "cse" in text.lower():
                    courses.append(text)

    faculty["courses_taught"] = courses
    return faculty


def save_faculty_data(faculty_list):

    save_json(faculty_list, MODULE_NAME, "faculty.json")

    csv_rows = []
    for f in faculty_list:
        row = {}
        for key in f:
            value = f[key]
            if isinstance(value, list):
                row[key] = "; ".join(value)
            elif isinstance(value, bool):
                row[key] = str(value)
            else:
                row[key] = value
        csv_rows.append(row)

    columns = []
    for row in csv_rows:
        for key in row:
            if key not in columns:
                columns.append(key)

    save_csv(csv_rows, columns, MODULE_NAME, "faculty.csv")

def run():
    print("MODULE: Faculty Scraper")

    all_faculty = []

    for url in FACULTY_DIRECTORY_URLS:
        faculty_list = get_faculty_list_from_directory(url)
        all_faculty.extend(faculty_list)

    if len(all_faculty) == 0:
        print("No faculty found. Exiting module.")
        return []

    print(f"\nScraping {len(all_faculty)} profiles")
    for i in range(len(all_faculty)):
        name = all_faculty[i].get("name", "Unknown")
        print(f"    [{i+1:2d}/{len(all_faculty)}] {name}")
        all_faculty[i] = scrape_profile(all_faculty[i])
        time.sleep(DELAY_BETWEEN_REQUESTS)

    print(f"\nScraping")
    for i in range(len(all_faculty)):
        name = all_faculty[i].get("name", "Unknown")
        print(f"    [{i+1:2d}/{len(all_faculty)}] {name}")
        all_faculty[i] = scrape_teaching(all_faculty[i])
        time.sleep(DELAY_BETWEEN_REQUESTS)

    save_faculty_data(all_faculty)

    with_research = sum(1 for f in all_faculty if len(f.get("research_interests", [])) > 0)
    with_courses = sum(1 for f in all_faculty if len(f.get("courses_taught", [])) > 0)

    print(f"\nResults:")
    print(f"Total faculty:{len(all_faculty)}")
    print(f"With research interests: {with_research}")
    print(f"With courses listed: {with_courses}")

    return all_faculty
