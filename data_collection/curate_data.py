import json
import re
import os
import sys
from collections import Counter


def clean_faculty_name(name):
    name = re.sub(r'^(PhD|MS|MD|DO|JD|PE|MBA|MPH){1,3}\s+', '', name)
    name = re.sub(r'^(PhDPhD|MSMS|PhDMS|MDPhD)\s*', '', name)
    return name.strip()


def clean_name_raw(name_raw):
    name_raw = re.sub(r',\s*(PhDPhD|MSMS|PhDMS|MDPhD|PhD|MS)', '', name_raw)
    return name_raw.strip()


def clean_research_interests(interests):
    cleaned = []
    for interest in interests:
        interest = re.sub(r'^Research\s*Topics\s*', '', interest)
        if ',' in interest and len(interest) > 60:
            parts = [p.strip() for p in interest.split(',') if p.strip()]
            cleaned.extend(parts)
        else:
            interest = interest.strip()
            if interest:
                cleaned.append(interest)
    return cleaned


AWARD_KEYWORDS = [
    "award", "fellow", "fellowship", "prize", "honor", "honour",
    "named", "recipient", "distinction", "scholarship", "grant",
    "recognized", "selected", "elected", "inducted", "medal",
    "nomination", "nominated", "career award", "young investigator",
    "researcher of the year", "teacher of the year", "faculty teaching",
    "excellence", "outstanding", "best paper",
]

MONTHS = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"

def _is_award(item):
    lower = item.lower()
    if re.match(rf"^{MONTHS}[\.\s]{{0,2}}\s*\d{{4}}", item, re.IGNORECASE):
        return True
    if re.match(r"^\d{4}\s+\w", item):
        return True
    if re.search(r"[—\-]\s*\d{4}$", item):
        return True
    if any(kw in lower for kw in AWARD_KEYWORDS):
        return True
    if re.match(r"^Mult\.", item):
        return True
    return False


def separate_education_from_courses(courses_taught):
    education = []
    awards = []
    actual_courses = []

    degree_patterns = [
        r'^(PhD|Ph\.D|MS|MSc|M\.S|BS|BSc|B\.S|BA|B\.A|MD|MBA|MPH|M\.Eng|BE|B\.Tech)',
    ]

    for item in courses_taught:
        item = item.strip().replace('\xa0', ' ')
        if not item:
            continue

        is_education = any(re.match(p, item, re.IGNORECASE) for p in degree_patterns)
        if is_education:
            education.append(item)
            continue

        if _is_award(item):
            awards.append(item)
            continue

        actual_courses.append(item)

    return actual_courses, education, awards


def clean_office_field(office_str):
    if not office_str:
        return ""

    office_str = re.sub(r'^Contact\s*Information\s*', '', office_str)

    match = re.search(r'(\d{1,4}[A-Z]?\s*Davis\s*Hall)', office_str)
    if match:
        return match.group(1).strip()

    match = re.search(r'(\d{1,4}[A-Z]?\s*Bell\s*Hall)', office_str)
    if match:
        return match.group(1).strip()

    match = re.search(r'(\d{1,4}[A-Z]?\s+[A-Z][a-z]+\s+Hall)', office_str)
    if match:
        return match.group(1).strip()

    match = re.search(r'^(.+?)(?:Buffalo|@|Phone|Related)', office_str)
    if match:
        return match.group(1).strip()

    return ""


def extract_phone_from_office(office_str):
    if not office_str:
        return ""
    match = re.search(r'\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}', office_str)
    if match:
        return match.group(0).strip()
    return ""


def clean_faculty(faculty_list):
    cleaned = []
    for fac in faculty_list:
        f = dict(fac)

        f["name"] = clean_faculty_name(f.get("name", ""))
        f["name_raw"] = clean_name_raw(f.get("name_raw", ""))

        f["research_interests"] = clean_research_interests(f.get("research_interests", []))

        actual_courses, education, awards = separate_education_from_courses(f.get("courses_taught", []))
        f["courses_taught"] = actual_courses
        f["education"] = education
        f["awards"] = awards

        if f.get("phone", "") == "":
            f["phone"] = extract_phone_from_office(f.get("office", ""))

        f["office"] = clean_office_field(f.get("office", ""))

        f["has_phd"] = any("phd" in e.lower() or "ph.d" in e.lower() for e in education)

        cleaned.append(f)

    return cleaned

JS_ARTIFACTS = [
    "jQuery", "UBCMS", "function()", "var ", "const ",
    ".init()", "$(", "});", "magnificPopup", "ubcms",
    "getFullYear", "initLoadListeners", "monitorAriaAttrs",
]


def clean_pages(pages):
    cleaned = []
    seen_urls = set()

    for page in pages:
        url = page.get("url", "")
        text = page.get("text", "")

        if url in seen_urls:
            continue
        seen_urls.add(url)

        if len(text) < 150:
            continue

        has_js = any(artifact in text for artifact in JS_ARTIFACTS)
        if has_js:
            lines = text.split("\n")
            clean_lines = []
            for line in lines:
                if not any(a in line for a in JS_ARTIFACTS):
                    clean_lines.append(line)
            text = "\n".join(clean_lines)
            if len(text) < 150:
                continue
            page = dict(page)
            page["text"] = text
            page["char_count"] = len(text)

        cleaned.append(page)

    return cleaned


def clean_pdfs(pdfs):
    """Remove very short/empty PDFs."""
    return [p for p in pdfs if p.get("char_count", 0) >= 200]


def generate_report(data, output_path):
    """Generate a data overview report for the milestone report."""

    faculty = data.get("faculty", [])
    pages = data.get("general_pages", [])
    courses = data.get("courses", [])
    research = data.get("research", [])
    pdfs = data.get("pdf_documents", [])

    lines = []
    lines.append("=" * 70)
    lines.append("UB CSE DATA COLLECTION — CURATED DATA OVERVIEW")
    lines.append("For CSE 635 Milestone 2 Report")
    lines.append("=" * 70)

    total = len(faculty) + len(pages) + len(courses) + len(research) + len(pdfs)
    lines.append(f"\n1. DATASET SUMMARY")
    lines.append(f"   Total documents:     {total}")
    lines.append(f"   Faculty profiles:    {len(faculty)}")
    lines.append(f"   General web pages:   {len(pages)}")
    lines.append(f"   Course pages:        {len(courses)}")
    lines.append(f"   Research pages:      {len(research)}")
    lines.append(f"   PDF documents:       {len(pdfs)}")

    total_chars = 0
    total_chars += sum(len(json.dumps(f)) for f in faculty)
    total_chars += sum(p.get("char_count", 0) for p in pages)
    total_chars += sum(p.get("char_count", 0) for p in courses)
    total_chars += sum(p.get("char_count", 0) for p in research)
    total_chars += sum(p.get("char_count", 0) for p in pdfs)
    lines.append(f"   Total text volume:   ~{total_chars:,} characters ({total_chars // 1000}K)")
    lines.append(f"   Estimated tokens:    ~{total_chars // 4:,} (at ~4 chars/token)")

    lines.append(f"\n2. FACULTY DATA ({len(faculty)} profiles)")
    with_email = sum(1 for f in faculty if f.get("email"))
    with_research = sum(1 for f in faculty if f.get("research_interests"))
    with_office = sum(1 for f in faculty if f.get("office"))
    with_phone = sum(1 for f in faculty if f.get("phone"))
    with_education = sum(1 for f in faculty if f.get("education"))
    with_courses = sum(1 for f in faculty if f.get("courses_taught"))
    with_bio = sum(1 for f in faculty if f.get("bio"))
    with_phd = sum(1 for f in faculty if f.get("has_phd"))
    with_websites = sum(1 for f in faculty if f.get("websites"))

    lines.append(f"   With email:              {with_email}/{len(faculty)} ({100*with_email//len(faculty)}%)")
    lines.append(f"   With research interests: {with_research}/{len(faculty)} ({100*with_research//len(faculty)}%)")
    lines.append(f"   With office location:    {with_office}/{len(faculty)} ({100*with_office//len(faculty)}%)")
    lines.append(f"   With phone number:       {with_phone}/{len(faculty)} ({100*with_phone//len(faculty)}%)")
    lines.append(f"   With education history:  {with_education}/{len(faculty)} ({100*with_education//len(faculty)}%)")
    lines.append(f"   With courses taught:     {with_courses}/{len(faculty)} ({100*with_courses//len(faculty)}%)")
    lines.append(f"   With PhD:                {with_phd}/{len(faculty)} ({100*with_phd//len(faculty)}%)")
    lines.append(f"   With personal websites:  {with_websites}/{len(faculty)} ({100*with_websites//len(faculty)}%)")

    all_interests = []
    for f in faculty:
        all_interests.extend(f.get("research_interests", []))
    interest_counts = Counter(all_interests)
    lines.append(f"\n   Top 15 Research Areas (across faculty):")
    for interest, count in interest_counts.most_common(15):
        lines.append(f"     {count:3d} faculty — {interest}")

    lines.append(f"\n3. WEB PAGES ({len(pages)} pages)")
    page_chars = [p.get("char_count", 0) for p in pages]
    if page_chars:
        lines.append(f"   Avg text length:     {sum(page_chars) // len(page_chars):,} chars")
        lines.append(f"   Min text length:     {min(page_chars):,} chars")
        lines.append(f"   Max text length:     {max(page_chars):,} chars")
        lines.append(f"   Total text:          {sum(page_chars):,} chars")

    lines.append(f"   Sample page titles:")
    for p in pages[:10]:
        lines.append(f"     - {p.get('title', 'Untitled')}")

    lines.append(f"\n4. COURSE PAGES ({len(courses)} pages)")
    total_tables = sum(len(c.get("tables", [])) for c in courses)
    total_items = sum(len(c.get("course_items", [])) for c in courses)
    lines.append(f"   Tables extracted:    {total_tables}")
    lines.append(f"   Course items:        {total_items}")
    for c in courses:
        lines.append(f"     - {c.get('title', 'Untitled')} ({c.get('char_count', 0)} chars)")

    lines.append(f"\n5. RESEARCH PAGES ({len(research)} pages)")
    for r in research[:15]:
        lines.append(f"     - {r.get('title', 'Untitled')} ({r.get('char_count', 0)} chars)")

    lines.append(f"\n6. PDF DOCUMENTS ({len(pdfs)} documents)")
    pdf_chars = [p.get("char_count", 0) for p in pdfs]
    if pdf_chars:
        lines.append(f"   Avg text length:     {sum(pdf_chars) // len(pdf_chars):,} chars")
        lines.append(f"   Total text:          {sum(pdf_chars):,} chars")
    lines.append(f"   Sample PDF files:")
    for p in pdfs[:10]:
        lines.append(f"     - {p.get('filename', '')} ({p.get('char_count', 0)} chars)")

    lines.append(f"\n7. DATA CURATION APPLIED")
    lines.append(f"   - Removed 'PhDPhD' / 'MSMS' prefix from all faculty names")
    lines.append(f"   - Stripped 'Research Topics' prefix from research interests")
    lines.append(f"   - Split concatenated interests into individual topics")
    lines.append(f"   - Separated education history from courses_taught field")
    lines.append(f"   - Extracted clean office room numbers (e.g., '353 Davis Hall')")
    lines.append(f"   - Extracted phone numbers from concatenated contact strings")
    lines.append(f"   - Removed pages with <150 characters")
    lines.append(f"   - Removed pages with JavaScript artifacts")
    lines.append(f"   - Removed PDFs with <200 characters of extracted text")

    lines.append(f"\n8. DATA SOURCES")
    lines.append(f"   Primary: https://engineering.buffalo.edu/computer-science-engineering.html")
    lines.append(f"   Faculty directory, profile pages, teaching pages")
    lines.append(f"   Course catalog, schedule, degree requirement pages")
    lines.append(f"   Research area, lab, and center pages")
    lines.append(f"   PDF syllabi and handouts hosted on the site")
    lines.append(f"   RateMyProfessors GraphQL API (external)")

    report_text = "\n".join(lines)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report_text)

    return report_text


def generate_stats_json(data):
    """Generate structured stats as JSON for programmatic use."""
    faculty = data.get("faculty", [])
    pages = data.get("general_pages", [])
    courses = data.get("courses", [])
    research = data.get("research", [])
    pdfs = data.get("pdf_documents", [])

    all_interests = []
    for f in faculty:
        all_interests.extend(f.get("research_interests", []))

    return {
        "total_documents": len(faculty) + len(pages) + len(courses) + len(research) + len(pdfs),
        "faculty": {
            "count": len(faculty),
            "with_email": sum(1 for f in faculty if f.get("email")),
            "with_research": sum(1 for f in faculty if f.get("research_interests")),
            "with_office": sum(1 for f in faculty if f.get("office")),
            "with_phone": sum(1 for f in faculty if f.get("phone")),
            "with_education": sum(1 for f in faculty if f.get("education")),
            "with_phd": sum(1 for f in faculty if f.get("has_phd")),
        },
        "pages": {
            "count": len(pages),
            "total_chars": sum(p.get("char_count", 0) for p in pages),
        },
        "courses": {
            "count": len(courses),
            "total_tables": sum(len(c.get("tables", [])) for c in courses),
            "total_items": sum(len(c.get("course_items", [])) for c in courses),
        },
        "research": {"count": len(research)},
        "pdfs": {
            "count": len(pdfs),
            "total_chars": sum(p.get("char_count", 0) for p in pdfs),
        },
        "top_research_areas": dict(Counter(all_interests).most_common(20)),
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Curate all_data.json")
    parser.add_argument("--input", default="all_data.json", help="Input file")
    parser.add_argument("--output", default="all_data_curated.json", help="Output file")
    parser.add_argument("--report", default="data_overview_report.txt", help="Report file")
    parser.add_argument("--stats", default="data_stats.json", help="Stats JSON file")
    args = parser.parse_args()

    print(f"\n{'='*60}")
    print(f"  DATA CURATION PIPELINE")
    print(f"{'='*60}\n")

    print(f"  Loading: {args.input}")
    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)

    orig_faculty = len(data.get("faculty", []))
    orig_pages = len(data.get("general_pages", []))
    orig_pdfs = len(data.get("pdf_documents", []))

    print(f"  Cleaning {orig_faculty} faculty records...")
    data["faculty"] = clean_faculty(data.get("faculty", []))

    print(f"  Cleaning {orig_pages} pages...")
    data["general_pages"] = clean_pages(data.get("general_pages", []))

    print(f"  Cleaning {orig_pdfs} PDFs...")
    data["pdf_documents"] = clean_pdfs(data.get("pdf_documents", []))

    data["metadata"] = {
        "total_documents": (
            len(data["faculty"]) + len(data["general_pages"]) +
            len(data.get("courses", [])) + len(data.get("research", [])) +
            len(data["pdf_documents"])
        ),
        "faculty_count": len(data["faculty"]),
        "pages_count": len(data["general_pages"]),
        "courses_count": len(data.get("courses", [])),
        "research_count": len(data.get("research", [])),
        "pdf_count": len(data["pdf_documents"]),
        "curated": True,
    }

    print(f"\n  Saving: {args.output}")
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    size_mb = os.path.getsize(args.output) / (1024 * 1024)
    print(f"  Size: {size_mb:.1f} MB")

    print(f"  Generating report: {args.report}")
    report = generate_report(data, args.report)

    print(f"  Generating stats: {args.stats}")
    stats = generate_stats_json(data)
    with open(args.stats, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print(f"\n{'='*60}")
    print(f"  CURATION COMPLETE")
    print(f"{'='*60}")
    print(f"  Faculty:  {orig_faculty} → {len(data['faculty'])} (names cleaned, fields separated)")
    print(f"  Pages:    {orig_pages} → {len(data['general_pages'])} (removed low-quality)")
    print(f"  PDFs:     {orig_pdfs} → {len(data['pdf_documents'])} (removed empty)")
    print(f"  Total:    {data['metadata']['total_documents']} documents")
    print(f"\n  Sample cleaned faculty:")
    for f in data["faculty"][:3]:
        print(f"    Name: {f['name']}")
        print(f"    Office: {f['office']}")
        print(f"    Research: {f['research_interests'][:3]}")
        print(f"    Education: {f['education'][:1]}")
        print(f"    Courses: {f['courses_taught'][:2]}")
        print()

    print(f"  Output files:")
    print(f"    {args.output}     — curated dataset")
    print(f"    {args.report}     — report for milestone")
    print(f"    {args.stats}      — structured stats")
    print()


if __name__ == "__main__":
    main()