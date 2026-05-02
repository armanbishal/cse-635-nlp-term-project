import os
import json

from config import OUTPUT_BASE_DIR
from utils import save_json, get_output_dir


MODULE_NAME = "merged"


def load_module_output(module_name, filename):
    filepath = os.path.join(OUTPUT_BASE_DIR, module_name, filename)

    if not os.path.exists(filepath):
        print(f"  [SKIP] {filepath} not found")
        return None

    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    return data


def run():
    print("MODULE: Merge All Data")

    faculty_data = load_module_output("faculty", "faculty.json")
    if faculty_data is None:
        faculty_data = []
    faculty_count = len(faculty_data)
    print(f"Faculty records: {faculty_count}")

    pages_data = load_module_output("pages", "pages.json")
    if pages_data is not None:
        pages_list = pages_data.get("pages", [])
    else:
        pages_list = []
    pages_count = len(pages_list)
    print(f"General pages:   {pages_count}")

    courses_data = load_module_output("courses", "courses.json")
    if courses_data is not None:
        courses_list = courses_data.get("pages", [])
    else:
        courses_list = []
    courses_count = len(courses_list)
    print(f"Course pages:    {courses_count}")

    research_data = load_module_output("research", "research.json")
    if research_data is not None:
        research_list = research_data.get("pages", [])
    else:
        research_list = []
    research_count = len(research_list)
    print(f"Research pages:  {research_count}")

    pdf_data = load_module_output("pdfs", "pdf_texts.json")
    if pdf_data is None:
        pdf_data = []
    pdf_count = len(pdf_data)
    print(f"PDF documents:   {pdf_count}")

    total = faculty_count + pages_count + courses_count + research_count + pdf_count

    merged = {
        "metadata": {
            "total_documents": total,
            "faculty_count": faculty_count,
            "pages_count": pages_count,
            "courses_count": courses_count,
            "research_count": research_count,
            "pdf_count": pdf_count,
        },
        "faculty": faculty_data,
        "general_pages": pages_list,
        "courses": courses_list,
        "research": research_list,
        "pdf_documents": pdf_data,
    }

    save_json(merged, MODULE_NAME, "all_data.json")

    output_dir = get_output_dir(MODULE_NAME)
    summary_path = os.path.join(output_dir, "summary.txt")

    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("UB CSE Data Collection — Summary\n")
        f.write("=" * 50 + "\n\n")

        f.write(f"Total documents: {total}\n\n")

        f.write(f"Faculty records:  {faculty_count}\n")
        f.write(f"General pages:    {pages_count}\n")
        f.write(f"Course pages:     {courses_count}\n")
        f.write(f"Research pages:   {research_count}\n")
        f.write(f"PDF documents:    {pdf_count}\n\n")

        if len(faculty_data) > 0:
            f.write("Faculty Members:\n")
            for fac in faculty_data:
                name = fac.get("name", "Unknown")
                email = fac.get("email", "")
                f.write(f"  - {name} ({email})\n")
            f.write("\n")

        if len(pages_list) > 0:
            f.write("General Pages:\n")
            for page in pages_list:
                title = page.get("title", "Untitled")
                f.write(f"  - {title}\n")
            f.write("\n")

        if len(courses_list) > 0:
            f.write("Course Pages:\n")
            for page in courses_list:
                title = page.get("title", "Untitled")
                f.write(f"  - {title}\n")
            f.write("\n")

        if len(research_list) > 0:
            f.write("Research Pages:\n")
            for page in research_list:
                title = page.get("title", "Untitled")
                f.write(f"  - {title}\n")
            f.write("\n")

        if len(pdf_data) > 0:
            f.write("PDF Documents:\n")
            for pdf in pdf_data:
                filename = pdf.get("filename", "unknown.pdf")
                f.write(f"  - {filename}\n")

    print(f"Saved: {summary_path}")

    print(f"\nTOTAL DOCUMENTS: {total}")

    return merged