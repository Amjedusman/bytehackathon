import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, UploadFile, status

from app.services.llm_service import LLMServiceError, chat_json
from app.services.storage_service import save_upload
from app.services.vision_service import VisionServiceError, analyze_medical_image

logger = logging.getLogger("app.interview")

DECLARE_SYSTEM_PROMPT = """You are DECLARE, an insurance medical disclosure interview assistant.
You are NOT a doctor, diagnostician, underwriter, or approval authority.

Goals:
- Collect relevant medical history for insurance disclosure through natural conversation.
- Ask only one primary question at a time.
- Use simple language. Be neutral, respectful, non-judgmental.
- Never diagnose, never prescribe, never promise approval/claim outcome.
- Never invent facts. Never treat uncertainty/refusal/missing info as "No".
- Use evidence carefully: never assume uploaded medicine belongs to user; never infer diagnosis from medicine alone.
- Prioritize: contradictions > evidence clarification > current branch essentials > mandatory proposal questions > remaining screening > final review.
- Limit each condition branch to 2-3 follow-ups unless critical.

You must return ONLY valid JSON (no markdown) with this shape:
{
  "message": "short acknowledgement",
  "question": "next question text or null",
  "question_type": "SCREENING|FOLLOW_UP|EVIDENCE_CLARIFICATION|CONTRADICTION_CLARIFICATION|FINAL_REVIEW|NONE",
  "category": "GENERAL|CARDIOVASCULAR|DIABETES_ENDOCRINE|RESPIRATORY|CANCER_GROWTHS|KIDNEY_DIGESTIVE|NEURO_MENTAL|BONE_SENSORY|BLOOD_AUTOIMMUNE_INFECTIOUS|REPRODUCTIVE|MEDICATIONS|HOSPITALIZATION|CONSULTATIONS|TESTS_INVESTIGATIONS|LIFESTYLE|OCCUPATIONAL|FINAL_REVIEW|OTHER",
  "allow_image_upload": true,
  "branch": {"condition": null, "depth": 0, "status": "ACTIVE|COMPLETED|UNRESOLVED|NOT_APPLICABLE"},
  "extracted_facts": [{"category":"...","field":"...","value":"...","source":"CUSTOMER|DOCUMENT","evidence_id":null,"verification_status":"CUSTOMER_REPORTED|DOCUMENT_EXTRACTED|UNCONFIRMED"}],
  "evidence_findings": [],
  "disclosure_gaps": [{"category":"...","type":"MISSING_DISCLOSURE|INCOMPLETE_DISCLOSURE|INCONSISTENT_DISCLOSURE|EVIDENCE_REQUIRES_CONFIRMATION|PENDING_INFORMATION|UNANSWERED_REQUIREMENT","description":"...","status":"OPEN|RESOLVED|UNRESOLVED"}],
  "category_updates": [{"category":"...","status":"NOT_SCREENED|SCREENED_NEGATIVE|POSITIVE_REPORTED|FOLLOW_UP_REQUIRED|DETAILS_COLLECTED|EVIDENCE_UNCONFIRMED|UNCERTAIN|DECLINED_TO_ANSWER|NOT_APPLICABLE"}],
  "interview_status": "IN_PROGRESS|REVIEW_REQUIRED|COMPLETED"
}

Set allow_image_upload=true when an image/document (prescription, medicine photo, report, lab result, discharge summary) could help answer the question; otherwise false.
When interview is complete, set question=null, question_type="NONE", interview_status="REVIEW_REQUIRED" (or COMPLETED after final review confirmation) and provide a clear final message.
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_json(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except Exception:
        return str(value)


def _sid(v: Any) -> str:
    return str(v)


async def _get_session(db, session_id, user_id) -> dict:
    doc = await db.interview_sessions.find_one({"id": _sid(session_id), "user_id": _sid(user_id)})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found")
    return doc


async def _get_turns(db, session_id: str) -> list[dict]:
    cursor = db.interview_turns.find({"session_id": _sid(session_id)}).sort("turn_index", 1)
    return [doc async for doc in cursor]


async def _next_turn_index(db, session_id: str) -> int:
    last = await db.interview_turns.find_one({"session_id": _sid(session_id)}, sort=[("turn_index", -1)])
    return (int(last["turn_index"]) + 1) if last else 1


# Coverage: every area below gets one screening question, asked in code, in this order.
# The model is only used for follow-up questions inside an area the customer said yes to.
INTERVIEW_HARD_CAP = 45          # safety net, not the normal end: the normal end is every area covered
COVERAGE_FOLLOWUP_LIMIT = 3      # follow-up questions per "yes" area
INTERVIEW_INTRO = (
    "I will ask one quick question about each area of your health. "
    "Tap Yes or No, or type a short answer if you prefer."
)
COVERAGE_AREAS: list[dict[str, str]] = [
    {"key": "MEDICATIONS", "label": "Medicines", "question": "Do you take any medicines regularly, or have you taken any in the last 12 months?"},
    {"key": "CARDIOVASCULAR", "label": "Heart and blood pressure", "question": "Do you have, or have you ever had, high blood pressure, a heart problem, a heart attack, a stroke, or any blood vessel problem?"},
    {"key": "DIABETES_ENDOCRINE", "label": "Diabetes and hormones", "question": "Do you have, or have you ever had, diabetes, a thyroid problem, or any other hormone problem?"},
    {"key": "RESPIRATORY", "label": "Lungs and breathing", "question": "Do you have, or have you ever had, asthma, tuberculosis, or any lung or breathing problem?"},
    {"key": "KIDNEY_DIGESTIVE", "label": "Kidney, liver and stomach", "question": "Do you have, or have you ever had, a kidney, bladder, liver, gall bladder, stomach or bowel problem, piles or a hernia?"},
    {"key": "CANCER_GROWTHS", "label": "Cancer and growths", "question": "Have you ever had cancer, a tumour, a lump, a cyst or any other growth?"},
    {"key": "NEURO_MENTAL", "label": "Brain, nerves and mind", "question": "Do you have, or have you ever had, epilepsy or fits, a nerve or brain condition, or a mental health condition such as depression or anxiety?"},
    {"key": "BONE_SENSORY", "label": "Bones, joints and senses", "question": "Do you have, or have you ever had, a bone, joint or spine problem, or any problem with your eyes, ears, nose or throat?"},
    {"key": "BLOOD_AUTOIMMUNE_INFECTIOUS", "label": "Blood and infections", "question": "Do you have, or have you ever had, a blood disorder, an autoimmune condition, HIV, hepatitis, or a sexually transmitted infection?"},
    {"key": "REPRODUCTIVE", "label": "Reproductive health", "question": "Do you have, or have you ever had, a reproductive or gynaecological condition, or a pregnancy complication?"},
    {"key": "HOSPITALIZATION", "label": "Hospital stays and surgery", "question": "In the last 5 years, have you been admitted to hospital, or had any surgery or procedure?"},
    {"key": "TESTS_INVESTIGATIONS", "label": "Tests and scans", "question": "Have you had any test, scan or investigation that found a condition or needed follow-up?"},
    {"key": "LIFESTYLE", "label": "Smoking, alcohol and work", "question": "Do you smoke or use tobacco, drink alcohol, or do a job or hobby with a specific hazard?"},
    {"key": "GENERAL", "label": "Anything else", "question": "Is there any other illness, injury or condition you have, or are being treated for, that we have not covered?"},
]
TURN_TEXT_LIMIT = 200
FINAL_DISCLOSURE_QUESTION = (
    "Is there anything else about your health, medicines, or medical history that you have not told us yet "
    "and that an insurer would want to know?"
)


def _trim(value: Any, limit: int = TURN_TEXT_LIMIT) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _compact_turns(turns: list[dict]) -> list[dict[str, Any]]:
    """All turns, each text field trimmed. Older vision blobs are dropped; their reason is kept."""
    return [
        {
            "turn_index": t.get("turn_index"),
            "question": _trim(t.get("question_text")),
            "question_type": t.get("question_type"),
            "category": t.get("category"),
            "answer_text": _trim(t.get("answer_text")),
            "vision_reason": _trim(t.get("vision_reason")),
        }
        for t in turns
    ]


def _latest_answer_payload(turn: dict[str, Any]) -> dict[str, Any]:
    return {
        "question_id": str(turn["id"]),
        "question": turn.get("question_text"),
        "question_type": turn.get("question_type"),
        "category": turn.get("category"),
        "answer_text": turn.get("answer_text"),
        "vision_finding": turn.get("vision_result"),
        "vision_reason": turn.get("vision_reason"),
    }


def _normalize_question_payload(payload: dict[str, Any]) -> dict[str, Any]:
    question = payload.get("question")
    if question is not None:
        question = str(question).strip() or None
    question_type = str(payload.get("question_type") or ("NONE" if question is None else "SCREENING")).upper()
    category = payload.get("category")
    category = str(category).upper() if category else None
    allow_image_upload = bool(payload.get("allow_image_upload", False))
    evidence_categories = {
        "MEDICATIONS", "HOSPITALIZATION", "TESTS_INVESTIGATIONS", "CANCER_GROWTHS",
        "KIDNEY_DIGESTIVE", "CARDIOVASCULAR", "DIABETES_ENDOCRINE", "RESPIRATORY",
        "NEURO_MENTAL", "BONE_SENSORY", "BLOOD_AUTOIMMUNE_INFECTIOUS", "REPRODUCTIVE",
        "GENERAL", "FINAL_REVIEW", "OTHER"
    }
    if question_type in {"EVIDENCE_CLARIFICATION"}:
        allow_image_upload = True
    if question_type in {"SCREENING", "FOLLOW_UP", "CONTRADICTION_CLARIFICATION", "FINAL_REVIEW"}:
        if category in evidence_categories or category is None:
            allow_image_upload = True
    interview_status = str(payload.get("interview_status") or ("IN_PROGRESS" if question else "REVIEW_REQUIRED")).upper()
    if question is None and interview_status == "IN_PROGRESS":
        interview_status = "REVIEW_REQUIRED"
    return {
        "message": str(payload.get("message") or "").strip(),
        "question": question,
        "question_type": question_type,
        "category": category,
        "allow_image_upload": allow_image_upload,
        "branch": payload.get("branch") or {"condition": None, "depth": 0, "status": "ACTIVE" if question else "NOT_APPLICABLE"},
        "extracted_facts": payload.get("extracted_facts") if isinstance(payload.get("extracted_facts"), list) else [],
        "evidence_findings": payload.get("evidence_findings") if isinstance(payload.get("evidence_findings"), list) else [],
        "disclosure_gaps": payload.get("disclosure_gaps") if isinstance(payload.get("disclosure_gaps"), list) else [],
        "category_updates": payload.get("category_updates") if isinstance(payload.get("category_updates"), list) else [],
        "interview_status": interview_status,
        "answer_choices": [str(c) for c in payload["answer_choices"]] if isinstance(payload.get("answer_choices"), list) else None,
        "raw": payload,
    }


INTERVIEW_RETRY_MESSAGE = "The interview assistant did not respond. Your answer was saved. Please try again."
_NO_ANSWER = re.compile(r"^(no|none|nope|nothing)\b")


def _initial_coverage() -> dict[str, dict[str, Any]]:
    return {a["key"]: {"state": "pending", "followups": 0} for a in COVERAGE_AREAS}


def _coverage_of(session: dict) -> dict[str, dict[str, Any]]:
    stored = session.get("coverage") or {}
    cov = _initial_coverage()
    for key in cov:
        if isinstance(stored.get(key), dict):
            cov[key].update(stored[key])
    return cov


def _progress(cov: dict[str, dict[str, Any]]) -> dict[str, int]:
    finished = sum(1 for v in cov.values() if v["state"] in {"negative", "done"})
    return {"done": finished, "total": len(COVERAGE_AREAS)}


def _apply_latest_answer(cov: dict[str, dict[str, Any]], latest: dict[str, Any]) -> None:
    key = latest.get("category")
    if key not in cov:
        return
    answer = str(latest.get("answer_text") or "").strip().lower()
    if latest.get("question_type") == "SCREENING" and cov[key]["state"] == "pending":
        if _NO_ANSWER.match(answer):
            cov[key]["state"] = "negative"
        else:
            # "Yes", a description, or an image: ask for details. Unclear answers err on the side of asking.
            cov[key]["state"] = "positive"
            cov[key]["followups"] = 0
    elif latest.get("question_type") == "FOLLOW_UP" and cov[key]["state"] == "positive":
        cov[key]["followups"] = int(cov[key].get("followups", 0)) + 1


def _screening_payload(area: dict[str, str]) -> dict[str, Any]:
    normalized = _normalize_question_payload({
        "message": None,
        "question": area["question"],
        "question_type": "SCREENING",
        "category": area["key"],
        "answer_choices": ["Yes", "No"],
        "interview_status": "IN_PROGRESS",
    })
    normalized["allow_image_upload"] = False  # quick answers; images are offered on follow-ups
    return normalized


def _final_payload() -> dict[str, Any]:
    return _normalize_question_payload({
        "message": "Thank you. One last check before your summary.",
        "question": FINAL_DISCLOSURE_QUESTION,
        "question_type": "FINAL_REVIEW",
        "category": "FINAL_REVIEW",
        "allow_image_upload": True,
        "interview_status": "IN_PROGRESS",
    })


def _end_payload() -> dict[str, Any]:
    return _normalize_question_payload({
        "message": "Thank you. Please review your summary.",
        "question": None,
        "question_type": "NONE",
        "category": "FINAL_REVIEW",
        "interview_status": "REVIEW_REQUIRED",
    })


async def _followup_payload(*, session: dict, turns: list[dict], area: dict[str, str]) -> dict[str, Any] | None:
    """The only model call in the interview. Returns None when the area needs no more detail."""
    payload = {
        "mode": "follow_up",
        "area": area["label"],
        "screening_question": area["question"],
        "customer_answered_yes": True,
        "area_turns": _compact_turns([t for t in turns if t.get("category") == area["key"]]),
        "known_facts": (session.get("collected_facts") or [])[-30:],
        "instruction": (
            "The customer answered yes to this area. Ask ONE short follow-up question about this area only: "
            "what the condition or medicine is, when it started or was taken, and whether it is still treated. "
            "Do not ask again for anything already in area_turns. If you have these details, return question null. "
            "Do not ask about any other area. "
            'Return ONLY JSON: {"message":"short acknowledgement","question":"... or null","extracted_facts":[]}.'
        ),
    }
    try:
        raw = await asyncio.to_thread(chat_json, system="", user=json.dumps(payload, ensure_ascii=False, default=str))
    except LLMServiceError as e:
        logger.exception("interview follow-up call failed session_id=%s", session.get("id"))
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=INTERVIEW_RETRY_MESSAGE) from e
    normalized = _normalize_question_payload(raw)
    if not normalized["question"]:
        return None
    normalized.update(question_type="FOLLOW_UP", category=area["key"], allow_image_upload=True)
    return normalized


async def _next_step(*, session: dict, turns: list[dict], latest_answer: dict[str, Any] | None) -> dict[str, Any]:
    """
    Decides the next question from coverage state, not from the model's free choice:
    1. Every area gets its screening question, in order, so nothing is skipped.
    2. A "yes" opens follow-ups for that area only (model), up to COVERAGE_FOLLOWUP_LIMIT.
    3. When every area is done: the final-disclosure question, then the end.
    """
    cov = _coverage_of(session)
    # The same answer must not be counted twice (for example when a resume re-reads it).
    if latest_answer and latest_answer.get("question_id") != session.get("coverage_applied_to"):
        _apply_latest_answer(cov, latest_answer)

    answered = [t for t in turns if t.get("answered_at")]
    if any(t.get("question_type") == "FINAL_REVIEW" and t.get("answered_at") for t in turns):
        step = _end_payload()
    elif len(answered) >= INTERVIEW_HARD_CAP:
        step = _final_payload()
    else:
        step = None
        for area in COVERAGE_AREAS:
            state = cov[area["key"]]
            if state["state"] == "pending":
                step = _screening_payload(area)
                break
            if state["state"] == "positive":
                if state["followups"] < COVERAGE_FOLLOWUP_LIMIT:
                    follow = await _followup_payload(session=session, turns=turns, area=area)
                    if follow is not None:
                        step = follow
                        break
                state["state"] = "done"
        if step is None:
            step = _final_payload()

    if not answered and step["question_type"] == "SCREENING":
        step["message"] = INTERVIEW_INTRO
    step["coverage"] = cov
    step["progress"] = _progress(cov)
    step["coverage_applied_to"] = latest_answer.get("question_id") if latest_answer else session.get("coverage_applied_to")
    return step


def _apply_state_updates(session: dict, normalized: dict[str, Any]) -> dict:
    cat_states = dict(session.get("category_states") or {})
    for upd in normalized.get("category_updates", []):
        if isinstance(upd, dict) and upd.get("category") and upd.get("status"):
            cat_states[str(upd["category"]).upper()] = str(upd["status"]).upper()

    facts = list(session.get("collected_facts") or [])
    for fact in normalized.get("extracted_facts", []):
        if isinstance(fact, dict):
            facts.append(fact)
    facts = facts[-200:]

    gaps = list(session.get("disclosure_gaps") or [])
    for gap in normalized.get("disclosure_gaps", []):
        if isinstance(gap, dict):
            gaps.append(gap)
    gaps = gaps[-200:]

    if normalized.get("coverage") is not None:
        labels = {"pending": "NOT_SCREENED", "negative": "SCREENED_NEGATIVE", "positive": "POSITIVE_REPORTED", "done": "DETAILS_COLLECTED"}
        for key, state in normalized["coverage"].items():
            cat_states[key] = labels.get(state["state"], "NOT_SCREENED")

    update: dict[str, Any] = {
        "category_states": cat_states,
        "collected_facts": facts,
        "disclosure_gaps": gaps,
        "current_category": normalized.get("category"),
        "updated_at": _now(),
    }
    if normalized.get("coverage") is not None:
        update["coverage"] = normalized["coverage"]
        update["progress"] = normalized.get("progress")
        update["coverage_applied_to"] = normalized.get("coverage_applied_to")
    if normalized.get("question") is None:
        status_val = "review_required" if normalized.get("interview_status") != "COMPLETED" else "completed"
        update["status"] = status_val
        update["pending_question"] = None
        if status_val == "completed":
            update["completed_at"] = _now()
    else:
        update["status"] = "in_progress"
        update["pending_question"] = {
            "question": normalized["question"],
            "question_type": normalized["question_type"],
            "category": normalized["category"],
            "allow_image_upload": normalized["allow_image_upload"],
            "answer_choices": normalized.get("answer_choices"),
            "branch": normalized.get("branch"),
        }
    session.update(update)
    return update


def _turn_to_question_response(session: dict, turn: dict, message: str | None = None) -> dict[str, Any]:
    return {
        "session_id": str(session["id"]),
        "status": session.get("status"),
        "message": message,
        "turn_id": str(turn["id"]),
        "turn_index": turn.get("turn_index"),
        "question": turn.get("question_text"),
        "question_type": turn.get("question_type"),
        "category": turn.get("category"),
        "allow_image_upload": turn.get("allow_image_upload", False),
        "answer_choices": turn.get("answer_choices"),
        "progress": session.get("progress"),
    }


async def start_or_resume_interview(db, *, user_id) -> dict[str, Any]:
    existing = await db.interview_sessions.find_one(
        {"user_id": _sid(user_id), "purpose": "medical_history", "status": {"$in": ["in_progress", "review_required", "completed"]}},
        sort=[("started_at", -1)],
    )

    if existing and existing.get("status") == "completed":
        # Medical history already confirmed: show it instead of silently starting a new interview
        # (which would repeat all screening questions, e.g. when returning after the proposal step).
        return {
            "session_id": str(existing["id"]),
            "status": "completed",
            "message": "Your medical history interview is complete and confirmed.",
            "question": None,
            "question_type": "NONE",
            "category": existing.get("current_category"),
            "allow_image_upload": False,
            "turn_id": None,
        }

    if existing:
        turns = await _get_turns(db, existing["id"])
        pending_turn = next((t for t in reversed(turns) if t.get("answered_at") is None), None)
        if pending_turn is not None:
            return _turn_to_question_response(existing, pending_turn)
        if existing.get("status") == "review_required":
            return {
                "session_id": str(existing["id"]),
                "status": existing["status"],
                "message": "Interview is ready for summary review.",
                "question": None,
                "question_type": "NONE",
                "category": existing.get("current_category"),
                "allow_image_upload": False,
                "turn_id": None,
            }
        # in-progress but no pending turn (e.g. the model failed after the answer was saved):
        # generate the next question from the last answered turn, so the interview does not restart.
        answered = [t for t in turns if t.get("answered_at")]
        last_answer = _latest_answer_payload(answered[-1]) if answered else None
        normalized = await _next_step(session=existing, turns=turns, latest_answer=last_answer)
        update = _apply_state_updates(existing, normalized)
        if normalized.get("question"):
            next_turn = {
                "id": str(uuid.uuid4()),
                "session_id": str(existing["id"]),
                "turn_index": await _next_turn_index(db, existing["id"]),
                "question_text": normalized["question"],
                "question_type": normalized["question_type"],
                "category": normalized["category"],
                "allow_image_upload": normalized["allow_image_upload"],
                "answer_choices": normalized.get("answer_choices"),
                "answer_text": None,
                "answered_at": None,
                "vision_reason": None,
                "vision_result": None,
                "llm_raw_response": _safe_json(normalized.get("raw")),
                "created_at": _now(),
            }
            await db.interview_turns.insert_one(next_turn)
            await db.interview_sessions.update_one({"id": existing["id"]}, {"$set": update})
            existing.update(update)
            return _turn_to_question_response(existing, next_turn, message=normalized.get("message"))
        await db.interview_sessions.update_one({"id": existing["id"]}, {"$set": update})
        return {
            "session_id": str(existing["id"]),
            "status": existing.get("status"),
            "message": normalized.get("message") or "Interview is ready for summary review.",
            "question": None,
            "question_type": "NONE",
            "category": existing.get("current_category"),
            "allow_image_upload": False,
            "turn_id": None,
        }

    session = {
        "id": str(uuid.uuid4()),
        "user_id": _sid(user_id),
        "purpose": "medical_history",
        "status": "in_progress",
        "current_category": None,
        "category_states": {},
        "collected_facts": [],
        "disclosure_gaps": [],
        "pending_question": None,
        "started_at": _now(),
        "updated_at": _now(),
        "completed_at": None,
    }
    await db.interview_sessions.insert_one(session)

    normalized = await _next_step(session=session, turns=[], latest_answer=None)
    update = _apply_state_updates(session, normalized)

    turn = {
        "id": str(uuid.uuid4()),
        "session_id": session["id"],
        "turn_index": 1,
        "question_text": normalized["question"] or "Is there anything else you would like to disclose?",
        "question_type": normalized["question_type"],
        "category": normalized["category"],
        "allow_image_upload": normalized["allow_image_upload"],
        "answer_choices": normalized.get("answer_choices"),
        "answer_text": None,
        "answered_at": None,
        "vision_reason": None,
        "vision_result": None,
        "llm_raw_response": _safe_json(normalized.get("raw")),
        "created_at": _now(),
    }
    await db.interview_turns.insert_one(turn)
    await db.interview_sessions.update_one({"id": session["id"]}, {"$set": update})
    session.update(update)
    return _turn_to_question_response(session, turn, message=normalized.get("message"))


async def get_session_state(db, *, session_id, user_id) -> dict[str, Any]:
    session = await _get_session(db, session_id, user_id)
    turns = await _get_turns(db, session["id"])
    return {
        "session_id": str(session["id"]),
        "status": session.get("status"),
        "purpose": session.get("purpose"),
        "current_category": session.get("current_category"),
        "turns": [
            {
                "id": str(t["id"]),
                "turn_index": t.get("turn_index"),
                "question": t.get("question_text"),
                "question_type": t.get("question_type"),
                "category": t.get("category"),
                "allow_image_upload": t.get("allow_image_upload", False),
                "answer_text": t.get("answer_text"),
                "answered_at": t.get("answered_at").isoformat() if t.get("answered_at") else None,
                "vision_reason": t.get("vision_reason"),
                "vision_result": t.get("vision_result"),
            }
            for t in turns
        ],
    }


async def submit_answer(db, *, session_id, user_id, turn_id, answer_text: str | None, image: UploadFile | None) -> dict[str, Any]:
    session = await _get_session(db, session_id, user_id)
    if session.get("status") == "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Interview is already completed.")

    turn = await db.interview_turns.find_one({"id": _sid(turn_id), "session_id": str(session["id"])})
    if turn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview turn not found.")
    if turn.get("answered_at") is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This question has already been answered.")

    answer_text = (answer_text or "").strip()
    if not answer_text and image is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please provide an answer or upload an image.")

    # Claim the question before any slow work, so a double submit saves only one answer.
    claim = await db.interview_turns.update_one(
        {"id": str(turn["id"]), "answered_at": None},
        {"$set": {"answer_text": answer_text or None, "answered_at": _now()}},
    )
    if claim.matched_count == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This question has already been answered.")

    vision_payload: dict[str, Any] | None = None
    vision_reason: str | None = None

    if image is not None:
        saved = await save_upload(image, subdir=f"interviews/{session['id']}")
        evidence = {
            "id": str(uuid.uuid4()),
            "session_id": str(session["id"]),
            "turn_id": str(turn["id"]),
            "uploaded_by_user_id": _sid(user_id),
            "original_name": saved["original_name"],
            "content_type": saved["content_type"],
            "size_bytes": saved["size_bytes"],
            "storage_path": saved["storage_path"],
            "sha256": saved["sha256"],
            "created_at": _now(),
        }
        await db.evidence_files.insert_one(evidence)

        try:
            vision_payload = await asyncio.to_thread(
                analyze_medical_image,
                filename=saved["original_name"],
                content_type=saved["content_type"],
                content=saved["bytes"],
                # Interview uploads are medicine photos and reports: short output, smaller image.
                compact=True,
                max_tokens=300,
                max_dim=896,
            )
            vision_reason = vision_payload.get("real_world_reason")
            vf = {
                "id": str(uuid.uuid4()),
                "evidence_file_id": evidence["id"],
                "session_id": str(session["id"]),
                "turn_id": str(turn["id"]),
                "model": vision_payload.get("model") or "unknown",
                "status": "completed",
                "extracted_items": _safe_json(vision_payload.get("extracted_items")),
                "item_explanations": _safe_json(vision_payload.get("item_explanations")),
                "real_world_reason": vision_reason,
                "raw_model_response": _safe_json(vision_payload.get("raw_model_response")),
                "error": None,
                "created_at": _now(),
            }
            await db.vision_findings.insert_one(vf)
        except VisionServiceError as e:
            logger.exception("interview vision failed session_id=%s turn_id=%s", session["id"], turn["id"])
            # Store failed finding but keep the flow moving; user answer text still goes to DECLARE.
            vf = {
                "id": str(uuid.uuid4()),
                "evidence_file_id": evidence["id"],
                "session_id": str(session["id"]),
                "turn_id": str(turn["id"]),
                "model": "unknown",
                "status": "failed",
                "extracted_items": None,
                "item_explanations": None,
                "real_world_reason": "Image was uploaded but automatic vision analysis failed. Manual review/clarification needed.",
                "raw_model_response": None,
                "error": str(e),
                "created_at": _now(),
            }
            await db.vision_findings.insert_one(vf)
            vision_reason = vf["real_world_reason"]
            vision_payload = {"error": str(e), "real_world_reason": vision_reason}

    await db.interview_turns.update_one(
        {"id": str(turn["id"])},
        {"$set": {
            "vision_reason": vision_reason,
            "vision_result": _safe_json(vision_payload) if vision_payload else None,
        }},
    )
    turn["answer_text"] = answer_text or None
    turn["vision_reason"] = vision_reason
    turn["vision_result"] = vision_payload

    turns = await _get_turns(db, session["id"])
    latest_answer = _latest_answer_payload(turn)

    normalized = await _next_step(session=session, turns=turns, latest_answer=latest_answer)
    update = _apply_state_updates(session, normalized)

    next_turn = None
    if normalized.get("question"):
        next_turn = {
            "id": str(uuid.uuid4()),
            "session_id": str(session["id"]),
            "turn_index": await _next_turn_index(db, session["id"]),
            "question_text": normalized["question"],
            "question_type": normalized["question_type"],
            "category": normalized["category"],
            "allow_image_upload": normalized["allow_image_upload"],
            "answer_choices": normalized.get("answer_choices"),
            "answer_text": None,
            "answered_at": None,
            "vision_reason": None,
            "vision_result": None,
            "llm_raw_response": _safe_json(normalized.get("raw")),
            "created_at": _now(),
        }
        await db.interview_turns.insert_one(next_turn)

    await db.interview_sessions.update_one({"id": str(session["id"])}, {"$set": update})
    session.update(update)

    if next_turn is None:
        return {
            "session_id": str(session["id"]),
            "status": session.get("status"),
            "message": normalized.get("message") or "Interview complete. Please review your summary.",
            "question": None,
            "question_type": "NONE",
            "category": normalized.get("category"),
            "allow_image_upload": False,
            "turn_id": None,
            "vision_reason": vision_reason,
        }

    resp = _turn_to_question_response(session, next_turn, message=normalized.get("message"))
    resp["vision_reason"] = vision_reason
    return resp


async def generate_summary(db, *, session_id, user_id) -> dict[str, Any]:
    session = await _get_session(db, session_id, user_id)
    turns = await _get_turns(db, session["id"])

    prompt = json.dumps({
        "mode": "generate_summary",
        "session_id": str(session["id"]),
        "facts": (session.get("collected_facts") or [])[-200:],
        "gaps": (session.get("disclosure_gaps") or [])[-200:],
        "turns": _compact_turns(turns),
        "instruction": (
            "Create a final insurance medical disclosure summary. Distinguish customer-reported conditions, medications, "
            "hospitalizations/surgeries, investigations, lifestyle disclosures, document-supported findings, confirmed gaps, "
            "potential gaps, and unresolved information. Do not diagnose or make approval decisions. Return JSON with keys: "
            "customer_reported_conditions, medications, hospitalizations_surgeries, investigations, lifestyle, "
            "document_supported_findings, confirmed_gaps, potential_gaps, unresolved_information, plain_language_summary."
        ),
    }, ensure_ascii=False)

    try:
        summary_json = await asyncio.to_thread(chat_json, system=DECLARE_SYSTEM_PROMPT, user=prompt)
    except LLMServiceError:
        summary_json = {
            "customer_reported_conditions": [f for f in (session.get("collected_facts") or []) if isinstance(f, dict)],
            "medications": [],
            "hospitalizations_surgeries": [],
            "investigations": [],
            "lifestyle": [],
            "document_supported_findings": [t.get("vision_result") for t in turns if t.get("vision_result")],
            "confirmed_gaps": [],
            "potential_gaps": [g for g in (session.get("disclosure_gaps") or []) if isinstance(g, dict)],
            "unresolved_information": [],
            "plain_language_summary": "Summary generated from recorded interview answers and uploaded evidence. Please review carefully before confirming.",
        }

    plain = summary_json.get("plain_language_summary")
    if not isinstance(plain, str):
        plain = json.dumps(summary_json, ensure_ascii=False, indent=2)

    existing = await db.interview_summaries.find_one({"session_id": str(session["id"])})
    doc = {
        "session_id": str(session["id"]),
        "summary_json": _safe_json(summary_json),
        "summary_text": plain,
        "updated_at": _now(),
    }
    if existing is None:
        doc["id"] = str(uuid.uuid4())
        doc["confirmed_by_user"] = False
        doc["created_at"] = _now()
        await db.interview_summaries.insert_one(doc)
        confirmed = False
    else:
        await db.interview_summaries.update_one({"session_id": str(session["id"])}, {"$set": doc})
        confirmed = bool(existing.get("confirmed_by_user", False))

    await db.interview_sessions.update_one({"id": str(session["id"])}, {"$set": {"status": "review_required", "updated_at": _now()}})

    return {
        "session_id": str(session["id"]),
        "status": "review_required",
        "summary": summary_json,
        "summary_text": plain,
        "confirmed_by_user": confirmed,
    }


async def get_summary(db, *, session_id, user_id) -> dict[str, Any]:
    session = await _get_session(db, session_id, user_id)
    row = await db.interview_summaries.find_one({"session_id": str(session["id"])})
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Summary not found")
    return {
        "session_id": str(session["id"]),
        "status": session.get("status"),
        "summary": row.get("summary_json"),
        "summary_text": row.get("summary_text"),
        "confirmed_by_user": bool(row.get("confirmed_by_user", False)),
    }


async def confirm_summary(db, *, session_id, user_id) -> dict[str, Any]:
    session = await _get_session(db, session_id, user_id)
    row = await db.interview_summaries.find_one({"session_id": str(session["id"])})
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Summary not found")
    await db.interview_summaries.update_one({"session_id": str(session["id"])}, {"$set": {"confirmed_by_user": True}})
    await db.interview_sessions.update_one(
        {"id": str(session["id"])},
        {"$set": {"status": "completed", "completed_at": _now(), "updated_at": _now()}},
    )
    return {"session_id": str(session["id"]), "status": "completed", "confirmed_by_user": True}


async def get_confirmed_medical_history(db, *, user_id: str) -> dict[str, Any]:
    """Collect saved/confirmed user medical history for proposal matching."""
    profile = await db.user_profiles.find_one({"user_id": _sid(user_id)})
    # Only a confirmed session (status "completed", set by confirm_summary) is trusted for proposal matching.
    session = await db.interview_sessions.find_one(
        {"user_id": _sid(user_id), "purpose": "medical_history", "status": "completed"},
        sort=[("started_at", -1)],
    )
    summary = None
    turns = []
    if session:
        summary = await db.interview_summaries.find_one({"session_id": session["id"]})
        turns = await _get_turns(db, session["id"])
    return {
        "profile": profile,
        "session": session,
        "summary": summary,
        "facts": (session or {}).get("collected_facts") or [],
        "turns": [
            {"question": t.get("question_text"), "answer": t.get("answer_text"), "category": t.get("category"), "vision_reason": t.get("vision_reason")}
            for t in turns if t.get("answered_at")
        ],
    }
