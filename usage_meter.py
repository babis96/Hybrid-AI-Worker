"""Store only provider-reported token counters. Never store prompts or keys."""
from contextlib import contextmanager, closing
from contextvars import ContextVar
import hashlib
import logging
import math
import re
import sqlite3
import time

_active = ContextVar("hybrid_usage_receipt", default=None)
_LOG = logging.getLogger(__name__)
FIELDS = ("input_tokens", "output_tokens", "total_tokens", "cached_tokens",
          "reasoning_tokens", "tool_input_tokens", "billed_input_tokens", "billed_output_tokens")
SCHEMA = """
CREATE TABLE IF NOT EXISTS usage_receipts (
 request_hash TEXT PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL,
 task_id TEXT, kind TEXT NOT NULL, started REAL NOT NULL, recorded REAL, reported_model TEXT,
 state TEXT NOT NULL, input_tokens INTEGER, output_tokens INTEGER, total_tokens INTEGER,
 cached_tokens INTEGER, reasoning_tokens INTEGER, tool_input_tokens INTEGER,
 billed_input_tokens INTEGER, billed_output_tokens INTEGER, total_basis TEXT
);
CREATE INDEX IF NOT EXISTS usage_receipts_started ON usage_receipts(started);
CREATE INDEX IF NOT EXISTS usage_receipts_model ON usage_receipts(provider,model,started);
"""


def count(value):
    # JSON booleans, strings, negative and implausible values are not counters.
    if type(value) is int and 0 <= value <= 10**12:
        return value
    if type(value) is float and math.isfinite(value) and value.is_integer() and 0 <= value <= 10**12:
        return int(value)
    return None


def obj(value):
    return value if isinstance(value, dict) else {}


def extract(provider, response):
    data = obj(response)
    values = dict.fromkeys(FIELDS)
    basis = None
    if provider == "gemini":
        u = obj(data.get("usageMetadata"))
        mapping = {"input_tokens": "promptTokenCount", "output_tokens": "candidatesTokenCount",
                   "total_tokens": "totalTokenCount", "cached_tokens": "cachedContentTokenCount",
                   "reasoning_tokens": "thoughtsTokenCount", "tool_input_tokens": "toolUsePromptTokenCount"}
        values.update({k: count(u.get(v)) for k, v in mapping.items()})
    elif provider == "ollama":
        values["input_tokens"] = count(data.get("prompt_eval_count"))
        values["output_tokens"] = count(data.get("eval_count"))
    elif provider == "cohere":
        u = obj(data.get("usage"))
        tokens, billed = obj(u.get("tokens")), obj(u.get("billed_units"))
        values.update(input_tokens=count(tokens.get("input_tokens")),
                      output_tokens=count(tokens.get("output_tokens")),
                      total_tokens=count(tokens.get("total_tokens")),
                      billed_input_tokens=count(billed.get("input_tokens")),
                      billed_output_tokens=count(billed.get("output_tokens")))
    else:
        u = obj(data.get("usage"))
        if provider == "cloudflare" and not u:
            u = obj(obj(data.get("result")).get("usage"))
        values.update(input_tokens=count(u.get("prompt_tokens")),
                      output_tokens=count(u.get("completion_tokens")),
                      total_tokens=count(u.get("total_tokens")),
                      cached_tokens=count(obj(u.get("prompt_tokens_details")).get("cached_tokens")),
                      reasoning_tokens=count(obj(u.get("completion_tokens_details")).get("reasoning_tokens")))
        # Some compatible APIs use input/output names.
        if values["input_tokens"] is None:
            values["input_tokens"] = count(u.get("input_tokens"))
        if values["output_tokens"] is None:
            values["output_tokens"] = count(u.get("output_tokens"))
    if values["total_tokens"] is not None:
        basis = "provider"
    elif provider in ("ollama", "cohere") and all(values[k] is not None for k in ("input_tokens", "output_tokens")):
        values["total_tokens"] = values["input_tokens"] + values["output_tokens"]
        basis = "sum_components"
    state = ("reported" if all(values[k] is not None for k in ("input_tokens", "output_tokens", "total_tokens"))
             else "partial" if any(v is not None for v in values.values()) else "missing")
    return values, basis, state


def connect(path):
    # Never create a new ledger or alter quota tables.
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=2)
    db.execute("PRAGMA busy_timeout=2000")
    return db


def safe_name(value, pattern):
    return value if isinstance(value, str) and re.fullmatch(pattern, value) else None


@contextmanager
def measure(path, ticket, provider, model, task=None, kind="task"):
    """Associate one already-authorized dispatch with a unique, opaque receipt."""
    provider = safe_name(provider, r"[a-z0-9_-]{1,32}")
    model = safe_name(model, r"[A-Za-z0-9_@./:-]{1,160}")
    task = safe_name(task, r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
    if not provider or not model or kind not in ("task", "smoke", "canary"):
        yield
        return
    receipt = {"path": path, "hash": hashlib.sha256(ticket.encode()).hexdigest(),
               "provider": provider, "observed": False, "created": False}
    try:
        with closing(connect(path)) as db, db:
            db.executescript(SCHEMA)
            cur = db.execute("INSERT OR IGNORE INTO usage_receipts "
                             "(request_hash,provider,model,task_id,kind,started,state) VALUES (?,?,?,?,?,?,?)",
                             (receipt["hash"], provider, model, task, kind, time.time(), "pending"))
            receipt["created"] = cur.rowcount == 1
    except (OSError, sqlite3.Error):
        _LOG.warning("Token receipt unavailable")
    token = _active.set(receipt)
    failed = False
    try:
        yield
    except Exception:
        failed = True
        raise
    finally:
        _active.reset(token)
        if receipt["created"] and not receipt["observed"]:
            try:
                with closing(connect(path)) as db, db:
                    db.execute("UPDATE usage_receipts SET state=?,recorded=? "
                               "WHERE request_hash=? AND state='pending'",
                               ("no_response" if failed else "missing", time.time(), receipt["hash"]))
            except (OSError, sqlite3.Error):
                _LOG.warning("Token receipt unavailable")


def observe(response):
    """Call immediately after JSON parsing, even if response validation later fails."""
    receipt = _active.get()
    if not receipt or not receipt["created"] or receipt["observed"]:
        return response
    values, basis, state = extract(receipt["provider"], response)
    try:
        with closing(connect(receipt["path"])) as db, db:
            assignments = ",".join(k + "=?" for k in FIELDS)
            data = obj(response)
            reported_model = safe_name(
                data.get("modelVersion") if receipt["provider"] == "gemini" else
                (data.get("model") or obj(data.get("result")).get("model")),
                r"[A-Za-z0-9_@./:-]{1,160}")
            db.execute("UPDATE usage_receipts SET " + assignments +
                       ",total_basis=?,state=?,recorded=?,reported_model=? WHERE request_hash=? AND state='pending'",
                       (*[values[k] for k in FIELDS], basis, state, time.time(), reported_model, receipt["hash"]))
        receipt["observed"] = True
    except (OSError, sqlite3.Error):
        _LOG.warning("Token receipt unavailable")
    return response
