"""Opt-in, pinned scheduled backlog. The Docs bridge owns one active slot."""
import json
import os
import re
import stat
from contextlib import closing
from pathlib import Path

from oauth_transport import private_read

ID = re.compile(r"HW-SCHEDULED-[0-9]{3,6}")
PATH = re.compile(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.[a-z0-9.]+")
MODULE = re.compile(r"[a-z0-9-]+\.mjs")
TEST = re.compile(r"[a-z0-9-]+\.test\.mjs")


def batch_rows(config, cfg):
    """Validate the entire optional manifest before exposing any batch row."""
    tasks = config.get("scheduled_tasks", [])
    if type(tasks) is not list or len(tasks) > 128:
        raise ValueError("scheduled batch size")
    if not tasks:
        return []
    commit = config.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("scheduled commit")
    repository = cfg.get("cp_repository")
    root = cfg.get("cp_checkout")
    if not isinstance(repository, str) or not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("scheduled repository")
    if not isinstance(root, str) or not Path(root).is_absolute():
        raise ValueError("scheduled checkout")
    seen, targets, output = set(), set(), []
    for t in tasks:
        if type(t) is not dict or set(t) != {"id", "path", "test", "objective", "depends"}:
            raise ValueError("scheduled task shape")
        id, path, test, objective, deps = (t[k] for k in ("id", "path", "test", "objective", "depends"))
        if not isinstance(id, str) or not ID.fullmatch(id) or id in seen:
            raise ValueError("scheduled identity")
        if any(not isinstance(p, str) or len(p) > 240 or not PATH.fullmatch(p)
               or any(x.casefold().rstrip(".") == ".git" for x in p.split("/"))
               for p in (path, test)):
            raise ValueError("scheduled path")
        if not MODULE.fullmatch(Path(path).name) or not TEST.fullmatch(Path(test).name) or path == test:
            raise ValueError("scheduled module")
        if path.casefold() in targets:
            raise ValueError("duplicate scheduled target")
        if not isinstance(objective, str) or not 1 <= len(objective) <= 2000 or "\x00" in objective:
            raise ValueError("scheduled objective")
        if (type(deps) is not list or any(not isinstance(d, str) or d not in seen for d in deps)
                or len(set(deps)) != len(deps)):
            raise ValueError("scheduled dependencies")
        seen.add(id)
        targets.add(path.casefold())
        output.append((id, {"lane": "scheduled", "repository": repository, "files": [path],
                            "cp": dict(t), "commit": commit, "root": str(Path(root).resolve()),
                            "batch": True, "depends": deps}))
    return output


def active_id(p):
    arm = p / "scheduled-doc-arm.json"
    if not arm.exists():
        return None
    data = json.loads(private_read(arm))
    if (not isinstance(data, dict) or not isinstance(data.get("id"), str)
            or not isinstance(data.get("nonce"), str)
            or not re.fullmatch(r"[a-f0-9]{32}", data["nonce"])):
        raise ValueError("invalid active scheduled slot")
    return data["id"]


def ready(queue, deps):
    with closing(queue.connect()) as db:
        return all(db.execute("SELECT state FROM backlog WHERE id=?", (dep,)).fetchone() == ("PASS",)
                   for dep in deps)


def read_download(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
            raise ValueError("download size or type")
        raw = f.read(65537)
        if len(raw) > 65536:
            raise ValueError("download size")
        return raw.decode("utf-8").strip()


def admit_document(queue, p, cfg, id, row, doc=None):
    """Advance one slot without overwriting another task's pending document."""
    if doc is None:
        import scheduled_doc as doc
    with closing(queue.connect()) as db:
        existing = db.execute("SELECT state,result FROM backlog WHERE id=?", (id,)).fetchone()
    active = active_id(p)
    if existing:
        queue.add_task(id, row, deps=row.get('depends', []))
        if existing[0] in ("PASS", "FAIL") and active == id:
            doc.finalize(doc.connect(p), p, row, json.loads(existing[1]))
        return False
    deps = row.get("depends", [])
    if not ready(queue, deps) or active not in (None, id):
        return False
    store = doc.connect(p)
    arm = doc.publish(store, p, row)
    nonce = arm["nonce"]
    if not isinstance(nonce, str) or not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise ValueError("scheduled nonce")
    dest = p / (id + ".proposal.json")
    if not dest.exists():
        for f in sorted(Path(cfg["scheduled_downloads"]).glob("cp003-proposal-" + nonce + "*.txt")):
            try:
                doc.receive(p, row, read_download(f))
                break
            except (OSError, ValueError, TypeError, KeyError):
                continue
    if not dest.exists():
        return False
    queue.add_task(id, row, deps=deps)
    return True


def admit_cp(queue, p, cfg):
    """Keep the Docs and legacy capture paths mutually exclusive."""
    from cp_service import rows
    try:
        entries = list(rows(p, cfg))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print('CP backlog paused:', type(exc).__name__, flush=True)
        return
    for id, row in entries:
        try:
            if row['lane'] == 'scheduled':
                if cfg.get('scheduled_doc_enabled') is True:
                    admit_document(queue, p, cfg, id, row)
                    continue
                if row.get('batch'):
                    continue
                from cp_capture import collect
                collect(p, row)
                if not (p / (id + '.proposal.json')).exists():
                    continue
            queue.add_task(id, row, deps=row.get('depends', []))
        except (ValueError, TypeError, KeyError, OSError) as exc:
            print('CP task paused:', type(exc).__name__, flush=True)
        except Exception as exc:
            # Google transport errors must not terminate the local service.
            print('CP transport paused:', type(exc).__name__, flush=True)
