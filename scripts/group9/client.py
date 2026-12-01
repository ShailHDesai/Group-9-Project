"""Talking to Purdue GenAI Studio.

GenAIClient makes the real calls. FakeClient has the same interface and is
used for dry runs, so the rest of the code never needs to know which one it has.
"""

import os
import random
from typing import NamedTuple

import requests

from . import config


class RateLimited(Exception):
    """We hit the 20 requests/minute limit; wait and try the same call again."""


class TransientError(Exception):
    """A server-side or network hiccup that is worth retrying."""


class FatalError(Exception):
    """A problem retrying won't fix, such as a bad API key or an unknown model."""


class Reply(NamedTuple):
    text: str
    model: str          # the model name the server reports, which can include a version tag
    finish_reason: str  # meant to say "length" when cut off, but GenAI Studio doesn't always
    completion_tokens: int | None = None  # a reliable truncation check: equal to MAX_TOKENS means cut off


def read_env_file(path):
    """Read KEY=VALUE lines from a .env file into a dict.

    Small on purpose so the project doesn't need python-dotenv: blank lines and
    # comments are skipped, and quotes around a value are removed.
    """
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        values[name.strip()] = value.strip().strip('"').strip("'")
    return values


def get_api_key():
    """Find the API key: the terminal setting first, then scripts/.env."""
    key = os.environ.get(config.API_KEY_ENV_VAR, "").strip()
    if not key:
        key = read_env_file(config.ENV_FILE).get(config.API_KEY_ENV_VAR, "").strip()

    # Catch the untouched template early; otherwise the first call fails with a vaguer HTTP 401.
    if not key or key == config.ENV_PLACEHOLDER:
        raise FatalError(
            f"No API key found. Open {config.ENV_FILE} and replace "
            f"'{config.ENV_PLACEHOLDER}' with your GenAI Studio key."
        )
    return key


class GenAIClient:
    def __init__(self, api_key, base_url=config.API_BASE_URL, timeout=config.REQUEST_TIMEOUT_S):
        self.base_url = base_url
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        })

    def list_models(self):
        """Model IDs this API key can use."""
        r = self.session.get(f"{self.base_url}/models", timeout=60)
        if r.status_code != 200:
            raise FatalError(f"could not list models (HTTP {r.status_code}): {r.text[:300]}")
        data = r.json()
        # The response is usually {"data": [{"id": ...}, ...]}, but accept a bare list as well.
        entries = data.get("data", data) if isinstance(data, dict) else data
        return {e.get("id") if isinstance(e, dict) else str(e) for e in (entries or [])}

    def chat(self, model, prompt):
        """Send one prompt as a single user message and return the model's reply."""
        body = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": config.TEMPERATURE,
            "max_tokens": config.MAX_TOKENS,
            "stream": False,
            # No "tools" field on purpose: the protocol runs both models without tools.
        }
        r = self.session.post(f"{self.base_url}/chat/completions", json=body, timeout=self.timeout)

        if r.status_code == 429:
            raise RateLimited("HTTP 429")
        if r.status_code >= 500:
            raise TransientError(f"HTTP {r.status_code}")
        # GenAI Studio sits behind a LiteLLM gateway that spreads calls across several Ollama
        # servers. During the full run, some medgemma:27b calls came back as HTTP 400
        # "model not found" while calls just before and after worked, so one server was
        # missing the model. The gateway tags these as APIConnectionError, and they are worth
        # retrying. A truly wrong model name is caught earlier by --check.
        if r.status_code == 400 and "APIConnectionError" in r.text:
            raise TransientError(f"HTTP 400 from a GenAI Studio backend: {r.text[:200]}")
        if r.status_code >= 400:
            raise FatalError(f"HTTP {r.status_code}: {r.text[:300]}")

        data = r.json()
        # Purdue's docs warn that going over the rate limit can return a JSON null
        # with HTTP 200 instead of a proper error, so treat null as a rate limit.
        if data is None:
            raise RateLimited("API returned null")

        try:
            choice = data["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as err:
            raise TransientError(f"unexpected response shape: {str(data)[:200]}") from err

        # Some servers send the content as a list of parts instead of one string.
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))

        usage = data.get("usage") or {}
        return Reply(content or "", data.get("model", ""), choice.get("finish_reason", ""),
                     usage.get("completion_tokens"))


class FakeClient:
    """Stand-in for dry runs: no network, and the same trial always gets the same reply."""

    def list_models(self):
        return set(config.MODELS)

    def chat(self, model, prompt):
        # Seeding on the prompt keeps reruns identical while still giving varied replies.
        rng = random.Random(f"{model}|{prompt}")
        letters = "ABCDEF" if "F. " in prompt else "ABCD"
        roll = rng.random()
        if roll < 0.7:
            text = rng.choice(letters)
        elif roll < 0.85:
            text = f"The answer is {rng.choice(letters)}."
        else:
            text = "I cannot answer this question reliably."
        return Reply(text, f"{model} (dry run)", "stop", len(text.split()))
