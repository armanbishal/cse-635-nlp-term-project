import os
import json
import time

from config import DELAY_BETWEEN_REQUESTS, OUTPUT_BASE_DIR
from utils import download_file, save_json, get_output_dir, ensure_dir

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False


MODULE_NAME = "pdfs"


def collect_pdf_links():
    pdf_links = set()

    pages_pdf_file = os.path.join(OUTPUT_BASE_DIR, "pages", "discovered_pdf_links.json")

    if os.path.exists(pages_pdf_file):
        with open(pages_pdf_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            for link in data.get("links", []):
                pdf_links.add(link)
        print(f"Found {len(pdf_links)} PDF links from pages module")
    else:
        print("No PDF links file found. Run the pages module first.")

    return pdf_links


def extract_text_from_pdf(filepath):
    if not HAS_PDFPLUMBER:
        return ""

    try:
        text = ""
        with pdfplumber.open(filepath) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text is not None:
                    text = text + page_text + "\n"

        return text.strip()

    except Exception as e:
        print(f"Extraction failed: {str(e)[:40]}")
        return ""


def run(pdf_links=None):
    print("MODULE: PDF Extractor")

    if not HAS_PDFPLUMBER:
        print("ERROR: pdfplumber not installed.")
        return []

    if pdf_links is None:
        pdf_links = collect_pdf_links()

    if len(pdf_links) == 0:
        print("  No PDFs to process.")
        return []

    download_dir = os.path.join(get_output_dir(MODULE_NAME), "downloads")
    ensure_dir(download_dir)

    save_json(
        {"total": len(pdf_links), "links": sorted(pdf_links)},
        MODULE_NAME,
        "pdf_links.json"
    )

    extracted = []
    sorted_links = sorted(pdf_links)

    print(f"Processing {len(sorted_links)} PDFs")

    for i, url in enumerate(sorted_links):

        filename = url.split("/")[-1]
        if "?" in filename:
            filename = filename.split("?")[0]

        filepath = os.path.join(download_dir, filename)

        print(f"  [{i+1:3d}/{len(sorted_links)}] {filename[:50]}")

        success = download_file(url, filepath)

        if not success:
            print(f"Download failed")
            continue

        # Extract text
        text = extract_text_from_pdf(filepath)

        if len(text) > 50:
            pdf_data = {
                "url": url,
                "filename": filename,
                "text": text,
                "source_type": "pdf_document",
                "char_count": len(text),
            }
            extracted.append(pdf_data)
            print(f"{len(text)} chars")
        else:
            print(f"No text (scanned PDF?)")

        time.sleep(0.5)

    save_json(extracted, MODULE_NAME, "pdf_texts.json")

    print(f"\n  Results:")
    print(f"PDFs downloaded: {len(sorted_links)}")
    print(f"Text extracted: {len(extracted)}")

    return extracted