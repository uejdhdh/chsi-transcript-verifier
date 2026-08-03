# -*- coding: utf-8 -*-
"""
Layout detection — automatic column detection and reading-order inference.

Uses 1D histogram gap-detection (no heavy ML dependencies) to identify
column boundaries from word x-coordinate distributions, then infers the
reading order by analyzing y-coordinate alignment across columns.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, List, Tuple

from src.utils import LayoutDetectionError, get_logger

logger = get_logger()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Histogram bin width in points for x-coordinate discretization
BIN_WIDTH = 2.0

# Gaussian kernel sigma for histogram smoothing
SMOOTH_SIGMA = 5.0

# Minimum fraction of total words a peak must represent to be a column
MIN_PEAK_FRACTION = 0.02

# Maximum number of columns we attempt to detect
MAX_COLUMNS = 5

# Minimum gap between column boundaries (points) to consider them distinct
MIN_COLUMN_GAP = 30.0

# Threshold for reading-order inference (std of y-diffs in points)
ROW_FIRST_Y_STD_THRESHOLD = 15.0


# ---------------------------------------------------------------------------
# Column detection
# ---------------------------------------------------------------------------


def _build_histogram(
    x_values: List[float],
) -> Tuple[List[float], float, float]:
    """Build a 1D histogram of x-coordinates.

    Args:
        x_values: List of word x0 (left-edge) coordinates.

    Returns:
        Tuple of (histogram_bins, bin_start, bin_width).
    """
    if not x_values:
        return [], 0.0, BIN_WIDTH

    min_x = min(x_values)
    max_x = max(x_values)
    span = max_x - min_x

    if span < MIN_COLUMN_GAP:
        # Very narrow — single column
        num_bins = max(1, int(span / BIN_WIDTH))
    else:
        num_bins = int(span / BIN_WIDTH) + 1

    bins = [0.0] * num_bins

    for x in x_values:
        idx = int((x - min_x) / BIN_WIDTH)
        if 0 <= idx < num_bins:
            bins[idx] += 1.0

    return bins, min_x, BIN_WIDTH


def _gaussian_kernel(sigma: float, radius: int = 3) -> List[float]:
    """Create a 1D Gaussian kernel.

    Args:
        sigma: Standard deviation in bin units.
        radius: Kernel radius in bin units (kernel covers ±radius * sigma).

    Returns:
        List of kernel weights (will be normalized to sum to 1).
    """
    r = max(1, int(radius * sigma))
    kernel = []
    for i in range(-r, r + 1):
        kernel.append(math.exp(-(i ** 2) / (2 * sigma ** 2)))
    total = sum(kernel)
    return [k / total for k in kernel]


def _smooth_histogram(bins: List[float], sigma: float = 1.0) -> List[float]:
    """Apply Gaussian smoothing to histogram bins.

    Args:
        bins: Raw histogram counts.
        sigma: Gaussian sigma in bin units.

    Returns:
        Smoothed histogram (same length as input).
    """
    if not bins:
        return bins

    kernel = _gaussian_kernel(sigma)
    half_k = len(kernel) // 2
    n = len(bins)
    smoothed = [0.0] * n

    for i in range(n):
        total = 0.0
        for k_idx, k_val in enumerate(kernel):
            src_idx = i + k_idx - half_k
            if 0 <= src_idx < n:
                total += bins[src_idx] * k_val
        smoothed[i] = total

    return smoothed


def _find_peaks(
    bins: List[float], threshold: float
) -> List[int]:
    """Find local maxima (peaks) in a 1D array above a threshold.

    A peak is a bin whose value is greater than both its immediate neighbors
    and above the threshold.

    Args:
        bins: Signal values (smoothed histogram).
        threshold: Minimum value to qualify as a peak.

    Returns:
        List of peak bin indices, sorted by index.
    """
    if not bins:
        return []

    n = len(bins)
    peaks = []

    for i in range(n):
        if bins[i] < threshold:
            continue
        # Check left neighbor
        if i > 0 and bins[i] <= bins[i - 1]:
            continue
        # Check right neighbor
        if i < n - 1 and bins[i] <= bins[i + 1]:
            continue
        peaks.append(i)

    return peaks


def _merge_close_peaks(
    peaks: List[int], min_gap_bins: int
) -> List[int]:
    """Merge peaks that are too close together, keeping the stronger one.

    Args:
        peaks: Sorted list of peak indices.
        min_gap_bins: Minimum number of bins between distinct columns.

    Returns:
        Filtered peak list.
    """
    if not peaks:
        return peaks

    merged = [peaks[0]]
    for p in peaks[1:]:
        if p - merged[-1] >= min_gap_bins:
            merged.append(p)
    return merged


def detect_columns(
    words: List[dict], max_columns: int = MAX_COLUMNS
) -> Tuple[int, List[Tuple[float, float]], float]:
    """Detect column layout from word bounding-box coordinates.

    Uses 1D histogram gap detection:
    1. Project word x0 (left-edge) coordinates into a histogram.
    2. Smooth with a Gaussian kernel.
    3. Find local maxima (peaks) — one per column.
    4. Set column boundaries at midpoints between adjacent peaks.
    5. Compute confidence based on peak separation and count stability.

    Args:
        words: List of word dicts with ``x0``, ``x1``, ``top`` keys.
        max_columns: Maximum number of columns to detect.

    Returns:
        Tuple of (num_columns, column_boundaries, confidence) where
        boundaries is a list of (x_start, x_end) tuples and confidence
        is a float from 0.0 to 1.0.

    Raises:
        LayoutDetectionError: If fewer than 2 words are provided.
    """
    if len(words) < 2:
        raise LayoutDetectionError(
            f"Need at least 2 words for column detection, got {len(words)}"
        )

    x0_values = [w["x0"] for w in words]
    bins, bin_start, bin_width = _build_histogram(x0_values)

    if not bins:
        raise LayoutDetectionError("Empty histogram — no x-coordinate data")

    total_words = float(len(words))
    threshold = total_words * MIN_PEAK_FRACTION

    # Smooth and find peaks
    sigma_bins = SMOOTH_SIGMA / bin_width
    smoothed = _smooth_histogram(bins, sigma=sigma_bins)
    peaks = _find_peaks(smoothed, threshold)

    # Merge peaks that are too close
    min_gap_bins = int(MIN_COLUMN_GAP / bin_width)
    peaks = _merge_close_peaks(peaks, min_gap_bins)

    # Limit to max_columns, preferring the strongest peaks
    if len(peaks) > max_columns:
        peak_strengths = [(p, smoothed[p]) for p in peaks]
        peak_strengths.sort(key=lambda x: x[1], reverse=True)
        peaks = sorted([p for p, _ in peak_strengths[:max_columns]])

    num_columns = len(peaks)

    if num_columns == 0:
        logger.warning("No columns detected — defaulting to single column")
        all_x0 = [w["x0"] for w in words]
        all_x1 = [w["x1"] for w in words]
        return 1, [(min(all_x0), max(all_x1))], 0.3

    # Convert peak indices to x-coordinates
    peak_x = [bin_start + p * bin_width + bin_width / 2 for p in peaks]

    # Build column boundaries
    boundaries: List[Tuple[float, float]] = []
    for i, px in enumerate(peak_x):
        if i == 0:
            left = bin_start
        else:
            left = (peak_x[i - 1] + px) / 2

        if i == len(peak_x) - 1:
            right = bin_start + len(bins) * bin_width
        else:
            right = (px + peak_x[i + 1]) / 2

        boundaries.append((round(left, 1), round(right, 1)))

    # Compute confidence
    confidence = _compute_column_confidence(peaks, smoothed, bin_width, boundaries)

    logger.info(
        "Detected %d column(s): %s (confidence=%.2f)",
        num_columns,
        [(round(b[0]), round(b[1])) for b in boundaries],
        confidence,
    )

    return num_columns, boundaries, confidence


def _compute_column_confidence(
    peaks: List[int],
    smoothed: List[float],
    bin_width: float,
    boundaries: List[Tuple[float, float]],
) -> float:
    """Compute a confidence score for the column detection.

    Factors considered:
    - Peak clarity: ratio of peak height to valley height
    - Peak consistency: how similar the peak strengths are
    - Separation: minimum gap between columns

    Args:
        peaks: Peak bin indices.
        smoothed: Smoothed histogram.
        bin_width: Bin width in points.
        boundaries: Detected column boundaries.

    Returns:
        Confidence score 0.0–1.0.
    """
    if len(peaks) <= 1:
        return 1.0  # Single column is always high confidence

    factors = []

    # Factor 1: Peak-to-valley ratio
    for p in peaks:
        peak_val = smoothed[p]
        # Find deepest valley to the right (between this peak and next)
        valley_val = peak_val
        next_p = None
        for other in peaks:
            if other > p:
                next_p = other
                break
        if next_p is not None:
            valley_region = smoothed[p: next_p + 1]
            if valley_region:
                min_valley = min(valley_region)
                valley_val = min_valley
        if peak_val > 0:
            factors.append(min(1.0, (peak_val - valley_val) / peak_val))

    # Factor 2: Minimum gap score
    min_gap = float("inf")
    for i in range(1, len(boundaries)):
        gap = boundaries[i][0] - boundaries[i - 1][1]
        if gap < min_gap:
            min_gap = gap
    gap_score = min(1.0, min_gap / (MIN_COLUMN_GAP * 2)) if min_gap < float("inf") else 0.5
    factors.append(gap_score)

    # Factor 3: Peak count stability (if we reduced peaks under max_columns)
    # More peaks = slightly lower confidence (more can go wrong)
    stability = max(0.5, 1.0 - (len(peaks) - 1) * 0.1)
    factors.append(stability)

    confidence = sum(factors) / len(factors)
    return round(max(0.0, min(1.0, confidence)), 3)


# ---------------------------------------------------------------------------
# Reading order inference
# ---------------------------------------------------------------------------


def infer_reading_order(
    pages: Dict[Tuple[int, int], List[dict]],
    column_boundaries: List[Tuple[float, float]],
) -> Tuple[str, float]:
    """Infer the reading order (column_first vs row_first) from y-coordinate patterns.

    For each adjacent column pair, the algorithm compares the y-coordinates
    of lines at corresponding positions. If lines align horizontally across
    columns (low y-variance), the layout is ``row_first`` (table style).
    If columns have independent y-sequences (high y-variance), it's
    ``column_first`` (flow/streaming style).

    Args:
        pages: Dict mapping (page_num, col_num) to list of word dicts.
        column_boundaries: Detected column boundary tuples.

    Returns:
        Tuple of (reading_order, confidence) where reading_order is one of
        "column_first", "row_first", or "mixed".
    """
    num_columns = len(column_boundaries)
    if num_columns <= 1:
        return "column_first", 1.0

    # Organize pages
    max_page = max(p for p, _ in pages.keys()) if pages else 0
    page_diffs: List[float] = []

    for page_num in range(max_page + 1):
        col_lines: Dict[int, List[float]] = {}

        for col_num in range(1, num_columns + 1):
            key = (page_num, col_num)
            if key not in pages:
                continue
            # Get unique y-coordinates (tops) for this column's lines
            words = pages[key]
            y_set = sorted({round(w["top"], 1) for w in words})
            if y_set:
                col_lines[col_num] = y_set

        # Compare adjacent column pairs
        for col_a in range(1, num_columns):
            col_b = col_a + 1
            if col_a not in col_lines or col_b not in col_lines:
                continue

            lines_a = col_lines[col_a]
            lines_b = col_lines[col_b]
            min_len = min(len(lines_a), len(lines_b))

            if min_len < 2:
                continue

            # Align by index and compute y-differences
            diffs = []
            for i in range(min_len):
                diffs.append(abs(lines_a[i] - lines_b[i]))

            if diffs:
                # Use median absolute deviation (more robust than std)
                median_diff = sorted(diffs)[len(diffs) // 2]
                page_diffs.append(median_diff)

    if not page_diffs:
        logger.info("Insufficient data for reading-order inference — assuming column_first")
        return "column_first", 0.5

    mean_diff = sum(page_diffs) / len(page_diffs)

    if mean_diff <= ROW_FIRST_Y_STD_THRESHOLD:
        order = "row_first"
        confidence = 1.0 - (mean_diff / ROW_FIRST_Y_STD_THRESHOLD)
    elif mean_diff <= ROW_FIRST_Y_STD_THRESHOLD * 2:
        order = "mixed"
        confidence = 0.5
    else:
        order = "column_first"
        confidence = min(1.0, mean_diff / (ROW_FIRST_Y_STD_THRESHOLD * 3))

    confidence = round(max(0.0, min(1.0, confidence)), 3)

    logger.info(
        "Inferred reading order: %s (mean_y_diff=%.1fpt, confidence=%.2f)",
        order,
        mean_diff,
        confidence,
    )

    return order, confidence
