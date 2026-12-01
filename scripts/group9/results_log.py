"""The raw-response log.

The log is append-only: rows are added, never edited or deleted. A failed call
stays in the file next to its later successful retry, which keeps an honest
record of what happened during the run.
"""

import csv
from pathlib import Path

FIELDS = [
    "run_order", "test_id", "run_type", "item", "test", "model", "persona",
    "prompt", "raw_response", "response_model", "finish_reason", "completion_tokens",
    "error", "attempts", "latency_s", "timestamp_utc", "temperature", "max_tokens",
    "items_file", "items_sha256",
]


class LogFormatError(Exception):
    """An existing log has different columns, so appending to it would scramble the file."""


def check_header(path):
    """Refuse to append to a log written by an older version of the script."""
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        header = next(csv.reader(f), [])
    if header != FIELDS:
        raise LogFormatError(
            f"{path} has different columns from this version of the script. "
            "Rename or move it before running again; it is kept as a record, never overwritten."
        )


def append_row(path, row):
    path = Path(path)
    is_new = not path.exists()
    # Write a byte-order mark only when creating the file, so Excel opens it as UTF-8
    # and appended rows don't get a stray mark in the middle of the file.
    with path.open("a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def read_rows(path):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def completed_trials(path):
    """(test_id, prompt) pairs that already have a successful reply, so a rerun can skip them.

    The prompt is part of the key on purpose: if a new items version swaps a question
    but keeps its ID (say N07), the new prompt doesn't match the logged one, so the
    swapped item runs again while unchanged items are skipped.
    """
    return {(row["test_id"], row["prompt"]) for row in read_rows(path) if not row.get("error")}


def latest_successful(path):
    """The most recent successful row for each trial; this is what gets scored."""
    latest = {}
    for row in read_rows(path):
        if not row.get("error"):
            latest[row["test_id"]] = row  # later rows win
    return latest
