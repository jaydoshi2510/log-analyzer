# Log Analyzer

A Python CLI that parses application/support log files and answers the first questions of any incident: *how many errors, which ones keep recurring, which component, and when did it start?*

## The problem

When users report "the app is down," the evidence is usually in a log file nobody wants to read line by line. The same failure also appears dozens of times with different IPs, timings, and user IDs, so a plain text search overcounts unique problems and hides the real pattern. This tool groups those repeats, counts by level and component, and shows the error pattern over time, the summary you would paste into an incident ticket.

## Features

- **Tolerant parsing**, standard `2026-12-19 09:14:02 ERROR [api] message` lines, ISO timestamps, `WARN`/`FATAL` aliases, lines without timestamp/component; unrecognized lines are counted, never silently dropped
- **Error grouping**, messages are normalized (numbers, IPs, emails, UUIDs, hex IDs become placeholders) so `Timeout after 3000ms for 10.0.0.5` and `Timeout after 5120ms for 10.0.0.9` count as one recurring pattern, with first/last seen and an example line
- **Counts that matter**, by level, by component, error rate, warning count, unique error patterns
- **Time patterns**, errors-by-hour bar chart in the terminal and the busiest error hour, to spot bursts vs. steady failures
- **Filters, JSON, and CSV**, `--level`, `--component`, `--top N`, `--json` for piping into other tools, and `--csv` to export top error patterns for a spreadsheet or trend tracking
- **Script-friendly exit code**, exits `1` when errors are present, `2` on unreadable files, so it can gate a cron/CI check; reads stdin with `-`

## Tech

Python 3.10+ standard library only (`argparse`, `re`, `json`, `collections`). Zero external dependencies.

## Setup

```bash
git clone https://github.com/jaydoshi2510/log-analyzer.git
cd log-analyzer
python3 -m log_analyzer.cli --help
```

## Usage

Analyze the included sample log (a simulated day of auth/API/database/disk events):

```bash
python3 -m log_analyzer.cli data/sample.log
```

Real output:

```
Log analysis: data/sample.log
=============================
Lines analyzed : 51 (1 unrecognized)
Time range     : 2026-12-19T08:02:11 -> 2026-12-19T15:38:54
Errors         : 17 (33.33% of lines, 8 unique patterns)
Warnings       : 12

By level:
  INFO      21
  WARNING   12
  ERROR     16
  CRITICAL  1
  UNKNOWN   1

By component:
  api          18
  auth         11
  db           7
  disk         5
  sync         3
  vpn          2
  email        2
  queue        1
  backup       1
  unknown      1

Top error patterns (grouped, values normalized):
  1. [7x] (api) Upstream timeout after <n> calling inventory-service from <ip>
     first 2026-12-19T09:02:48  last 2026-12-19T12:02:07
  2. [2x] (db) Database connection refused to <ip>
     first 2026-12-19T09:18:03  last 2026-12-19T09:18:29
  3. [2x] (db) Query timeout after <n> on table tickets
     first 2026-12-19T13:04:48  last 2026-12-19T13:05:12
  4. [2x] (email) SMTP delivery failed for <email>: mailbox full
     first 2026-12-19T11:03:26  last 2026-12-19T14:51:08
  5. [1x] (auth) Account locked for marcus.lee after <n> failed attempts
     first 2026-12-19T08:17:31  last 2026-12-19T08:17:31

Errors by hour:
  08:00    1 #####
  09:00    4 ####################
  10:00    6 ##############################
  11:00    1 #####
  12:00    1 #####
  13:00    2 ##########
  14:00    2 ##########
  15:00    0
  Busiest error hour: 10:00 (6 errors)
```

That one screen already tells the story: an inventory-service timeout burst peaked at 10:00 (circuit breaker territory), separate from a brief database refusal at 09:18 and a disk filling up through the afternoon.

More options:

```bash
python3 -m log_analyzer.cli data/sample.log --top 3          # fewer patterns
python3 -m log_analyzer.cli data/sample.log --component auth # one component only
python3 -m log_analyzer.cli data/sample.log --level ERROR --json
python3 -m log_analyzer.cli data/sample.log --csv > top-errors.csv
cat /var/log/app.log | python3 -m log_analyzer.cli -         # stdin
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

18 tests covering parsing variants, message normalization/grouping, counts and error rate, busiest-hour detection, empty input, JSON and CSV output, and CLI exit codes against the sample log.

## Project structure

```
log_analyzer/
  parser.py     # log-line parsing + message normalization
  analyzer.py   # aggregation: counts, top errors, hourly pattern, report
  cli.py        # argparse CLI (text/JSON, filters, exit codes)
data/
  sample.log    # simulated day of support-relevant log events
tests/
  test_log_analyzer.py
```

## What this demonstrates

Log-driven troubleshooting and root-cause habits from application support: separating one recurring failure from noise, using timestamps to find when an incident started, and turning raw logs into a summary a team can act on. Built as a portfolio project; the sample log is simulated data, not production logs.

## Future improvements

- Multi-line stack-trace folding
- `--since` / `--until` time-window filters

## License

MIT, see [LICENSE](LICENSE).
