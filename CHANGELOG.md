# Changelog

All notable changes to the CHSI Transcript Verifier project.

## [2.0.0] — 2026-08-03

### Added
- **Universal layout detection engine**: Automatically detects 1–5 column layouts
  using 1D histogram gap detection (no ML dependencies).
- **Reading order inference**: Automatically determines `column_first` vs
  `row_first` text flow from y-coordinate alignment patterns.
- **Config-driven fallback mode**: JSON layout configuration files for
  universities where auto-detection needs guidance.
- **Modular parser architecture**: `src/parser/` package with separate modules
  for layout detection, semester detection, row extraction, and field mapping.
- **Data model layer**: `Course`, `Transcript`, and `LayoutProfile` dataclasses
  with type annotations and backward-compatible `to_dict()` methods.
- **Click-based unified CLI**: `chsi-verify` command with `parse`, `verify`,
  `fix`, and `detect-layout` subcommands.
- **Exception hierarchy**: `TranscriptError` → `PDFParseError`,
  `LayoutDetectionError`, `ConfigError`.
- **Structured logging**: Replaces all `print()` calls with `logging` module.
- **Comprehensive test suite**: 30+ tests across layout, semester, field
  mapping, and integration using synthetic word coordinate data.
- **pyproject.toml**: Build system, pytest/black/isort config, and
  `pip install -e .` support.
- **CONTRIBUTING.md**: Contribution guidelines for the project.
- **Expanded semester detection**: Supports 8 regex patterns including
  Chinese numerals (第一学期), season-based (春季学期), and English formats.

### Changed
- **BREAKING internally**: `extract_pdf.py` rewritten as a thin compatibility
  wrapper delegating to the new parser. Old public API preserved.
- `verify.py` and `fix.py` now use the new `PdfParser` internally while
  maintaining their v1.x argparse CLI.
- `src/__init__.py` re-exports core types: `Course`, `Transcript`,
  `LayoutProfile`, and exception classes.
- `requirements.txt` adds `click>=8.0.0`.

### Removed
- Hardcoded 35%/68% column boundary ratios for Soochow University.
- Hardcoded skip patterns and category lists (now configurable).
- Duplicated CN/EN parsing logic (unified in the parser pipeline).

## [1.0.0] — 2025-05-02

### Added
- Initial release with three-column flow layout parser for Soochow University.
- PDF-to-Excel verification (`src/verify.py`).
- Automatic semester fixer (`src/fix.py`).
- Claude Code skill integration (`.claude/skills/chsi-verify.md`).
