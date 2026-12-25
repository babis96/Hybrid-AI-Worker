
import json
import re
from pathlib import Path
from oauth_transport import private_read
from qa_eligibility import write_private_new, digest
from shared_budget import reserve

def plan(nonce):
    if not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise ValueError("nonce")
    return {
        "nonce": nonce,
        "prompt": "Return exactly the integer result of 137 * 29.",
        "expected": "3973",
        "max_calls": 1,
        "private_source": False,
        "delivery": False
    }

def execute(root, proposal, confirmation, provider):
    root = Path(root)
    if proposal != plan(proposal["nonce"]):
        raise ValueError("invalid proposal")
    if confirmation != "APPROVE " + digest(proposal):
        raise ValueError("explicit approval required")
    cfg = json.loads(private_read(root / "service-config.json"))
    if cfg.get("free_only") is not True:
        raise ValueError("free-only required")
    if cfg.get("billing_disabled_confirmed") is not True:
        raise ValueError("billing confirmation required")
    if cfg.get("github_delivery_enabled") is not False:
        raise ValueError("delivery must be disabled")
    limit = cfg.get("daily_limit", 2)
    if type(limit) is not int or not 1 <= limit <= 450:
        raise ValueError("invalid daily limit")
    identity = "GEMINI-SMOKE:" + proposal["nonce"]
    if not reserve(root / "ledger.db", identity,
                   daily_limit=limit, token_bound=1024):
        raise ValueError("quota or duplicate")
    response = provider(proposal["prompt"])
    result = {
        "status": "PASS" if isinstance(response, str)
                  and response.strip() == proposal["expected"]
                  else "FAIL",
        "proposal_sha256": digest(proposal),
        "reserved_calls": 1,
        "delivery": False
    }
    write_private_new(root / (identity.replace(":", "-") + ".json"),
                      result)
    return result
