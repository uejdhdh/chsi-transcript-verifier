# -*- coding: utf-8 -*-
"""Tests for field_mapper.py — course field extraction and mapping."""

from __future__ import annotations

import pytest

from src.models import Course
from src.parser.field_mapper import (
    FieldMapper,
    _parse_credit,
    _parse_score,
    detect_header_row,
    map_fields,
)
from src.parser.row_extractor import filter_noise_lines, group_into_lines


class TestScoreParsing:
    """Tests for score value parsing."""

    def test_numeric_score(self):
        """Integer score like '85' should parse as float 85.0."""
        result = _parse_score("85")
        assert result == 85.0

    def test_decimal_score(self):
        """Decimal score like '85.5' should parse as float."""
        result = _parse_score("85.5")
        assert result == 85.5

    def test_letter_grade_cn(self):
        """Chinese letter grades should parse as strings."""
        assert _parse_score("优秀") == "优秀"
        assert _parse_score("良好") == "良好"
        assert _parse_score("中等") == "中等"
        assert _parse_score("及格") == "及格"

    def test_letter_grade_en(self):
        """English letter grades should parse as strings."""
        assert _parse_score("A") == "A"
        assert _parse_score("B+") == "B+"
        assert _parse_score("F") == "F"

    def test_invalid_score_returns_raw(self):
        """Unrecognized score formats should return as-is."""
        result = _parse_score("N/A")
        assert result == "N/A"

    def test_empty_score(self):
        """Empty score should return None."""
        assert _parse_score("") is None


class TestCreditParsing:
    """Tests for credit value parsing."""

    def test_integer_credit(self):
        """Credit '4' should parse as 4.0."""
        assert _parse_credit("4") == 4.0

    def test_decimal_credit(self):
        """Credit '3.5' should parse as 3.5."""
        assert _parse_credit("3.5") == 3.5

    def test_large_credit_rejected(self):
        """Credit > 50 is unreasonable and should return None."""
        assert _parse_credit("100") is None

    def test_empty_credit(self):
        """Empty credit should return None."""
        assert _parse_credit("") is None


class TestFieldMapper:
    """Tests for the FieldMapper class."""

    def test_map_by_category_cn(self, synthetic_words_three_column):
        """Standard CN course line should map via category keyword."""
        mapper = FieldMapper(lang="cn")
        boundaries = [(0, 200), (200, 400), (400, 600)]

        # Take a course line from col 1
        # "高等数学（一） 专业必修课程 85 4.0"
        # These words are at indices 2-5 in the fixture
        course_words = synthetic_words_three_column[2:6]
        course = mapper.map_line(course_words, boundaries)

        assert course is not None
        assert course.name == "高等数学（一）"
        assert course.category == "专业必修课程"
        assert course.score == 85.0
        assert course.credit == 4.0

    def test_map_by_category_en(self):
        """English course line should map via category keyword."""
        mapper = FieldMapper(lang="en")
        boundaries = [(0, 300), (300, 600)]

        # Build synthetic English course words
        words = [
            {"text": "Calculus", "x0": 50, "x1": 100, "top": 100, "bottom": 112},
            {"text": "I", "x0": 105, "x1": 115, "top": 100, "bottom": 112},
            {"text": "Major", "x0": 200, "x1": 235, "top": 100, "bottom": 112},
            {"text": "Core", "x0": 240, "x1": 270, "top": 100, "bottom": 112},
            {"text": "85", "x0": 280, "x1": 295, "top": 100, "bottom": 112},
            {"text": "4.0", "x0": 300, "x1": 318, "top": 100, "bottom": 112},
        ]
        course = mapper.map_line(words, boundaries)

        assert course is not None
        assert course.name == "Calculus I"
        assert course.category == "Major Core"
        assert course.score == 85.0
        assert course.credit == 4.0

    def test_map_letter_grade(self, synthetic_words_with_letter_grades):
        """Letter grades (优秀/良好) should map correctly."""
        mapper = FieldMapper(lang="cn")
        boundaries = [(0, 300)]

        # "思想政治理论 公共基础课程 优秀 3.0"
        # Words at indices 2-5
        course_words = synthetic_words_with_letter_grades[2:6]
        course = mapper.map_line(course_words, boundaries)

        assert course is not None
        assert course.name == "思想政治理论"
        assert course.score == "优秀"

    def test_map_returns_none_for_noise(self):
        """Non-course text should return None."""
        mapper = FieldMapper(lang="cn")
        boundaries = [(0, 300)]

        words = [
            {"text": "苏州大学", "x0": 50, "x1": 110, "top": 100, "bottom": 112},
        ]
        result = mapper.map_line(words, boundaries)
        assert result is None  # No category match, no numeric fields

    def test_map_with_header(self):
        """Header-based mapping should work when header_map provided."""
        header_map = {
            "name": 0,
            "score": 1,
            "credit": 2,
            "category": 3,
            "_boundaries": [(40, 160), (160, 230), (230, 300), (300, 450)],
        }
        mapper = FieldMapper(header_map=header_map, lang="cn")
        boundaries = [(40, 160), (160, 230), (230, 300), (300, 450)]

        words = [
            {"text": "高等数学", "x0": 50, "x1": 110, "top": 100, "bottom": 112},
            {"text": "85", "x0": 170, "x1": 185, "top": 100, "bottom": 112},
            {"text": "4.0", "x0": 240, "x1": 255, "top": 100, "bottom": 112},
            {"text": "专业必修课程", "x0": 310, "x1": 370, "top": 100, "bottom": 112},
        ]
        course = mapper.map_line(words, boundaries)

        assert course is not None
        assert course.name == "高等数学"
        assert course.score == 85.0
        assert course.credit == 4.0
        assert course.category == "专业必修课程"


class TestDetectHeaderRow:
    """Tests for header row detection."""

    def test_detect_cn_header(self):
        """Chinese table header should be detected."""
        words = [
            {"text": "课程名称", "x0": 50, "x1": 110, "top": 100, "bottom": 114},
            {"text": "课程性质", "x0": 160, "x1": 220, "top": 100, "bottom": 114},
            {"text": "成绩", "x0": 270, "x1": 300, "top": 100, "bottom": 114},
            {"text": "学分", "x0": 350, "x1": 380, "top": 100, "bottom": 114},
        ]
        line_text = "课程名称 课程性质 成绩 学分"
        lines = [(100.0, words, line_text)]

        result = detect_header_row(lines, lang="cn")
        assert result is not None
        assert "name" in result
        assert "score" in result
        assert "credit" in result
        assert "_boundaries" in result

    def test_no_header_in_course_lines(self):
        """Course data lines should not be detected as headers."""
        words = [
            {"text": "高等数学", "x0": 50, "x1": 110, "top": 100, "bottom": 112},
            {"text": "专业必修课程", "x0": 160, "x1": 220, "top": 100, "bottom": 112},
        ]
        line_text = "高等数学 专业必修课程"
        lines = [(100.0, words, line_text)]

        result = detect_header_row(lines, lang="cn")
        assert result is None


class TestMapFieldsConvenience:
    """Tests for the module-level map_fields convenience function."""

    def test_convenience_function(self):
        """Module-level map_fields should work without explicit FieldMapper."""
        words = [
            {"text": "线性代数", "x0": 50, "x1": 100, "top": 100, "bottom": 112},
            {"text": "专业必修课程", "x0": 110, "x1": 170, "top": 100, "bottom": 112},
            {"text": "78", "x0": 175, "x1": 190, "top": 100, "bottom": 112},
            {"text": "3.0", "x0": 195, "x1": 210, "top": 100, "bottom": 112},
        ]
        boundaries = [(0, 300)]
        course = map_fields(words, boundaries)

        assert course is not None
        assert course.name == "线性代数"
        assert course.score == 78.0
