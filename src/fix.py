# -*- coding: utf-8 -*-
"""
修正模块 - 根据PDF三栏流式布局规则自动修正Excel中的学期划分

Uses the new universal parser internally for PDF extraction,
while preserving the v1.x argparse CLI for backward compatibility.
"""

from __future__ import annotations

import sys
from typing import Any, Dict, List, Optional

import xlrd
from xlwt import Workbook, easyxf

from src.parser.pdf_parser import PdfParser


# ---------------------------------------------------------------------------
# Core fix logic (adapted to use new parser)
# ---------------------------------------------------------------------------


def fix_semesters(
    pdf_path: str,
    excel_path: str,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Fix semester errors in an Excel file based on PDF ground truth.

    Args:
        pdf_path: Path to the original PDF transcript.
        excel_path: Path to the Excel file to fix.
        output_path: Path for the corrected output (default: overwrite input).

    Returns:
        Report dict with ``fixes`` list, ``total_fixes`` count, and
        ``output_path``.
    """
    if output_path is None:
        output_path = excel_path

    # 1. Extract correct course→semester mapping from PDF
    parser = PdfParser()
    transcript = parser.parse(pdf_path)
    pdf_sem_map: Dict[str, str] = {}
    for c in transcript.courses:
        if c.name and c.semester:
            pdf_sem_map[c.name] = c.semester

    # 2. Read Excel
    wb = xlrd.open_workbook(excel_path)
    sheet = wb.sheets()[0]

    # Determine Excel type
    is_bilingual = sheet.ncols >= 13
    sem_col = 12 if is_bilingual else 6

    # 3. Read all cell data
    rows: List[List[Dict[str, Any]]] = []
    for i in range(sheet.nrows):
        row: List[Dict[str, Any]] = []
        for j in range(sheet.ncols):
            row.append({
                "value": sheet.cell_value(i, j),
                "type": sheet.cell_type(i, j),
            })
        rows.append(row)

    # 4. Apply fixes
    fixes: List[Dict[str, Any]] = []
    for i in range(1, len(rows)):
        name_cell = rows[i][0]
        course_name = str(name_cell["value"]).strip()

        if not course_name:
            continue

        # Exact or fuzzy match
        correct_sem = pdf_sem_map.get(course_name)
        if not correct_sem:
            for pdf_name, pdf_sem in pdf_sem_map.items():
                if course_name in pdf_name or pdf_name in course_name:
                    correct_sem = pdf_sem
                    break

        if not correct_sem:
            continue

        old_sem = str(rows[i][sem_col]["value"]).strip()
        if old_sem != correct_sem:
            rows[i][sem_col]["value"] = correct_sem
            fixes.append({
                "course": course_name,
                "old_semester": old_sem,
                "new_semester": correct_sem,
                "row": i + 1,
            })

    # 5. Write corrected Excel
    out_wb = Workbook(encoding="utf-8")
    out_ws = out_wb.add_sheet("分学期", cell_overwrite_ok=True)

    # Styles
    header_style = easyxf(
        "font: name 宋体, bold on, height 220;"
        "alignment: horiz center, vert center;"
        "border: left thin, right thin, top thin, bottom thin;"
    )
    data_style = easyxf(
        "font: name 宋体, height 200;"
        "alignment: horiz center, vert center;"
        "border: left thin, right thin, top thin, bottom thin;"
    )
    name_style = easyxf(
        "font: name 宋体, height 200;"
        "alignment: horiz left, vert center, wrap on;"
        "border: left thin, right thin, top thin, bottom thin;"
    )

    # Column widths
    if is_bilingual:
        widths = [5500, 11000, 3000, 3000, 2500, 2500, 2500, 2500,
                   3000, 3000, 4500, 6000, 4500]
    else:
        widths = [6000, 3000, 3000, 3000, 3000, 4000, 6000]

    for i, w in enumerate(widths):
        out_ws.col(i).width = w

    for row_idx, row in enumerate(rows):
        for col_idx, cell in enumerate(row):
            val = cell["value"]
            if col_idx in [0, 1] and is_bilingual:
                out_ws.write(row_idx, col_idx, val, name_style)
            elif col_idx == 0:
                out_ws.write(row_idx, col_idx, val, name_style)
            elif row_idx == 0:
                out_ws.write(row_idx, col_idx, val, header_style)
            else:
                out_ws.write(row_idx, col_idx, val, data_style)

    out_wb.save(output_path)

    return {
        "fixes": fixes,
        "total_fixes": len(fixes),
        "output_path": output_path,
    }


# ---------------------------------------------------------------------------
# Report printing
# ---------------------------------------------------------------------------


def print_fix_report(report: Dict[str, Any]) -> None:
    """Print a human-readable fix report.

    Args:
        report: Output from ``fix_semesters()``.
    """
    print("=" * 70)
    print("  学期划分自动修正报告")
    print("=" * 70)

    if report["total_fixes"] == 0:
        print("\n  ✅ 未发现需要修正的学期错误。")
        return

    print(f"\n  共修正 {report['total_fixes']} 门课程的学期:")
    print(f"  {'─' * 60}")
    for f in report["fixes"]:
        print(f"  Row {f['row']}: {f['course']}")
        print(f"    {f['old_semester']} → {f['new_semester']}")
    print(f"\n  已保存至: {report['output_path']}")


# ---------------------------------------------------------------------------
# Legacy CLI (backward compatible)
# ---------------------------------------------------------------------------


def main() -> None:
    """Legacy CLI entry point using argparse.

    Maintains backward compatibility with v1.x usage::

        python src/fix.py --pdf transcript.pdf --excel upload.xls
    """
    import argparse

    from src.verify import compare, read_excel_courses

    parser = argparse.ArgumentParser(description="学信网成绩单学期修正工具")
    parser.add_argument("--pdf", required=True, help="PDF成绩单路径")
    parser.add_argument("--excel", required=True, help="需要修正的Excel路径")
    parser.add_argument("--output", help="输出路径（默认覆盖原文件）")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="仅显示将要修改的内容，不实际修改",
    )
    args = parser.parse_args()

    if args.dry_run:
        # Parse PDF
        pdf_parser_obj = PdfParser()
        transcript = pdf_parser_obj.parse(args.pdf)
        pdf_courses = transcript.to_dicts()

        # Read Excel
        excel_courses = read_excel_courses(
            args.excel,
            lang="bilingual" if args.excel.lower().endswith("english") else "cn",
        )

        result = compare(pdf_courses, excel_courses)
        sem_errors = [e for e in result["errors"] if e["type"] == "semester"]
        print(f"将修正 {len(sem_errors)} 门课程:")
        for e in sem_errors:
            print(f"  {e['course']}: {e['excel_value']} → {e['pdf_value']}")
    else:
        report = fix_semesters(args.pdf, args.excel, args.output)
        print_fix_report(report)


if __name__ == "__main__":
    main()
