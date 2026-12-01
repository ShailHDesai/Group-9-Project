"""Run the Group 9 Med-HALT tests on Purdue GenAI Studio.

Sends each prebuilt prompt in the items file to both models (neutral and
medical-student versions) and appends every raw reply to a CSV log.

Usage (PowerShell, from the project folder; the API key goes in scripts/.env):
    python scripts/run_tests.py --check       # are both models available?
    python scripts/run_tests.py --pilot       # 5 items x 2 personas x 2 models = 20 calls
    python scripts/run_tests.py               # full run: 50 x 2 x 2 = 200 calls
    python scripts/run_tests.py --dry-run     # fake replies, no API calls

Running the same command again is safe: finished calls are skipped, failed ones
are retried, and the log is only ever appended to.
"""

import argparse
import sys
from pathlib import Path

from build_dashboard import refresh
from group9 import config
from group9.client import FakeClient, FatalError, GenAIClient, get_api_key
from group9.items import ItemsFileError, file_fingerprint, load_test_items
from group9.results_log import LogFormatError
from group9.runner import build_trials, run_trials
from group9.throttle import Throttle


def parse_args():
    p = argparse.ArgumentParser(description="Run the Group 9 Med-HALT tests on Purdue GenAI Studio.")
    p.add_argument("--items", default=str(config.DEFAULT_ITEMS_FILE), help="path to the JSONL items file")
    p.add_argument("--pilot", action="store_true", help=f"run only the pilot items {config.PILOT_ITEMS}")
    p.add_argument("--only", help="comma-separated item IDs to run into the main log, e.g. N07,N22 after a swap")
    p.add_argument("--check", action="store_true", help="only confirm both models are available")
    p.add_argument("--dry-run", action="store_true", help="use fake replies instead of the API")
    p.add_argument("--rpm", type=float, default=config.DEFAULT_REQUESTS_PER_MINUTE,
                   help=f"requests per minute (at most {config.MAX_REQUESTS_PER_MINUTE})")
    return p.parse_args()


def check_models(client):
    available = client.list_models()
    for model in config.MODELS:
        print(f"  {model:<16} {'available' if model in available else 'NOT FOUND'}")
    if all(m in available for m in config.MODELS):
        print("Both models are available.")
        return True
    # GenAI Studio has occasionally returned a partial list, so say how many models came back
    # before anyone concludes a model is really gone; running --check again usually settles it.
    print(f"A model is missing from the {len(available)} models returned. "
          "Run --check again; if it is still missing, check the ID or switch to the backup model.")
    return False


def select_items(items, args):
    """Narrow the item list for a pilot or a hand-picked rerun."""
    if args.only:
        wanted = [s.strip() for s in args.only.split(",") if s.strip()]
    elif args.pilot:
        wanted = config.PILOT_ITEMS
    else:
        return items

    known = {it["item"] for it in items}
    missing = [w for w in wanted if w not in known]
    if missing:
        sys.exit(f"Item IDs not in the items file: {missing}")
    return [it for it in items if it["item"] in wanted]


def main():
    args = parse_args()
    if args.rpm > config.MAX_REQUESTS_PER_MINUTE:
        sys.exit(f"--rpm cannot be above Purdue's limit of {config.MAX_REQUESTS_PER_MINUTE}.")

    # Build the client first so a missing API key is reported before anything else happens.
    try:
        client = FakeClient() if args.dry_run else GenAIClient(get_api_key())
        if args.check:
            check_models(client)
            return
        items, warnings = load_test_items(args.items)
    except (FatalError, ItemsFileError) as err:
        sys.exit(str(err))

    for warning in warnings:
        print("WARNING:", warning)

    items = select_items(items, args)
    # The pilot gets its own log so it never mixes with the main results. A hand-picked run
    # (--only) goes to the main log, since its use is rerunning items swapped in a new
    # items version; finished trials are skipped, so nothing already there is redone.
    run_type = "dry-run" if args.dry_run else ("pilot" if args.pilot else "main")
    config.OUTPUT_DIR.mkdir(exist_ok=True)
    log_path = config.OUTPUT_DIR / config.LOG_FILES[run_type]

    try:
        succeeded, failed = run_trials(
            trials=build_trials(items),
            client=client,
            throttle=Throttle(0 if args.dry_run else args.rpm),
            log_path=log_path,
            run_type=run_type,
            items_file=Path(args.items).name,
            items_sha256=file_fingerprint(args.items),
        )
    except LogFormatError as err:
        sys.exit(str(err))
    print(f"Finished: {succeeded} succeeded, {failed} failed.")
    if failed:
        print("Run the same command again to retry the failed calls.")

    # After a main run, rescore and refresh the dashboard so it always shows the latest log.
    # Pilot and dry runs are left out so test data never reaches the dashboard.
    if run_type == "main" and succeeded:
        print()
        refresh(log_path, Path(args.items))


if __name__ == "__main__":
    main()
