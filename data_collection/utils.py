import requests
from bs4 import BeautifulSoup
import json
import os
import re
from urllib.parse import urljoin, urlparse

from config import HEADERS, REQUEST_TIMEOUT, OUTPUT_BASE_DIR, SKIP_URL_PATTERNS, SKIP_EXTENSIONS, CSE_DOMAIN_PREFIX

try:
    import trafilatura
    HAS_TRAFILATURA = True
except ImportError:
    HAS_TRAFILATURA = False

def fetch_page(url):
    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT
        )

        if response.status_code == 200:
            return response.text
        else:
            print(f"Status {response.status_code}: {url[:70]}")
            return None

    except requests.exceptions.Timeout:
        print(f"Timeout: {url[:70]}")
        return None

    except requests.exceptions.ConnectionError:
        print(f"Connection failed: {url[:70]}")
        return None

    except Exception as e:
        print(f"{str(e)[:40]}: {url[:70]}")
        return None


def download_file(url, save_path):
    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=30
        )

        if response.status_code != 200:
            return False

        with open(save_path, "wb") as f:
            f.write(response.content)

        return True

    except Exception as e:
        print(f"Download failed: {str(e)[:40]}")
        return False

def extract_clean_text(html, url=""):
    if HAS_TRAFILATURA:
        text = trafilatura.extract(
            html,
            include_comments=False,
            include_tables=True,
            no_fallback=False,
            favor_precision=False,
            url=url,
        )
        if text is not None and len(text.strip()) > 0:
            return text.strip()
    return extract_clean_text_bs4(html)


def extract_clean_text_bs4(html):
    soup = BeautifulSoup(html, "html.parser")
    tags_to_remove = [
        "script", "style", "nav", "footer",
        "header", "noscript", "iframe"
    ]
    for tag_name in tags_to_remove:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    raw_text = soup.get_text(separator="\n", strip=True)

    clean_lines = []

    js_keywords = [
        "jQuery", "UBCMS", "function()", "var ", "const ",
        ".init()", "$(", "});", "namespace", "listlimit",
        "magnificPopup", "appendAround", "addClass",
        "removeClass", "Carousel", "ArticleTools",
        "ubcms", "getFullYear", "iparsys", "Accordion",
        "longTermAlert", "StickyHeader", "SubmenuLoader",
        "initLoadListeners", "initScrollListener",
        "monitorAriaAttrs", "\\u002D", "jcr:content",
        "/content/engineering", "slideGallery",
    ]

    skip_lines = [
        "Skip to Content", "Toggle Navigation Menu",
        "Apply", "Give to CSE", "Search", "Info For",
        "Site Index", "Connect With Us", "Facebook",
        "Instagram", "LinkedIn (Company)", "LinkedIn (Group)",
        "YouTube", "Privacy", "Accessibility", "Okay",
        "Quick Links", "Loading events…",
        "More Research Highlights", "More upcoming SEAS events",
        "More News", "Your Privacy is Important To Us.",
        "We're busy planning new events. Check back soon.",
        "Share This", "Print", "next", "previous",
        "Next", "Previous", "of", "change view", "fullscreen",
        "(UB)", "Apply to UBCSE",
        "School of Engineering and Applied Sciences",
        "University at Buffalo (UB)",
        "Department of Computer Science and Engineering",
        "Students", "Faculty & Staff", "Alumni & Friends",
        "About Us", "Undergraduate", "Graduate", "Research",
        "People", "News & Events", "Alumni", "Academics",
    ]

    for line in raw_text.split("\n"):
        line = line.strip()

        if line == "":
            continue

        if len(line) < 3:
            continue

        if re.match(r"^\d{1,2}/\d{1,2}/\d{2,4}$", line):
            continue

        is_js = False
        for kw in js_keywords:
            if kw in line:
                is_js = True
                break
        if is_js:
            continue

        if line in skip_lines:
            continue

        clean_lines.append(line)

    return "\n".join(clean_lines)


def get_page_title(html):
    soup = BeautifulSoup(html, "html.parser")
    title_tag = soup.find("title")

    if title_tag is None:
        return ""

    title = title_tag.get_text(strip=True)

    parts = title.split(" - Department of")
    title = parts[0].strip()

    return title


def find_links_on_page(html, base_url):
    soup = BeautifulSoup(html, "html.parser")

    page_links = set()
    pdf_links = set()

    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"]
        full_url = urljoin(base_url, href)
        full_url = normalize_url(full_url)

        if href.lower().endswith(".pdf"):
            pdf_links.add(full_url)
        else:
            page_links.add(full_url)

    return page_links, pdf_links


def normalize_url(url):
    url = url.split("#")[0]

    if "par_newslist_start" in url:
        url = url.split("?")[0]

    return url


def is_cse_url(url):
    return url.startswith(CSE_DOMAIN_PREFIX)


def should_skip_url(url):
    for pattern in SKIP_URL_PATTERNS:
        if pattern in url:
            return True

    parsed = urlparse(url)
    path = parsed.path.lower()

    for ext in SKIP_EXTENSIONS:
        if path.endswith(ext):
            return True

    return False

def ensure_dir(directory):
    if not os.path.exists(directory):
        os.makedirs(directory)


def get_output_dir(module_name):
    path = os.path.join(OUTPUT_BASE_DIR, module_name)
    ensure_dir(path)
    return path


def save_json(data, module_name, filename):
    output_dir = get_output_dir(module_name)
    filepath = os.path.join(output_dir, filename)

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    size_kb = os.path.getsize(filepath) / 1024
    print(f"  Saved: {filepath} ({size_kb:.1f} KB)")
    return filepath


def save_csv(rows, columns, module_name, filename):
    import csv

    output_dir = get_output_dir(module_name)
    filepath = os.path.join(output_dir, filename)

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    print(f"  Saved: {filepath}")
    return filepath