"""Bounded self-development using the existing durable queue and local Git.

Only the installed, reviewed catalog defines executable tasks. Generated code
runs in the existing isolated executor. Passing candidates are committed to a
local feature ref using compare-and-swap, never to the live checkout or main.
"""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from contextlib import closing
from pathlib import Path
from generic_executor import run_suite
from generic_generator import generate
from task_policy import path_ok
from provider_dispatch import eligible, generate as provider_generate

REPOSITORY = "babis96/Hybrid-AI-Worker"
BRANCH = "refs/heads/implementation/hw-self-development"
CATALOG = Path(__file__).with_name("self_development.json")
CATALOG_REF = "refs/remotes/hw-self/catalog"
CATALOG_REMOTE = "https://github.com/babis96/Hybrid-AI-Worker.git"
CATALOG_BRANCH = "refs/heads/implementation/hw-reviewed-catalog-20261230-next3"
ALLOWED_TARGETS = frozenset(("shared_budget.py", "backlog.py", "parallel_backlog.py",
                             "free_ai_registry.py", "task_policy.py",
                             "generic_generator.py", "quality_gate.py"))
_last_catalog_check = None


def git(root, *args, data=None, extra_env=None, check=True):
    env = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_NO_REPLACE_OBJECTS": "1",
           "GIT_TERMINAL_PROMPT": "0", "GIT_AUTHOR_NAME": "Hybrid Worker",
           "GIT_AUTHOR_EMAIL": "hybrid-worker@localhost",
           "GIT_COMMITTER_NAME": "Hybrid Worker", "GIT_COMMITTER_EMAIL": "hybrid-worker@localhost"}
    if extra_env:
        env.update(extra_env)
    return subprocess.run(["/usr/bin/git", "-C", str(root), "-c", "core.hooksPath=/dev/null",
                           "-c", "core.fsmonitor=false", *args], input=data, capture_output=True,
                          env=env, timeout=30, check=check)


def oid(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
        raise ValueError("commit identity")
    return value


def catalog(root, commit):
    data = json.loads(read_files(root, commit, ["self_development.json"])["self_development.json"])
    if not isinstance(data, list) or not data:
        raise ValueError("empty catalog")
    seen = set()
    tests = set()
    for t in data:
        if not isinstance(t, dict) or set(t) != {"id", "objective", "file", "test", "expected", "failure", "depends"}:
            raise ValueError("catalog shape")
        if not isinstance(t["id"], str) or not re.fullmatch(r"HW-SD-[0-9]{3,6}", t["id"]) or t["id"] in seen:
            raise ValueError("catalog identity")
        if (not isinstance(t["file"], str) or t["file"] not in ALLOWED_TARGETS or not isinstance(t["test"], str)
                or not re.fullmatch(r"test_self_[a-z0-9_]+\.py", t["test"]) or t["test"] in tests):
            raise ValueError("catalog paths")
        if type(t["expected"]) is not int or t["expected"] < 1:
            raise ValueError("catalog test count")
        if (not isinstance(t["failure"], str) or not re.fullmatch(r"test_[A-Za-z0-9_]+", t["failure"])
                or not isinstance(t["objective"], str) or not 1 <= len(t["objective"]) <= 2000):
            raise ValueError("catalog objective")
        if not isinstance(t["depends"], list) or any(not isinstance(d, str) or d not in seen for d in t["depends"]):
            raise ValueError("catalog dependency order")
        seen.add(t["id"])
        tests.add(t["test"])
    return data


def validate_catalog_ref(root, base, candidate):
    oid(base)
    oid(candidate)
    # Catalog and runtime may be separate branches. Validate the catalog's
    # changes from their unique common ancestor, then compare the installed
    # catalog and existing contracts directly.
    common = git(root, "merge-base", "--all", base, candidate, check=False).stdout.decode().splitlines()
    if len(common) != 1:
        raise ValueError("catalog ancestry")
    ancestor = oid(common[0])
    changes = git(root, "diff", "--name-status", "--no-renames", ancestor, candidate).stdout.decode().splitlines()
    for line in changes:
        status, path = line.split("\t", 1)
        if path == "self_development.json" and status == "M":
            continue
        if status != "A" or not re.fullmatch(r"test_self_[a-z0-9_]+\.py", path):
            raise ValueError("catalog changed non-catalog files")
    original = catalog(root, base)
    updated = catalog(root, candidate)
    if updated[:len(original)] != original:
        raise ValueError("catalog is append-only")
    for t in updated:
        path = t["test"]
        contract = read_files(root, candidate, [path])[path]
        if git(root, "ls-tree", base, "--", path).stdout:
            if read_files(root, base, [path])[path] != contract:
                raise ValueError("installed catalog contract changed")
    return updated


def verify_contracts(root, commit, specs, pins):
    """Check reviewed test bytes before admitting or executing a bound task."""
    if not isinstance(pins, dict):
        raise ValueError("design contract pins")
    for spec in specs:
        expected = pins.get(spec["id"])
        if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
            raise ValueError("missing design contract pin")
        data = read_files(root, commit, [spec["test"]])[spec["test"]]
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("design contract changed")


def reviewed_specs(root, commit, cfg):
    from self_design import bound_specs
    specs = bound_specs(catalog(root, commit), cfg)
    if cfg.get("self_design_enabled", True) is True:
        pins = json.loads(Path(__file__).with_name("self_design_contracts.json").read_text(encoding="utf-8"))
        verify_contracts(root, commit, specs, pins)
    return specs


def sync_catalog(root, base, enabled):
    global _last_catalog_check
    current = git(root, "rev-parse", "--verify", CATALOG_REF, check=False)
    prior = oid(current.stdout.decode().strip()) if current.returncode == 0 else base
    validate_catalog_ref(root, base, prior)
    if not enabled or (_last_catalog_check is not None and time.monotonic() - _last_catalog_check < 21600):
        return prior
    _last_catalog_check = time.monotonic()
    try:
        remote = git(root, "-c", "credential.helper=", "-c", "http.followRedirects=false",
                     "ls-remote", "--exit-code", CATALOG_REMOTE, CATALOG_BRANCH)
        sha = oid(remote.stdout.decode().split()[0])
        if sha == prior:
            return prior
        git(root, "-c", "credential.helper=", "-c", "http.followRedirects=false",
            "fetch", "--no-tags", "--no-recurse-submodules", "--no-write-fetch-head", CATALOG_REMOTE, sha)
        validate_catalog_ref(root, base, sha)
        # The first refresh may import a separately reviewed catalog lineage.
        # Subsequent refreshes must extend the previously accepted catalog.
        if current.returncode == 0:
            if git(root, "merge-base", "--is-ancestor", prior, sha, check=False).returncode:
                raise ValueError("catalog history changed")
            validate_catalog_ref(root, prior, sha)
        if current.returncode == 0:
            git(root, "update-ref", CATALOG_REF, sha, prior)
        else:
            git(root, "update-ref", CATALOG_REF, sha, "0" * 40)
        return sha
    except (OSError, ValueError, subprocess.SubprocessError, IndexError):
        print("Self-development catalog refresh unavailable", flush=True)
        return prior


def ref_head(root, base):
    base = oid(base)
    git(root, "cat-file", "-e", base + "^{commit}")
    current = git(root, "rev-parse", "--verify", BRANCH, check=False)
    if current.returncode:
        git(root, "update-ref", BRANCH, base, "0" * 40)
        return base
    head = oid(current.stdout.decode().strip())
    if git(root, "merge-base", "--is-ancestor", base, head, check=False).returncode:
        raise ValueError("unexpected self-development ancestry")
    return head


def read_files(root, commit, paths):
    result = {}
    for path in paths:
        if not path_ok(path):
            raise ValueError("path")
        entry = git(root, "ls-tree", oid(commit), "--", path).stdout.decode().strip()
        if not entry.startswith(("100644 blob ", "100755 blob ")) or entry.split("\t", 1)[-1] != path:
            raise ValueError("untracked or unsafe file")
        blob = oid(entry.split()[2])
        size = int(git(root, "cat-file", "-s", blob).stdout)
        if not 0 <= size <= 65536:
            raise ValueError("file size")
        result[path] = git(root, "cat-file", "blob", blob).stdout
        result[path].decode("utf-8")
    return result


def commit_change(root, parent, changes, task_id, additions=None):
    additions = additions or {}
    if not re.fullmatch(r"HW-SD-[0-9]{3,6}", task_id) or not (changes or additions):
        raise ValueError("commit scope")
    # Ref updates to a checked-out branch would leave its worktree inconsistent.
    if ("branch " + BRANCH) in git(root, "worktree", "list", "--porcelain").stdout.decode().splitlines():
        raise ValueError("self-development branch is checked out")
    with tempfile.TemporaryDirectory() as d:
        env = {"GIT_INDEX_FILE": str(Path(d) / "index")}
        git(root, "read-tree", oid(parent), extra_env=env)
        for path, content in sorted(changes.items()):
            if not path_ok(path) or not isinstance(content, bytes):
                raise ValueError("change scope")
            # Preserve the tracked file mode.
            entry = git(root, "ls-tree", parent, "--", path).stdout.decode().strip()
            if not entry.startswith(("100644 blob ", "100755 blob ")) or entry.split("\t", 1)[-1] != path:
                raise ValueError("untracked change")
            mode = entry.split()[0]
            blob = git(root, "hash-object", "-w", "--stdin", data=content).stdout.decode().strip()
            git(root, "update-index", "--add", "--cacheinfo", mode + "," + oid(blob) + "," + path, extra_env=env)
        for path, content in sorted(additions.items()):
            if (not re.fullmatch(r"test_self_[a-z0-9_]+\.py", path) or not isinstance(content, bytes)
                    or len(content) > 65536 or path in changes
                    or git(root, "ls-tree", parent, "--", path).stdout):
                raise ValueError("invalid test addition")
            blob = git(root, "hash-object", "-w", "--stdin", data=content).stdout.decode().strip()
            git(root, "update-index", "--add", "--cacheinfo", "100644," + oid(blob) + "," + path, extra_env=env)
        tree = git(root, "write-tree", extra_env=env).stdout.decode().strip()
        new = git(root, "commit-tree", oid(tree), "-p", parent,
                  data=("Hybrid Worker " + task_id + " [skip ci]\n").encode()).stdout.decode().strip()
        git(root, "update-ref", BRANCH, oid(new), parent)
        return new


def config(cfg):
    if cfg.get("self_development_enabled") is not True:
        raise ValueError("self-development disabled")
    root = Path(cfg["self_development_root"]).resolve()
    base = oid(cfg["self_development_base"])
    return root, base


def admit(queue, p, cfg, preferred=()):
    if cfg.get("self_development_enabled") is not True:
        return
    root, base = config(cfg)
    if not eligible(p, cfg):
        return
    with closing(queue.connect()) as c:
        rows = c.execute("SELECT id,state,result FROM backlog WHERE id LIKE 'HW-SD-%'").fetchall()
    states = {id: (state, json.loads(result) if result else {}) for id, state, result in rows}
    from self_promotion import parallelism
    limit = parallelism(cfg.get("self_parallelism", 1))
    # An interrupted task or a failed receipt claiming a commit needs reconciliation.
    # Independent work may proceed after a failure only if the feature ref below
    # still matches a recorded successful promotion.
    if any(s == "INTERRUPTED" or (s == "FAIL" and
           (not isinstance(r, dict) or r.get("commit"))) for s, r in states.values()):
        return
    active = {i for i, (s, _) in states.items() if s in ("PENDING", "RUNNING")}
    if len(active) >= limit:
        return
    parent = ref_head(root, base)
    commits = [r.get("commit") for state, r in states.values() if state == "PASS"]
    if (not commits and parent != base) or (commits and parent not in commits):
        # A concurrent promotion may have finished before its queue receipt.
        if active:
            return
        raise ValueError("unreconciled self-development branch")
    catalog_commit = sync_catalog(root, base, cfg.get("self_catalog_remote_enabled") is True)
    specs = reviewed_specs(root, catalog_commit, cfg)
    occupied = {path for t in specs if t["id"] in active for path in (t["file"], t["test"])}
    ranks = {task_id: i for i, task_id in enumerate(preferred)}
    for t in sorted(specs, key=lambda x: ranks.get(x["id"], len(ranks))):
        if t["id"] in states:
            continue
        if occupied.intersection((t["file"], t["test"])):
            continue
        if not all(d in states and states[d][0] == "PASS" for d in t["depends"]):
            continue
        row = {"lane": "free-api", "repository": REPOSITORY, "files": [t["file"]],
               "self_task": t["id"], "parent": parent, "catalog_commit": catalog_commit}
        queue.add_task(t["id"], row, priority=80, deps=t["depends"])
        active.add(t["id"])
        occupied.update((t["file"], t["test"]))
        if len(active) >= limit:
            return


def retry_feedback(patch, evidence):
    """Provide bounded repair context to the next model without storing source in receipts."""
    raw = json.dumps(patch, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    failed = evidence.get("failed_tests", []) if isinstance(evidence, dict) else []
    names = [name for name in failed if isinstance(name, str)
             and re.fullmatch(r"test_[A-Za-z0-9_]{1,80}", name)][:8] if isinstance(failed, list) else []
    result = {"instruction": "The previous candidate failed. Correct the listed contract failures and propose a different patch.",
              "failed_tests": names, "patch_sha256": hashlib.sha256(raw).hexdigest()}
    if len(raw) <= 32768:
        result["previous_candidate"] = patch
    return result


def verify_prior_contracts(root, parent, catalog_commit, prior, target, changes, runner):
    """Recheck installed contracts for this target before promoting a new change."""
    from self_verifier import verify_candidate
    installed = [t for t in prior if t["file"] == target
                 and git(root, "ls-tree", parent, "--", t["test"]).stdout]
    if len(installed) > 32 or sum(t["expected"] for t in installed) > 256:
        raise ValueError("prior contract limit")
    paths = [t["test"] for t in installed]
    contracts = read_files(root, catalog_commit, paths)
    if read_files(root, parent, paths) != contracts:
        raise ValueError("prior contract changed")
    from self_baseline_repair import TARGETS, contract
    expected = sum(t["expected"] for t in installed)
    for task, (file, _, count) in TARGETS.items():
        if file != target:
            continue
        name, source, _ = contract(task)
        if git(root, "ls-tree", parent, "--", name).stdout:
            if read_files(root, parent, [name])[name] != source:
                raise ValueError("prior recovery contract changed")
            paths.append(name)
            contracts[name] = source
            expected += count
    if not paths:
        return None
    inventory = read_files(root, parent, [target])
    inventory.update(contracts)
    suite = {"modules": [Path(path).stem for path in paths],
             "expected": expected}
    return verify_candidate(inventory, suite, changes, [target], runner)


def run_task(p, cfg, task_id, row, provider=provider_generate, runner=run_suite):
    root, base = config(cfg)
    catalog_commit = oid(row["catalog_commit"])
    validate_catalog_ref(root, base, catalog_commit)
    trusted_ref = git(root, "rev-parse", "--verify", CATALOG_REF, check=False)
    trusted_head = oid(trusted_ref.stdout.decode().strip()) if trusted_ref.returncode == 0 else base
    if git(root, "merge-base", "--is-ancestor", catalog_commit, trusted_head, check=False).returncode:
        raise ValueError("untrusted catalog")
    specs = {t["id"]: t for t in reviewed_specs(root, catalog_commit, cfg)}
    if task_id not in specs:
        raise ValueError("unbound self-development task")
    t = specs[task_id]
    parent = oid(row["parent"])
    expected = {"lane": "free-api", "repository": REPOSITORY, "files": [t["file"]],
                "self_task": task_id, "parent": parent, "catalog_commit": catalog_commit}
    if row != expected:
        raise ValueError("stale or unauthorized task")
    from self_promotion import resolve_parent, promote
    ordered = list(specs.values())
    prior = ordered[:next(i for i, spec in enumerate(ordered) if spec["id"] == task_id)]
    scope = [t["file"], t["test"]] + [s["test"] for s in prior if s["file"] == t["file"]]
    from self_baseline_repair import TARGETS
    scope += [module + ".py" for file, module, _ in TARGETS.values() if file == t["file"]]
    parent = resolve_parent(root, base, parent, scope)
    inv = read_files(root, parent, [t["file"]])
    test = read_files(root, catalog_commit, [t["test"]])
    inv.update(test)
    existing = git(root, "ls-tree", parent, "--", t["test"]).stdout
    if existing and read_files(root, parent, [t["test"]]) != test:
        raise ValueError("test changed in development branch")
    additions = {} if existing else test
    suite = {"modules": [Path(t["test"]).stem], "expected": t["expected"]}
    baseline = runner(inv, suite)
    repair = cfg.get("_self_repair") in (1, 2) and task_id in TARGETS
    if repair:
        from self_baseline_repair import check_baseline
        check_baseline(task_id, baseline)
    if baseline["status"] == "PASS":
        from self_verifier import verify_candidate
        verification = verify_candidate(inv, suite, {}, [t["file"]], runner)
        if verification["status"] != "PASS":
            return {"status": "FAIL", "baseline": baseline, "verification": verification}
        regression = verify_prior_contracts(root, parent, catalog_commit, prior, t["file"], {}, runner)
        if regression is not None and regression["status"] != "PASS":
            return {"status": "FAIL", "baseline": baseline, "regression": regression, "reason": "regression"}
        commit, parent = promote(root, base, parent, {}, task_id, additions, scope)
        result = {"status": "PASS", "commit": commit, "baseline": baseline,
                  "verification": verification, "reason": "already satisfied"}
        if regression is not None:
            result["regression"] = regression
        return result
    fails = baseline.get("failed_tests", [])
    if not repair and (baseline.get("exit_code") != 1 or baseline.get("executed") != t["expected"]
            or baseline.get("error_tests") or len(fails) != 1
            or fails[0] != t["failure"]):
        raise ValueError("expected baseline failure not demonstrated")
    candidate_attempts = []
    routing = None
    if repair:
        from self_baseline_repair import make_candidate
        changes = {t["file"]: make_candidate(task_id, inv[t["file"]])}
        candidate = runner(inv, suite, changes)
    elif cfg.get("_self_repair") in (1, 2) and task_id == "HW-SD-002" and t["file"] == "backlog.py":
        source = inv["backlog.py"].decode()
        anchor = '        with closing(self.connect()) as c:\n            c.execute("CREATE TABLE IF NOT EXISTS backlog'
        if source.count(anchor) != 1 or "PRAGMA journal_mode=WAL" in source:
            raise ValueError("unexpected WAL repair source")
        replacement = anchor.replace('            c.execute("CREATE TABLE', 
                                     '            c.execute("PRAGMA journal_mode=WAL")\n            c.execute("CREATE TABLE')
        changes = {"backlog.py": source.replace(anchor, replacement, 1).encode()}
        candidate = runner(inv, suite, changes)
    else:
        from model_routing import DispatchBudget, MAX_CANDIDATES, retryable_candidate, receipt_summary
        from task_policy import plan, validate_patch
        routing = DispatchBudget()
        local_cfg = dict(cfg, _dispatch_budget=routing)
        feedback = None
        for candidate_number in range(MAX_CANDIDATES):
            before = routing.count
            task = {"task_id": task_id, "nonce": "v1", "revision": 1, "objective": t["objective"],
                    "files": [t["file"]], "suite": "contract"}
            policy = {"files": {t["file"]}, "suites": {"contract": suite}}

            def propose(payload):
                if candidate_number:
                    data = json.loads(payload)
                    data["feedback"] = feedback
                    payload = json.dumps(data)
                return provider(p, local_cfg, task_id, payload)

            try:
                patch = generate(task, inv, policy, propose, lambda _: True, approved_disclosure=True)
            except RuntimeError as exc:
                if candidate_attempts and str(exc) in ("free provider capacity exhausted", "no verified free provider"):
                    break
                raise
            changes = validate_patch(plan(task, inv, policy), patch, inv)
            candidate = runner(inv, suite, changes)
            candidate_attempts.append(receipt_summary(candidate))
            if candidate.get("status") == "PASS":
                break
            if not retryable_candidate(candidate, suite["expected"]):
                break
            feedback = retry_feedback(patch, candidate)
            if routing.pending is not None:
                from multi_models import record_candidate_outcome
                record_candidate_outcome(p, routing, False)
            if routing.count == before:
                break
    if candidate["status"] != "PASS":
        result = {"status": "FAIL", "baseline": baseline, "candidate": candidate}
        if len(candidate_attempts) > 1:
            result["candidate_attempts"] = candidate_attempts
        return result
    extra = None
    if repair:
        from self_baseline_repair import contract
        name, source, extra_suite = contract(task_id)
        extra_inv = dict(inv, **{name: source})
        extra = runner(extra_inv, extra_suite, changes)
        if extra["status"] != "PASS":
            return {"status": "FAIL", "baseline": baseline, "candidate": candidate,
                    "extra": extra, "reason": "regression"}
        existing_extra = git(root, "ls-tree", parent, "--", name).stdout
        if existing_extra and read_files(root, parent, [name])[name] != source:
            raise ValueError("recovery contract changed")
        if not existing_extra:
            additions[name] = source
    if cfg.get("_self_repair") in (1, 2) and task_id == "HW-SD-002":
        extra_name = "test_self_wal_extra.py"
        extra_source = Path(__file__).with_name("wal_regression_contract.py").read_bytes()
        extra_inv = dict(inv, **{extra_name: extra_source})
        extra = runner(extra_inv, {"modules": ["test_self_wal_extra"], "expected": 4}, changes)
        if extra["status"] != "PASS":
            return {"status": "FAIL", "baseline": baseline, "candidate": candidate,
                    "extra": extra, "reason": "WAL regression failed"}
        if not git(root, "ls-tree", parent, "--", extra_name).stdout:
            additions[extra_name] = extra_source
    from self_verifier import verify_candidate
    verification = verify_candidate(inv, suite, changes, [t["file"]], runner)
    if verification["status"] != "PASS":
        result = {"status": "FAIL", "baseline": baseline, "candidate": candidate,
                  "verification": verification}
        if len(candidate_attempts) > 1:
            result["candidate_attempts"] = candidate_attempts
        return result
    regression = verify_prior_contracts(root, parent, catalog_commit, prior, t["file"], changes, runner)
    if regression is not None and regression["status"] != "PASS":
        if routing is not None and routing.pending is not None:
            from multi_models import record_candidate_outcome
            record_candidate_outcome(p, routing, False)
        return {"status": "FAIL", "baseline": baseline, "candidate": candidate,
                "regression": regression, "reason": "regression"}
    if routing is not None and routing.pending is not None:
        from multi_models import record_candidate_outcome
        record_candidate_outcome(p, routing, True)
    commit, parent = promote(root, base, parent, changes, task_id, additions, scope)
    result = {"status": "PASS", "commit": commit, "parent": parent,
              "baseline": baseline, "candidate": candidate, "verification": verification,
              "delivery": "local-feature-ref"}
    if extra is not None:
        result["extra"] = extra
    if regression is not None:
        result["regression"] = regression
    if len(candidate_attempts) > 1:
        result["candidate_attempts"] = candidate_attempts
    return result


def publish_results(queue, p, cfg, published):
    if cfg.get("self_log_enabled") is not True:
        return
    pending = [(i, r) for i, r in queue.completed() if i.startswith("HW-SD-") and i not in published]
    day = time.strftime("%Y-%m-%d", time.gmtime())
    waiting = [("HW_SELF_WAIT:" + i + ":" + day + ":" + reason, reason)
               for i, reason in queue.self_waiting()]
    waiting = [(marker, reason) for marker, reason in waiting if marker not in published]
    if not pending and not waiting:
        return
    from scheduled_doc import connect
    store = connect(p)
    for marker, reason in waiting:
        store.ensure_line("log", marker, marker + " DEFERRED " + reason)
        published.add(marker)
    for task_id, r in pending:
        if not task_id.startswith("HW-SD-"):
            continue
        marker = "HW_SELF_RESULT:" + task_id
        if r.get("repair_attempt"):
            marker += ":REPAIR" + str(int(r["repair_attempt"]))
        # Do not publish source, credentials, local paths or host metadata.
        summary = {k: r[k] for k in ("status", "commit", "parent", "reason", "delivery", "repair_attempt") if k in r}
        for stage in ("baseline", "candidate", "extra", "regression"):
            evidence = r.get(stage)
            if isinstance(evidence, dict):
                if stage == "regression":
                    evidence = dict(evidence.get("evidence", {}), status=evidence.get("status"))
                fields = ("status", "executed", "exit_code", "output_sha256", "evidence_trust")
                if r.get("repair_attempt") == 2:
                    fields += ("failed_tests", "error_tests")
                summary[stage] = {k: evidence[k] for k in fields if k in evidence}
        attempts = r.get("candidate_attempts")
        if isinstance(attempts, list) and len(attempts) > 1:
            from model_routing import MAX_CANDIDATES, receipt_summary
            summary["candidate_attempts"] = [receipt_summary(e) for e in attempts[:MAX_CANDIDATES]]
        store.ensure_line("log", marker, marker + " " + json.dumps(summary, sort_keys=True))
        published.add(task_id)

