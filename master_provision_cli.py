
import argparse
import json
from pathlib import Path
from oauth_transport import private_read
from master_local_provision import provision_reviewed
from qa_eligibility import digest
from qa_live_review import PIN, REPO

def provision(root, raw, item, evidence, confirmation,
              verifier):
    task = item["task"]
    if task["repository"] != REPO or task["commit"] != PIN:
        raise ValueError("unpinned task")
    report = json.loads(private_read(Path(evidence)))
    if verifier(report, task) is not True:
        raise ValueError("independent certification required")
    return provision_reviewed(
        root, raw, item, evidence, confirmation)


def verify_independent(report, task, trusted):
    from qa_eligibility import digest
    if type(trusted) is not dict:
        return False
    expected = trusted.get(task["task_id"])
    if type(expected) is not dict:
        return False
    return (
        expected.get("status") == "PASS"
        and expected.get("full_acceptance_verified") is True
        and expected.get("commit") == task["commit"]
        and expected.get("task_sha256") == digest(task)
        and expected.get("evidence_sha256") == digest(report)
    )

def main():
    from oauth_transport import private_dir
    parser = argparse.ArgumentParser()
    parser.add_argument("--item", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--approve")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    item = json.loads(private_read(args.item))
    confirmation = "APPROVE " + digest(item)
    if not args.apply:
        print(json.dumps({
            "task_id": item["task"]["task_id"],
            "confirmation": confirmation,
            "production_write": False
        }))
        return 0

    if args.approve != confirmation:
        raise ValueError("explicit approval required")
    if args.catalog is None:
        raise ValueError("catalog required")

    root = private_dir()
    trusted = json.loads(private_read(
        root / "independent-certifications.json"))
    # Compare local catalog against the pinned upstream source.
    from qa_master_bootstrap import catalog
    from qa_master_import import candidates
    raw = private_read(args.catalog)
    if candidates(raw) != catalog():
        raise ValueError("catalog mismatch")

    result = provision(
        root, raw, item, args.evidence, args.approve,
        lambda report, task:
            verify_independent(report, task, trusted)
    )
    print(json.dumps({
        "status": "PASS",
        "provisioned": len(result["items"]),
        "delivery": False
    }))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
