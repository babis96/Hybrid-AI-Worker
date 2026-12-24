"""Single bounded Gemini request. Free-tier status must be verified externally."""
import json
import urllib.error
import urllib.request
from pathlib import Path
from github_read import NoRedirect
from shared_budget import reserve

MODEL_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent"
DEFAULT_SCHEMA = {
    "type": "OBJECT",
    "properties": {"test:list": {"type": "STRING"}},
    "required": ["test:list"],
}

def generate(
    prompt,
    key,
    *,
    free_confirmed=False,
    max_output_tokens=2048,
    response_schema=None,
    budget_db=None,
    budget_identity=None,
    token_bound=0,
):
    if free_confirmed is not True:
        raise ValueError("free tier not confirmed")
    if not key or not isinstance(prompt, str) or len(prompt) > 1024:
        raise ValueError("invalid input")
    if type(max_output_tokens) is not int or not 1 <= max_output_tokens <= 8192:
        raise ValueError("invalid max_output_tokens")

    schema = DEFAULT_SCHEMA if response_schema is None else response_schema
    if not isinstance(schema, dict):
        raise ValueError("invalid response_schema")

    if budget_db is not None:
        identity = budget_identity or "gemini_transport"
        if not reserve(Path(budget_db), identity, token_bound=token_bound):
            raise RuntimeError("quota exhausted")

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "maxOutputTokens": max_output_tokens,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }
    req = urllib.request.Request(
        MODEL_ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=90) as r:
            raw = r.read(65537)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"gemini http error: {exc.code}") from exc

    if len(raw) > 65536:
        raise ValueError("response size")

    payload = json.loads(raw)
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError("empty candidates")
    candidate = candidates[0]
    if candidate.get("finishReason") != "STOP":
        raise ValueError("incomplete response")
    parts = (candidate.get("content") or {}).get("parts") or []
    return "".join(p["text"] for p in parts if not p.get("thought") and "text" in p)