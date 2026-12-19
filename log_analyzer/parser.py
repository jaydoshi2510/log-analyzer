"""Parsing for common plain-text log lines.

Supported shapes (timestamp and component are optional)::

    2026-12-19 09:14:02 INFO  [auth] User jane.doe signed in
    2026-12-19T09:14:02Z ERROR [api] Upstream timeout after 3000ms
    2026-12-19 09:14:02 WARNING Disk usage at 87%
    ERROR Database connection refused

Lines that do not match are kept as level ``UNKNOWN`` with the raw text as
the message, so nothing is silently dropped during an investigation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

# Normalize common aliases so counts are not split across spellings.
_LEVEL_ALIASES = {"WARN": "WARNING", "FATAL": "CRITICAL", "ERR": "ERROR"}

_LINE_RE = re.compile(
    r"^\s*"
    r"(?:(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\s+)?"
    r"(?P<level>DEBUG|INFO|WARN(?:ING)?|ERROR|ERR|CRITICAL|FATAL)\b"
    r"[\s:\-]*"
    r"(?:\[(?P<component>[^\]]+)\]\s*)?"
    r"(?P<message>.*)$",
    re.IGNORECASE,
)


@dataclass
class LogEntry:
    timestamp: datetime | None
    level: str
    component: str
    message: str
    raw: str
    line_number: int


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    cleaned = value.replace("T", " ").rstrip("Z")
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return None


def parse_line(line: str, line_number: int = 0) -> LogEntry | None:
    """Parse one log line. Returns ``None`` for blank lines."""
    raw = line.rstrip("\n")
    if not raw.strip():
        return None
    match = _LINE_RE.match(raw)
    if not match:
        return LogEntry(
            timestamp=None,
            level="UNKNOWN",
            component="unknown",
            message=raw.strip(),
            raw=raw,
            line_number=line_number,
        )
    level = match.group("level").upper()
    level = _LEVEL_ALIASES.get(level, level)
    return LogEntry(
        timestamp=_parse_timestamp(match.group("ts")),
        level=level,
        component=(match.group("component") or "unknown").strip().lower(),
        message=match.group("message").strip(),
        raw=raw,
        line_number=line_number,
    )


def parse_lines(lines) -> list[LogEntry]:
    entries = []
    for number, line in enumerate(lines, start=1):
        entry = parse_line(line, number)
        if entry is not None:
            entries.append(entry)
    return entries


def parse_file(path: str) -> list[LogEntry]:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return parse_lines(handle)


# Values that differ per occurrence and would otherwise split one recurring
# problem into many "unique" messages: numbers, IPs, UUIDs, hex ids, emails.
_NORMALIZERS = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<ip>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "<email>"),
    (re.compile(r"\b0x[0-9a-f]+\b", re.I), "<hex>"),
    (re.compile(r"\b\d+(?:\.\d+)?(?:\s*(?:ms|s|%|mb|gb|kb)\b)?", re.I), "<n>"),
]


def normalize_message(message: str) -> str:
    """Collapse per-occurrence values so recurring errors group together.

    ``"Timeout after 3000ms for 10.0.0.5"`` and
    ``"Timeout after 5120ms for 10.0.0.9"`` both become
    ``"Timeout after <n> for <ip>"``.
    """
    normalized = message.strip()
    for pattern, replacement in _NORMALIZERS:
        normalized = pattern.sub(replacement, normalized)
    return re.sub(r"\s+", " ", normalized)
