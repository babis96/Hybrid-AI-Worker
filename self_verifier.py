"""Independent scope and receipt checks for self-development promotion.

This verifier is outside the self-development target allowlist. The runner is
provided by the pinned host runtime. Its process-reported evidence does not
prove resistance to a hostile test process.
"""
import hashlib
import re


def _target_path(path):
    # The current self-development allowlist contains top-level Python files.
    return isinstance(path, str) and re.fullmatch(r"[a-z][a-z0-9_]*\.py", path) is not None


def _valid_receipt(evidence, expected):
    if not isinstance(evidence, dict):
        return False
    if evidence.get("status") != "PASS":
        return False
    if type(evidence.get("exit_code")) is not int or evidence["exit_code"] != 0:
        return False
    if type(evidence.get("executed")) is not int or evidence["executed"] != expected:
        return False
    if evidence.get("evidence_trust") != "process-reported":
        return False
    digest = evidence.get("output_sha256")
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        return False
    for field in ("failed_tests", "error_tests"):
        if evidence.get(field) != []:
            return False
    # Reject contradictory optional fields if a future runner supplies them.
    for field in ("skipped", "skipped_tests", "cancelled", "todo"):
        if field in evidence and evidence[field] not in (0, []):
            return False
    return True


def verify_candidate(inventory, suite, changes, allowed, runner):
    """Check candidate scope and require a fresh, complete runner receipt."""
    if not isinstance(inventory, dict) or not isinstance(changes, dict):
        raise ValueError("verification scope")
    if not isinstance(allowed, (list, tuple, set, frozenset)):
        raise ValueError("verification allowlist")
    if not all(_target_path(path) for path in allowed):
        raise ValueError("verification allowlist")
    if set(changes) - set(allowed) or set(changes) - set(inventory):
        raise ValueError("verification scope")
    if not isinstance(suite, dict) or type(suite.get("expected")) is not int or suite["expected"] < 1:
        raise ValueError("verification suite")
    for path, data in changes.items():
        if not _target_path(path) or not isinstance(data, bytes):
            raise ValueError("verification source")
        if len(data) > 65536 or b"\x00" in data or data == inventory[path]:
            raise ValueError("verification content")
        compile(data, path, "exec", dont_inherit=True)
    evidence = runner(inventory, suite, changes)
    passed = _valid_receipt(evidence, suite["expected"])
    digest = hashlib.sha256()
    for path in sorted(changes):
        digest.update(path.encode() + b"\x00" + hashlib.sha256(changes[path]).digest())
    return {"status": "PASS" if passed else "FAIL", "changes_sha256": digest.hexdigest(),
            "evidence": evidence if isinstance(evidence, dict) else {}}
