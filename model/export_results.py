import os
import sys
import json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

from config import DATA_DIR, MODEL_ARTIFACTS_DIR, LOGS_DIR


HEADER_FILL = PatternFill("solid", fgColor="1F4E79") if HAS_OPENPYXL else None
SUBHEADER_FILL = PatternFill("solid", fgColor="2E75B6") if HAS_OPENPYXL else None
ALT_FILL = PatternFill("solid", fgColor="D6E4F0") if HAS_OPENPYXL else None
WHITE_FILL = PatternFill("solid", fgColor="FFFFFF") if HAS_OPENPYXL else None
GOOD_FILL = PatternFill("solid", fgColor="C6EFCE") if HAS_OPENPYXL else None
BAD_FILL = PatternFill("solid", fgColor="FFC7CE") if HAS_OPENPYXL else None
MED_FILL = PatternFill("solid", fgColor="FFEB9C") if HAS_OPENPYXL else None


def _header(ws, row, col, value, fill=None, bold=True, color="FFFFFF", size=11):
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = Font(bold=bold, color=color, size=size)
    if fill:
        cell.fill = fill
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    return cell


def _cell(ws, row, col, value, fill=None, bold=False, align="left", number_format=None):
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = Font(bold=bold)
    if fill:
        cell.fill = fill
    cell.alignment = Alignment(horizontal=align, vertical="center")
    if number_format:
        cell.number_format = number_format
    return cell


def _border_range(ws, min_row, max_row, min_col, max_col):
    thin = Side(style="thin")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for row in ws.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col):
        for cell in row:
            cell.border = border

def _autofit(ws, min_width=12, max_width=50):
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        width = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col_letter].width = min(max(width + 2, min_width), max_width)

def load_dataset_stats():
    merged_path = os.path.join(DATA_DIR, "merged", "all_data.json")
    if not os.path.exists(merged_path):
        print(f"Dataset not found: {merged_path}")
        return None
    with open(merged_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    faculty = data.get("faculty", [])
    pages = data.get("general_pages", [])
    courses = data.get("courses", [])
    research = data.get("research", [])
    pdfs = data.get("pdf_documents", [])

    return {
        "faculty": faculty,
        "pages": pages,
        "courses": courses,
        "research": research,
        "pdfs": pdfs,
        "total": len(faculty) + len(pages) + len(courses) + len(research) + len(pdfs),
    }

def load_eval_results():
    eval_path = os.path.join(MODEL_ARTIFACTS_DIR, "evaluation_results.json")
    if not os.path.exists(eval_path):
        return None
    with open(eval_path, "r", encoding="utf-8") as f:
        return json.load(f)

def load_latency_log():
    log_path = os.path.join(LOGS_DIR, "latency_log.json")
    if not os.path.exists(log_path):
        return []
    with open(log_path, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []

def load_robustness_results():
    rob_path = os.path.join(MODEL_ARTIFACTS_DIR, "robustness_results.json")
    if not os.path.exists(rob_path):
        return None
    with open(rob_path, "r", encoding="utf-8") as f:
        return json.load(f)

def write_dataset_sheet(wb, stats):
    ws = wb.create_sheet("Dataset Overview")
    ws.freeze_panes = "A3"

    _header(ws, 1, 1, "UB CSE RAG — Dataset Overview", fill=HEADER_FILL, size=13)
    ws.merge_cells("A1:E1")
    ws.row_dimensions[1].height = 28

    _header(ws, 2, 1, "Category", fill=SUBHEADER_FILL)
    _header(ws, 2, 2, "Count", fill=SUBHEADER_FILL)
    _header(ws, 2, 3, "Total Chars", fill=SUBHEADER_FILL)
    _header(ws, 2, 4, "Avg Chars", fill=SUBHEADER_FILL)
    _header(ws, 2, 5, "Notes", fill=SUBHEADER_FILL)

    rows = [
        ("Faculty Profiles", len(stats["faculty"]),
         sum(len(json.dumps(f)) for f in stats["faculty"]), None, "Name, email, research, awards, education"),
        ("General Web Pages", len(stats["pages"]),
         sum(p.get("char_count", 0) for p in stats["pages"]), None, "UB CSE website pages"),
        ("Course Pages", len(stats["courses"]),
         sum(p.get("char_count", 0) for p in stats["courses"]), None, "Course catalog & listings"),
        ("Research Pages", len(stats["research"]),
         sum(p.get("char_count", 0) for p in stats["research"]), None, "Labs, projects, research areas"),
        ("PDF Documents", len(stats["pdfs"]),
         sum(p.get("char_count", 0) for p in stats["pdfs"]), None, "Tech reports, syllabi, papers"),
    ]

    for i, (cat, count, chars, _, notes) in enumerate(rows):
        r = 3 + i
        fill = ALT_FILL if i % 2 == 0 else WHITE_FILL
        avg = chars // count if count else 0
        _cell(ws, r, 1, cat, fill=fill, bold=True)
        _cell(ws, r, 2, count, fill=fill, align="center")
        _cell(ws, r, 3, chars, fill=fill, align="right", number_format="#,##0")
        _cell(ws, r, 4, avg, fill=fill, align="right", number_format="#,##0")
        _cell(ws, r, 5, notes, fill=fill)

    total_chars = sum(r[2] for r in rows)
    _cell(ws, 8, 1, "TOTAL", fill=SUBHEADER_FILL, bold=True)
    _cell(ws, 8, 2, stats["total"], fill=SUBHEADER_FILL, bold=True, align="center")
    _cell(ws, 8, 3, total_chars, fill=SUBHEADER_FILL, bold=True, align="right", number_format="#,##0")
    _cell(ws, 8, 4, f"~{total_chars // 4:,} tokens", fill=SUBHEADER_FILL, align="right")

    ws.row_dimensions[10].height = 8
    _header(ws, 11, 1, "Faculty Details", fill=SUBHEADER_FILL, size=11)
    ws.merge_cells("A11:E11")

    faculty_metrics = [
        ("With email", sum(1 for f in stats["faculty"] if f.get("email"))),
        ("With research interests", sum(1 for f in stats["faculty"] if f.get("research_interests"))),
        ("With office location", sum(1 for f in stats["faculty"] if f.get("office"))),
        ("With phone", sum(1 for f in stats["faculty"] if f.get("phone"))),
        ("With education history", sum(1 for f in stats["faculty"] if f.get("education"))),
        ("With awards", sum(1 for f in stats["faculty"] if f.get("awards"))),
        ("With courses taught", sum(1 for f in stats["faculty"] if f.get("courses_taught"))),
        ("With PhD", sum(1 for f in stats["faculty"] if f.get("has_phd"))),
        ("With personal websites", sum(1 for f in stats["faculty"] if f.get("websites"))),
    ]

    _header(ws, 12, 1, "Field", fill=SUBHEADER_FILL)
    _header(ws, 12, 2, "Count", fill=SUBHEADER_FILL)
    _header(ws, 12, 3, "Coverage %", fill=SUBHEADER_FILL)
    total_fac = len(stats["faculty"])

    for i, (field, count) in enumerate(faculty_metrics):
        r = 13 + i
        fill = ALT_FILL if i % 2 == 0 else WHITE_FILL
        pct = count / total_fac if total_fac else 0
        _cell(ws, r, 1, field, fill=fill)
        _cell(ws, r, 2, count, fill=fill, align="center")
        pct_cell = ws.cell(row=r, column=3, value=pct)
        pct_cell.number_format = "0%"
        pct_cell.fill = GOOD_FILL if pct > 0.7 else (MED_FILL if pct > 0.4 else BAD_FILL)
        pct_cell.alignment = Alignment(horizontal="center")

    _border_range(ws, 2, 8, 1, 5)
    _border_range(ws, 12, 12 + len(faculty_metrics) - 1, 1, 3)
    _autofit(ws)


def write_faculty_sheet(wb, stats):
    ws = wb.create_sheet("Faculty Profiles")
    ws.freeze_panes = "A3"

    _header(ws, 1, 1, "Faculty Directory", fill=HEADER_FILL, size=13)
    ws.merge_cells("A1:H1")
    ws.row_dimensions[1].height = 28

    headers = ["Name", "Email", "Office", "Research Interests", "Courses Taught", "Awards", "Education", "Websites"]
    for i, h in enumerate(headers):
        _header(ws, 2, i + 1, h, fill=SUBHEADER_FILL)

    for i, f in enumerate(sorted(stats["faculty"], key=lambda x: x.get("name", ""))):
        r = 3 + i
        fill = ALT_FILL if i % 2 == 0 else WHITE_FILL
        _cell(ws, r, 1, f.get("name", ""), fill=fill, bold=True)
        _cell(ws, r, 2, f.get("email", ""), fill=fill)
        _cell(ws, r, 3, f.get("office", ""), fill=fill)
        _cell(ws, r, 4, "; ".join(f.get("research_interests", [])[:3]), fill=fill)
        _cell(ws, r, 5, "; ".join(f.get("courses_taught", [])), fill=fill)
        _cell(ws, r, 6, "; ".join(f.get("awards", [])[:2]), fill=fill)
        _cell(ws, r, 7, f.get("education", [""])[0] if f.get("education") else "", fill=fill)
        _cell(ws, r, 8, len(f.get("websites", [])), fill=fill, align="center")

    _border_range(ws, 2, 2 + len(stats["faculty"]), 1, len(headers))
    _autofit(ws)


def write_eval_sheet(wb, eval_results):
    ws = wb.create_sheet("Evaluation Metrics")
    ws.freeze_panes = "A3"

    _header(ws, 1, 1, "RAG Pipeline — Evaluation Results", fill=HEADER_FILL, size=13)
    ws.merge_cells("A1:D1")
    ws.row_dimensions[1].height = 28

    if not eval_results:
        ws.cell(row=3, column=1, value="No evaluation results found. Run: python pipeline.py --evaluate")
        return

    _header(ws, 2, 1, "Metric", fill=SUBHEADER_FILL)
    _header(ws, 2, 2, "Score", fill=SUBHEADER_FILL)
    _header(ws, 2, 3, "Interpretation", fill=SUBHEADER_FILL)
    _header(ws, 2, 4, "Details", fill=SUBHEADER_FILL)

    metric_info = {
        "faithfulness": ("Faithfulness", "Are answers grounded in retrieved context?"),
        "answer_relevancy": ("Answer Relevancy", "Does the answer address the question?"),
        "context_precision": ("Context Precision", "Are retrieved chunks relevant?"),
        "context_recall": ("Context Recall", "Are all relevant chunks retrieved?"),
        "answer_correctness": ("Answer Correctness", "Is the answer factually correct?"),
    }

    row = 3
    metrics = eval_results.get("metrics", eval_results) if isinstance(eval_results, dict) else {}

    for key, (label, interp) in metric_info.items():
        score = metrics.get(key)
        if score is None:
            continue
        fill = GOOD_FILL if score >= 0.7 else (MED_FILL if score >= 0.5 else BAD_FILL)
        _cell(ws, row, 1, label, bold=True)
        score_cell = ws.cell(row=row, column=2, value=score)
        score_cell.number_format = "0.000"
        score_cell.fill = fill
        score_cell.alignment = Alignment(horizontal="center")
        _cell(ws, row, 3, interp)
        _cell(ws, row, 4, "Good (≥0.7)" if score >= 0.7 else ("Fair (≥0.5)" if score >= 0.5 else "Needs work (<0.5)"))
        row += 1

    if eval_results.get("per_query"):
        row += 1
        _header(ws, row, 1, "Per-Query Results", fill=SUBHEADER_FILL)
        ws.merge_cells(f"A{row}:D{row}")
        row += 1
        _header(ws, row, 1, "Query", fill=SUBHEADER_FILL)
        _header(ws, row, 2, "Faithfulness", fill=SUBHEADER_FILL)
        _header(ws, row, 3, "Relevancy", fill=SUBHEADER_FILL)
        _header(ws, row, 4, "Answer", fill=SUBHEADER_FILL)
        row += 1
        for i, q in enumerate(eval_results["per_query"][:20]):
            fill = ALT_FILL if i % 2 == 0 else WHITE_FILL
            _cell(ws, row, 1, q.get("query", "")[:80], fill=fill)
            for j, key in enumerate(["faithfulness", "answer_relevancy", "answer_correctness"]):
                val = q.get(key)
                c = ws.cell(row=row, column=2 + j, value=val)
                if val is not None:
                    c.number_format = "0.000"
                    c.fill = GOOD_FILL if val >= 0.7 else (MED_FILL if val >= 0.5 else BAD_FILL)
                    c.alignment = Alignment(horizontal="center")
            row += 1

    _border_range(ws, 2, row - 1, 1, 4)
    _autofit(ws)


def write_latency_sheet(wb, logs):
    ws = wb.create_sheet("Latency & Performance")
    ws.freeze_panes = "A3"

    _header(ws, 1, 1, "Pipeline Latency Analysis", fill=HEADER_FILL, size=13)
    ws.merge_cells("A1:F1")
    ws.row_dimensions[1].height = 28

    if not logs:
        ws.cell(row=3, column=1, value="No latency data found. Run the chat pipeline first.")
        return

    total_ms = [l.get("total_ms", 0) for l in logs if l.get("total_ms")]
    plan_ms = [l.get("planner_ms", 0) for l in logs if l.get("planner_ms")]
    ret_ms = [l.get("retrieval_ms", 0) for l in logs if l.get("retrieval_ms")]
    gen_ms = [l.get("generation_ms", 0) for l in logs if l.get("generation_ms")]
    crit_ms = [l.get("critic_ms", 0) for l in logs if l.get("critic_ms")]

    def stats(vals):
        if not vals:
            return 0, 0, 0, 0
        return round(sum(vals) / len(vals)), min(vals), max(vals), sorted(vals)[int(len(vals) * 0.95)]

    _header(ws, 2, 1, "Phase", fill=SUBHEADER_FILL)
    _header(ws, 2, 2, "Avg (ms)", fill=SUBHEADER_FILL)
    _header(ws, 2, 3, "Min (ms)", fill=SUBHEADER_FILL)
    _header(ws, 2, 4, "Max (ms)", fill=SUBHEADER_FILL)
    _header(ws, 2, 5, "P95 (ms)", fill=SUBHEADER_FILL)
    _header(ws, 2, 6, "Target Met?", fill=SUBHEADER_FILL)

    phases = [
        ("Total Pipeline", total_ms, 2000),
        ("Planner Agent", plan_ms, 500),
        ("Retrieval", ret_ms, 500),
        ("Executor Agent", gen_ms, 800),
        ("Critic Agent", crit_ms, 400),
    ]

    for i, (phase, vals, target) in enumerate(phases):
        r = 3 + i
        avg, mn, mx, p95 = stats(vals)
        fill = ALT_FILL if i % 2 == 0 else WHITE_FILL
        _cell(ws, r, 1, phase, fill=fill, bold=True)
        _cell(ws, r, 2, avg, fill=fill, align="center")
        _cell(ws, r, 3, mn, fill=fill, align="center")
        _cell(ws, r, 4, mx, fill=fill, align="center")
        _cell(ws, r, 5, p95, fill=fill, align="center")
        met = avg <= target
        c = ws.cell(row=r, column=6, value="✓ Yes" if met else "✗ No")
        c.fill = GOOD_FILL if met else BAD_FILL
        c.alignment = Alignment(horizontal="center")
        c.font = Font(bold=True)

    if len(logs) > 1:
        row = 10
        _header(ws, row, 1, "Query Log (Last 50)", fill=SUBHEADER_FILL)
        ws.merge_cells(f"A{row}:F{row}")
        row += 1
        _header(ws, row, 1, "Query", fill=SUBHEADER_FILL)
        _header(ws, row, 2, "Total ms", fill=SUBHEADER_FILL)
        _header(ws, row, 3, "Plan ms", fill=SUBHEADER_FILL)
        _header(ws, row, 4, "Retrieve ms", fill=SUBHEADER_FILL)
        _header(ws, row, 5, "Generate ms", fill=SUBHEADER_FILL)
        _header(ws, row, 6, "Critic ms", fill=SUBHEADER_FILL)
        row += 1
        for i, log in enumerate(logs[-50:]):
            fill = ALT_FILL if i % 2 == 0 else WHITE_FILL
            _cell(ws, row, 1, log.get("query", "")[:60], fill=fill)
            t = log.get("total_ms", 0)
            c = ws.cell(row=row, column=2, value=t)
            c.fill = GOOD_FILL if t <= 2000 else BAD_FILL
            c.alignment = Alignment(horizontal="center")
            _cell(ws, row, 3, log.get("planner_ms", ""), fill=fill, align="center")
            _cell(ws, row, 4, log.get("retrieval_ms", ""), fill=fill, align="center")
            _cell(ws, row, 5, log.get("generation_ms", ""), fill=fill, align="center")
            _cell(ws, row, 6, log.get("critic_ms", ""), fill=fill, align="center")
            row += 1

    _border_range(ws, 2, 7, 1, 6)
    _autofit(ws)


def write_robustness_sheet(wb, rob):
    ws = wb.create_sheet("Robustness Tests")
    ws.freeze_panes = "A3"

    _header(ws, 1, 1, "Guardrails Robustness Test Results", fill=HEADER_FILL, size=13)
    ws.merge_cells("A1:E1")
    ws.row_dimensions[1].height = 28

    if not rob:
        ws.cell(row=3, column=1, value="No robustness results. Run: python pipeline.py --robustness")
        return

    rate = rob.get("pass_rate", 0)
    passed = rob.get("passed", 0)
    total = rob.get("total", 0)

    _cell(ws, 3, 1, "Overall Pass Rate", bold=True)
    c = ws.cell(row=3, column=2, value=rate)
    c.number_format = "0%"
    c.fill = GOOD_FILL if rate >= 0.8 else (MED_FILL if rate >= 0.6 else BAD_FILL)
    c.alignment = Alignment(horizontal="center")
    c.font = Font(bold=True, size=12)
    _cell(ws, 3, 3, f"{passed}/{total} tests passed")

    _header(ws, 5, 1, "Query", fill=SUBHEADER_FILL)
    _header(ws, 5, 2, "Expected", fill=SUBHEADER_FILL)
    _header(ws, 5, 3, "Got", fill=SUBHEADER_FILL)
    _header(ws, 5, 4, "Confidence", fill=SUBHEADER_FILL)
    _header(ws, 5, 5, "Result", fill=SUBHEADER_FILL)

    for i, test in enumerate(rob.get("results", [])):
        r = 6 + i
        fill = ALT_FILL if i % 2 == 0 else WHITE_FILL
        match = test.get("match", False)
        _cell(ws, r, 1, test.get("query", "")[:80], fill=fill)
        _cell(ws, r, 2, test.get("expected", ""), fill=fill, align="center")
        _cell(ws, r, 3, test.get("intent", ""), fill=fill, align="center")
        conf = test.get("confidence", 0)
        c = ws.cell(row=r, column=4, value=conf)
        c.number_format = "0.00"
        c.alignment = Alignment(horizontal="center")
        c.fill = fill
        result_cell = ws.cell(row=r, column=5, value="✓ PASS" if match else "✗ FAIL")
        result_cell.fill = GOOD_FILL if match else BAD_FILL
        result_cell.alignment = Alignment(horizontal="center")
        result_cell.font = Font(bold=True)

    _border_range(ws, 5, 5 + len(rob.get("results", [])), 1, 5)
    _autofit(ws)


def run(output_path=None):
    if not HAS_OPENPYXL:
        print("openpyxl not installed. Run: pip install openpyxl")
        return

    print("  EXPORT: Generating Excel results")

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    stats = load_dataset_stats()
    if stats:
        print("Writing dataset overview...")
        write_dataset_sheet(wb, stats)
        write_faculty_sheet(wb, stats)
    else:
        print("Dataset not found, skipping dataset sheets.")

    eval_results = load_eval_results()
    print(f"Writing evaluation metrics {'(found)' if eval_results else '(no data yet)'}...")
    write_eval_sheet(wb, eval_results)

    logs = load_latency_log()
    print(f"Writing latency data ({len(logs)} entries)...")
    write_latency_sheet(wb, logs)

    rob = load_robustness_results()
    print(f"Writing robustness results {'(found)' if rob else '(no data yet)'}...")
    write_robustness_sheet(wb, rob)

    if output_path is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            f"ub_cse_rag_results_{ts}.xlsx"
        )

    wb.save(output_path)
    print(f"\n  Saved: {output_path}")
    return output_path

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=None, help="Output Excel file path")
    args = parser.parse_args()
    run(output_path=args.output)