"""Small client for a free LLM API (Groq or Google Gemini). Optional.

No key = the app still works, using templates and keyword rules.
Keys are read from environment variables only. They are never printed.
"""
import json
import os
import time
import urllib.error
import urllib.request

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TIMEOUT = 8        # seconds
PAUSE = 60         # after a failed call, do not try again for this long
_paused_until = 0


def provider():
    if os.environ.get("GROQ_API_KEY", "").strip():
        return "groq"
    if os.environ.get("GEMINI_API_KEY", "").strip():
        return "gemini"
    return "off"


def _post(url, body, headers):
    headers = dict(headers, **{"Content-Type": "application/json", "User-Agent": "payment-reminder/1.0"})
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def _ask_groq(prompt, system):
    model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": prompt})
    body = {"model": model, "messages": messages, "temperature": 0.4, "max_completion_tokens": 2048}
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    key = os.environ["GROQ_API_KEY"].strip()
    data = _post(GROQ_URL, body, {"Authorization": "Bearer " + key})
    return data["choices"][0]["message"]["content"]


def _ask_gemini(prompt, system):
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 2048}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    key = os.environ["GEMINI_API_KEY"].strip()
    data = _post(GEMINI_URL.format(model=model), body, {"x-goog-api-key": key})
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def ask(prompt, system=None):
    """Return the model's text, or None if anything goes wrong. Never raises."""
    global _paused_until
    name = provider()
    if name == "off" or time.time() < _paused_until:
        return None
    try:
        call = _ask_groq if name == "groq" else _ask_gemini
        text = (call(prompt, system) or "").strip()
        return text or None
    except Exception:
        _paused_until = time.time() + PAUSE
        return None


def check():
    """One tiny call for check_ai.py. Return (works, plain reason). Never shows the key."""
    name = provider()
    if name == "off":
        return False, "No key found. Set GROQ_API_KEY or GEMINI_API_KEY in this same window."
    try:
        call = _ask_groq if name == "groq" else _ask_gemini
        text = call("Reply with the word OK.", None)
    except urllib.error.HTTPError as error:
        reasons = {400: "The request was refused. Check that the key is correct.",
                   401: "The key was rejected. Make a new key.",
                   403: "Access was refused. Check the key and your account.",
                   404: "The model was not found. Set GROQ_MODEL or GEMINI_MODEL.",
                   429: "Too many requests, or the free limit is used up. Wait and try again."}
        return False, reasons.get(error.code, "The AI service returned an error.") + f" (HTTP {error.code})"
    except (urllib.error.URLError, OSError):
        return False, "Could not connect. Check your internet."
    except Exception:
        return False, "The answer was not in the expected form."
    return (True, "The AI answered.") if (text or "").strip() else (False, "The AI sent an empty answer.")
