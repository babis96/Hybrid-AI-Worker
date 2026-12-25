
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

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--item", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args()
    item = json.loads(private_read(args.item))
    print(json.dumps({
        "task_id": item["task"]["task_id"],
        "confirmation": "APPROVE " + digest(item),
        "status": "REVIEW_REQUIRED",
        "production_write": False
    }))

if __name__ == "__main__":
    main()
