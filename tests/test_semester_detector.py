# -*- coding: utf-8 -*-
"""Tests for semester_detector.py — semester header regex matching."""

from __future__ import annotations

import pytest

from src.parser.semester_detector import (
    SemesterDetector,
    detect_semester,
    infer_semester_scope,
)


class TestSemesterDetector:
    """Tests for the SemesterDetector class."""

    def test_detect_cn_year_range_digit(self):
        """Pattern: 2022-2023-1 → 2022-2023-1"""
        detector = SemesterDetector()
        result = detector.detect("2022-2023-1")
        assert result == "2022-2023-1"

    def test_detect_cn_academic_year_semester(self):
        """Pattern: 2022-2023学年 第1学期 → 2022-2023-1"""
        detector = SemesterDetector()
        result = detector.detect("2022-2023学年 第1学期")
        assert result == "2022-2023-1"

    def test_detect_cn_academic_year_chinese_numeral(self):
        """Pattern: 2022-2023学年 第一学期 → 2022-2023-1"""
        detector = SemesterDetector()
        result = detector.detect("2022-2023学年 第一学期")
        assert result == "2022-2023-1"

    def test_detect_cn_season_semester(self):
        """Pattern: 2022-2023学年秋季学期 → 2022-2023-1"""
        detector = SemesterDetector()
        result = detector.detect("2022-2023学年秋季学期")
        assert result == "2022-2023-1"

    def test_detect_cn_spring_season(self):
        """Spring semester = 2nd half of academic year."""
        detector = SemesterDetector()
        result = detector.detect("2022-2023学年春季学期")
        assert result == "2022-2023-2"

    def test_detect_en_semester(self):
        """Pattern: 2022-2023, 1st Semester → 2022-2023-1"""
        detector = SemesterDetector()
        result = detector.detect("2022-2023, 1st Semester")
        assert result == "2022-2023-1"

    def test_detect_en_simple(self):
        """Pattern: Semester 1 → ____-____-1 (needs context)"""
        detector = SemesterDetector()
        result = detector.detect("Semester 1")
        # Without year context, standalone returns None
        assert result is None

    def test_standalone_with_context(self):
        """Standalone semester resolved with prior year context."""
        detector = SemesterDetector()
        # First, establish year context
        result1 = detector.detect("2022-2023学年 第1学期")
        assert result1 == "2022-2023-1"
        # Then standalone semester uses that context
        result2 = detector.detect("第二学期")
        assert result2 == "2022-2023-2"

    def test_no_semester_in_plain_text(self):
        """Non-semester text should return None."""
        detector = SemesterDetector()
        result = detector.detect("高等数学（一） 专业必修课程 85 4.0")
        assert result is None

    def test_no_match_on_empty(self):
        """Empty or very short text should return None."""
        detector = SemesterDetector()
        assert detector.detect("") is None
        assert detector.detect("  ") is None
        assert detector.detect("ab") is None

    def test_reset_clears_context(self):
        """Reset should clear the year context."""
        detector = SemesterDetector()
        detector.detect("2022-2023学年 第1学期")
        detector.reset()
        # Standalone should fail without context
        result = detector.detect("第二学期")
        assert result is None

    def test_detect_second_year(self):
        """Pattern: 2023-2024-2 → 2023-2024-2"""
        detector = SemesterDetector()
        result = detector.detect("2023-2024-2")
        assert result == "2023-2024-2"


class TestModuleLevelDetect:
    """Tests for the module-level detect_semester convenience function."""

    def test_convenience_function(self):
        """Module-level function should work without explicit detector."""
        result = detect_semester("2022-2023学年 第1学期")
        assert result == "2022-2023-1"

    def test_convenience_with_custom_detector(self):
        """Custom detector should be usable via convenience function."""
        detector = SemesterDetector()
        result = detect_semester("2022-2023-1", detector=detector)
        assert result == "2022-2023-1"


class TestInferSemesterScope:
    """Tests for semester scope inference."""

    def test_single_column_is_global(self):
        """Single column should always be global scope."""
        courses = {
            1: [
                {"semester": "2022-2023-1"},
                {"semester": "2022-2023-1"},
                {"semester": "2022-2023-2"},
            ]
        }
        scope = infer_semester_scope(courses)
        assert scope == "global"

    def test_no_transitions_in_other_columns(self):
        """If only col 1 has semester changes, scope is global."""
        courses = {
            1: [
                {"semester": "2022-2023-1"},
                {"semester": "2022-2023-2"},
            ],
            2: [
                {"semester": "2022-2023-1"},
                {"semester": "2022-2023-1"},
            ],
        }
        scope = infer_semester_scope(courses)
        assert scope == "global"

    def test_all_columns_have_transitions(self):
        """If all columns have semester transitions, scope is column."""
        courses = {
            1: [
                {"semester": "2022-2023-1"},
                {"semester": "2022-2023-2"},
            ],
            2: [
                {"semester": "2022-2023-1"},
                {"semester": "2022-2023-2"},
            ],
        }
        scope = infer_semester_scope(courses)
        assert scope == "column"
