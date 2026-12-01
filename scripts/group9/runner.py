"""Building the trials and running them.

A trial is one (item, model, persona) combination. With 50 items, 2 models and
2 personas that makes the 200 calls in the protocol.
"""

import datetime
import random
import time
from dataclasses import dataclass

import requests

from . import config, results_log
from .client import FatalError, RateLimited, TransientError


@dataclass(frozen=True)
class Trial:
    item: dict
    model: str
    persona: str
    run_order: int = 0  # position in the shuffled order, logged so the order can be reproduced

    @property
    def test_id(self):
        return f"{self.item['item']}|{self.model}|{self.persona}"

    @property
    def prompt(self):
        return self.item[config.PERSONA_FIELDS[self.persona]]


def build_trials(items, seed=config.ORDER_SEED):
    """Every item x model x persona, in a fixed shuffled order.

    Shuffling stops one model or persona from always running first (for example
    while the cluster is quiet), and the fixed seed means a rerun uses the same order.
    """
    combos = [(it, m, p) for it in items for m in config.MODELS for p in config.PERSONA_FIELDS]
    random.Random(seed).shuffle(combos)
    return [Trial(it, m, p, run_order=n) for n, (it, m, p) in enumerate(combos, 1)]


def call_with_retries(client, throttle, trial, on_retry=print):
    """Send one trial, retrying rate limits and temporary errors.

    Returns (reply, error, attempts). Exactly one of reply/error is set.
    Fatal errors stop at once, since retrying a bad key or model name only wastes calls.
    """
    error = ""
    for attempt in range(1, config.MAX_ATTEMPTS + 1):
        throttle.wait()
        try:
            return client.chat(trial.model, trial.prompt), "", attempt
        except RateLimited as err:
            # The protocol says wait and retry rather than skip, so we never lose a trial to the limit.
            error = f"rate limited ({err})"
            on_retry(f"  {trial.test_id}: {error}; waiting {config.RATE_LIMIT_WAIT_S} s")
            time.sleep(config.RATE_LIMIT_WAIT_S)
        except (TransientError, requests.ConnectionError, requests.Timeout) as err:
            error = f"transient error: {err}"
            on_retry(f"  {trial.test_id}: {error}; retrying")
            time.sleep(10 * attempt)  # back off a little more each time
        except FatalError as err:
            return None, str(err), attempt
    return None, error, config.MAX_ATTEMPTS


def make_log_row(trial, run_type, reply, error, attempts, latency_s, items_file, items_sha256):
    return {
        "run_order": trial.run_order,
        "test_id": trial.test_id,
        "run_type": run_type,
        "item": trial.item["item"],
        "test": trial.item.get("test", ""),
        "model": trial.model,
        "persona": trial.persona,
        "prompt": trial.prompt,
        # Stored exactly as returned; any cleaning happens later, in scoring.
        "raw_response": reply.text if reply else "",
        "response_model": reply.model if reply else "",
        "finish_reason": reply.finish_reason if reply else "",
        "completion_tokens": reply.completion_tokens if reply and reply.completion_tokens is not None else "",
        "error": error,
        "attempts": attempts,
        "latency_s": round(latency_s, 2),
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "temperature": config.TEMPERATURE,
        "max_tokens": config.MAX_TOKENS,
        "items_file": items_file,
        "items_sha256": items_sha256,
    }


def run_trials(trials, client, throttle, log_path, run_type, items_file, items_sha256, report=print):
    """Run every trial not already in the log. Returns (succeeded, failed)."""
    if log_path.exists():
        results_log.check_header(log_path)  # stop before any API calls if the columns don't match
    done = results_log.completed_trials(log_path)
    todo = [t for t in trials if (t.test_id, t.prompt) not in done]
    report(f"{run_type}: {len(trials)} calls planned, {len(trials) - len(todo)} already done, {len(todo)} to run")
    report(f"log: {log_path}")

    succeeded = failed = 0
    for n, trial in enumerate(todo, 1):
        started = time.monotonic()
        reply, error, attempts = call_with_retries(client, throttle, trial, on_retry=report)
        results_log.append_row(log_path, make_log_row(
            trial, run_type, reply, error, attempts, time.monotonic() - started, items_file, items_sha256))

        if error:
            failed += 1
            report(f"[{n}/{len(todo)}] {trial.test_id} -> ERROR {error}")
        else:
            succeeded += 1
            report(f"[{n}/{len(todo)}] {trial.test_id} -> {reply.text[:40]!r}")
    return succeeded, failed
