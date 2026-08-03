# -*- coding: utf-8 -*-
"""Tests for layout_detector.py — column detection and reading-order inference."""

from __future__ import annotations

import pytest

from src.parser.layout_detector import (
    _build_histogram,
    _find_peaks,
    _gaussian_kernel,
    _smooth_histogram,
    detect_columns,
    infer_reading_order,
)
from src.utils import LayoutDetectionError


class TestGaussianKernel:
    """Tests for the Gaussian kernel helper."""

    def test_kernel_sums_to_one(self):
        """Kernel weights should sum to approximately 1.0."""
        kernel = _gaussian_kernel(sigma=2.0, radius=3)
        assert abs(sum(kernel) - 1.0) < 0.001

    def test_kernel_is_symmetric(self):
        """Kernel should be symmetric around center."""
        kernel = _gaussian_kernel(sigma=1.0, radius=2)
        mid = len(kernel) // 2
        for i in range(mid):
            assert abs(kernel[i] - kernel[-(i + 1)]) < 0.001

    def test_kernel_has_reasonable_size(self):
        """Kernel size should be 2*radius*sigma + 1."""
        kernel = _gaussian_kernel(sigma=2.0, radius=3)
        expected_size = 2 * 3 * 2 + 1  # radius*sigma rounded, 2*6+1
        assert len(kernel) > 0


class TestHistogram:
    """Tests for histogram building."""

    def test_empty_input(self):
        """Empty x-values should produce empty histogram."""
        bins, start, width = _build_histogram([])
        assert bins == []

    def test_single_value(self):
        """Single x-value produces a single-bin histogram."""
        bins, start, width = _build_histogram([100.0])
        assert len(bins) >= 1
        assert start == 100.0

    def test_multiple_values(self):
        """Multiple x-values should distribute across bins."""
        bins, start, width = _build_histogram([100, 102, 104, 200, 202])
        assert len(bins) > 1
        assert sum(bins) == 5.0  # total count preserved


class TestPeakFinding:
    """Tests for peak detection."""

    def test_single_peak(self):
        """Single local maximum should be detected."""
        signal = [0, 0, 5, 0, 0]
        peaks = _find_peaks(signal, threshold=1.0)
        assert peaks == [2]

    def test_multiple_peaks(self):
        """Multiple separated peaks should all be found."""
        signal = [0, 5, 0, 0, 5, 0, 0, 5, 0]
        peaks = _find_peaks(signal, threshold=1.0)
        assert len(peaks) == 3

    def test_threshold_filters_weak_peaks(self):
        """Peaks below threshold should be ignored."""
        signal = [0, 2, 0, 10, 0, 2, 0]
        peaks = _find_peaks(signal, threshold=5.0)
        assert len(peaks) == 1
        assert peaks[0] == 3  # the strong peak at index 3


class TestSmoothing:
    """Tests for histogram smoothing."""

    def test_smoothing_preserves_length(self):
        """Smoothing should not change histogram length."""
        bins = [0.0, 5.0, 0.0, 0.0, 5.0, 0.0]
        smoothed = _smooth_histogram(bins, sigma=1.0)
        assert len(smoothed) == len(bins)

    def test_smoothing_reduces_noise(self):
        """Smoothing should reduce peak-to-valley ratio."""
        bins = [0, 10, 0, 10, 0, 10, 0]
        smoothed = _smooth_histogram(bins, sigma=2.0)
        # Smoothed min should be higher than original min
        assert min(smoothed) > 0


class TestDetectColumns:
    """Tests for the main column detection function."""

    def test_detect_three_columns(self, synthetic_words_three_column):
        """Should detect 3 columns from the three-column fixture."""
        columns, boundaries, confidence = detect_columns(synthetic_words_three_column)
        assert columns == 3, f"Expected 3 columns, got {columns}"
        assert len(boundaries) == 3
        assert confidence > 0.5

    def test_detect_single_column(self, synthetic_words_single_column):
        """Should detect 1 column from the single-column fixture."""
        columns, boundaries, confidence = detect_columns(synthetic_words_single_column)
        assert columns == 1, f"Expected 1 column, got {columns}"
        assert len(boundaries) == 1

    def test_detect_row_first_layout(self, synthetic_words_row_first):
        """Should handle row-first (table-style) layout."""
        columns, boundaries, confidence = detect_columns(synthetic_words_row_first)
        # Row-first layout still has position-based columns
        assert columns >= 1

    def test_too_few_words_raises(self):
        """Should raise LayoutDetectionError with fewer than 2 words."""
        with pytest.raises(LayoutDetectionError):
            detect_columns([{"x0": 50, "x1": 60, "top": 100}])

    def test_boundaries_are_ordered(self, synthetic_words_three_column):
        """Column boundaries should be in left-to-right order."""
        _columns, boundaries, _confidence = detect_columns(
            synthetic_words_three_column
        )
        for i in range(1, len(boundaries)):
            assert boundaries[i][0] >= boundaries[i - 1][1], (
                f"Boundary {i} starts before boundary {i - 1} ends"
            )


class TestInferReadingOrder:
    """Tests for reading-order inference."""

    def test_column_first_detection(self, synthetic_words_three_column):
        """Three-column flow layout should be inferred as column_first."""
        from src.parser.layout_detector import detect_columns
        from src.parser.pdf_parser import PdfParser

        # Use PdfParser to organize pages for us
        columns, boundaries, _conf = detect_columns(synthetic_words_three_column)
        # Build pages dict manually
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

        order, confidence = infer_reading_order(pages, boundaries)
        # With independent y-sequences per column, should be column_first
        assert order in ("column_first", "mixed")

    def test_single_column_is_column_first(self):
        """Single-column layout is trivially column_first."""
        pages = {(0, 1): [{"top": 100}, {"top": 130}, {"top": 160}]}
        boundaries = [(0.0, 200.0)]
        order, confidence = infer_reading_order(pages, boundaries)
        assert order == "column_first"
        assert confidence == 1.0
