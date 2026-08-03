# -*- coding: utf-8 -*-
"""End-to-end integration tests for the full parsing pipeline."""

from __future__ import annotations

from src.parser.layout_detector import detect_columns
from src.parser.row_extractor import filter_noise_lines, group_into_lines
from src.parser.semester_detector import SemesterDetector
from src.parser.field_mapper import FieldMapper


class TestFullPipelineThreeColumn:
    """End-to-end test using synthetic three-column data."""

    def test_detect_and_parse_three_columns(self, synthetic_words_three_column):
        """Full pipeline: detect columns → group → parse semesters + courses."""
        # Step 1: Detect columns
        columns, boundaries, confidence = detect_columns(synthetic_words_three_column)
        assert columns == 3
        assert confidence > 0.5

        # Step 2: Organize words into page/column buckets (simulate)
        pages = {}
        for w in synthetic_words_three_column:
            p = w.get("page", 0)
            xc = (w["x0"] + w["x1"]) / 2
            col = 1
            for ci, (x_start, x_end) in enumerate(boundaries, start=1):
                if x_start <= xc < x_end:
                    col = ci
                    break
            key = (p, col)
            if key not in pages:
                pages[key] = []
            pages[key].append(w)

        # Step 3: Process in column-first order with semester detection
        semester_detector = SemesterDetector()
        mapper = FieldMapper(lang="cn")
        current_semester = None
        courses = []

        for page_num in range(1):  # single page
            for col_num in range(1, columns + 1):
                key = (page_num, col_num)
                if key not in pages:
                    continue

                lines = group_into_lines(pages[key])
                filtered = filter_noise_lines(lines)

                for _y, line_words, line_text in filtered:
                    # Detect semester
                    sem = semester_detector.detect(line_text)
                    if sem:
                        current_semester = sem
                        continue

                    # Map course
                    course = mapper.map_line(line_words, boundaries)
                    if course:
                        course.semester = current_semester
                        course.raw_text = line_text
                        courses.append(course)

        # Verify results
        assert len(courses) >= 4, f"Expected >= 4 courses, got {len(courses)}"

        # All courses should have semester "2022-2023-1" (inherited from header)
        for c in courses:
            assert c.semester == "2022-2023-1", (
                f"Course '{c.name}' has semester '{c.semester}', "
                f"expected '2022-2023-1'"
            )

        # Verify specific courses
        course_names = {c.name for c in courses}
        expected = {"高等数学（一）", "大学英语（一）", "线性代数", "程序设计基础", "体育（一）", "军事理论"}
        assert course_names == expected, f"Missing courses: {expected - course_names}"


class TestFullPipelineSingleColumn:
    """End-to-end test with single-column data."""

    def test_detect_and_parse_single_column(self, synthetic_words_single_column):
        """Single column with two semesters should parse correctly."""
        columns, boundaries, _confidence = detect_columns(synthetic_words_single_column)
        assert columns == 1

        semester_detector = SemesterDetector()
        mapper = FieldMapper(lang="cn")
        current_semester = None
        courses = []

        lines = group_into_lines(synthetic_words_single_column)
        filtered = filter_noise_lines(lines)

        for _y, line_words, line_text in filtered:
            sem = semester_detector.detect(line_text)
            if sem:
                current_semester = sem
                continue

            course = mapper.map_line(line_words, boundaries)
            if course:
                course.semester = current_semester
                courses.append(course)

        assert len(courses) == 2

        # First course should be semester 1
        assert courses[0].name == "高等数学（一）"
        assert courses[0].semester == "2022-2023-1"

        # Second course should be semester 2
        assert courses[1].name == "大学英语（一）"
        assert courses[1].semester == "2022-2023-2"


class TestBackwardCompatibility:
    """Ensure the legacy API still works."""

    def test_extract_courses_returns_dicts(self, synthetic_words_single_column):
        """extract_courses should still return list of dict."""
        from src.extract_pdf import extract_courses, get_semester_summary

        # We can't test with an actual PDF path, but we can verify
        # the module is importable and functions have correct signatures
        import inspect

        sig = inspect.signature(extract_courses)
        params = list(sig.parameters.keys())
        assert "pdf_path" in params
        assert "lang" in params

        sig2 = inspect.signature(get_semester_summary)
        assert "courses" in list(sig2.parameters.keys())

    def test_models_to_dict(self):
        """Course.to_dict() should produce legacy-compatible dict."""
        from src.models import Course

        course = Course(
            name="测试课程",
            semester="2022-2023-1",
            credit=4.0,
            score=85.0,
            category="专业必修课程",
        )
        d = course.to_dict()

        assert d["name"] == "测试课程"
        assert d["semester"] == "2022-2023-1"
        assert d["credit"] == "4"  # .0 stripped
        assert d["score"] == "85"  # .0 stripped
        assert d["category"] == "专业必修课程"

    def test_transcript_to_dicts(self):
        """Transcript.to_dicts() should produce list of legacy dicts."""
        from src.models import Course, Transcript

        transcript = Transcript(
            courses=[
                Course(name="课程A", semester="2022-2023-1"),
                Course(name="课程B", semester="2022-2023-2"),
            ],
            source_file="test.pdf",
        )
        dicts = transcript.to_dicts()
        assert len(dicts) == 2
        assert dicts[0]["name"] == "课程A"
        assert dicts[1]["name"] == "课程B"
