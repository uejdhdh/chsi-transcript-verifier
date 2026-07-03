# -*- coding: utf-8 -*-
"""
修正模块 - 根据PDF三栏流式布局规则自动修正Excel中的学期划分
"""
import sys
import os
import xlrd
from xlwt import Workbook, easyxf
from copy import deepcopy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.extract_pdf import extract_courses
from src.verify import read_excel_courses, compare


def fix_semesters(pdf_path, excel_path, output_path=None):
    """
    根据PDF成绩单自动修正Excel中的学期划分错误。

    Args:
        pdf_path: PDF成绩单路径
        excel_path: 需要修正的Excel路径
        output_path: 输出路径（默认覆盖原文件）

    Returns:
        dict: 修正报告
    """
    if output_path is None:
        output_path = excel_path

    # 1. 从PDF提取正确的课程-学期映射
    pdf_courses = extract_courses(pdf_path, lang='cn')
    pdf_sem_map = {}
    for c in pdf_courses:
        name = c.get('name', '')
        sem = c.get('semester', '')
        if name and sem:
            pdf_sem_map[name] = sem

    # 2. 读取Excel
    wb = xlrd.open_workbook(excel_path)
    sheet = wb.sheets()[0]

    # 判断Excel类型 (7列中文版 vs 13列双语版)
    is_bilingual = (sheet.ncols >= 13)
    sem_col = 12 if is_bilingual else 6

    # 3. 读取所有数据
    rows = []
    for i in range(sheet.nrows):
        row = []
        for j in range(sheet.ncols):
            row.append({
                'value': sheet.cell_value(i, j),
                'type': sheet.cell_type(i, j),
            })
        rows.append(row)

    # 4. 应用修正
    fixes = []
    for i in range(1, len(rows)):
        name_cell = rows[i][0]
        course_name = str(name_cell['value']).strip()

        if not course_name:
            continue

        # 精确匹配或模糊匹配PDF中的课程
        correct_sem = pdf_sem_map.get(course_name)
        if not correct_sem:
            for pdf_name, pdf_sem in pdf_sem_map.items():
                if course_name in pdf_name or pdf_name in course_name:
                    correct_sem = pdf_sem
                    break

        if not correct_sem:
            continue

        old_sem = str(rows[i][sem_col]['value']).strip()
        if old_sem != correct_sem:
            rows[i][sem_col]['value'] = correct_sem
            fixes.append({
                'course': course_name,
                'old_semester': old_sem,
                'new_semester': correct_sem,
                'row': i + 1,
            })

    # 5. 写入修正后的Excel
    out_wb = Workbook(encoding='utf-8')
    out_ws = out_wb.add_sheet('分学期', cell_overwrite_ok=True)

    # 样式
    header_style = easyxf(
        'font: name 宋体, bold on, height 220;'
        'alignment: horiz center, vert center;'
        'border: left thin, right thin, top thin, bottom thin;'
    )
    data_style = easyxf(
        'font: name 宋体, height 200;'
        'alignment: horiz center, vert center;'
        'border: left thin, right thin, top thin, bottom thin;'
    )
    name_style = easyxf(
        'font: name 宋体, height 200;'
        'alignment: horiz left, vert center, wrap on;'
        'border: left thin, right thin, top thin, bottom thin;'
    )

    # 列宽
    if is_bilingual:
        widths = [5500, 11000, 3000, 3000, 2500, 2500, 2500, 2500, 3000, 3000, 4500, 6000, 4500]
    else:
        widths = [6000, 3000, 3000, 3000, 3000, 4000, 6000]

    for i, w in enumerate(widths):
        out_ws.col(i).width = w

    for row_idx, row in enumerate(rows):
        for col_idx, cell in enumerate(row):
            val = cell['value']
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
        'fixes': fixes,
        'total_fixes': len(fixes),
        'output_path': output_path,
    }


def print_fix_report(report):
    """打印修正报告"""
    print("=" * 70)
    print("  学期划分自动修正报告")
    print("=" * 70)

    if report['total_fixes'] == 0:
        print("\n  ✅ 未发现需要修正的学期错误。")
        return

    print(f"\n  共修正 {report['total_fixes']} 门课程的学期:")
    print(f"  {'─' * 60}")
    for f in report['fixes']:
        print(f"  Row {f['row']}: {f['course']}")
        print(f"    {f['old_semester']} → {f['new_semester']}")
    print(f"\n  已保存至: {report['output_path']}")


def main():
    import argparse

    parser = argparse.ArgumentParser(description='学信网成绩单学期修正工具')
    parser.add_argument('--pdf', required=True, help='PDF成绩单路径')
    parser.add_argument('--excel', required=True, help='需要修正的Excel路径')
    parser.add_argument('--output', help='输出路径（默认覆盖原文件）')
    parser.add_argument('--dry-run', action='store_true',
                        help='仅显示将要修改的内容，不实际修改')
    args = parser.parse_args()

    if args.dry_run:
        pdf_courses = extract_courses(args.pdf, lang='cn')
        excel_courses = read_excel_courses(
            args.excel,
            lang='bilingual' if args.excel.lower().endswith('english') else 'cn'
        )
        result = compare(pdf_courses, excel_courses)
        sem_errors = [e for e in result['errors'] if e['type'] == 'semester']
        print(f"将修正 {len(sem_errors)} 门课程:")
        for e in sem_errors:
            print(f"  {e['course']}: {e['excel_value']} → {e['pdf_value']}")
    else:
        report = fix_semesters(args.pdf, args.excel, args.output)
        print_fix_report(report)


if __name__ == '__main__':
    main()
