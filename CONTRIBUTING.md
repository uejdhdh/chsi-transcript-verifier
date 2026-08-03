# Contributing

Thanks for your interest in improving the CHSI Transcript Verifier!

## Development Setup

```bash
# Clone and install in development mode
git clone https://github.com/uejdhdh/chsi-transcript-verifier.git
cd chsi-transcript-verifier
pip install -e ".[dev]"
```

## Running Tests

```bash
# Run the full test suite
python -m pytest

# Run with coverage
python -m pytest --cov=src --cov-report=term-missing

# Run a specific test file
python -m pytest tests/test_layout_detector.py -v
```

## Code Style

This project uses:
- **Black** for code formatting (line width 88)
- **isort** for import sorting (Black profile)
- **Type annotations** on all public functions (`from __future__ import annotations`)
- **Google-style docstrings** on all public classes and methods

Format before committing:
```bash
black src/ tests/
isort src/ tests/
```

## Architecture

```
src/parser/
├── base.py              # ABC TranscriptParser
├── layout_detector.py   # 1D histogram column detection
├── semester_detector.py # Regex-based semester header matching
├── row_extractor.py     # Line grouping + noise filtering
├── field_mapper.py      # Field→column mapping (name/score/credit/category)
├── pdf_parser.py        # Main orchestrator
└── config_loader.py     # JSON config loading + validation
```

The parsing pipeline:
1. **Extract words** — pdfplumber extracts all words with (x0, y0, x1, y1) coordinates
2. **Detect layout** — histogram peak detection finds column boundaries; y-alignment analysis infers reading order
3. **Organize pages** — words sorted into (page, column) buckets
4. **Parse sequentially** — following the reading order, each line is checked for semester headers, then for course data
5. **Map fields** — category keyword matching splits `name | category | score | credit`

## Adding Support for a New University

1. Run `chsi-verify detect-layout --pdf transcript.pdf` to see auto-detected layout
2. If auto-detection works, no further action needed
3. If it needs tuning, save the output, adjust parameters, and use `--config layout.json`

## Adding a New Semester Pattern

Add a (regex, normalizer, description) tuple to `DEFAULT_SEMESTER_PATTERNS` in
[src/parser/semester_detector.py](src/parser/semester_detector.py). The regex
must capture `year1`, `year2`, and `sem_cn`/`sem_num` named groups.

## Adding a New Course Category

Add the category string to `CN_CATEGORIES` or `EN_CATEGORIES` in
[src/parser/field_mapper.py](src/parser/field_mapper.py), or provide them
via the JSON config's `categories` list.

## License

By contributing, you agree that your contributions will be licensed under
the MIT License.
