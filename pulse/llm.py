"""Minimal Gemini client (standard library only) with JSON output, timeout and a disk cache.

The agent never depends on it: if there is no key, no network, a timeout or bad JSON,
`ask_json` returns None and the caller keeps its rule-based state.
"""
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".llm_cache"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
FAST_MODEL = os.environ.get("PULSE_LLM_FAST", "gemini-3.5-flash-lite")
GEN_MODEL = os.environ.get("PULSE_LLM_GEN", "gemini-3.5-flash-lite")
FALLBACK = {"gemini-3.5-flash": "gemini-3.5-flash-lite", "gemini-2.5-flash": "gemini-3.5-flash-lite"}

STATS = {"calls": 0, "cache_hits": 0, "failures": 0, "seconds": 0.0, "in_tokens": 0, "out_tokens": 0}


def _key():
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip()
    return None


def available():
    return _key() is not None and os.environ.get("PULSE_LLM", "on") != "off"


def ask_json(prompt, model=FAST_MODEL, timeout=8.0, temperature=0.0, cache=True, retries=0):
    """Send a prompt, return parsed JSON (dict/list) or None on any failure."""
    key = _key()
    if not key or os.environ.get("PULSE_LLM", "on") == "off":
        return None
    h = hashlib.sha256(f"{model}|{temperature}|{prompt}".encode()).hexdigest()[:24]
    path = CACHE_DIR / f"{h}.json"
    if cache and path.exists():
        STATS["cache_hits"] += 1
        return json.loads(path.read_text(encoding="utf-8"))
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
    }).encode()
    use = model
    for attempt in range(retries + 1):
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(URL.format(model=use, key=key), data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.load(r)
            STATS["calls"] += 1
            STATS["seconds"] += time.perf_counter() - t0
            u = data.get("usageMetadata", {})
            STATS["in_tokens"] += u.get("promptTokenCount", 0)
            STATS["out_tokens"] += u.get("candidatesTokenCount", 0)
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            out = json.loads(text)
            if cache:
                CACHE_DIR.mkdir(exist_ok=True)
                path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            return out
        except urllib.error.HTTPError as e:
            STATS["failures"] += 1
            if e.code in (429, 500, 503) and use in FALLBACK:
                use = FALLBACK[use]              # overloaded: fall back to the previous generation
            if attempt < retries:
                time.sleep((15 if e.code == 429 else 3) * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, OSError):
            STATS["failures"] += 1
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
    return None
