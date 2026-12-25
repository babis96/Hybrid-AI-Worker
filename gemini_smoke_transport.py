
import json
import urllib.request
from github_read import NoRedirect
from oauth_transport import private_read
from pathlib import Path
from gemini_live_smoke import execute

URL = (
    "https://generativelanguage.googleapis.com/v1beta/"
    "models/gemini-3.1-flash-lite:generateContent"
)

PROMPT = "Return exactly the integer result of 137 * 29."

def transport(prompt, key, opener=None):
    if prompt != PROMPT or not isinstance(key, str) or not key:
        raise ValueError("invalid synthetic request")
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "maxOutputTokens": 128,
            "temperature": 0
        }
    }
    request = urllib.request.Request(
        URL, data=json.dumps(body).encode(),
        headers={
            "x-goog-api-key": key,
            "Content-Type": "application/json"
        }, method="POST"
    )
    opener = opener or urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=45) as response:
        raw = response.read(32769)
    if len(raw) > 32768:
        raise ValueError("response limit")
    candidates = json.loads(raw)["candidates"]
    if len(candidates) != 1:
        raise ValueError("candidate count")
    candidate = candidates[0]
    if candidate.get("finishReason") != "STOP":
        raise ValueError("incomplete response")
    return "".join(
        part["text"]
        for part in candidate["content"]["parts"]
        if not part.get("thought")
    )

def live(root, proposal, confirmation, billing_verified=False):
    if billing_verified is not True:
        raise ValueError("billing verification required")
    root = Path(root)
    key = private_read(root / "gemini.key").strip()
    return execute(
        root, proposal, confirmation,
        lambda prompt: transport(prompt, key)
    )


def main():
    import argparse
    from gemini_live_smoke import plan
    from qa_eligibility import digest
    from oauth_transport import private_dir

    parser = argparse.ArgumentParser()
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--approve")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--billing-disabled-confirmed",
                        action="store_true")
    args = parser.parse_args()
    proposal = plan(args.nonce)
    confirmation = "APPROVE " + digest(proposal)

    if not args.execute:
        print(json.dumps({
            "proposal": proposal,
            "confirmation": confirmation,
            "network_calls": 0
        }, indent=2))
        return 0

    if args.approve != confirmation:
        raise ValueError("explicit approval required")
    if args.billing_disabled_confirmed is not True:
        raise ValueError("billing verification required")

    result = live(
        private_dir(), proposal, args.approve,
        billing_verified=True
    )
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 2

if __name__ == "__main__":
    raise SystemExit(main())
