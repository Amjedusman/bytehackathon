"""Print a proposal's questions, statuses, answers and evidence straight from Mongo.

Usage (from anywhere):
    backend/.venv/bin/python backend/scripts/dump_proposal.py <proposal_id>

Read-only. Uses the same settings (.env / atlas-credentials.env) as the API.
"""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
# Settings read .env files relative to the working directory, so run from backend/.
os.chdir(BACKEND_DIR)
sys.path.insert(0, str(BACKEND_DIR))

from pymongo import MongoClient  # noqa: E402

from app.core.config import settings  # noqa: E402


def _short(value, width: int = 110) -> str:
    text = "" if value is None else str(value).replace("\n", " ").strip()
    return text if len(text) <= width else text[: width - 3] + "..."


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip())
        return 2

    proposal_id = sys.argv[1]
    client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=8000)
    try:
        db = client[settings.mongodb_db_name]
        doc = db.proposal_forms.find_one({"id": proposal_id})
    finally:
        client.close()

    if doc is None:
        print(f"No proposal with id {proposal_id} in db '{settings.mongodb_db_name}'.")
        return 1

    questions = doc.get("questions") or []
    counts: dict[str, int] = {}
    for q in questions:
        counts[q.get("status") or "none"] = counts.get(q.get("status") or "none", 0) + 1

    print(f"Proposal {proposal_id}")
    print(f"  file:     {doc.get('original_name')} ({doc.get('content_type')})")
    print(f"  status:   {doc.get('status')}")
    if doc.get("extract_error"):
        print(f"  error:    {doc.get('extract_error')}")
    print(f"  questions: {len(questions)} total | " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print()

    for q in questions:
        print(f"[{q.get('order')}] {q.get('id')} | category={q.get('category')} | status={q.get('status')} | source={q.get('source')}")
        print(f"     Q: {_short(q.get('question'), 300)}")
        if q.get("answer") is not None:
            print(f"     A: {_short(q.get('answer'), 300)}")
        if q.get("evidence"):
            print(f"     evidence: {_short(q.get('evidence'), 300)}")
        if q.get("reason"):
            print(f"     reason: {_short(q.get('reason'), 300)}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
