"""Recheck scoped candidates in a fresh sandbox before updating a Git ref."""
import hashlib
from task_policy import path_ok


def verify_candidate(inventory, suite, changes, allowed, runner):
    if set(changes) - set(allowed) or set(changes) - set(inventory):
        raise ValueError("verification scope")
    for path, data in changes.items():
        if not path_ok(path) or not path.endswith(".py") or not isinstance(data, bytes):
            raise ValueError("verification source")
        if len(data) > 65536 or b"\x00" in data or data == inventory[path]:
            raise ValueError("verification content")
        compile(data, path, "exec", dont_inherit=True)
    evidence = runner(inventory, suite, changes)
    expected = suite["expected"]
    passed = (evidence.get("status") == "PASS" and type(evidence.get("exit_code")) is int
              and evidence["exit_code"] == 0 and type(evidence.get("executed")) is int
              and evidence["executed"] == expected and not evidence.get("failed_tests")
              and not evidence.get("error_tests"))
    digest = hashlib.sha256()
    for path in sorted(changes):
        digest.update(path.encode() + b"\x00" + hashlib.sha256(changes[path]).digest())
    return {"status": "PASS" if passed else "FAIL", "changes_sha256": digest.hexdigest(),
            "evidence": evidence}
