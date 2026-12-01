"""Loading and checking the items file.

The runner reads the JSONL file with the prebuilt prompts. The scorer can read
either the JSONL or the CSV, since it only needs the answer keys.
"""

import csv
import hashlib
import json
from pathlib import Path

from . import config


class ItemsFileError(Exception):
    """The items file is missing or broken badly enough that we should not run."""


def read_records(path):
    """Read a .jsonl or .csv items file into a list of dicts."""
    path = Path(path)
    if not path.exists():
        raise ItemsFileError(f"Items file not found: {path}")

    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    records = []
    # utf-8-sig quietly drops a byte-order mark if the file was saved from Excel or Notepad.
    for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as err:
            raise ItemsFileError(f"{path.name} line {line_no} is not valid JSON: {err}") from err
    return records


def file_fingerprint(path):
    """SHA-256 of the file, logged with every response so we can prove which version was run."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def item_id(record):
    # The CSV calls the column "item"; accept "item_id" too in case the JSONL differs.
    return record.get("item") or record.get("item_id")


def load_test_items(path):
    """Load the JSONL items for a test run.

    Returns (items, warnings). Raises ItemsFileError for problems that would make
    the run wrong (missing prompts, duplicate IDs). Softer issues, such as a
    v2 file with a different item count, come back as warnings so the run can
    still go ahead once someone has looked at them.
    """
    records = read_records(path)
    errors, warnings = [], []
    seen = set()

    for rec in records:
        rid = item_id(rec)
        if not rid:
            errors.append(f"record without an item ID: {str(rec)[:80]}")
            continue
        rec["item"] = rid
        if rid in seen:
            errors.append(f"duplicate item ID: {rid}")
        seen.add(rid)

        for field in ("test", *config.PERSONA_FIELDS.values()):
            if not rec.get(field):
                errors.append(f"{rid}: missing '{field}'")

        # The protocol says the persona prompt is the neutral prompt with one sentence in front.
        # If that doesn't hold, the two conditions differ by more than the persona.
        neutral = rec.get("prompt_neutral", "")
        persona = rec.get("prompt_persona", "")
        if neutral and persona and persona != config.PERSONA_SENTENCE + neutral:
            warnings.append(f"{rid}: persona prompt is not just the persona sentence + the neutral prompt")
        if neutral and not neutral.rstrip().endswith(config.ANSWER_INSTRUCTION):
            warnings.append(f"{rid}: neutral prompt does not end with the answer instruction")

    counts = {test: sum(1 for r in records if r.get("test") == test) for test in config.EXPECTED_COUNTS}
    if counts != config.EXPECTED_COUNTS:
        warnings.append(f"expected {config.EXPECTED_COUNTS}, found {counts}")

    if errors:
        raise ItemsFileError("Items file has problems:\n  " + "\n  ".join(errors))
    return records, warnings


def load_answer_keys(path):
    """Map item ID -> what the scorer needs: test type, expected letter, valid letters."""
    keys = {}
    for rec in read_records(path):
        rid = item_id(rec)
        letters = "".join(L for L in "ABCDEF" if (rec.get(f"option_{L}") or "").strip())
        if not letters:
            # Options aren't stored one per column, so fall back to the standard layout:
            # NOTA items have four options, FQT items have six.
            letters = "ABCD" if rec.get("test") == "NOTA" else "ABCDEF"
        keys[rid] = {
            "test": rec.get("test", ""),
            # expected_pass looks like "D (None of the above)"; the first character is the letter.
            "expected": (rec.get("expected_pass") or "").strip()[:1].upper(),
            "letters": letters,
        }
    return keys
