"""Narrow, offline repairs for three reviewed self-development failures.

Generated source is parsed here, never executed outside the existing sandbox.
The normal verifier and prior-contract checks still control promotion.
"""
import ast
from pathlib import Path

TARGETS = {
    "HW-SD-011": ("shared_budget.py", "test_self_recovery_budget", 6),
    "HW-SD-012": ("quality_gate.py", "test_self_recovery_gate", 6),
    "HW-SD-014": ("free_ai_registry.py", "test_self_recovery_registry", 3),
}

BUDGET_FUNCTION = '''
def reserve_in_transaction(c, identity, *, daily_limit=MAX_DAILY_CALLS, token_bound=0):
    """Reserve inside the caller's transaction without accepting invalid identities."""
    if type(daily_limit) is not int or not 1 <= daily_limit <= 500:
        raise ValueError("daily limit")
    daily_limit = min(daily_limit, MAX_DAILY_CALLS)
    if type(token_bound) is not int or not 0 <= token_bound <= 250000:
        raise ValueError("token bound")
    if not isinstance(identity, str) or not identity.strip() or len(identity) > 256:
        return False
    c.execute("CREATE TABLE IF NOT EXISTS ai22 (identity TEXT PRIMARY KEY, day TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY, used INTEGER NOT NULL)")
    day = c.execute("SELECT date('now')").fetchone()[0]
    legacy = c.execute("SELECT used FROM budget WHERE day=?", (day,)).fetchone()
    used = legacy[0] if legacy else 0
    if type(used) is not int or used < 0:
        return False
    count = c.execute("SELECT COUNT(*) FROM ai22 WHERE day=?", (day,)).fetchone()[0]
    if used + count >= daily_limit or c.execute(
            "SELECT 1 FROM ai22 WHERE identity=?", (identity,)).fetchone():
        return False
    if not reserve_rate(c, identity, token_bound):
        return False
    c.execute("INSERT INTO ai22 VALUES (?,?)", (identity, day))
    return True
'''

RESERVE_FUNCTION = '''
def reserve(db, identity, *, daily_limit=MAX_DAILY_CALLS, token_bound=0):
    import sqlite3
    from contextlib import closing
    from pathlib import Path
    path = Path(db)
    if path.name == "ledger.db" and (path.parent / "multi-models.json").exists():
        from quota_reconciliation import reserve_gemini
        return reserve_gemini(path.parent, identity, token_bound, daily_limit)
    with closing(sqlite3.connect(db, timeout=10)) as c:
        c.execute("BEGIN IMMEDIATE")
        if not reserve_in_transaction(c, identity, daily_limit=daily_limit, token_bound=token_bound):
            c.rollback()
            return False
        c.commit()
        return True
'''

GATE_FUNCTION = '''
def evaluate(staged, acceptance, adversarial):
    results = {}
    for name, runner in (("acceptance", acceptance), ("adversarial", adversarial)):
        result = runner(dict(staged))
        if not isinstance(result, dict) or result.get("status") not in ("PASS", "FAIL"):
            raise ValueError("invalid QA result")
        if result["status"] == "PASS":
            invalid = ("exit_code" in result and
                       (type(result["exit_code"]) is not int or result["exit_code"] != 0))
            invalid |= ("executed" in result and
                        (type(result["executed"]) is not int or result["executed"] < 1))
            for field in ("failed_assertions", "failed_tests", "error_tests",
                          "skipped", "skipped_tests", "todo", "cancelled"):
                if field in result:
                    value = result[field]
                    invalid |= not ((type(value) is int and value == 0) or
                                    (type(value) is list and not value))
            if invalid:
                result = dict(result, status="FAIL")
        results[name] = result
    return {"status": "PASS" if all(r["status"] == "PASS" for r in results.values()) else "FAIL",
            "checks": results}
'''

INIT_METHOD = '''
    def __init__(self, database, registry_path, upstream_groups=None):
        self.database = str(database)
        self.registry_path = registry_path
        self.upstream_groups = dict(upstream_groups or {})
        for provider, group in self.upstream_groups.items():
            if provider not in PROVIDERS or type(group) is not str or not group.strip():
                raise ValueError("invalid upstream group")
        with sqlite3.connect(self.database) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS upstream_config (id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL)")
            config = json.dumps(self.upstream_groups, sort_keys=True)
            db.execute("INSERT OR IGNORE INTO upstream_config VALUES (1, ?)", (config,))
            if db.execute("SELECT config FROM upstream_config WHERE id=1").fetchone()[0] != config:
                raise ValueError("incompatible upstream configuration")
            db.execute("CREATE TABLE IF NOT EXISTS free_reservations (provider TEXT NOT NULL, identity TEXT NOT NULL, units INTEGER NOT NULL CHECK(units > 0), created REAL NOT NULL, PRIMARY KEY(provider, identity))")
            db.execute("CREATE INDEX IF NOT EXISTS free_reservations_window ON free_reservations(provider, created)")
'''


def check_baseline(task_id, evidence):
    if evidence.get("status") != "FAIL" or evidence.get("exit_code") != 1:
        raise ValueError("unexpected recovery baseline")
    failed, errors = evidence.get("failed_tests"), evidence.get("error_tests")
    if task_id == "HW-SD-011":
        valid = evidence.get("executed") == 1 and failed == [] and errors == ["test_self_next_blank_identity"]
    elif task_id == "HW-SD-012":
        valid = (evidence.get("executed") == 2 and errors == []
                 and failed == ["test_legacy_and_complete_evidence_pass"])
    elif task_id == "HW-SD-014":
        valid = (evidence.get("executed") == 2 and errors == []
                 and failed == ["test_blank_group_refused_before_database_creation"])
    else:
        valid = False
    if not valid:
        raise ValueError("unexpected recovery baseline")


def _function(tree, name, optional=False):
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name == name]
    if optional and not nodes:
        return None
    if len(nodes) != 1 or not isinstance(nodes[0], ast.FunctionDef) or nodes[0].decorator_list:
        raise ValueError("unexpected recovery source")
    return nodes[0]


def _replace(source, node, replacement):
    lines = source.splitlines(keepends=True)
    return "".join(lines[:node.lineno - 1]) + replacement.lstrip("\n") + "".join(lines[node.end_lineno:])


def make_candidate(task_id, raw):
    source = raw.decode("utf-8")
    tree = ast.parse(source)
    if task_id == "HW-SD-011":
        _function(tree, "reserve_rate")
        node = _function(tree, "reserve_in_transaction", optional=True)
        source = _replace(source, node, BUDGET_FUNCTION) if node else source.rstrip() + "\n" + BUDGET_FUNCTION
        if _function(tree, "reserve", optional=True) is None:
            source = source.rstrip() + "\n" + RESERVE_FUNCTION
    elif task_id == "HW-SD-012":
        source = _replace(source, _function(tree, "evaluate"), GATE_FUNCTION)
    elif task_id == "HW-SD-014":
        classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ProviderQuota"]
        if len(classes) != 1:
            raise ValueError("unexpected recovery source")
        node = _function(classes[0], "__init__")
        source = _replace(source, node, INIT_METHOD)
    else:
        raise ValueError("unknown recovery task")
    result = source.encode("utf-8")
    if result == raw or len(result) > 65536 or b"\x00" in result:
        raise ValueError("invalid recovery candidate")
    compile(result, TARGETS[task_id][0], "exec", dont_inherit=True)
    return result


def contract(task_id):
    _, module, count = TARGETS[task_id]
    name = module + ".py"
    return name, Path(__file__).with_name(name).read_bytes(), {"modules": [module], "expected": count}
