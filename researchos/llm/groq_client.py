import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
REQUEST_TIMEOUT_SECONDS = 60


class LLMError(Exception):
    """Raised when the language model API call fails for any reason."""


def complete(system: str, user: str, api_key: str, model: str) -> str:
    """Send a system + user message to Groq and return the reply text."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
    }
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        response = requests.post(
            GROQ_URL, headers=headers, json=payload, timeout=REQUEST_TIMEOUT_SECONDS
        )
    except requests.RequestException as error:
        raise LLMError(f"could not reach Groq ({error})") from error

    if response.status_code != 200:
        hint = " (rate limit: wait a bit and retry)" if response.status_code == 429 else ""
        raise LLMError(
            f"Groq returned HTTP {response.status_code}{hint}: {response.text[:200]}"
        )

    try:
        return response.json()["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise LLMError("unexpected response format from Groq") from error
