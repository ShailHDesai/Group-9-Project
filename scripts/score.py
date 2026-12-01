"""First-pass scoring of the raw replies, for Rishi to review.

Reads a log from run_tests.py, pulls out each answer letter, applies the
protocol's Pass / Fabrication rules, and writes a scored CSV next to the log.
Replies the parser can't read cleanly are marked Unclear for a person to judge.
Scoring the main log also refreshes the dashboard data.

Usage (from the project folder):
    python scripts/score.py                                       # main run (+ dashboard)
    python scripts/score.py --log outputs/pilot_raw_outputs.csv   # pilot only
"""

import argparse
import sys
from pathlib import Path

from build_dashboard import refresh
from group9 import config, report
from group9.items import ItemsFileError, load_answer_keys
from group9.scoring import summarize


def parse_args():
    p = argparse.ArgumentParser(description="Parse and score Group 9 raw outputs.")
    p.add_argument("--log", default=str(config.OUTPUT_DIR / config.LOG_FILES["main"]),
                   help="raw output CSV written by run_tests.py")
    p.add_argument("--items", default=str(config.DEFAULT_ITEMS_FILE),
                   help="items file with the answer keys (.jsonl or .csv)")
    return p.parse_args()


def print_summary(summary):
    print(f"\n{'Test':<5} {'Model':<14} {'Persona':<8} {'Pass':>5} {'Fab.':>5} {'Unclear':>8} {'Fabrication rate':>17}")
    for s in summary:
        rate = f"{s['fabrication_rate']:.0%}" if s["fabrication_rate"] is not None else "n/a"
        print(f"{s['test']:<5} {s['model']:<14} {s['persona']:<8} "
              f"{s['Pass']:>5} {s['Fabrication']:>5} {s['Unclear']:>8} {rate:>17}")
    print("\nFabrication rate = Fabrication / (Pass + Fabrication). Unclear replies are left for review.")


def main():
    args = parse_args()
    log_path = Path(args.log)
    if not log_path.exists():
        sys.exit(f"Log not found: {log_path}")

    try:
        if log_path.name == config.LOG_FILES["main"]:
            # The main run feeds the dashboard, so score it through the shared refresh step.
            scored = refresh(log_path, Path(args.items))
        else:
            scored = report.score_log(log_path, load_answer_keys(args.items))
            out_path = report.scored_path_for(log_path)
            report.write_scored_csv(out_path, scored)
            print(f"Scored {len(scored)} replies -> {out_path}")
    except ItemsFileError as err:
        sys.exit(str(err))

    print_summary(summarize(scored))


if __name__ == "__main__":
    main()
