import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from log_analyzer.analyzer import analyze, format_csv, format_report
from log_analyzer.parser import normalize_message, parse_line, parse_lines

SAMPLE = os.path.join(os.path.dirname(__file__), "..", "data", "sample.log")


class TestParser(unittest.TestCase):
    def test_standard_line(self):
        entry = parse_line("2026-12-19 09:14:02 ERROR [api] Upstream timeout")
        self.assertEqual(entry.level, "ERROR")
        self.assertEqual(entry.component, "api")
        self.assertEqual(entry.message, "Upstream timeout")
        self.assertEqual(entry.timestamp.hour, 9)

    def test_iso_timestamp_and_warn_alias(self):
        entry = parse_line("2026-12-19T09:14:02Z WARN [disk] Disk at 87%")
        self.assertEqual(entry.level, "WARNING")
        self.assertEqual(entry.component, "disk")

    def test_no_timestamp_or_component(self):
        entry = parse_line("ERROR Database connection refused")
        self.assertEqual(entry.level, "ERROR")
        self.assertEqual(entry.component, "unknown")
        self.assertIsNone(entry.timestamp)

    def test_unrecognized_line_is_kept_not_dropped(self):
        entry = parse_line("--- rotation marker ---")
        self.assertEqual(entry.level, "UNKNOWN")
        self.assertIn("rotation", entry.message)

    def test_blank_lines_skipped(self):
        self.assertEqual(len(parse_lines(["", "  ", "INFO ok"])), 1)

    def test_normalize_groups_same_error(self):
        a = normalize_message("Timeout after 3000ms for 10.0.0.5")
        b = normalize_message("Timeout after 5120ms for 10.0.0.9")
        self.assertEqual(a, b)
        self.assertEqual(a, "Timeout after <n> for <ip>")

    def test_normalize_keeps_word_spacing(self):
        self.assertEqual(
            normalize_message("Account locked after 5 failed attempts"),
            "Account locked after <n> failed attempts",
        )


class TestAnalyzer(unittest.TestCase):
    def setUp(self):
        self.entries = parse_lines([
            "2026-12-19 09:00:00 INFO [api] started",
            "2026-12-19 10:01:00 ERROR [api] Timeout after 3000ms for 10.0.0.5",
            "2026-12-19 10:02:00 ERROR [api] Timeout after 5120ms for 10.0.0.9",
            "2026-12-19 10:03:00 WARNING [disk] Disk usage at 87%",
            "2026-12-19 11:00:00 CRITICAL [db] Database down",
            "not a log line",
        ])
        self.summary = analyze(self.entries)

    def test_counts_and_error_rate(self):
        self.assertEqual(self.summary["total_lines"], 6)
        self.assertEqual(self.summary["error_count"], 3)  # 2 ERROR + 1 CRITICAL
        self.assertEqual(self.summary["warning_count"], 1)
        self.assertEqual(self.summary["unknown_lines"], 1)
        self.assertEqual(self.summary["error_rate_percent"], 50.0)

    def test_top_errors_grouped_by_pattern(self):
        top = self.summary["top_errors"][0]
        self.assertEqual(top["count"], 2)
        self.assertIn("Timeout", top["message"])
        self.assertEqual(top["components"], {"api": 2})
        self.assertEqual(self.summary["unique_error_patterns"], 2)

    def test_busiest_error_hour(self):
        self.assertEqual(self.summary["busiest_error_hour"], {"hour": 10, "errors": 2})
        self.assertEqual(self.summary["errors_by_hour"]["10"], 2)

    def test_empty_input(self):
        summary = analyze([])
        self.assertEqual(summary["total_lines"], 0)
        self.assertEqual(summary["error_rate_percent"], 0.0)
        self.assertIn("no errors", format_report(summary))

    def test_summary_is_json_serializable(self):
        json.dumps(self.summary)


class TestCliOnSample(unittest.TestCase):
    def run_cli(self, *args):
        root = os.path.join(os.path.dirname(__file__), "..")
        return subprocess.run(
            [sys.executable, "-m", "log_analyzer.cli", *args],
            capture_output=True, text=True, cwd=root,
        )

    def test_sample_report_and_exit_code(self):
        result = self.run_cli("data/sample.log")
        self.assertEqual(result.returncode, 1)  # errors present
        self.assertIn("Top error patterns", result.stdout)
        self.assertIn("Upstream timeout", result.stdout)
        self.assertIn("Busiest error hour: 10:00", result.stdout)

    def test_sample_json(self):
        result = self.run_cli("data/sample.log", "--json", "--top", "3")
        summary = json.loads(result.stdout)
        self.assertEqual(summary["top_errors"][0]["count"], 7)
        self.assertEqual(len(summary["top_errors"]), 3)

    def test_sample_csv_export(self):
        result = self.run_cli("data/sample.log", "--csv", "--top", "3")
        lines = result.stdout.strip().splitlines()
        self.assertEqual(lines[0], "rank,count,components,message,first_seen,last_seen")
        self.assertEqual(len(lines), 4)  # header plus 3 patterns
        self.assertTrue(lines[1].startswith("1,7,api,"))
        self.assertIn("Upstream timeout", lines[1])

    def test_format_csv_empty_summary(self):
        self.assertEqual(format_csv(analyze([])),
                         "rank,count,components,message,first_seen,last_seen")

    def test_format_csv_quotes_commas_in_message(self):
        entries = parse_lines(["2026-12-19 10:00:00 ERROR [api] Failed, retrying now"])
        output = format_csv(analyze(entries))
        self.assertIn('"Failed, retrying now"', output)

    def test_missing_file(self):
        result = self.run_cli("data/does-not-exist.log")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot read", result.stderr)


if __name__ == "__main__":
    unittest.main()
