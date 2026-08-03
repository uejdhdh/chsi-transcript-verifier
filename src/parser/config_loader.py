# -*- coding: utf-8 -*-
"""
Configuration loader — JSON layout config loading, validation, and defaults.

Provides the "config-driven" (fallback) layer of the parsing architecture.
When auto-detection produces low confidence, users can supply a JSON config
that explicitly specifies the layout parameters.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from src.utils import ConfigError, get_logger

logger = get_logger()

# ---------------------------------------------------------------------------
# Config schema (expected keys and types)
# ---------------------------------------------------------------------------

_REQUIRED_TOP_KEYS = ["layout", "fields", "semester_detection"]

_LAYOUT_KEYS = {
    "columns": int,
    "column_boundaries": list,
    "reading_order": str,
    "semester_inheritance": str,
}

_FIELDS_KEYS = {
    "course_name": dict,
    "credit": dict,
    "score": dict,
    "category": dict,
}

_SEMESTER_KEYS = {
    "regex": str,
    "scope": str,
}

_VALID_READING_ORDERS = {"column_first", "row_first", "mixed"}
_VALID_SEMESTER_SCOPES = {"global", "column", "mixed"}
_VALID_INHERITANCE = {"cross_column", "per_column", "mixed"}


# ---------------------------------------------------------------------------
# Default configs
# ---------------------------------------------------------------------------


def get_default_config(lang: str = "cn") -> Dict[str, Any]:
    """Return the built-in default layout configuration.

    The defaults correspond to the current Soochow University three-column
    layout that the v1.x parser was hardcoded to handle.

    Args:
        lang: Language mode — "cn" or "en".

    Returns:
        Default configuration dict.
    """
    if lang == "en":
        categories = [
            "Major Core", "Major Elective", "General Basic",
            "General Elective", "Major Basic", "Freshman Seminar",
        ]
    else:
        categories = [
            "专业必修课程", "专业选修课程", "公共基础课程",
            "通识选修课程", "通识基础课程", "大类基础课程",
            "新生研讨课程", "跨专业选修课程",
        ]

    return {
        "layout": {
            "columns": 3,
            "column_boundaries": [[0, 200], [200, 400], [400, 600]],
            "reading_order": "column_first",
            "semester_inheritance": "cross_column",
        },
        "fields": {
            "course_name": {"column": 0, "regex": None},
            "credit": {"column": 1, "regex": r"^\d+(\.\d+)?$"},
            "score": {
                "column": 2,
                "regex": r"^(\d+|优秀|良好|中等|及格|不及格)$",
            },
            "category": {"column": None, "regex": None},
        },
        "semester_detection": {
            "regex": r"(\d{4})-(\d{4})学年\s+第(\d)学期",
            "scope": "global",
        },
        "categories": categories,
        "skip_patterns": [
            "苏州大学", "姓名:", "学号:", "学院", "专业:",
            "层次:", "学制:", "已修总学分", "平均学分绩点",
            "备注：", "以下空白", "课 程 课程性质 成绩 学分 绩点",
            "契契约约",
        ],
    }


# ---------------------------------------------------------------------------
# Loading and validation
# ---------------------------------------------------------------------------


def load_layout_config(json_path: str) -> Dict[str, Any]:
    """Load and validate a JSON layout configuration file.

    Args:
        json_path: Path to the JSON config file.

    Returns:
        Validated configuration dict.

    Raises:
        ConfigError: If the file cannot be read or the config is invalid.
        FileNotFoundError: If the file does not exist.
    """
    if not os.path.exists(json_path):
        raise FileNotFoundError(f"Config file not found: {json_path}")

    try:
        with open(json_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except json.JSONDecodeError as e:
        raise ConfigError(f"Invalid JSON in config file '{json_path}': {e}") from e
    except OSError as e:
        raise ConfigError(f"Cannot read config file '{json_path}': {e}") from e

    validate_config(config)
    logger.info("Loaded and validated config from '%s'", json_path)
    return config


def validate_config(config: Dict[str, Any]) -> None:
    """Validate a layout configuration dict against the expected schema.

    Args:
        config: Configuration dict to validate.

    Raises:
        ConfigError: If validation fails.
    """
    if not isinstance(config, dict):
        raise ConfigError("Config must be a JSON object (dict)")

    # Validate top-level keys
    for key in _REQUIRED_TOP_KEYS:
        if key not in config:
            raise ConfigError(f"Missing required key: '{key}'")

    # Validate layout section
    layout = config["layout"]
    if not isinstance(layout, dict):
        raise ConfigError("'layout' must be a dict")

    if "columns" not in layout:
        raise ConfigError("'layout.columns' is required")
    columns = layout["columns"]
    if not isinstance(columns, int) or not (1 <= columns <= 5):
        raise ConfigError(f"'layout.columns' must be 1-5, got {columns}")

    if "column_boundaries" in layout:
        boundaries = layout["column_boundaries"]
        if not isinstance(boundaries, list):
            raise ConfigError("'layout.column_boundaries' must be a list")
        if len(boundaries) != columns:
            raise ConfigError(
                f"'layout.column_boundaries' length ({len(boundaries)}) "
                f"must match columns ({columns})"
            )
        for i, b in enumerate(boundaries):
            if not isinstance(b, list) or len(b) != 2:
                raise ConfigError(
                    f"'layout.column_boundaries[{i}]' must be [x_start, x_end]"
                )

    if "reading_order" in layout:
        ro = layout["reading_order"]
        if ro not in _VALID_READING_ORDERS:
            raise ConfigError(
                f"Invalid reading_order '{ro}'. Must be one of: "
                f"{_VALID_READING_ORDERS}"
            )

    if "semester_inheritance" in layout:
        si = layout["semester_inheritance"]
        if si not in _VALID_INHERITANCE:
            raise ConfigError(
                f"Invalid semester_inheritance '{si}'. Must be one of: "
                f"{_VALID_INHERITANCE}"
            )

    # Validate fields section
    fields = config["fields"]
    if not isinstance(fields, dict):
        raise ConfigError("'fields' must be a dict")

    valid_field_keys = {"course_name", "credit", "score", "category"}
    for key in valid_field_keys:
        if key not in fields:
            raise ConfigError(f"Missing required field: 'fields.{key}'")

    # Validate semester_detection section
    sem = config["semester_detection"]
    if not isinstance(sem, dict):
        raise ConfigError("'semester_detection' must be a dict")

    if "regex" not in sem:
        raise ConfigError("'semester_detection.regex' is required")

    if "scope" in sem:
        scope = sem["scope"]
        if scope not in _VALID_SEMESTER_SCOPES:
            raise ConfigError(
                f"Invalid semester_detection.scope '{scope}'. "
                f"Must be one of: {_VALID_SEMESTER_SCOPES}"
            )

    logger.debug("Config validation passed")


def merge_configs(
    auto_detected: Dict[str, Any], user_config: Dict[str, Any]
) -> Dict[str, Any]:
    """Merge auto-detected layout into a user config, filling missing values.

    User config takes precedence; auto-detected values fill in gaps.

    Args:
        auto_detected: Layout parameters detected automatically.
        user_config: User-supplied config (may be partial).

    Returns:
        Merged configuration dict.
    """
    merged = dict(user_config)

    # Merge layout section
    if "layout" in auto_detected:
        if "layout" not in merged:
            merged["layout"] = {}
        for key, value in auto_detected["layout"].items():
            if key not in merged["layout"] or merged["layout"][key] is None:
                merged["layout"][key] = value

    return merged
