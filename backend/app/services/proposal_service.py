import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings
from app.services.declare_interview_service import get_confirmed_medical_history
from app.services.llm_service import LLMServiceError, chat_json
from app.services.storage_service import save_upload
from app.services.vision_service import VisionServiceError, analyze_medical_image, extract_pdf_text

logger = logging.getLogger("app.proposal")

PROPOSAL_VISION_MAX_TOKENS = 2500


def _now():
    return datetime.now(timezone.utc)


def _safe_json(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except Exception:
        return str(value)


def _extract_json(text_or_obj: Any) -> dict:
    if isinstance(text_or_obj, dict):
        return text_or_obj
    text = str(text_or_obj or "").strip()
    try:
        v = json.loads(text)
        if isinstance(v, dict):
            return v
    except Exception:
        pass
    s = text.find("{")
    e = text.rfind("}")
    if s != -1 and e != -1 and e > s:
        try:
            v = json.loads(text[s:e+1])
            if isinstance(v, dict):
                return v
        except Exception:
            pass
    raise LLMServiceError("Model did not return valid JSON.")


async def create_proposal(db, *, user_id: str, file: UploadFile) -> dict:
    saved = await save_upload(file, subdir=f"proposals/{user_id}")
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": str(user_id),
        "original_name": saved["original_name"],
        "content_type": saved["content_type"],
        "size_bytes": saved["size_bytes"],
        "storage_path": saved["storage_path"],
        "sha256": saved["sha256"],
        "status": "uploaded",
        "questions": [],
        "created_at": _now(),
        "updated_at": _now(),
    }
    await db.proposal_forms.insert_one(doc)
    logger.info("proposal uploaded id=%s user_id=%s filename=%s content_type=%s", doc["id"], user_id, doc["original_name"], doc["content_type"])

    # Automatic extraction + matching (user requested auto flow on upload)
    try:
        await extract_questions(db, proposal_id=doc["id"], user_id=user_id)
        doc = await get_proposal(db, proposal_id=doc["id"], user_id=user_id)
        if doc.get("status") == "extracted":
            try:
                await match_questions(db, proposal_id=doc["id"], user_id=user_id)
                doc = await get_proposal(db, proposal_id=doc["id"], user_id=user_id)
            except Exception:
                logger.exception("proposal auto-match failed id=%s", doc["id"])
                await db.proposal_forms.update_one({"id": doc["id"]}, {"$set": {"status": "extracted_match_failed", "updated_at": _now()}})
                doc = await get_proposal(db, proposal_id=doc["id"], user_id=user_id)
    except Exception as e:
        # extract_questions already stored extract_failed on its known failure paths; this catches the rest.
        logger.exception("proposal auto-extract failed id=%s", doc["id"])
        message = e.detail if isinstance(e, HTTPException) and isinstance(e.detail, str) else "Couldn't read the form. Please try again."
        await _mark_extract_failed(db, proposal_id=doc["id"], user_id=user_id, message=message)
        doc = await get_proposal(db, proposal_id=doc["id"], user_id=user_id)

    doc.pop("_id", None)
    return doc


async def get_proposal(db, *, proposal_id: str, user_id: str) -> dict:
    doc = await db.proposal_forms.find_one({"id": proposal_id, "user_id": str(user_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Proposal not found")
    doc.pop("_id", None)
    return doc


PROPOSAL_TEXT_MIN_CHARS_PER_PAGE = 200
PROPOSAL_KEEP_CATEGORIES = {"HEALTH", "LIFESTYLE"}
_LABEL_PREFIX = re.compile(r"^\s*\d+\s*[a-zA-Z]?\s*[.)]?\s*")


def _is_label_only(text: str) -> bool:
    """True for row labels such as '2a' or '3b' that carry no question text on their own."""
    rest = _LABEL_PREFIX.sub("", text, count=1)
    return not re.search(r"[A-Za-z]{3,}", rest)
PROPOSAL_VISION_INSTRUCTION = (
    "This is an insurance proposal form. Copy every question exactly as written. "
    "Do not describe or explain the questions. Do not invent questions that are not printed on the page."
)


async def _mark_extract_failed(db, *, proposal_id: str, user_id: str, message: str) -> None:
    await db.proposal_forms.update_one(
        {"id": proposal_id, "user_id": str(user_id)},
        {"$set": {"questions": [], "status": "extract_failed", "extract_error": message, "updated_at": _now()}},
    )


async def extract_questions(db, *, proposal_id: str, user_id: str) -> dict:
    """
    1. Digital PDF with a text layer -> read the text directly (no vision).
       Otherwise (scan or image) -> vision, with a verbatim-copy instruction.
    2. One proposal-agent call lists every question and classifies it HEALTH / LIFESTYLE / OTHER.
    3. Only HEALTH and LIFESTYLE are active. OTHER is stored as status "skipped" and hidden.
    No keyword guessing: if nothing usable is read, status is "extract_failed".
    """
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    content = open(proposal["storage_path"], "rb").read()
    logger.info("proposal extract start id=%s filename=%s bytes=%s", proposal_id, proposal.get("original_name"), len(content))

    is_pdf = (proposal.get("content_type") or "").lower() == "application/pdf" or Path(proposal.get("original_name") or "").suffix.lower() == ".pdf"
    pages = extract_pdf_text(content) if is_pdf else None
    vision_meta: Any = None
    if pages and all(len(p.strip()) >= PROPOSAL_TEXT_MIN_CHARS_PER_PAGE for p in pages):
        logger.info("proposal extract using text layer id=%s pages=%s", proposal_id, len(pages))
        form_input = {"source": "pdf_text_layer", "pages": [{"page": i, "text": p} for i, p in enumerate(pages, start=1)]}
        vision_meta = {"method": "pdf_text_layer", "pages": len(pages)}
    else:
        logger.info("proposal extract using vision id=%s is_pdf=%s text_pages=%s", proposal_id, is_pdf, len(pages) if pages else 0)
        try:
            vision = await asyncio.to_thread(
                analyze_medical_image,
                filename=proposal["original_name"],
                content_type=proposal["content_type"],
                content=content,
                # Form pages have many questions; 700 tokens truncated the JSON and lost whole pages.
                max_tokens=PROPOSAL_VISION_MAX_TOKENS,
                extra_instruction=PROPOSAL_VISION_INSTRUCTION,
            )
        except VisionServiceError as e:
            logger.exception("proposal vision extraction failed id=%s", proposal_id)
            message = "Couldn't read the form. The local vision model failed; check the vision service and try again."
            await _mark_extract_failed(db, proposal_id=proposal_id, user_id=user_id, message=message)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=message) from e
        form_input = {"source": "vision", "vision_result": vision}
        vision_meta = _safe_json(vision)

    filter_prompt = json.dumps({
        "task": "list_and_classify_proposal_form_questions",
        "instruction": (
            "List every question on this insurance proposal form that the applicant must answer. "
            "Give each one a category: "
            "HEALTH (illnesses, conditions, symptoms, treatment, medication, hospital stays, tests, surgery, disability, pregnancy, family medical history); "
            "LIFESTYLE (smoking, tobacco, alcohol, drugs, hazardous hobbies or hazardous work); "
            "OTHER (name, address, contact, date of birth, nominee, policy or claim details, occupation, bank, signature, declaration, anything else). "
            "Copy each question's text exactly as written on the form. Do not merge, invent, describe or explain questions. "
            "Do not list a bare row number or label on its own (for example '2a'); use the question text printed on that row. "
            "Do not list sub-fields such as 'Quantity per day:', 'Consuming for past:' or 'Amount consumed per week:' as separate questions. "
            "If the input is not a form with questions (for example a photo of a medicine box), return an empty list. "
            "Do not create questions from medicine names, dosages or other document content. "
            "Return ONLY JSON: {\"questions\":[{\"question\":\"...\",\"type\":\"yes_no|text|number|date|choice\",\"options\":[],\"category\":\"HEALTH|LIFESTYLE|OTHER\",\"notes\":null}]}"
        ),
        "form": form_input,
    }, ensure_ascii=False)
    try:
        parsed = await asyncio.to_thread(
            chat_json,
            system="You list and classify insurance proposal form questions. Return only JSON.",
            user=filter_prompt,
            agent=settings.proposal_agent_name,
        )
        parsed = _extract_json(parsed)
    except Exception as e:
        logger.exception("proposal question extraction via LLM failed id=%s", proposal_id)
        message = "Couldn't read the form: the AI service did not respond. Please try again."
        await _mark_extract_failed(db, proposal_id=proposal_id, user_id=user_id, message=message)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=message) from e

    raw_questions = parsed.get("questions") if isinstance(parsed.get("questions"), list) else []
    cleaned: list[dict] = []
    counts = {"HEALTH": 0, "LIFESTYLE": 0, "OTHER": 0}
    active_order = 0
    for q in raw_questions:
        if not isinstance(q, dict):
            continue
        text = str(q.get("question") or "").strip()
        if not text:
            continue
        if _is_label_only(text):
            logger.info("proposal extract dropped label-only item id=%s text=%r", proposal_id, text)
            continue
        category = str(q.get("category") or "OTHER").strip().upper()
        if category not in counts:
            logger.warning("proposal question unknown category=%r treated as OTHER id=%s", category, proposal_id)
            category = "OTHER"
        counts[category] += 1
        keep = category in PROPOSAL_KEEP_CATEGORIES
        if keep:
            active_order += 1
        cleaned.append({
            "id": f"q{len(cleaned) + 1}",  # unique across active and skipped; matching keys on this
            "order": active_order if keep else None,
            "question": text,
            "type": str(q.get("type") or "text"),
            "options": q.get("options") or [],
            "notes": q.get("notes"),
            "category": category,
            "answer": None,
            "status": "missing" if keep else "skipped",  # missing|answered|uncertain|skipped
            "source": None,
            "confidence": None,
        })

    active = [q for q in cleaned if q["status"] != "skipped"]
    logger.info("proposal extract classified id=%s health=%s lifestyle=%s other=%s", proposal_id, counts["HEALTH"], counts["LIFESTYLE"], counts["OTHER"])
    if active:
        new_status, extract_error = "extracted", None
    else:
        new_status = "extract_failed"
        extract_error = "No health or lifestyle questions were found on this form."

    await db.proposal_forms.update_one(
        {"id": proposal_id, "user_id": str(user_id)},
        {"$set": {
            "questions": cleaned,
            "vision_extraction": vision_meta,
            "status": new_status,
            "extract_error": extract_error,
            "updated_at": _now(),
        }},
    )
    logger.info("proposal extract done id=%s status=%s active=%s skipped=%s", proposal_id, new_status, len(active), len(cleaned) - len(active))
    return await get_proposal(db, proposal_id=proposal_id, user_id=user_id)


async def match_questions(db, *, proposal_id: str, user_id: str) -> dict:
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    all_questions = proposal.get("questions") or []
    # Skipped (non-health) fields are stored for audit only; they are never matched or asked.
    questions = [q for q in all_questions if q.get("status") != "skipped"]
    if not questions:
        raise HTTPException(status_code=400, detail="No extracted questions found. Extract questions first.")
    logger.info("proposal match start id=%s questions=%s", proposal_id, len(questions))

    history = await get_confirmed_medical_history(db, user_id=str(user_id))
    # compact history
    history_payload = {
        "profile": history.get("profile"),
        "facts": (history.get("facts") or [])[-100:],
        "summary": (history.get("summary") or {}).get("summary_json") if history.get("summary") else None,
        "answered_turns": (history.get("turns") or [])[-100:],
    }

    prompt = json.dumps({
        "task": "match_proposal_questions_to_medical_history",
        "instruction": (
            "For each proposal question, map the best answer from the user's saved medical history. "
            "Return ONLY JSON: {\"matches\":[{\"id\":\"q1\",\"answer\":\"...\",\"status\":\"answered|missing|uncertain\",\"source\":\"medical_history|profile|interview|none\",\"confidence\":0.0,\"reason\":\"...\"}]}. "
            "Use missing when no answer exists in history. Use uncertain when conflicting/unclear. Do not invent medical facts."
        ),
        "questions": [{"id": q["id"], "question": q["question"], "type": q.get("type"), "options": q.get("options")} for q in questions],
        "medical_history": history_payload,
    }, ensure_ascii=False, default=str)  # Mongo docs contain ObjectId values

    try:
        parsed = await asyncio.to_thread(
            chat_json,
            system="You map insurance proposal questions to known medical history. Return only JSON.",
            user=prompt,
            agent=settings.proposal_agent_name,
        )
        parsed = _extract_json(parsed)
    except Exception as e:
        logger.exception("proposal match LLM call failed id=%s", proposal_id)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Could not match proposal questions with your medical history. Please retry.") from e
    matches = parsed.get("matches") if isinstance(parsed.get("matches"), list) else None
    if not matches:
        # Do NOT silently mark every question as "missing" -- that re-asks questions the interview already answered.
        logger.error("proposal match returned no matches id=%s keys=%s", proposal_id, list(parsed.keys()))
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Matching returned an unexpected response. Please retry.")

    by_id = {m.get("id"): m for m in matches if isinstance(m, dict)}
    merged = []
    for q in all_questions:
        if q.get("status") == "skipped":
            merged.append(q)
            continue
        m = by_id.get(q["id"], {})
        status_val = str(m.get("status") or "missing")
        if status_val not in {"answered", "missing", "uncertain"}:
            status_val = "missing"
        answer = m.get("answer")
        if status_val == "answered" and (answer is None or str(answer).strip() == ""):
            status_val = "missing"
        merged.append({
            **q,
            "answer": answer,
            "status": status_val,
            "source": m.get("source") or ("medical_history" if status_val == "answered" else None),
            "confidence": m.get("confidence"),
            "reason": m.get("reason"),
        })

    await db.proposal_forms.update_one(
        {"id": proposal_id, "user_id": str(user_id)},
        {"$set": {"questions": merged, "status": "matched", "updated_at": _now()}},
    )
    active_merged = [q for q in merged if q.get("status") != "skipped"]
    logger.info("proposal match done id=%s answered=%s missing=%s", proposal_id, sum(1 for q in active_merged if q.get('status')=='answered'), sum(1 for q in active_merged if q.get('status')!='answered'))
    return await get_proposal(db, proposal_id=proposal_id, user_id=user_id)


async def next_gap_question(db, *, proposal_id: str, user_id: str) -> dict:
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    questions = proposal.get("questions") or []
    missing = [q for q in questions if q.get("status") in {"missing", "uncertain"} and not q.get("gap_filled")]
    if not missing:
        return {"proposal_id": proposal_id, "done": True, "question": None, "remaining": 0}
    q = missing[0]
    # Ask AI to phrase a clear follow-up question for this proposal question
    prompt = json.dumps({
        "task": "ask_gap_fill_question",
        "instruction": "Create ONE clear follow-up question to get the missing/uncertain information for this insurance proposal question. Return ONLY JSON: {\"message\":\"short context\",\"question\":\"...\"}.",
        "proposal_question": q,
    }, ensure_ascii=False)
    try:
        parsed = await asyncio.to_thread(chat_json, system="You ask clear insurance disclosure follow-up questions. Return only JSON.", user=prompt, agent=settings.proposal_agent_name)
        parsed = _extract_json(parsed)
        question_text = str(parsed.get("question") or q["question"]).strip()
        message = parsed.get("message")
    except Exception:
        question_text = q["question"]
        message = "I need this information to complete your proposal form."
    return {
        "proposal_id": proposal_id,
        "done": False,
        "remaining": len(missing),
        "question": {
            "proposal_question_id": q["id"],
            "question": question_text,
            "original_question": q["question"],
            "message": message,
        },
    }


async def answer_gap_question(db, *, proposal_id: str, user_id: str, proposal_question_id: str, answer_text: str) -> dict:
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    questions = proposal.get("questions") or []
    found = False
    for q in questions:
        if q.get("id") == proposal_question_id:
            q["answer"] = answer_text.strip()
            q["status"] = "answered"
            q["source"] = "gap_fill_interview"
            q["gap_filled"] = True
            q["gap_filled_at"] = _now().isoformat()
            found = True
            break
    if not found:
        raise HTTPException(status_code=404, detail="Proposal question not found")

    # also store in interview facts/medical history for reuse
    latest_session = await db.interview_sessions.find_one(
        {"user_id": str(user_id), "purpose": "medical_history", "status": {"$in": ["review_required", "completed"]}},
        sort=[("started_at", -1)],
    )
    if latest_session is not None:
        await db.interview_sessions.update_one(
            {"id": latest_session["id"]},
            {"$push": {"collected_facts": {
                "category": "PROPOSAL_GAP_FILL",
                "field": proposal_question_id,
                "value": answer_text.strip(),
                "source": "CUSTOMER",
                "verification_status": "CUSTOMER_REPORTED",
            }}},
        )

    await db.proposal_forms.update_one(
        {"id": proposal_id, "user_id": str(user_id)},
        {"$set": {"questions": questions, "updated_at": _now()}},
    )
    return await next_gap_question(db, proposal_id=proposal_id, user_id=user_id)
