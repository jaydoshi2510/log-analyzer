"""Aggregation over parsed log entries: counts, top errors, time patterns."""

from __future__ import annotations

import csv
import io
from collections import Counter

from .parser import LEVELS, LogEntry, normalize_message

ERROR_LEVELS = ("ERROR", "CRITICAL")


def analyze(entries: list[LogEntry], top: int = 5) -> dict:
    """Return a JSON-serializable summary of ``entries``."""
    total = len(entries)
    by_level = Counter(entry.level for entry in entries)
    by_component = Counter(entry.component for entry in entries)

    error_entries = [e for e in entries if e.level in ERROR_LEVELS]
    warning_entries = [e for e in entries if e.level == "WARNING"]

    # Group errors by normalized message so the same failure with different
    # ids / timings / IPs counts once, with an example line kept for context.
    grouped: dict[str, dict] = {}
    for entry in error_entries:
        key = normalize_message(entry.message)
        bucket = grouped.setdefault(
            key,
            {
                "message": key,
                "count": 0,
                "components": Counter(),
                "example": entry.raw,
                "first_seen": entry.timestamp,
                "last_seen": entry.timestamp,
            },
        )
        bucket["count"] += 1
        bucket["components"][entry.component] += 1
        if entry.timestamp:
            if bucket["first_seen"] is None or entry.timestamp < bucket["first_seen"]:
                bucket["first_seen"] = entry.timestamp
            if bucket["last_seen"] is None or entry.timestamp > bucket["last_seen"]:
                bucket["last_seen"] = entry.timestamp

    top_errors = sorted(grouped.values(), key=lambda b: (-b["count"], b["message"]))[:top]
    for bucket in top_errors:
        bucket["components"] = dict(bucket["components"].most_common())
        bucket["first_seen"] = bucket["first_seen"].isoformat() if bucket["first_seen"] else None
        bucket["last_seen"] = bucket["last_seen"].isoformat() if bucket["last_seen"] else None

    # Hour-of-day pattern: when do errors actually happen?
    errors_by_hour = Counter(
        e.timestamp.hour for e in error_entries if e.timestamp is not None
    )
    entries_by_hour = Counter(
        e.timestamp.hour for e in entries if e.timestamp is not None
    )
    busiest_error_hour = None
    if errors_by_hour:
        hour, count = max(errors_by_hour.items(), key=lambda item: (item[1], -item[0]))
        busiest_error_hour = {"hour": hour, "errors": count}

    timestamps = [e.timestamp for e in entries if e.timestamp is not None]

    return {
        "total_lines": total,
        "parsed_lines": total - by_level.get("UNKNOWN", 0),
        "unknown_lines": by_level.get("UNKNOWN", 0),
        "time_range": {
            "first": min(timestamps).isoformat() if timestamps else None,
            "last": max(timestamps).isoformat() if timestamps else None,
        },
        "by_level": {level: by_level.get(level, 0) for level in (*LEVELS, "UNKNOWN") if by_level.get(level)},
        "by_component": dict(by_component.most_common()),
        "error_count": len(error_entries),
        "warning_count": len(warning_entries),
        "error_rate_percent": round(100 * len(error_entries) / total, 2) if total else 0.0,
        "unique_error_patterns": len(grouped),
        "top_errors": top_errors,
        "errors_by_hour": {f"{hour:02d}": errors_by_hour.get(hour, 0) for hour in sorted(entries_by_hour)},
        "busiest_error_hour": busiest_error_hour,
    }


def format_report(summary: dict, source: str = "") -> str:
    """Render the summary as a plain-text report for a terminal / ticket."""
    lines = []
    title = f"Log analysis{f': {source}' if source else ''}"
    lines.append(title)
    lines.append("=" * len(title))
    lines.append(f"Lines analyzed : {summary['total_lines']} "
                 f"({summary['unknown_lines']} unrecognized)")
    time_range = summary["time_range"]
    if time_range["first"]:
        lines.append(f"Time range     : {time_range['first']} -> {time_range['last']}")
    lines.append(f"Errors         : {summary['error_count']} "
                 f"({summary['error_rate_percent']}% of lines, "
                 f"{summary['unique_error_patterns']} unique patterns)")
    lines.append(f"Warnings       : {summary['warning_count']}")
    lines.append("")
    lines.append("By level:")
    for level, count in summary["by_level"].items():
        lines.append(f"  {level:<9} {count}")
    lines.append("")
    lines.append("By component:")
    for component, count in summary["by_component"].items():
        lines.append(f"  {component:<12} {count}")
    lines.append("")
    lines.append(f"Top error patterns (grouped, values normalized):")
    if not summary["top_errors"]:
        lines.append("  (no errors found)")
    for rank, error in enumerate(summary["top_errors"], start=1):
        components = ", ".join(error["components"])
        lines.append(f"  {rank}. [{error['count']}x] ({components}) {error['message']}")
        if error["first_seen"]:
            lines.append(f"     first {error['first_seen']}  last {error['last_seen']}")
    lines.append("")
    lines.append("Errors by hour:")
    if summary["errors_by_hour"]:
        peak = max(summary["errors_by_hour"].values()) or 1
        for hour, count in summary["errors_by_hour"].items():
            bar = "#" * round(30 * count / peak) if count else ""
            lines.append(f"  {hour}:00  {count:>3} {bar}")
        busiest = summary["busiest_error_hour"]
        if busiest:
            lines.append(f"  Busiest error hour: {busiest['hour']:02d}:00 "
                         f"({busiest['errors']} errors)")
    else:
        lines.append("  (no timestamps found)")
    return "\n".join(lines)


def format_csv(summary: dict) -> str:
    """Render top error patterns as CSV for spreadsheets and trend tracking.

    Columns: rank, count, components, message, first_seen, last_seen.
    Components are joined with a semicolon so the field stays one column.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["rank", "count", "components", "message", "first_seen", "last_seen"])
    for rank, error in enumerate(summary["top_errors"], start=1):
        writer.writerow([
            rank,
            error["count"],
            ";".join(error["components"]),
            error["message"],
            error["first_seen"] or "",
            error["last_seen"] or "",
        ])
    return buffer.getvalue().rstrip("\n")
