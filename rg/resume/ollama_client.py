"""Thin Ollama client with typed, user-friendly errors."""
import json
import os
import re

import requests

OLLAMA_BASE = os.environ.get("OLLAMA_BASE", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")
CALL_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "100"))  # seconds per attempt


class AIError(Exception):
    """Base class: carries an HTTP status and a message safe to show users."""
    status = 500
    message = "The AI service failed."

    def __init__(self, message=None):
        super().__init__(message or self.message)
        self.message = message or self.message


class OllamaNotRunning(AIError):
    status = 503
    message = ("Cannot reach Ollama. Start it (run `ollama serve`) and try again.")


class ModelUnavailable(AIError):
    status = 503
    message = (f"The model '{OLLAMA_MODEL}' is not installed. "
               f"Run `ollama pull {OLLAMA_MODEL}` and try again.")


class AITimeout(AIError):
    status = 504
    message = ("The AI took too long to answer. Check that Ollama is running "
               "and the model is loaded, then try again.")


class InvalidAIResponse(AIError):
    status = 502
    message = "The AI returned an answer that could not be understood. Please try again."


def _extract_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start:end + 1])
        raise


def ask_json(prompt, attempts=2, temperature=0.3, num_ctx=4096):
    """Send a prompt, return a parsed JSON object. Retries once on bad JSON."""
    last = None
    for _ in range(attempts):
        try:
            resp = requests.post(
                f"{OLLAMA_BASE}/api/generate",
                json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False,
                      "format": "json",
                      "options": {"temperature": temperature, "num_ctx": num_ctx}},
                timeout=CALL_TIMEOUT,
            )
        except requests.exceptions.ConnectionError:
            raise OllamaNotRunning()
        except requests.exceptions.Timeout:
            raise AITimeout()
        except requests.exceptions.RequestException as exc:
            raise AIError(f"Could not talk to Ollama: {type(exc).__name__}")

        if resp.status_code == 404:
            raise ModelUnavailable()
        if resp.status_code >= 400:
            raise AIError(f"Ollama returned an error (HTTP {resp.status_code}).")

        try:
            data = _extract_json(resp.json().get("response", ""))
        except (ValueError, json.JSONDecodeError) as exc:
            last = exc
            continue
        if isinstance(data, dict):
            return data
        last = ValueError("not an object")
    raise InvalidAIResponse()


def health():
    """{'ollama': bool, 'model': bool, 'model_name': str}"""
    try:
        r = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=3)
        r.raise_for_status()
        names = [m.get("name", "") for m in r.json().get("models", [])]
        have = any(n == OLLAMA_MODEL or n.startswith(OLLAMA_MODEL + ":") for n in names)
        return {"ollama": True, "model": have, "model_name": OLLAMA_MODEL}
    except requests.exceptions.RequestException:
        return {"ollama": False, "model": False, "model_name": OLLAMA_MODEL}
