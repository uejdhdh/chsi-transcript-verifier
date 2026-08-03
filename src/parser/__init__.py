# -*- coding: utf-8 -*-
"""
Parser package — universal PDF transcript parsing engine.

Modules:
    base              — Abstract base class for transcript parsers
    layout_detector   — Automatic column / reading-order detection
    semester_detector — Semester header regex matching and scope inference
    row_extractor     — Line grouping and course-line identification
    field_mapper      — Field-to-column mapping (name, credit, score, category)
    pdf_parser        — Main orchestrator implementing the full pipeline
    config_loader     — JSON layout-configuration loading and validation
"""

from src.parser.base import TranscriptParser
from src.parser.layout_detector import detect_columns, infer_reading_order
from src.parser.semester_detector import (
    SemesterDetector,
    detect_semester,
    infer_semester_scope,
)
from src.parser.row_extractor import filter_noise_lines, group_into_lines, is_course_line
from src.parser.field_mapper import FieldMapper, detect_header_row, map_fields
from src.parser.pdf_parser import PdfParser
from src.parser.config_loader import (
    get_default_config,
    load_layout_config,
    validate_config,
)

__all__ = [
    # Base
    "TranscriptParser",
    # Layout
    "detect_columns",
    "infer_reading_order",
    # Semester
    "SemesterDetector",
    "detect_semester",
    "infer_semester_scope",
    # Row extraction
    "group_into_lines",
    "is_course_line",
    "filter_noise_lines",
    # Field mapping
    "FieldMapper",
    "detect_header_row",
    "map_fields",
    # Main parser
    "PdfParser",
    # Config
    "get_default_config",
    "load_layout_config",
    "validate_config",
]
