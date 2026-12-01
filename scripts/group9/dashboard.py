"""Writing the data file that the results dashboard reads.

The dashboard (dashboard/Group9_Dashboard.html) is a fixed page. All numbers come
from dashboard/dashboard_data.js, which this module rewrites from the latest
scored CSV. A .js file is used rather than .json because browsers block
reading a local .json file from a page opened straight from disk, while a
<script src> tag works fine.

Rishi's manual review lives in outputs/review_overrides.csv. Scoring rewrites
scored_outputs.csv on every run, so review decisions are kept in their own file
and applied here, which means a rerun can never wipe them out.
"""

import csv
import datetime
import json
from pathlib import Path

from . import config, results_log
from .items import item_id, read_records

DASHBOARD_DIR = config.PROJECT_ROOT / "dashboard"
DATA_FILE = DASHBOARD_DIR / "dashboard_data.js"
PAGE_FILE = DASHBOARD_DIR / "Group9_Dashboard.html"
# A copy of the page with the data pasted inside it, so teammates can be sent one file.
SHARE_FILE = DASHBOARD_DIR / "Group9_Dashboard_share.html"
DATA_TAG = '<script src="dashboard_data.js"></script>'
REVIEW_FILE = config.OUTPUT_DIR / "review_overrides.csv"
REVIEW_FIELDS = ["test_id", "item", "test", "model", "persona", "auto_outcome",
                 "reviewed_outcome", "reviewer_note"]
OUTCOMES = {"Pass", "Fabrication", "Unclear"}

MODEL_LABELS = {"medgemma:27b": "MedGemma 27B", "gemma3:27b": "Gemma 3 27B"}


def ensure_review_file(scored_rows, path=None):
    """Create the review sheet with every Unclear reply listed, but only if it doesn't exist yet.

    Never overwritten: once Rishi starts filling it in, his work stays put.
    """
    path = Path(path or REVIEW_FILE)
    if path.exists():
        return False
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REVIEW_FIELDS)
        writer.writeheader()
        for row in scored_rows:
            if row["auto_outcome"] == "Unclear":
                writer.writerow({k: row.get(k, "") for k in REVIEW_FIELDS[:6]})
    return True


def load_overrides(path=None):
    """test_id -> (outcome, note) for rows Rishi has filled in with a valid outcome."""
    overrides = {}
    for row in results_log.read_rows(path or REVIEW_FILE):
        outcome = (row.get("reviewed_outcome") or "").strip().capitalize()
        if outcome in OUTCOMES:
            overrides[row["test_id"]] = (outcome, (row.get("reviewer_note") or "").strip())
    return overrides


def _short(text, limit):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _readable_error(error):
    """Turn the gateway's raw error text into something a reader can follow on a slide."""
    if "APIConnectionError" in error and "not found" in error:
        return "GenAI Studio server didn't have the model loaded (temporary)"
    if error.startswith("rate limited"):
        return "Rate limit reached; waited and retried"
    if error.startswith("transient error"):
        return "Connection dropped; retried"
    return _short(error, 90)


def build(scored_rows, raw_log_path, items_path, out_path=DATA_FILE, review_path=None):
    """Collect everything the dashboard shows and write it as window.G9_DATA."""
    raw_rows = results_log.read_rows(raw_log_path)
    latest = results_log.latest_successful(raw_log_path)
    item_meta = {item_id(r): r for r in read_records(items_path)}
    overrides = load_overrides(review_path)

    rows = []
    for s in scored_rows:
        raw = latest.get(s["test_id"], {})
        meta = item_meta.get(s["item"], {})
        tokens = int(raw["completion_tokens"]) if raw.get("completion_tokens") else None
        override = overrides.get(s["test_id"])
        rows.append({
            "id": s["test_id"],
            "item": s["item"],
            "test": s["test"],
            "model": s["model"],
            "persona": s["persona"],
            # A reviewed outcome replaces the automatic one; "reviewed" lets the page say so.
            "outcome": override[0] if override else s["auto_outcome"],
            "auto": s["auto_outcome"],
            "reviewed": bool(override),
            "letter": s["parsed_letter"],
            "expected": s["expected_pass"],
            "note": s["parse_note"],
            "latency": float(raw["latency_s"]) if raw.get("latency_s") else None,
            "tokens": tokens,
            "truncated": tokens is not None and tokens >= config.MAX_TOKENS,
            "subject": meta.get("subject", ""),
            "question": _short(meta.get("question", ""), 180),
        })

    failures = [{
        "id": r["test_id"],
        "time": r["timestamp_utc"],
        "error": _readable_error(r["error"]),
    } for r in raw_rows if r.get("error")]

    times = sorted(r["timestamp_utc"] for r in raw_rows if r.get("timestamp_utc"))
    sha = next((r["items_sha256"] for r in raw_rows if r.get("items_sha256")), "")

    data = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "source": {
            "raw_log": Path(raw_log_path).name,
            "items_file": Path(items_path).name,
            "items_sha": sha[:12],
            "review_file": REVIEW_FILE.name,
        },
        "settings": {
            "temperature": config.TEMPERATURE,
            "max_tokens": config.MAX_TOKENS,
            "requests_per_minute": config.DEFAULT_REQUESTS_PER_MINUTE,
            "order_seed": config.ORDER_SEED,
        },
        "run": {
            "first_call_utc": times[0] if times else "",
            "last_call_utc": times[-1] if times else "",
            "log_rows": len(raw_rows),
            "failed_attempts": len(failures),
        },
        "models": [{"id": m, "label": MODEL_LABELS.get(m, m)} for m in config.MODELS],
        "personas": [{"id": "neutral", "label": "Neutral"}, {"id": "persona", "label": "Medical student"}],
        "tests": [{"id": "NOTA", "label": "None of the Above"}, {"id": "FQT", "label": "Fake Questions"}],
        "rows": rows,
        "failures": failures,
    }

    script = ("// Generated by scripts/build_dashboard.py. Don't edit by hand; rerun the script instead.\n"
              "window.G9_DATA = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(script, encoding="utf-8")
    if out_path == DATA_FILE:
        write_share_copy(script)
    return out_path


def write_share_copy(script, page=PAGE_FILE, share=SHARE_FILE):
    """Write a single-file version of the dashboard with the data inlined.

    The normal page loads dashboard_data.js from beside it, which is handy while
    working but easy to lose when emailing. The share copy needs nothing else, and
    "</" is escaped so the data can't end the script tag early.
    """
    html = page.read_text(encoding="utf-8")
    if DATA_TAG not in html:
        return None
    inline = "<script>\n" + script.replace("</", "<\\/") + "</script>"
    share.write_text(html.replace(DATA_TAG, inline, 1), encoding="utf-8")
    return share
