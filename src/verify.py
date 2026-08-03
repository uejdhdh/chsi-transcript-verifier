# -*- coding: utf-8 -*-
"""
验证模块 - 对照PDF原始成绩单与学信网上传版Excel

Uses the new universal parser internally for PDF extraction,
while preserving the v1.x argparse CLI for backward compatibility.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional

import xlrd

from src.parser.pdf_parser import PdfParser


# ---------------------------------------------------------------------------
# Excel reading (unchanged from v1.x)
# ---------------------------------------------------------------------------


def read_excel_courses(excel_path: str, lang: str = "cn") -> List[Dict[str, Any]]:
    """Read course data from a CHSI uploaded Excel file.

    Args:
        excel_path: Path to .xls or .xlsx file.
        lang: ``"cn"`` for Chinese (7 columns) or ``"bilingual"`` for
            bilingual format (13 columns).

    Returns:
        List of course dicts with keys: name, score, credit, category,
        semester, row (1-indexed Excel row).
    """
    wb = xlrd.open_workbook(excel_path)
    sheet = wb.sheets()[0]

    courses: List[Dict[str, Any]] = []

    if lang == "bilingual":
        # 中英双语版: 13列
        for i in range(1, sheet.nrows):
            name = str(sheet.cell_value(i, 0)).strip()
            if not name:
                continue
            courses.append({
                "name": name,
                "score": _clean_score(str(sheet.cell_value(i, 2)).strip()),
                "credit": _clean_score(str(sheet.cell_value(i, 4)).strip()),
                "category": str(sheet.cell_value(i, 10)).strip(),
                "semester": str(sheet.cell_value(i, 12)).strip(),
                "row": i + 1,
            })
    else:
        # 中文版: 7列
        for i in range(1, sheet.nrows):
            name = str(sheet.cell_value(i, 0)).strip()
            if not name:
                continue
            courses.append({
                "name": name,
                "score": _clean_score(str(sheet.cell_value(i, 1)).strip()),
                "credit": _clean_score(str(sheet.cell_value(i, 2)).strip()),
                "category": str(sheet.cell_value(i, 5)).strip(),
                "semester": str(sheet.cell_value(i, 6)).strip(),
                "row": i + 1,
            })

    return courses


def _clean_score(val: str) -> str:
    """Strip trailing .0 from score/credit string values."""
    if val.endswith(".0"):
        return val[:-2]
    return val


# ---------------------------------------------------------------------------
# New API: compare using Transcript model
# ---------------------------------------------------------------------------


def compare_transcripts(
    pdf_courses: List[Dict[str, Any]],
    excel_courses: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compare PDF and Excel courses (delegates to ``compare()``).

    Args:
        pdf_courses: List of course dicts from PDF parsing.
        excel_courses: List of course dicts from Excel reading.

    Returns:
        Result dict with ``errors``, ``warnings``, and summary fields.
    """
    return compare(pdf_courses, excel_courses)


# ---------------------------------------------------------------------------
# Core comparison logic (unchanged from v1.x)
# ---------------------------------------------------------------------------


def compare(
    pdf_courses: List[Dict[str, Any]],
    excel_courses: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compare PDF-extracted courses against Excel courses.

    Args:
        pdf_courses: List of course dicts from PDF.
        excel_courses: List of course dicts from Excel.

    Returns:
        Dict with keys: errors, warnings, pdf_summary, excel_summary,
        total_pdf, total_excel.
    """
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    # Build Excel lookup table
    excel_lookup: Dict[str, Dict[str, Any]] = {}
    for c in excel_courses:
        excel_lookup[c["name"]] = c

    matched_excel: set = set()

    for pdf_c in pdf_courses:
        pdf_name = pdf_c.get("name", "")
        pdf_sem = pdf_c.get("semester", "")
        pdf_score = str(pdf_c.get("score", ""))
        pdf_credit = str(pdf_c.get("credit", ""))
        pdf_cat = pdf_c.get("category", "")

        # Exact or fuzzy match
        excel_c = excel_lookup.get(pdf_name)
        if not excel_c:
            for ename, ec in excel_lookup.items():
                if pdf_name in ename or ename in pdf_name:
                    excel_c = ec
                    break

        if not excel_c:
            errors.append({
                "type": "missing",
                "course": pdf_name,
                "pdf_semester": pdf_sem,
                "message": f"PDF中有「{pdf_name}」({pdf_sem})，但Excel中找不到",
            })
            continue

        matched_excel.add(excel_c["name"])

        # Check semester
        if excel_c["semester"] != pdf_sem:
            errors.append({
                "type": "semester",
                "course": pdf_name,
                "pdf_value": pdf_sem,
                "excel_value": excel_c["semester"],
                "message": (
                    f"学期错误: 「{pdf_name}」→ "
                    f"PDF={pdf_sem}, Excel={excel_c['semester']}"
                ),
            })

        # Check score
        ex_score = _clean_score(str(excel_c["score"]))
        if ex_score != pdf_score:
            errors.append({
                "type": "score",
                "course": pdf_name,
                "pdf_value": pdf_score,
                "excel_value": excel_c["score"],
                "message": (
                    f"成绩错误: 「{pdf_name}」→ "
                    f"PDF={pdf_score}, Excel={excel_c['score']}"
                ),
            })

        # Check credit
        ex_credit = _clean_score(str(excel_c["credit"]))
        if ex_credit != pdf_credit:
            errors.append({
                "type": "credit",
                "course": pdf_name,
                "pdf_value": pdf_credit,
                "excel_value": excel_c["credit"],
                "message": (
                    f"学分错误: 「{pdf_name}」→ "
                    f"PDF={pdf_credit}, Excel={excel_c['credit']}"
                ),
            })

        # Check category
        if excel_c["category"] != pdf_cat:
            errors.append({
                "type": "category",
                "course": pdf_name,
                "pdf_value": pdf_cat,
                "excel_value": excel_c["category"],
                "message": (
                    f"类别错误: 「{pdf_name}」→ "
                    f"PDF={pdf_cat}, Excel={excel_c['category']}"
                ),
            })

    # Check for extra courses in Excel
    for ename in excel_lookup:
        if ename not in matched_excel:
            ec = excel_lookup[ename]
            warnings.append({
                "type": "extra",
                "course": ename,
                "excel_semester": ec["semester"],
                "message": f"Excel中多余课程: 「{ename}」，PDF中不存在",
            })

    # Semester summaries
    pdf_summary = _summarize_by_semester(pdf_courses)
    excel_summary: Dict[str, int] = defaultdict(int)
    for c in excel_courses:
        excel_summary[c["semester"]] += 1

    return {
        "errors": errors,
        "warnings": warnings,
        "pdf_summary": pdf_summary,
        "excel_summary": dict(excel_summary),
        "total_pdf": len(pdf_courses),
        "total_excel": len(excel_courses),
    }


def _summarize_by_semester(courses: List[Dict[str, Any]]) -> Dict[str, int]:
    """Count courses per semester in presentation order."""
    from collections import OrderedDict

    sem_order = [
        "2022-2023-1", "2022-2023-2",
        "2023-2024-1", "2023-2024-2",
        "2024-2025-1", "2024-2025-2",
        "2025-2026-1", "2025-2026-2",
    ]

    summary: Dict[str, int] = OrderedDict()
    seen_sems: set = set()

    for sem in sem_order:
        count = sum(1 for c in courses if c.get("semester") == sem)
        if count > 0:
            summary[sem] = count
            seen_sems.add(sem)

    for c in courses:
        sem = c.get("semester", "")
        if sem and sem not in seen_sems:
            summary[sem] = 1
            seen_sems.add(sem)

    return dict(summary)


# ---------------------------------------------------------------------------
# Report printing (unchanged from v1.x)
# ---------------------------------------------------------------------------


def print_report(result: Dict[str, Any]) -> bool:
    """Print a human-readable verification report.

    Args:
        result: Output from ``compare()``.

    Returns:
        True if no errors were found.
    """
    print("=" * 70)
    print("  学信网成绩单验证报告")
    print("=" * 70)
    print(f"  PDF原始成绩单: {result['total_pdf']}门课程")
    print(f"  学信网Excel:   {result['total_excel']}门课程")
    print()

    # Semester-by-semester comparison
    all_sems = sorted(
        set(list(result["pdf_summary"].keys()) + list(result["excel_summary"].keys()))
    )
    for sem in all_sems:
        pdf_n = result["pdf_summary"].get(sem, 0)
        ex_n = result["excel_summary"].get(sem, 0)
        ok = "✓" if pdf_n == ex_n else "✗"
        print(f"  [{sem}] PDF={pdf_n}门, Excel={ex_n}门 {ok}")

    errors = result["errors"]
    warnings = result["warnings"]

    if errors:
        print(f"\n  🔴 发现 {len(errors)} 个错误:")
        for e in errors:
            print(f"     [{e['type']}] {e['message']}")

    if warnings:
        print(f"\n  🟡 发现 {len(warnings)} 个警告:")
        for w in warnings:
            print(f"     {w['message']}")

    if not errors and not warnings:
        print(f"\n  ✅ 全部一致！Excel与原始成绩单完全匹配。")

    print()
    return len(errors) == 0


# ---------------------------------------------------------------------------
# Legacy CLI (backward compatible)
# ---------------------------------------------------------------------------


def main() -> None:
    """Legacy CLI entry point using argparse.

    Maintains backward compatibility with v1.x usage::

        python src/verify.py --pdf transcript.pdf --excel upload.xls
    """
    import argparse

    parser = argparse.ArgumentParser(description="学信网成绩单验证工具")
    parser.add_argument("--pdf", required=True, help="PDF成绩单路径")
    parser.add_argument("--excel", required=True, help="学信网上传版Excel路径")
    parser.add_argument(
        "--lang",
        default="cn",
        choices=["cn", "en", "bilingual"],
        help="语言版本 (cn/en/bilingual)",
    )
    parser.add_argument("--json", action="store_true", help="输出JSON格式报告")
    args = parser.parse_args()

    # Use new parser internally
    pdf_parser_obj = PdfParser(
        lang="cn" if args.lang != "en" else "en"
    )
    transcript = pdf_parser_obj.parse(args.pdf)
    pdf_courses = transcript.to_dicts()

    excel_courses = read_excel_courses(
        args.excel,
        lang="bilingual" if args.lang == "bilingual" else "cn",
    )

    result = compare(pdf_courses, excel_courses)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        ok = print_report(result)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
