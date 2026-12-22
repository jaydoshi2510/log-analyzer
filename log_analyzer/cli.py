"""Command-line interface.

Examples:
    python3 -m log_analyzer.cli data/sample.log
    python3 -m log_analyzer.cli data/sample.log --top 3
    python3 -m log_analyzer.cli data/sample.log --level ERROR
    python3 -m log_analyzer.cli data/sample.log --json
    python3 -m log_analyzer.cli data/sample.log --csv > top-errors.csv
    cat app.log | python3 -m log_analyzer.cli -
"""

from __future__ import annotations

import argparse
import json
import sys

from .analyzer import analyze, format_csv, format_report
from .parser import parse_file, parse_lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="log-analyzer",
        description="Parse a log file and summarize errors, warnings, and time patterns.",
    )
    parser.add_argument("path", help="Log file to analyze, or - to read from stdin")
    parser.add_argument("--top", type=int, default=5,
                        help="How many top error patterns to show (default: 5)")
    parser.add_argument("--level", choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
                        help="Only include entries at this level")
    parser.add_argument("--component", help="Only include entries from this component, e.g. auth")
    parser.add_argument("--json", action="store_true",
                        help="Output the summary as JSON instead of a text report")
    parser.add_argument("--csv", action="store_true",
                        help="Output top error patterns as CSV for spreadsheets")
    args = parser.parse_args(argv)

    try:
        if args.path == "-":
            entries = parse_lines(sys.stdin)
            source = "stdin"
        else:
            entries = parse_file(args.path)
            source = args.path
    except OSError as exc:
        print(f"error: cannot read {args.path}: {exc.strerror or exc}", file=sys.stderr)
        return 2

    if args.level:
        entries = [e for e in entries if e.level == args.level]
    if args.component:
        entries = [e for e in entries if e.component == args.component.lower()]

    summary = analyze(entries, top=max(args.top, 0))
    if args.csv:
        print(format_csv(summary))
    elif args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(format_report(summary, source=source))
    # Non-zero exit when errors are present, so this can gate a script/CI check.
    return 1 if summary["error_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
