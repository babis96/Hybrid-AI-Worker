"""Serialize Git promotion while allowing isolated candidate evaluation."""
import os
from pathlib import Path


def resolve_parent(root, base, pinned, scope):
    import self_development as sd
    current = sd.ref_head(root, base)
    if current == pinned:
        return current
    if sd.git(root, "merge-base", "--is-ancestor", pinned, current, check=False).returncode:
        raise ValueError("self-development history changed")
    for path in scope:
        if not sd.path_ok(path):
            raise ValueError("unsafe promotion scope")
        before = sd.git(root, "ls-tree", pinned, "--", path).stdout
        after = sd.git(root, "ls-tree", current, "--", path).stdout
        if before != after:
            raise ValueError("self-development scope changed")
    return current


def promote(root, base, pinned, changes, task_id, additions, scope):
    import fcntl
    import self_development as sd
    common = sd.git(root, "rev-parse", "--git-common-dir").stdout.decode().strip()
    common = Path(common)
    if not common.is_absolute():
        common = Path(root) / common
    fd = os.open(common / "hw-self-promotion.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        current = resolve_parent(root, base, pinned, scope)
        commit = sd.commit_change(root, current, changes, task_id, additions) if changes or additions else current
        return commit, current
    finally:
        os.close(fd)


def parallelism(value):
    if type(value) is not int or value not in (1, 2):
        raise ValueError("self parallelism must be 1 or 2")
    return value
