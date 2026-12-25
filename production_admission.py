
import os
from pathlib import Path

def maintenance(root):
    return os.path.lexists(Path(root) / "maintenance.lock")

def require_admission(root):
    if maintenance(root):
        raise RuntimeError("maintenance mode")
