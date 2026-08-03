# -*- coding: utf-8 -*-
"""
PDF成绩单解析模块 — 通用布局解析引擎（向后兼容包装层）

This module maintains the v1.x public API (``extract_courses`` and
``get_semester_summary``) while delegating all parsing logic to the
new ``src.parser`` package.

用于旧代码兼容：``from src.extract_pdf import extract_courses`` 仍然可用。
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any, Dict, List

from src.parser.pdf_parser import PdfParser


def extract_courses(pdf_path: str, lang: str = "cn") -> List[Dict[str, Any]]:
    """Extract all courses from a PDF transcript.

    Backward-compatible wrapper that delegates to the new universal parser.

    Args:
        pdf_path: Path to the PDF file.
        lang: ``"cn"`` for Chinese or ``"en"`` for English.

    Returns:
        List of course dicts with keys: name, category, score, credit, semester.
    """
    parser = PdfParser(lang=lang)
    transcript = parser.parse(pdf_path)
    return transcript.to_dicts()


def get_semester_summary(
    courses: List[Dict[str, Any]],
) -> "OrderedDict[str, List[Dict[str, Any]]]":
    """Group courses by semester in a consistent presentation order.

    Args:
        courses: List of course dicts as returned by ``extract_courses()``.

    Returns:
        OrderedDict mapping semester string to list of course dicts.
    """
    summary: OrderedDict[str, List[Dict[str, Any]]] = OrderedDict()

    sem_order = [
        "2022-2023-1", "2022-2023-2",
        "2023-2024-1", "2023-2024-2",
        "2024-2025-1", "2024-2025-2",
        "2025-2026-1", "2025-2026-2",
    ]

    for sem in sem_order:
        sem_courses = [c for c in courses if c.get("semester") == sem]
        if sem_courses:
            summary[sem] = sem_courses

    # Append any semesters not in the preset list
    for c in courses:
        sem = c.get("semester", "")
        if sem and sem not in summary:
            summary[sem] = [c]

    return summary
