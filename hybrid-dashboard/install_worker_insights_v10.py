#!/usr/bin/env python3
"""Install the pinned queue-insight runtime using the guarded v9 switch."""
import os
import install_worker_next_leap_v9 as installer

BASE = "41adceff8c14637f3fca3b9f09d4e2043f5ae32a"
installer.BASE = BASE
_prepare = installer.prepare


def prepare(parent, sha, python, config):
    runtime = _prepare(parent, sha, python, config)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    installer.run([python, "-B", "-m", "unittest", "-q", "test_worker_insights",
                   "test_control_insights", "test_local_queue_insights",
                   "test_install_worker_insights_v10"], cwd=runtime, timeout=120, env=env)
    installer.verify_runtime(runtime, sha)
    return runtime


installer.prepare = prepare

if __name__ == "__main__":
    raise SystemExit(installer.main())
