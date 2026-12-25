
import json
import sqlite3
from pathlib import Path
from contextlib import closing
from master_provisioning import initialize
from oauth_transport import private_read
from qa_eligibility import digest

def completed(root):
    db = (Path(root) / "service-backlog.db").resolve()
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as c:
        return {r[0] for r in c.execute(
            "SELECT id FROM backlog WHERE state='PASS'")}

def provision_reviewed(root, raw, item, evidence_path, confirmation):
    root = Path(root)
    evidence = json.loads(private_read(Path(evidence_path)))
    review = evidence["review"]
    certificate = evidence["certificate"]
    task = item["task"]
    if certificate.get("status") != "PASS":
        raise ValueError("review not passed")
    if certificate.get("review_sha256") != digest(review):
        raise ValueError("review digest mismatch")
    if review.get("task_id") != task["task_id"]:
        raise ValueError("task mismatch")
    if review.get("commit") != task["commit"]:
        raise ValueError("commit mismatch")
    if review.get("full_acceptance_verified") is not True:
        raise ValueError("partial review")
    scope = dict(review, evidence_sha256=digest(evidence))
    return initialize(root, raw, item, completed(root),
                      scope, confirmation)
