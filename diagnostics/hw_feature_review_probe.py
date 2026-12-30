"""Read-only review of the local Hybrid Worker feature chain and scoped source."""
import ast
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys

ORDER = ("HW-SD-010", "HW-SD-013", "HW-SD-011", "HW-SD-012",
         "HW-SD-014", "HW-SD-015", "HW-SD-016", "HW-SD-017")
SHA = re.compile(r"[a-f0-9]{40}")
DIGEST = re.compile(r"[a-f0-9]{64}")


def private_config(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("configuration permissions")
        data = f.read(65537)
        if len(data) > 65536:
            raise ValueError("configuration size")
    return json.loads(data)


def git(root, *args):
    if not args or args[0] not in ("rev-parse", "cat-file", "ls-tree"):
        raise ValueError("git scope")
    env = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_NO_REPLACE_OBJECTS": "1",
           "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(["/usr/bin/git", "-C", str(root), "-c", "core.hooksPath=/dev/null",
                           "-c", "core.fsmonitor=false", *args], env=env, capture_output=True,
                          timeout=30, check=True).stdout


def source(root, commit, path):
    entry = git(root, "ls-tree", commit, "--", path).decode().strip()
    if not entry.startswith(("100644 blob ", "100755 blob ")) or entry.split("\t")[-1] != path:
        raise ValueError("source entry")
    blob = entry.split()[2]
    if not SHA.fullmatch(blob):
        raise ValueError("source identity")
    size = int(git(root, "cat-file", "-s", blob))
    if not 0 <= size <= 65536:
        raise ValueError("source size")
    return blob, git(root, "cat-file", "blob", blob)


def main(folder):
    cfg = private_config(folder / "service-config.json")
    root = Path(cfg["self_development_root"]).resolve(strict=True)
    dbpath = (folder / "service-backlog.db").resolve(strict=True)
    with closing(sqlite3.connect(dbpath.as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        db.execute("PRAGMA query_only=ON")
        rows = dict(db.execute("SELECT id,result FROM backlog WHERE state='PASS' AND id LIKE 'HW-SD-%'"))
    commits = []
    previous = None
    for task in ORDER:
        receipt = json.loads(rows[task])
        commit = receipt.get("commit", "")
        if receipt.get("status") != "PASS" or not isinstance(commit, str) or not SHA.fullmatch(commit):
            raise ValueError("receipt identity")
        if git(root, "cat-file", "-t", commit).strip() != b"commit":
            raise ValueError("commit type")
        if int(git(root, "cat-file", "-s", commit)) > 1048576:
            raise ValueError("commit size")
        raw = git(root, "cat-file", "-p", commit).split(b"\n\n", 1)[0].decode()
        parents = [line[7:] for line in raw.splitlines() if line.startswith("parent ")]
        if previous is not None and commit != previous and parents != [previous]:
            raise ValueError("commit chain")
        if "parent" in receipt and receipt["parent"] != (parents[0] if parents else commit):
            raise ValueError("receipt parent")
        for stage in ("baseline", "candidate", "regression"):
            evidence = receipt.get(stage)
            if stage != "baseline" and isinstance(evidence, dict) and evidence.get("status") != "PASS":
                raise ValueError("receipt evidence")
            if isinstance(evidence, dict) and "output_sha256" in evidence:
                if not isinstance(evidence["output_sha256"], str) or not DIGEST.fullmatch(evidence["output_sha256"]):
                    raise ValueError("receipt digest")
        print(task, commit, "parent", parents[0] if parents else "none")
        commits.append(commit)
        previous = commit
    head = git(root, "rev-parse", "--verify", "refs/heads/implementation/hw-self-development").decode().strip()
    if head != commits[-1]:
        raise ValueError("feature ref changed")
    print("feature_chain: PASS", head)
    for path, names in (("quality_gate.py", {"evaluate"}),
                        ("task_policy.py", {"path_ok", "plan", "validate_patch"})):
        blob, raw = source(root, head, path)
        text = raw.decode("utf-8")
        tree = ast.parse(text)
        print("SOURCE", path, "blob", blob, "sha256", hashlib.sha256(raw).hexdigest())
        all_functions = [node for node in tree.body
                         if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        selected = set(names)
        for _ in range(20):
            refs = {part.id for node in all_functions if node.name in selected
                    for part in ast.walk(node) if isinstance(part, ast.Name)}
            expanded = selected | (refs & {node.name for node in all_functions})
            if expanded == selected:
                break
            selected = expanded
        functions = [node for node in all_functions if node.name in selected]
        if not names.issubset({node.name for node in functions}) or len(functions) > 30:
            raise ValueError("source functions")
        for node in functions:
            print("---", node.name, "---")
            print(ast.get_source_segment(text, node))
        print("END", path)


if __name__ == "__main__":
    try:
        main(Path.home() / ".config/hybrid-worker")
    except Exception as exc:
        allowed = {"configuration permissions", "configuration size", "git scope", "source entry",
                   "source identity", "source size", "receipt identity", "commit type", "commit size",
                   "commit chain", "receipt parent", "receipt evidence", "receipt digest",
                   "feature ref changed", "source functions"}
        reason = str(exc) if isinstance(exc, ValueError) and str(exc) in allowed else ""
        print("review_probe_error:", type(exc).__name__, reason)
        sys.exit(1)
