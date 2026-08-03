# -*- coding: utf-8 -*-
"""
Unified CLI — click-based command-line interface for chsi-transcript-verifier.

Provides commands:
    chsi-verify parse --pdf file.pdf [--output result.json] [--config cfg.json]
    chsi-verify verify --pdf file.pdf --excel file.xls [--lang cn] [--json]
    chsi-verify fix --pdf file.pdf --excel file.xls [--output fixed.xls] [--dry-run]
    chsi-verify detect-layout --pdf file.pdf
"""

from __future__ import annotations

import json
import sys
from typing import Optional

import click

from src.models import Course, LayoutProfile, Transcript
from src.parser.pdf_parser import PdfParser
from src.utils import setup_logging


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


@click.group()
@click.option("--verbose", is_flag=True, help="Enable debug logging.")
@click.option("--quiet", is_flag=True, help="Suppress non-error output.")
@click.pass_context
def cli(ctx: click.Context, verbose: bool, quiet: bool) -> None:
    """CHSI Transcript Verifier — parse, verify, and fix university transcripts.

    Automatically detects PDF layout (columns, reading order, semester scope)
    and extracts course data for comparison with CHSI (学信网) Excel uploads.
    """
    ctx.ensure_object(dict)
    ctx.obj["logger"] = setup_logging(verbose=verbose, quiet=quiet)
    ctx.obj["verbose"] = verbose
    ctx.obj["quiet"] = quiet


# ---------------------------------------------------------------------------
# parse — extract courses from PDF
# ---------------------------------------------------------------------------


@cli.command()
@click.option("--pdf", required=True, type=click.Path(exists=True),
              help="PDF transcript file path.")
@click.option("--output", "-o", type=click.Path(),
              help="Output JSON file path (prints to stdout if omitted).")
@click.option("--config", "-c", type=click.Path(exists=True),
              help="JSON layout config file for config-driven mode.")
@click.option("--lang", default="cn", type=click.Choice(["cn", "en"]),
              help="Language mode (default: cn).")
@click.pass_context
def parse(
    ctx: click.Context,
    pdf: str,
    output: Optional[str],
    config: Optional[str],
    lang: str,
) -> None:
    """Parse a PDF transcript and output extracted course data as JSON.

    Uses automatic layout detection by default. Provide --config for
    explicit layout overrides.

    Example:

        chsi-verify parse --pdf transcript.pdf --output courses.json
    """
    logger = ctx.obj["logger"]

    try:
        parser = PdfParser(config_path=config, lang=lang) if config else PdfParser(lang=lang)
        transcript = parser.parse(pdf)

        result = {
            "source_file": transcript.source_file,
            "metadata": transcript.metadata,
            "courses": [c.to_dict() for c in transcript.courses],
        }

        json_output = json.dumps(result, ensure_ascii=False, indent=2)

        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(json_output)
            if not ctx.obj.get("quiet"):
                click.echo(f"Parsed {len(transcript.courses)} courses → {output}")
        else:
            click.echo(json_output)

    except Exception as e:
        logger.error("Parse failed: %s", e)
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# verify — compare PDF transcript against CHSI Excel
# ---------------------------------------------------------------------------


@cli.command()
@click.option("--pdf", required=True, type=click.Path(exists=True),
              help="PDF transcript file path.")
@click.option("--excel", required=True, type=click.Path(exists=True),
              help="CHSI (学信网) uploaded Excel file path.")
@click.option("--lang", default="cn",
              type=click.Choice(["cn", "en", "bilingual"]),
              help="Language mode (default: cn).")
@click.option("--json", "json_output", is_flag=True,
              help="Output results as JSON.")
@click.option("--config", "-c", type=click.Path(exists=True),
              help="JSON layout config for PDF parsing.")
@click.pass_context
def verify(
    ctx: click.Context,
    pdf: str,
    excel: str,
    lang: str,
    json_output: bool,
    config: Optional[str],
) -> None:
    """Verify a CHSI Excel file against the original PDF transcript.

    Compares each course's semester, score, credit, and category between
    the PDF and the Excel upload. Reports all discrepancies.

    Example:

        chsi-verify verify --pdf transcript.pdf --excel upload.xls
    """
    # Delegate to the existing verify module's logic
    from src.verify import compare, print_report, read_excel_courses

    logger = ctx.obj["logger"]

    try:
        # Parse PDF using new parser
        parser = PdfParser(config_path=config) if config else PdfParser(
            lang="cn" if lang != "en" else "en"
        )
        transcript = parser.parse(pdf)
        pdf_courses = transcript.to_dicts()

        # Read Excel
        excel_courses = read_excel_courses(
            excel,
            lang="bilingual" if lang == "bilingual" else "cn",
        )

        # Compare
        result = compare(pdf_courses, excel_courses)

        if json_output:
            click.echo(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            ok = print_report(result)
            if not ok:
                sys.exit(1)

    except Exception as e:
        logger.error("Verification failed: %s", e)
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# fix — auto-correct semester errors in Excel
# ---------------------------------------------------------------------------


@cli.command()
@click.option("--pdf", required=True, type=click.Path(exists=True),
              help="PDF transcript file path.")
@click.option("--excel", required=True, type=click.Path(exists=True),
              help="CHSI Excel file to fix.")
@click.option("--output", "-o", type=click.Path(),
              help="Output path (default: overwrite input).")
@click.option("--dry-run", is_flag=True,
              help="Preview fixes without writing.")
@click.option("--config", "-c", type=click.Path(exists=True),
              help="JSON layout config for PDF parsing.")
@click.pass_context
def fix(
    ctx: click.Context,
    pdf: str,
    excel: str,
    output: Optional[str],
    dry_run: bool,
    config: Optional[str],
) -> None:
    """Fix semester errors in a CHSI Excel file.

    Compares semesters between the PDF and Excel, then writes a corrected
    Excel file with proper semester assignments.

    Example:

        chsi-verify fix --pdf transcript.pdf --excel upload.xls --output fixed.xls
    """
    from src.fix import fix_semesters, print_fix_report
    from src.verify import compare, read_excel_courses

    logger = ctx.obj["logger"]

    try:
        if dry_run:
            parser = PdfParser(config_path=config) if config else PdfParser()
            transcript = parser.parse(pdf)
            pdf_courses = transcript.to_dicts()

            excel_lang = "bilingual" if "english" in excel.lower() else "cn"
            excel_courses = read_excel_courses(excel, lang=excel_lang)

            result = compare(pdf_courses, excel_courses)
            sem_errors = [e for e in result["errors"] if e["type"] == "semester"]

            click.echo(f"Would fix {len(sem_errors)} course(s):")
            for e in sem_errors:
                click.echo(
                    f"  {e['course']}: {e.get('excel_value', '?')} → "
                    f"{e.get('pdf_value', '?')}"
                )
        else:
            # Use the existing fix_semesters function
            report = fix_semesters(pdf, excel, output)
            print_fix_report(report)

    except Exception as e:
        logger.error("Fix failed: %s", e)
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# detect-layout — analyze and output PDF layout
# ---------------------------------------------------------------------------


@cli.command()
@click.option("--pdf", required=True, type=click.Path(exists=True),
              help="PDF transcript file path.")
@click.option("--output", "-o", type=click.Path(),
              help="Output JSON file path (prints to stdout if omitted).")
@click.option("--lang", default="cn", type=click.Choice(["cn", "en"]),
              help="Language mode.")
@click.pass_context
def detect_layout(
    ctx: click.Context,
    pdf: str,
    output: Optional[str],
    lang: str,
) -> None:
    """Detect and output the PDF layout profile as JSON.

    This is useful for creating a custom layout config: run this command,
    review the detected parameters, then save as a JSON config for use
    with --config in other commands.

    Example:

        chsi-verify detect-layout --pdf transcript.pdf

        chsi-verify detect-layout --pdf transcript.pdf --output layout.json
    """
    logger = ctx.obj["logger"]

    try:
        parser = PdfParser(lang=lang)  # Always auto-detect
        transcript = parser.parse(pdf)

        layout = transcript.metadata.get("layout", {})

        json_output = json.dumps(layout, ensure_ascii=False, indent=2)

        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(json_output)
            if not ctx.obj.get("quiet"):
                click.echo(f"Layout profile saved → {output}")
        else:
            click.echo(json_output)

    except Exception as e:
        logger.error("Layout detection failed: %s", e)
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Entry point for the chsi-verify console script."""
    cli(prog_name="chsi-verify")


if __name__ == "__main__":
    main()
