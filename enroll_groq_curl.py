#!/usr/bin/env python3
"""Enroll Groq only, using existing private configuration and shared quota."""
import json
import sys
from bulk_enroll_free import enroll, smoke
from oauth_transport import private_dir, private_read


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Interactive terminal required.")
    p = private_dir()
    cfg = json.loads(private_read(p / "service-config.json"))
    if cfg.get("free_only") is not True or cfg.get("billing_disabled_confirmed") is not True:
        raise SystemExit("Free-only billing confirmation missing.")
    try:
        if enroll(p, "groq"):
            if input("Type TEST for one quota-accounted free smoke request, or Enter to skip: ").strip() == "TEST":
                smoke(p, ["groq"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("Enrollment stopped:", type(exc).__name__)
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nEnrollment cancelled.")
        sys.exit(1)

