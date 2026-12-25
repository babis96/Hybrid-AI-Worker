
import json
import subprocess
import time
from pathlib import Path
from release_transaction import upgrade
from oauth_transport import private_read

UNIT = "hybrid-worker.service"

class Systemd:
    def __init__(self, runner=subprocess.run):
        self.runner = runner

    def call(self, *args):
        return self.runner(
            ["systemctl", "--user", *args],
            check=True, capture_output=True,
            text=True, timeout=120
        ).stdout.strip()

    def pid(self):
        return int(self.call("show", UNIT,
                             "-p", "MainPID", "--value"))

    def stop(self):
        self.call("stop", UNIT)
        if self.pid() != 0:
            raise RuntimeError("service still running")

    def start(self):
        self.call("start", UNIT)
        if self.pid() <= 0:
            raise RuntimeError("service did not start")

    def active(self):
        return self.call("show", UNIT,
                         "-p", "ActiveState",
                         "--value") == "active"

def sequence(root):
    obj = json.loads(private_read(
        Path(root) / "WORKER_STATUS.json"))
    seq = obj["latest"]["seq"]
    if type(seq) is not int or seq < 1:
        raise ValueError("invalid heartbeat")
    return seq

def health(root, service, previous, attempts=30, delay=2):
    for _ in range(attempts):
        try:
            if service.active() and service.pid() > 0:
                if sequence(root) > previous:
                    return True
        except (ValueError, KeyError, OSError,
                subprocess.SubprocessError):
            pass
        time.sleep(delay)
    return False

def run(root, pointer, candidate, probe, certification,
        service=None):
    if certification() is not True:
        raise ValueError("production certification required")
    root = Path(root)
    pointer = Path(pointer)
    service = service or Systemd()
    previous = sequence(root)
    if not service.active() or service.pid() <= 0:
        raise ValueError("existing service not healthy")
    def start():
        nonlocal previous
        previous = sequence(root)
        service.start()
    return upgrade(
        pointer, candidate, root, probe,
        service.stop, start,
        lambda: health(root, service, previous)
    )


def certified_deploy(root, pointer, candidate, probe,
                     service=None):
    from final_complete_gate import inspect
    root = Path(root)
    def certified():
        result = inspect(root)
        return (
            result.get("deployment_allowed") is True
            and result.get("blockers") == []
        )
    return run(root, pointer, candidate, probe,
               certified, service)
