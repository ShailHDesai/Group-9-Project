"""Score the main run and refresh the dashboard data.

run_tests.py calls this automatically after a main run, so normally you don't
need it. Run it by hand after Rishi updates outputs/review_overrides.csv, or to
point the dashboard at a different log.

Usage (from the project folder):
    python scripts/build_dashboard.py
    python scripts/build_dashboard.py --log outputs/raw_outputs.csv --items Datasets/Group9_Items_v2.jsonl
"""

import argparse
import sys
from pathlib import Path

from group9 import config, dashboard, report
from group9.items import ItemsFileError, load_answer_keys


def refresh(log_path, items_path, report_line=print):
    """Score the log, write the scored CSV, make sure the review sheet exists, rebuild the data file."""
    keys = load_answer_keys(items_path)
    scored = report.score_log(log_path, keys, warn=report_line)
    scored_path = report.scored_path_for(log_path)
    report.write_scored_csv(scored_path, scored)
    if dashboard.ensure_review_file(scored):
        report_line(f"Review sheet created for the Unclear replies: {dashboard.REVIEW_FILE}")
    data_path = dashboard.build(scored, log_path, items_path)
    report_line(f"Scored {len(scored)} replies -> {scored_path}")
    report_line(f"Dashboard data updated -> {data_path}")
    report_line(f"Single-file copy for sharing -> {dashboard.SHARE_FILE}")
    return scored


def main():
    p = argparse.ArgumentParser(description="Score the main run and refresh the dashboard data.")
    p.add_argument("--log", default=str(config.OUTPUT_DIR / config.LOG_FILES["main"]))
    p.add_argument("--items", default=str(config.DEFAULT_ITEMS_FILE))
    args = p.parse_args()

    if not Path(args.log).exists():
        sys.exit(f"Log not found: {args.log}")
    try:
        refresh(Path(args.log), Path(args.items))
    except ItemsFileError as err:
        sys.exit(str(err))
    print(f"Open {dashboard.DASHBOARD_DIR / 'Group9_Dashboard.html'} (or refresh it if it's already open).")


if __name__ == "__main__":
    main()
