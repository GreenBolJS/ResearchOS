import sys
import time

import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
REQUEST_TIMEOUT_SECONDS = 60
RATE_LIMIT_RETRIES = 2
RATE_LIMIT_WAIT_SECONDS = 25


class LLMError(Exception):
    """Raised when the language model API call fails for any reason."""


def complete(system: str, user: str, api_key: str, model: str) -> str:
    """Send a system + user message to Groq and return the reply text.

    On HTTP 429 (rate limit) it waits and retries a couple of times, since
    free-tier limits reset every minute.
    """
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
    }
    headers = {"Authorization": f"Bearer {api_key}"}

    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            response = requests.post(
                GROQ_URL, headers=headers, json=payload, timeout=REQUEST_TIMEOUT_SECONDS
            )
        except requests.RequestException as error:
            raise LLMError(f"could not reach Groq ({error})") from error

        if response.status_code == 429 and attempt < RATE_LIMIT_RETRIES:
            print(
                f"Rate limited by Groq; waiting {RATE_LIMIT_WAIT_SECONDS}s and retrying...",
                file=sys.stderr,
            )
            time.sleep(RATE_LIMIT_WAIT_SECONDS)
            continue
        if response.status_code == 200:
            try:
                reply = response.json()["choices"][0]["message"]["content"].strip()
            except (KeyError, IndexError, TypeError, ValueError) as error:
                raise LLMError("unexpected response format from Groq") from error
            if reply:
                return reply
            if attempt < RATE_LIMIT_RETRIES:
                print("Groq returned an empty reply; retrying...", file=sys.stderr)
                continue
            raise LLMError("Groq returned an empty reply")
        break

    hint = " (rate limit: wait a bit and retry)" if response.status_code == 429 else ""
    raise LLMError(
        f"Groq returned HTTP {response.status_code}{hint}: {response.text[:200]}"
    )
