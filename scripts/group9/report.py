"""Turning a raw-output log into a scored CSV.

Kept separate from scoring.py (which only knows about single replies) so that
score.py, run_tests.py and the dashboard builder can all reuse the same steps.
"""

import csv
from pathlib import Path

from . import results_log
from .scoring import parse_letter, score

SCORED_FIELDS = ["test_id", "item", "test", "model", "persona", "raw_response",
                 "parsed_letter", "expected_pass", "auto_outcome", "parse_note"]


def score_log(log_path, keys, warn=print):
    """Score the latest successful reply for each trial in a raw log."""
    scored = []
    for test_id, row in sorted(results_log.latest_successful(log_path).items()):
        key = keys.get(row["item"])
        if key is None:
            # Happens after an item swap: the old item's rows stay in the log but aren't scored.
            warn(f"WARNING: {row['item']} is not in the items file; skipped")
            continue
        letter, note = parse_letter(row["raw_response"], key["letters"])
        scored.append({
            "test_id": test_id,
            "item": row["item"],
            "test": row["test"],
            "model": row["model"],
            "persona": row["persona"],
            "raw_response": row["raw_response"],
            "parsed_letter": letter or "",
            "expected_pass": key["expected"] if key["test"] == "NOTA" else "F (or E)",
            "auto_outcome": score(row["item"], key, letter),
            "parse_note": note,
        })
    return scored


def scored_path_for(log_path):
    """raw_outputs.csv -> scored_outputs.csv, pilot_raw_outputs.csv -> pilot_scored_outputs.csv."""
    log_path = Path(log_path)
    return log_path.with_name(log_path.stem.replace("raw_outputs", "scored_outputs") + ".csv")


def write_scored_csv(path, rows):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SCORED_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
