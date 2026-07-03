# -*- coding: utf-8 -*-
"""
PDF成绩单解析模块 - 支持中国大学常见的三栏流式布局

三栏流式布局规则:
  第1栏从上到下 → 第2栏从上到下 → 第3栏从上到下
  学期标题一旦出现持续有效，直到遇到下一个学期标题
"""
import pdfplumber
import re
from collections import OrderedDict


def extract_courses(pdf_path, lang='cn'):
    """
    从PDF成绩单中提取所有课程及其学期。

    Args:
        pdf_path: PDF文件路径
        lang: 'cn' 中文成绩单, 'en' 英文成绩单

    Returns:
        list of dict: [{
            'name': 课程名,
            'category': 课程类别,
            'score': 成绩,
            'credit': 学分,
            'semester': 学期 (格式: '2022-2023-1')
        }]
    """
    if lang == 'cn':
        return _extract_cn(pdf_path)
    else:
        return _extract_en(pdf_path)


def _extract_cn(pdf_path):
    """提取中文成绩单"""
    # Step 1: 提取所有单词及其坐标
    all_words = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            words = page.extract_words(
                x_tolerance=3, y_tolerance=3,
                keep_blank_chars=True, use_text_flow=True
            )
            for w in words:
                w['page'] = page_num
                all_words.append(w)

    if not all_words:
        return []

    # Step 2: 确定三栏边界
    min_x = min(w['x0'] for w in all_words)
    max_x = max(w['x1'] for w in all_words)
    page_w = max_x - min_x
    col1_end = min_x + page_w * 0.35
    col2_end = min_x + page_w * 0.68

    # Step 3: 按页和栏分组
    pages = {}
    for w in all_words:
        p = w['page']
        xc = (w['x0'] + w['x1']) / 2
        if xc < col1_end:
            col = 1
        elif xc < col2_end:
            col = 2
        else:
            col = 3

        key = (p, col)
        if key not in pages:
            pages[key] = []
        pages[key].append(w)

    # Step 4: 构建流式阅读顺序
    # Page 0: col1→col2→col3, Page 1: col1→col2→col3
    max_page = max(p for p, _ in pages.keys())
    reading_order = []
    for page_num in range(max_page + 1):
        for col_num in [1, 2, 3]:
            key = (page_num, col_num)
            if key in pages:
                reading_order.append(key)

    # Step 5: 按阅读顺序提取课程和学期标题
    courses = []
    current_semester = None

    for key in reading_order:
        words = pages[key]
        # 按y坐标分行
        lines = _group_into_lines(words)

        for y, line_words in lines:
            line_text = ' '.join(w['text'] for w in line_words)

            # 跳过无关行
            if _is_skip_line_cn(line_text):
                continue

            # 检测学期标题
            sem_match = re.search(r'(\d{4}-\d{4})学年\s+第(\d)学期', line_text)
            if sem_match:
                current_semester = f"{sem_match.group(1)}-{sem_match.group(2)}"
                # 同一行可能还有课程数据（溢出位置的课程与标题同行）
                # 检查标题后是否还有课程数据
                after_header = line_text[sem_match.end():].strip()
                course = _parse_course_line_cn(after_header)
                if course and current_semester:
                    course['semester'] = current_semester
                    courses.append(course)
                continue

            # 尝试解析课程行
            course = _parse_course_line_cn(line_text)
            if course and current_semester:
                course['semester'] = current_semester
                courses.append(course)

    # Step 6: 合并跨行课程名
    courses = _merge_wrapped_courses(courses)

    return courses


def _extract_en(pdf_path):
    """提取英文成绩单"""
    all_words = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            words = page.extract_words(
                x_tolerance=3, y_tolerance=3,
                keep_blank_chars=True, use_text_flow=True
            )
            for w in words:
                w['page'] = page_num
                all_words.append(w)

    if not all_words:
        return []

    min_x = min(w['x0'] for w in all_words)
    max_x = max(w['x1'] for w in all_words)
    page_w = max_x - min_x
    col1_end = min_x + page_w * 0.35
    col2_end = min_x + page_w * 0.68

    pages = {}
    for w in all_words:
        p = w['page']
        xc = (w['x0'] + w['x1']) / 2
        if xc < col1_end:
            col = 1
        elif xc < col2_end:
            col = 2
        else:
            col = 3
        key = (p, col)
        if key not in pages:
            pages[key] = []
        pages[key].append(w)

    max_page = max(p for p, _ in pages.keys())
    reading_order = []
    for page_num in range(max_page + 1):
        for col_num in [1, 2, 3]:
            key = (page_num, col_num)
            if key in pages:
                reading_order.append(key)

    courses = []
    current_semester = None

    for key in reading_order:
        words = pages[key]
        lines = _group_into_lines(words)

        for y, line_words in lines:
            line_text = ' '.join(w['text'] for w in line_words)

            if _is_skip_line_en(line_text):
                continue

            sem_match = re.search(r'(\d{4}-\d{4}),\s*(\d)(?:st|nd|rd|th)\s+Semester', line_text)
            if sem_match:
                current_semester = f"{sem_match.group(1)}-{sem_match.group(2)}"
                after_header = line_text[sem_match.end():].strip()
                course = _parse_course_line_en(after_header)
                if course and current_semester:
                    course['semester'] = current_semester
                    courses.append(course)
                continue

            course = _parse_course_line_en(line_text)
            if course and current_semester:
                course['semester'] = current_semester
                courses.append(course)

    courses = _merge_wrapped_courses(courses)
    return courses


def _group_into_lines(words, y_tolerance=5):
    """将单词按y坐标分组成行"""
    sorted_words = sorted(words, key=lambda w: (round(w['top'], 1), w['x0']))
    lines = []
    current_line = []
    current_y = None
    for w in sorted_words:
        wy = round(w['top'], 1)
        if current_y is None or abs(wy - current_y) <= y_tolerance:
            current_line.append(w)
            if current_y is None:
                current_y = wy
        else:
            lines.append((current_y, current_line))
            current_line = [w]
            current_y = wy
    if current_line:
        lines.append((current_y, current_line))
    return lines


def _is_skip_line_cn(line_text):
    """判断中文成绩单中应跳过的行"""
    skip_patterns = [
        '苏州大学', '姓名:', '学号:', '学院', '专业:', '层次:', '学制:',
        '已修总学分', '平均学分绩点', '备注：', '以下空白',
        '课 程 课程性质 成绩 学分 绩点',
        '契契约约',
    ]
    for pat in skip_patterns:
        if pat in line_text:
            return True
    # 纯空白或只有数字/符号的行
    if not line_text.strip():
        return True
    return False


def _is_skip_line_en(line_text):
    """判断英文成绩单中应跳过的行"""
    skip_patterns = [
        'Soochow University', 'Name:', 'Student ID:', 'School',
        'Major:', 'Degree:', 'Program Length:',
        'Finished Credits', 'Overall GPA', 'Note:',
        'End of Report', '契契约约',
        'Course Title Course Category Score Credit',
        'Grade Point',
    ]
    for pat in skip_patterns:
        if pat in line_text:
            return True
    if not line_text.strip():
        return True
    return False


# 中文课程类别关键词
CN_CATEGORIES = [
    '专业必修课程', '专业选修课程', '公共基础课程',
    '通识选修课程', '通识基础课程', '大类基础课程',
    '新生研讨课程', '跨专业选修课程',
]

# 英文课程类别关键词
EN_CATEGORIES = [
    'Major Core', 'Major Elective', 'General Basic',
    'General Elective', 'Major Basic', 'Freshman Seminar',
]


def _parse_course_line_cn(line_text):
    """从一行中文文本中解析课程信息"""
    if not line_text or len(line_text) < 5:
        return None

    # 尝试匹配模式: [课程名] [类别] [成绩] [学分] [绩点]
    # 课程类别在已知列表中查找
    for cat in CN_CATEGORIES:
        if cat in line_text:
            idx = line_text.find(cat)
            name = line_text[:idx].strip().rstrip('*#△ ').strip()
            after = line_text[idx + len(cat):].strip()

            # 解析 after 部分: [成绩] [学分] [绩点]
            parts = after.split()
            if len(parts) >= 2:
                score = parts[0].strip()
                credit = parts[1].strip()
                # 清理成绩和学分格式
                if score.endswith('.0'):
                    score = score[:-2]
                if credit.endswith('.0'):
                    credit = credit[:-2]
                return {
                    'name': name,
                    'category': cat,
                    'score': score,
                    'credit': credit,
                }

    return None


def _parse_course_line_en(line_text):
    """从一行英文文本中解析课程信息"""
    if not line_text or len(line_text) < 5:
        return None

    for cat in EN_CATEGORIES:
        if cat in line_text:
            idx = line_text.rfind(cat)  # 从右边找，避免课程名中包含类别名
            name = line_text[:idx].strip().rstrip('*#').strip()
            after = line_text[idx + len(cat):].strip()

            parts = after.split()
            if len(parts) >= 2:
                score = parts[0].strip()
                credit = parts[1].strip()
                if score.endswith('.0'):
                    score = score[:-2]
                if credit.endswith('.0'):
                    credit = credit[:-2]
                return {
                    'name': name,
                    'category': cat,
                    'score': score,
                    'credit': credit,
                }

    return None


def _merge_wrapped_courses(courses):
    """合并跨行拆分的课程名"""
    if not courses:
        return courses

    merged = []
    pending = None

    for c in courses:
        # 如果当前条目没有category（说明是上一门课的名称延续）
        if not c.get('category'):
            if pending:
                pending['name'] += c['name']
            continue

        if pending:
            merged.append(pending)

        pending = c

    if pending:
        merged.append(pending)

    return merged


def get_semester_summary(courses):
    """按学期汇总课程"""
    summary = OrderedDict()
    sem_order = ['2022-2023-1', '2022-2023-2', '2023-2024-1', '2023-2024-2',
                 '2024-2025-1', '2024-2025-2', '2025-2026-1', '2025-2026-2']

    for sem in sem_order:
        sem_courses = [c for c in courses if c.get('semester') == sem]
        if sem_courses:
            summary[sem] = sem_courses

    # 添加任何不在预设列表中的学期
    for c in courses:
        sem = c.get('semester', '')
        if sem and sem not in summary:
            summary[sem] = [c]

    return summary
