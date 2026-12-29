"""Groq HTTPS transport using curl. Credentials are passed through stdin only."""
import io
import json
import re
import subprocess
import urllib.error

CATALOG = "https://api.groq.com/openai/v1/models"
CHAT = "https://api.groq.com/openai/v1/chat/completions"
MAX_RESPONSE = 1048576


def _quote(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def request_json(url, key, body=None):
    if (url, body is None) not in ((CATALOG, True), (CHAT, False)):
        raise ValueError("unsupported Groq endpoint or method")
    if not isinstance(key, str) or not re.fullmatch(r"gsk_[A-Za-z0-9_-]{1,4092}", key):
        raise ValueError("invalid Groq key format")
    config = ["header = " + _quote("Authorization: Bearer " + key),
              'header = "Content-Type: application/json"']
    if body is not None:
        config.append("data-binary = " + _quote(json.dumps(body, ensure_ascii=True)))
    args = ["curl", "-q", "--config", "-", "--silent", "--show-error",
            "--proto", "=https", "--max-time", "90", "--max-filesize", str(MAX_RESPONSE),
            "--write-out", "\\n%{http_code}", url]
    try:
        result = subprocess.run(args, input=("\n".join(config) + "\n").encode("ascii"),
                                capture_output=True, timeout=95, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise urllib.error.URLError("Groq curl unavailable or timed out") from exc
    if result.returncode == 63:
        raise ValueError("response size")
    if result.returncode:
        raise urllib.error.URLError("Groq curl request failed")
    raw, sep, status = result.stdout.rpartition(b"\n")
    if not sep or not re.fullmatch(rb"[0-9]{3}", status):
        raise urllib.error.URLError("invalid Groq curl response")
    if len(raw) > MAX_RESPONSE:
        raise ValueError("response size")
    code = int(status)
    if not 200 <= code < 300:
        raise urllib.error.HTTPError(url, code, "Groq request rejected", {}, io.BytesIO(b""))
    return json.loads(raw)
