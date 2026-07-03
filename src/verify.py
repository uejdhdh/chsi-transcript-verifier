# -*- coding: utf-8 -*-
"""
验证模块 - 对照PDF原始成绩单与学信网上传版Excel
"""
import sys
import os
import json
import xlrd
from collections import defaultdict

# Add parent to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.extract_pdf import extract_courses, get_semester_summary


def read_excel_courses(excel_path, lang='cn'):
    """
    读取学信网上传版Excel文件中的课程数据。

    Args:
        excel_path: Excel文件路径 (.xls 或 .xlsx)
        lang: 'cn' 中文版, 'bilingual' 中英双语版

    Returns:
        list of dict: 课程数据
    """
    wb = xlrd.open_workbook(excel_path)
    sheet = wb.sheets()[0]

    courses = []

    if lang == 'bilingual':
        # 中英双语版: 13列
        # 中文课程名(0), 英文课程名(1), 中文分数(2), 英文分数(3),
        # 中文学分(4), 英文学分(5), 中文学时(6), 英文学时(7),
        # 中文学时单位(8), 英文学时单位(9), 中文课程类别(10),
        # 英文课程类别(11), 中文学期(12)
        for i in range(1, sheet.nrows):
            name = str(sheet.cell_value(i, 0)).strip()
            if not name:
                continue
            courses.append({
                'name': name,
                'score': _clean_score(str(sheet.cell_value(i, 2)).strip()),
                'credit': _clean_score(str(sheet.cell_value(i, 4)).strip()),
                'category': str(sheet.cell_value(i, 10)).strip(),
                'semester': str(sheet.cell_value(i, 12)).strip(),
                'row': i + 1,
            })
    else:
        # 中文版: 7列
        # 课程名(0), 分数(1), 学分(2), 学时(3), 学时单位(4), 课程类别(5), 学期(6)
        for i in range(1, sheet.nrows):
            name = str(sheet.cell_value(i, 0)).strip()
            if not name:
                continue
            courses.append({
                'name': name,
                'score': _clean_score(str(sheet.cell_value(i, 1)).strip()),
                'credit': _clean_score(str(sheet.cell_value(i, 2)).strip()),
                'category': str(sheet.cell_value(i, 5)).strip(),
                'semester': str(sheet.cell_value(i, 6)).strip(),
                'row': i + 1,
            })

    return courses


def _clean_score(val):
    """清理分数/学分格式"""
    if val.endswith('.0'):
        return val[:-2]
    return val


def compare(pdf_courses, excel_courses):
    """
    逐项对照PDF和Excel中的课程。

    Returns:
        dict: {
            'errors': list of error dicts,
            'warnings': list of warning dicts,
            'summary': semester-by-semester summary
        }
    """
    errors = []
    warnings = []

    # 建立Excel课程查找表（模糊匹配）
    excel_lookup = {}
    for c in excel_courses:
        excel_lookup[c['name']] = c

    # PDF到Excel的匹配
    matched_excel = set()

    for pdf_c in pdf_courses:
        pdf_name = pdf_c.get('name', '')
        pdf_sem = pdf_c.get('semester', '')
        pdf_score = str(pdf_c.get('score', ''))
        pdf_credit = str(pdf_c.get('credit', ''))
        pdf_cat = pdf_c.get('category', '')

        # 精确匹配或模糊匹配
        excel_c = excel_lookup.get(pdf_name)
        if not excel_c:
            for ename, ec in excel_lookup.items():
                if pdf_name in ename or ename in pdf_name:
                    excel_c = ec
                    break

        if not excel_c:
            errors.append({
                'type': 'missing',
                'course': pdf_name,
                'pdf_semester': pdf_sem,
                'message': f'PDF中有「{pdf_name}」({pdf_sem})，但Excel中找不到',
            })
            continue

        matched_excel.add(excel_c['name'])

        # 检查学期
        if excel_c['semester'] != pdf_sem:
            errors.append({
                'type': 'semester',
                'course': pdf_name,
                'pdf_value': pdf_sem,
                'excel_value': excel_c['semester'],
                'message': f'学期错误: 「{pdf_name}」→ PDF={pdf_sem}, Excel={excel_c["semester"]}',
            })

        # 检查成绩
        ex_score = _clean_score(str(excel_c['score']))
        if ex_score != pdf_score:
            errors.append({
                'type': 'score',
                'course': pdf_name,
                'pdf_value': pdf_score,
                'excel_value': excel_c['score'],
                'message': f'成绩错误: 「{pdf_name}」→ PDF={pdf_score}, Excel={excel_c["score"]}',
            })

        # 检查学分
        ex_credit = _clean_score(str(excel_c['credit']))
        if ex_credit != pdf_credit:
            errors.append({
                'type': 'credit',
                'course': pdf_name,
                'pdf_value': pdf_credit,
                'excel_value': excel_c['credit'],
                'message': f'学分错误: 「{pdf_name}」→ PDF={pdf_credit}, Excel={excel_c["credit"]}',
            })

        # 检查类别
        if excel_c['category'] != pdf_cat:
            errors.append({
                'type': 'category',
                'course': pdf_name,
                'pdf_value': pdf_cat,
                'excel_value': excel_c['category'],
                'message': f'类别错误: 「{pdf_name}」→ PDF={pdf_cat}, Excel={excel_c["category"]}',
            })

    # 检查Excel中多余的课程
    for ename in excel_lookup:
        if ename not in matched_excel:
            ec = excel_lookup[ename]
            warnings.append({
                'type': 'extra',
                'course': ename,
                'excel_semester': ec['semester'],
                'message': f'Excel中多余课程: 「{ename}」，PDF中不存在',
            })

    # 按学期汇总
    pdf_summary = get_semester_summary(pdf_courses)
    excel_summary = defaultdict(list)
    for c in excel_courses:
        excel_summary[c['semester']].append(c)

    return {
        'errors': errors,
        'warnings': warnings,
        'pdf_summary': {s: len(cs) for s, cs in pdf_summary.items()},
        'excel_summary': {s: len(cs) for s, cs in excel_summary.items()},
        'total_pdf': len(pdf_courses),
        'total_excel': len(excel_courses),
    }


def print_report(result):
    """打印可读的验证报告"""
    print("=" * 70)
    print("  学信网成绩单验证报告")
    print("=" * 70)
    print(f"  PDF原始成绩单: {result['total_pdf']}门课程")
    print(f"  学信网Excel:   {result['total_excel']}门课程")
    print()

    # 各学期数量对比
    all_sems = sorted(set(list(result['pdf_summary'].keys()) +
                          list(result['excel_summary'].keys())))
    for sem in all_sems:
        pdf_n = result['pdf_summary'].get(sem, 0)
        ex_n = result['excel_summary'].get(sem, 0)
        ok = "✓" if pdf_n == ex_n else "✗"
        print(f"  [{sem}] PDF={pdf_n}门, Excel={ex_n}门 {ok}")

    errors = result['errors']
    warnings = result['warnings']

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


def main():
    import argparse

    parser = argparse.ArgumentParser(description='学信网成绩单验证工具')
    parser.add_argument('--pdf', required=True, help='PDF成绩单路径')
    parser.add_argument('--excel', required=True, help='学信网上传版Excel路径')
    parser.add_argument('--lang', default='cn',
                        choices=['cn', 'en', 'bilingual'],
                        help='语言版本 (cn/en/bilingual)')
    parser.add_argument('--json', action='store_true',
                        help='输出JSON格式报告')
    args = parser.parse_args()

    pdf_courses = extract_courses(args.pdf, lang='cn' if args.lang != 'en' else 'en')
    excel_courses = read_excel_courses(
        args.excel,
        lang='bilingual' if args.lang == 'bilingual' else 'cn'
    )

    result = compare(pdf_courses, excel_courses)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        ok = print_report(result)
        sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
