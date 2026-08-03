# -*- coding: utf-8 -*-
"""
Main PDF parser — orchestrates the full parsing pipeline.

Coordinates layout detection, semester detection, row extraction, and
field mapping to produce a complete ``Transcript`` from a PDF file.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

import pdfplumber

from src.models import Course, LayoutProfile, Transcript
from src.parser.base import TranscriptParser
from src.parser.config_loader import get_default_config, load_layout_config, merge_configs
from src.parser.field_mapper import FieldMapper, detect_header_row
from src.parser.layout_detector import detect_columns, infer_reading_order
from src.parser.row_extractor import filter_noise_lines, group_into_lines
from src.parser.semester_detector import (
    SemesterDetector,
    detect_semester,
    infer_semester_scope,
)
from src.utils import PDFParseError, get_logger

logger = get_logger()


class PdfParser(TranscriptParser):
    """Main PDF transcript parser.

    Supports two modes:
    1. **Auto-detect** (default): Automatically detects layout, reading order,
       and semester scope from the PDF.
    2. **Config-driven**: Uses an explicit JSON configuration file or dict
       to override auto-detection.

    Example usage::

        parser = PdfParser()
        transcript = parser.parse("transcript.pdf")

        # With config:
        parser = PdfParser(config="layout_config.json")
        transcript = parser.parse("transcript.pdf")
    """

    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        config_path: Optional[str] = None,
        lang: str = "cn",
    ):
        """Initialize the parser.

        Args:
            config: Configuration dict (takes precedence over auto-detect).
            config_path: Path to JSON config file.
            lang: Language mode — "cn" or "en".

        Raises:
            ConfigError: If config_path is provided but invalid.
        """
        self.lang = lang
        self.config: Dict[str, Any] = {}

        if config_path:
            self.config = load_layout_config(config_path)
        elif config:
            self.config = dict(config)
        else:
            self.config = get_default_config(lang=lang)

        self._semester_detector = SemesterDetector()
        self._field_mapper: Optional[FieldMapper] = None

    def parse(self, pdf_path: str) -> Transcript:
        """Parse a PDF transcript and return a ``Transcript`` object.

        Args:
            pdf_path: Path to the PDF file.

        Returns:
            Transcript with extracted courses and metadata.

        Raises:
            PDFParseError: If the PDF is unreadable or produces no words.
        """
        logger.info("Parsing PDF: %s (lang=%s)", pdf_path, self.lang)

        # Step 1: Extract all words from PDF
        all_words = self._extract_words(pdf_path)
        if not all_words:
            raise PDFParseError(f"No extractable text found in '{pdf_path}'")

        # Step 2: Detect or load layout
        layout = self._get_layout(all_words)

        # Step 3: Organize words into pages and columns
        pages = self._organize_pages(all_words, layout)

        # Step 4: Build reading order
        reading_order = self._build_reading_order(pages, layout)

        # Step 5: Parse courses
        courses = self._parse_courses(pages, reading_order, layout)

        # Step 6: Merge wrapped courses
        courses = self._merge_wrapped_courses(courses)

        # Build metadata
        metadata: Dict[str, Any] = {
            "layout": layout.to_dict(),
            "total_pages": max(p for p, _ in pages.keys()) + 1 if pages else 0,
            "lang": self.lang,
            "total_courses": len(courses),
        }

        return Transcript(
            courses=courses,
            metadata=metadata,
            source_file=pdf_path,
        )

    # ------------------------------------------------------------------
    # Internal steps
    # ------------------------------------------------------------------

    def _extract_words(self, pdf_path: str) -> List[dict]:
        """Extract all word objects from a PDF using pdfplumber."""
        all_words: List[dict] = []
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page_num, page in enumerate(pdf.pages):
                    words = page.extract_words(
                        x_tolerance=3,
                        y_tolerance=3,
                        keep_blank_chars=True,
                        use_text_flow=True,
                    )
                    for w in words:
                        w["page"] = page_num
                        all_words.append(w)
        except Exception as e:
            raise PDFParseError(f"Failed to read PDF '{pdf_path}': {e}") from e

        logger.debug("Extracted %d words from %s", len(all_words), pdf_path)
        return all_words

    def _get_layout(self, all_words: List[dict]) -> LayoutProfile:
        """Determine layout — auto-detect or from config."""
        config_layout = self.config.get("layout", {})

        # Check if user explicitly set columns in config
        user_columns = config_layout.get("columns")
        user_boundaries = config_layout.get("column_boundaries")

        if user_boundaries and len(user_boundaries) > 0:
            # Use config-driven layout
            boundaries = [(float(b[0]), float(b[1])) for b in user_boundaries]
            columns = len(boundaries)
            reading_order = config_layout.get("reading_order", "column_first")
            semester_scope = self.config.get("semester_detection", {}).get(
                "scope", "global"
            )
            logger.info("Using config-driven layout: %d columns", columns)
            return LayoutProfile(
                columns=columns,
                column_boundaries=boundaries,
                reading_order=reading_order,
                semester_scope=semester_scope,
                detection_confidence=1.0,
                warnings=[],
            )

        # Auto-detect
        warnings: List[str] = []
        columns, boundaries, col_confidence = detect_columns(all_words)

        # Organize pages for reading-order inference
        pages = self._organize_pages(
            all_words,
            LayoutProfile(columns=columns, column_boundaries=boundaries),
        )
        reading_order, ro_confidence = infer_reading_order(pages, boundaries)

        # Semester scope: we'll infer after initial parse, start with "global"
        semester_scope = "global"

        if col_confidence < 0.5:
            warnings.append(
                f"Low column detection confidence ({col_confidence:.2f}). "
                "Consider providing a JSON config."
            )

        confidence = (col_confidence + ro_confidence) / 2

        return LayoutProfile(
            columns=columns,
            column_boundaries=boundaries,
            reading_order=reading_order,
            semester_scope=semester_scope,
            detection_confidence=round(confidence, 3),
            warnings=warnings,
        )

    def _organize_pages(
        self, all_words: List[dict], layout: LayoutProfile
    ) -> Dict[tuple, List[dict]]:
        """Organize words into (page_num, col_num) buckets."""
        pages: Dict[tuple, List[dict]] = defaultdict(list)
        boundaries = layout.column_boundaries

        for w in all_words:
            p = w["page"]
            xc = (w["x0"] + w["x1"]) / 2

            col = 1  # default
            for ci, (x_start, x_end) in enumerate(boundaries, start=1):
                if x_start <= xc < x_end:
                    col = ci
                    break

            pages[(p, col)].append(w)

        return dict(pages)

    def _build_reading_order(
        self,
        pages: Dict[tuple, List[dict]],
        layout: LayoutProfile,
    ) -> List[tuple]:
        """Build the page/column reading order sequence."""
        if not pages:
            return []

        max_page = max(p for p, _ in pages.keys())
        num_cols = layout.columns
        reading_order: List[tuple] = []

        if layout.reading_order == "row_first":
            # Row-first: process all columns for each row, page by page
            for page_num in range(max_page + 1):
                # Get all lines across all columns for this page
                page_lines: Dict[float, Dict[int, List[dict]]] = defaultdict(dict)
                for col_num in range(1, num_cols + 1):
                    key = (page_num, col_num)
                    if key in pages:
                        lines = group_into_lines(pages[key])
                        for y, words in lines:
                            page_lines[y][col_num] = words

                for y in sorted(page_lines.keys()):
                    for col_num in sorted(page_lines[y].keys()):
                        reading_order.append((page_num, col_num, y))
        else:
            # Column-first: read each column top-to-bottom, then next column
            for page_num in range(max_page + 1):
                for col_num in range(1, num_cols + 1):
                    key = (page_num, col_num)
                    if key in pages:
                        reading_order.append((page_num, col_num))

        return reading_order

    def _parse_courses(
        self,
        pages: Dict[tuple, List[dict]],
        reading_order: List[tuple],
        layout: LayoutProfile,
    ) -> List[Course]:
        """Parse courses following the reading order."""
        courses: List[Course] = []
        current_semester: Optional[str] = None
        per_column_semester: Dict[int, Optional[str]] = {}

        # Detect header row from first page
        first_page_lines = self._get_first_page_lines(pages)
        header_map = detect_header_row(first_page_lines, lang=self.lang) if first_page_lines else None

        # Initialize field mapper
        categories = self.config.get("categories", None)
        self._field_mapper = FieldMapper(
            categories=categories,
            header_map=header_map,
            lang=self.lang,
        )

        # Get skip patterns from config
        extra_skip = self.config.get("skip_patterns", None)

        # Reset semester detector
        self._semester_detector.reset()

        # Track processed (page, col) pairs to avoid reprocessing in row_first mode
        processed_keys: set = set()

        for entry in reading_order:
            if len(entry) == 3:
                # Row-first: entry is (page_num, col_num, target_y)
                page_num, col_num, target_y = entry
            else:
                # Column-first: entry is (page_num, col_num) — process all lines
                page_num, col_num = entry
                target_y = None

            key = (page_num, col_num)
            if key not in pages:
                continue

            words = pages[key]

            # In column-first mode, process each column's lines once
            if target_y is None:
                if key in processed_keys:
                    continue  # already processed this column
                processed_keys.add(key)

            lines = group_into_lines(words)
            filtered = filter_noise_lines(lines, extra_skip_patterns=extra_skip)

            for _y, line_words, line_text in filtered:
                # In row-first mode, only process the line at target_y
                if target_y is not None and abs(_y - target_y) > 5:
                    continue
                # Check for semester header
                sem = self._semester_detector.detect(line_text)
                if sem:
                    current_semester = sem
                    if layout.semester_scope in ("column", "mixed"):
                        per_column_semester[col_num] = sem
                    logger.debug(
                        "Semester set: %s (page=%d, col=%d)", sem, page_num, col_num
                    )

                    # Check for course data after the header on the same line
                    after_text = self._get_text_after_semester(
                        line_text, sem
                    )
                    if after_text and self._field_mapper:
                        course = self._field_mapper.map_line(
                            _build_words_from_text(after_text, line_words),
                            layout.column_boundaries,
                        )
                        if course:
                            course.semester = sem
                            courses.append(course)
                    continue

                # Try to parse as course line
                if self._field_mapper:
                    course = self._field_mapper.map_line(
                        line_words, layout.column_boundaries
                    )
                    if course:
                        # Determine semester
                        sem = None
                        if layout.semester_scope == "column":
                            sem = per_column_semester.get(col_num, current_semester)
                        elif layout.semester_scope == "mixed":
                            sem = per_column_semester.get(col_num) or current_semester
                        else:
                            sem = current_semester

                        course.semester = sem
                        course.raw_text = line_text
                        if sem is None:
                            course.confidence *= 0.5
                        courses.append(course)

        # Infer semester scope from results
        if layout.detection_confidence < 1.0:
            col_courses: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
            for c in courses:
                for ci, (x_start, x_end) in enumerate(layout.column_boundaries, start=1):
                    # Approximate column assignment for scope inference
                    col_courses[ci].append({"semester": c.semester})
                    break
            inferred_scope = infer_semester_scope(dict(col_courses))
            layout.semester_scope = inferred_scope

        return courses

    def _get_first_page_lines(
        self, pages: Dict[tuple, List[dict]]
    ) -> List[tuple]:
        """Get filtered lines from the first page."""
        page0_keys = [k for k in pages if k[0] == 0]
        if not page0_keys:
            return []

        all_lines = []
        for key in page0_keys:
            lines = group_into_lines(pages[key])
            for y, words in lines:
                line_text = " ".join(w.get("text", "") for w in words)
                all_lines.append((y, words, line_text))

        return all_lines

    def _get_text_after_semester(
        self, line_text: str, semester: str
    ) -> Optional[str]:
        """Extract text that appears after a semester header on the same line."""
        # Find where the semester pattern ends
        # Try common patterns
        import re

        patterns = [
            re.escape(semester.replace("-", r"[-–]")),
            r"\d{4}[-–]\d{4}学年\s*第[一二三1-8]\s*学期",
            r"\d{4}[-–]\d{4}[-–]\d",
        ]
        for pat in patterns:
            m = re.search(pat, line_text)
            if m:
                after = line_text[m.end():].strip()
                if len(after) >= 3:
                    return after
                break

        return None

    def _merge_wrapped_courses(self, courses: List[Course]) -> List[Course]:
        """Merge continuation lines where a course name was split across two lines.

        A continuation line is identified by having a name but no category,
        score, or credit (i.e., it's just text that belongs to the previous
        course's name).
        """
        if not courses:
            return courses

        merged: List[Course] = []
        pending: Optional[Course] = None

        for c in courses:
            # If this course has no category AND no score AND no credit,
            # it's likely a continuation of the previous course name
            if not c.category and c.score is None and c.credit is None:
                if pending:
                    pending.name += c.name
                    pending.raw_text += " | " + c.raw_text
                continue

            if pending:
                merged.append(pending)

            pending = c

        if pending:
            merged.append(pending)

        return merged


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_words_from_text(
    text: str, reference_words: List[dict]
) -> List[dict]:
    """Create synthetic word dicts from text for field mapping.

    Used when we have text after a semester header on the same line
    and need to pass it through the field mapper.

    Args:
        text: The text to split into words.
        reference_words: Original words from the line (used for x-position
            estimation).

    Returns:
        List of synthetic word dicts.
    """
    if not reference_words:
        return []

    # Use the x-position of the last reference word as starting point
    last_x1 = max(w["x1"] for w in reference_words)
    y = reference_words[0]["top"]
    bottom = reference_words[0].get("bottom", y + 12)

    tokens = text.split()
    words = []
    x_pos = last_x1 + 5  # small gap after the semester text

    for token in tokens:
        # Estimate width: ~6pt per character for Chinese, ~5pt for ASCII
        char_width = 6 if any(ord(c) > 127 for c in token) else 5
        est_width = len(token) * char_width
        words.append({
            "text": token,
            "x0": x_pos,
            "x1": x_pos + est_width,
            "top": y,
            "bottom": bottom,
        })
        x_pos += est_width + 3  # word spacing

    return words
