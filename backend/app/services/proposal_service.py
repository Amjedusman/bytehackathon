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
            except HTTPException as e:
                if e.status_code == status.HTTP_409_CONFLICT:
                    # Not confirmed yet: status is already needs_confirmed_history. Not a failure.
                    logger.info("proposal match waiting for confirmed interview id=%s", doc["id"])
                else:
                    logger.exception("proposal auto-match failed id=%s", doc["id"])
                    await db.proposal_forms.update_one({"id": doc["id"]}, {"$set": {"status": "extracted_match_failed", "updated_at": _now()}})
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


async def get_current_proposal(db, *, user_id: str) -> dict | None:
    doc = await db.proposal_forms.find_one({"user_id": str(user_id)}, sort=[("created_at", -1)])
    if doc is not None:
        doc.pop("_id", None)
    return doc


async def get_proposal(db, *, proposal_id: str, user_id: str) -> dict:
    doc = await db.proposal_forms.find_one({"id": proposal_id, "user_id": str(user_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Proposal not found")
    doc.pop("_id", None)
    return doc


PROPOSAL_TEXT_MIN_CHARS_PER_PAGE = 200
# Bump when the extraction prompt or output shape changes, so old cached results are not reused.
FORM_EXTRACTION_VERSION = "2"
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


async def _cached_questions(db, proposal: dict) -> list[dict] | None:
    """Same file bytes -> same questions. Forms are not personal, so the cache is shared across users."""
    sha = proposal.get("sha256")
    if not sha:
        return None
    hit = await db.form_extractions.find_one({"sha256": sha, "version": FORM_EXTRACTION_VERSION})
    if not hit or not hit.get("questions"):
        return None
    return [dict(q) for q in hit["questions"]]


async def _store_cached_questions(db, proposal: dict, questions: list[dict]) -> None:
    sha = proposal.get("sha256")
    if not sha:
        return
    await db.form_extractions.update_one(
        {"sha256": sha, "version": FORM_EXTRACTION_VERSION},
        {"$set": {"questions": [dict(q) for q in questions], "created_at": _now()}},
        upsert=True,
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
    cached = await _cached_questions(db, proposal)
    if cached is not None:
        logger.info("proposal extract served from cache id=%s questions=%s", proposal_id, len(cached))
        await db.proposal_forms.update_one(
            {"id": proposal_id, "user_id": str(user_id)},
            {"$set": {"questions": cached, "vision_extraction": {"method": "cache"}, "status": "extracted", "extract_error": None, "updated_at": _now()}},
        )
        return await get_proposal(db, proposal_id=proposal_id, user_id=user_id)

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
        "task": "list_health_and_lifestyle_questions",
        "instruction": (
            "From this insurance proposal form, list ONLY the questions about the applicant's health or lifestyle that the applicant must answer. "
            "Health: illnesses, conditions, symptoms, treatment, medication, hospital stays, tests, surgery, disability, pregnancy, family medical history. "
            "Lifestyle: smoking, tobacco, alcohol, drugs, hazardous hobbies or hazardous work. "
            "Leave out every other field (name, address, contact, date of birth, nominee, policy, occupation, bank, signature, declaration). Do not return them, not even with a category. "
            "Copy each question's text exactly as written on the form, without row numbers or labels. Do not merge, invent, describe or explain questions. "
            "Do not list sub-fields such as 'Quantity per day:'. "
            "If the input has no health or lifestyle questions (for example a photo of a medicine box), return an empty list. "
            "Do not create questions from medicine names, dosages or other document content. "
            "Return ONLY JSON: {\"questions\":[{\"question\":\"...\",\"type\":\"yes_no|text|number|date|choice\",\"options\":[],\"category\":\"HEALTH|LIFESTYLE\",\"notes\":null}]}"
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
    if active:
        await _store_cached_questions(db, proposal, active)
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


CONFIRM_HISTORY_MESSAGE = "Finish and confirm your medical interview first."
MATCH_STATUSES = {"answered", "needs_confirmation", "missing"}
_EMPTY_TEXT = {"", "null", "none", "n/a", "na", "-"}


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in _EMPTY_TEXT else text


def _normalise_match(m: dict) -> dict:
    """
    Code guard on the model's match. An 'answered' result is only trusted when it has both
    an answer and evidence (the interview question and answer it came from). Otherwise it is
    downgraded to 'missing'. Legacy 'uncertain' becomes 'needs_confirmation'.
    """
    raw = str(m.get("status") or "missing").strip().lower()
    if raw == "uncertain":
        raw = "needs_confirmation"
    if raw not in MATCH_STATUSES:
        raw = "missing"
    suggested = _clean_text(m.get("suggested_answer") if m.get("suggested_answer") is not None else m.get("answer"))
    evidence = _clean_text(m.get("evidence"))
    reason = _clean_text(m.get("reason"))
    if raw == "answered" and (suggested is None or evidence is None):
        raw = "missing"
        reason = "No supporting interview evidence, so this was not treated as answered."
    if raw == "missing":
        return {"status": "missing", "answer": None, "suggested_answer": None, "evidence": None,
                "source": None, "confidence": None, "reason": reason}
    if raw == "needs_confirmation":
        # Keep the suggestion visible, but the customer must confirm it (gap-fill asks about it).
        return {"status": "needs_confirmation", "answer": None, "suggested_answer": suggested, "evidence": evidence,
                "source": "medical_history", "confidence": m.get("confidence"), "reason": reason}
    return {"status": "answered", "answer": suggested, "suggested_answer": None, "evidence": evidence,
            "source": "medical_history", "confidence": m.get("confidence"), "reason": reason}


async def match_questions(db, *, proposal_id: str, user_id: str) -> dict:
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    all_questions = proposal.get("questions") or []
    # Skipped (non-health) fields are stored for audit only; they are never matched or asked.
    questions = [q for q in all_questions if q.get("status") != "skipped"]
    if not questions:
        raise HTTPException(status_code=400, detail="No extracted questions found. Extract questions first.")
    logger.info("proposal match start id=%s questions=%s", proposal_id, len(questions))

    history = await get_confirmed_medical_history(db, user_id=str(user_id))
    if history.get("session") is None:
        # Only a confirmed interview is used. Stop before any model call.
        await db.proposal_forms.update_one(
            {"id": proposal_id, "user_id": str(user_id)},
            {"$set": {"status": "needs_confirmed_history", "updated_at": _now()}},
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CONFIRM_HISTORY_MESSAGE)

    history_payload = {
        "profile": history.get("profile"),
        "facts": (history.get("facts") or [])[-100:],
        "summary": (history.get("summary") or {}).get("summary_json") if history.get("summary") else None,
        "answered_turns": (history.get("turns") or [])[-100:],
    }

    prompt = json.dumps({
        "task": "match_proposal_questions_to_medical_history",
        "instruction": (
            "For each proposal question, decide from the customer's CONFIRMED medical history only. "
            "Return ONLY JSON: {\"matches\":[{\"id\":\"q1\",\"status\":\"answered|needs_confirmation|missing\","
            "\"suggested_answer\":\"Yes|No|short text|null\",\"evidence\":\"the interview question and the customer's answer that support it, or null\","
            "\"confidence\":0.0,\"reason\":\"short why\"}]}. "
            "Rules: "
            "(1) answered: the history covers the same condition or topic AND the same time period as the form question, and you can quote the evidence. "
            "(2) A 'No' from the interview answers a form question only if the interview question covered the same conditions and time period. "
            "Otherwise return needs_confirmation. "
            "(3) needs_confirmation: related information exists but the scope, period or wording differs, or it conflicts. Give your suggested_answer. "
            "(4) missing: the history does not cover this question at all. "
            "Never turn missing information into 'No'. Do not invent medical facts. Do not change the question text."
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
        if q.get("status") == "skipped" or q.get("gap_filled"):
            # Skipped fields stay as they are. The customer's own gap-fill answers are never overwritten by a re-match.
            merged.append(q)
            continue
        m = by_id.get(q["id"]) or {}
        merged.append({**q, **_normalise_match(m)})

    await db.proposal_forms.update_one(
        {"id": proposal_id, "user_id": str(user_id)},
        {"$set": {"questions": merged, "status": "matched", "updated_at": _now()}},
    )
    active = [q for q in merged if q.get("status") != "skipped"]
    logger.info(
        "proposal match done id=%s answered=%s needs_confirmation=%s missing=%s",
        proposal_id,
        sum(1 for q in active if q.get("status") == "answered"),
        sum(1 for q in active if q.get("status") == "needs_confirmation"),
        sum(1 for q in active if q.get("status") == "missing"),
    )
    return await get_proposal(db, proposal_id=proposal_id, user_id=user_id)


GAP_STATUSES = {"missing", "needs_confirmation", "uncertain"}


def _known_context(history: dict[str, Any]) -> dict[str, Any]:
    """What the customer already told us, trimmed, so the follow-up question builds on it."""
    summary = history.get("summary") or {}
    summary_json = summary.get("summary_json") if isinstance(summary, dict) else None
    turns = [
        {"question": str(t.get("question") or "")[:200], "answer": str(t.get("answer") or "")[:200]}
        for t in (history.get("turns") or [])[-30:]
    ]
    return {
        "confirmed_summary": json.dumps(summary_json, ensure_ascii=False, default=str)[:3000] if summary_json else None,
        "recent_interview_answers": turns,
    }


async def next_gap_question(db, *, proposal_id: str, user_id: str) -> dict:
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    questions = proposal.get("questions") or []
    missing = [q for q in questions if q.get("status") in GAP_STATUSES and not q.get("gap_filled") and q.get("status") != "skipped"]
    if not missing:
        return {"proposal_id": proposal_id, "done": True, "question": None, "remaining": 0}
    q = missing[0]
    history = await get_confirmed_medical_history(db, user_id=str(user_id))
    # Ask AI to phrase a clear follow-up question, using what the customer already confirmed.
    prompt = json.dumps({
        "task": "ask_gap_fill_question",
        "instruction": (
            "Create ONE clear follow-up question to get the missing information for this insurance proposal question. "
            "Use the known_context: phrase the question around what the customer has already told us, and do not ask again for anything it already answers. "
            "If proposal_question has a suggested_answer, ask the customer to confirm or correct it. "
            "Ask only about this proposal_question. Return ONLY JSON: {\"message\":\"short context\",\"question\":\"...\"}."
        ),
        "proposal_question": q,
        "known_context": _known_context(history),
    }, ensure_ascii=False, default=str)
    try:
        parsed = await asyncio.to_thread(chat_json, system="You ask clear insurance disclosure follow-up questions. Return only JSON.", user=prompt, agent=settings.proposal_agent_name)
        parsed = _extract_json(parsed)
        question_text = str(parsed.get("question") or q["question"]).strip()
        message = parsed.get("message")
    except Exception:
        # Model unavailable: show the form's own question rather than freezing the page.
        logger.exception("gap-fill phrasing failed id=%s", proposal_id)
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


def _require_text(answer_text: str) -> str:
    text = (answer_text or "").strip()
    if not text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Answer cannot be empty.")
    return text


def _find_question(questions: list[dict], question_id: str) -> dict:
    for q in questions:
        if q.get("id") == question_id:
            return q
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal question not found")


async def answer_gap_question(db, *, proposal_id: str, user_id: str, proposal_question_id: str, answer_text: str) -> dict:
    text = _require_text(answer_text)
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    questions = proposal.get("questions") or []
    q = _find_question(questions, proposal_question_id)
    q.update({
        "answer": text,
        "status": "answered",
        "source": "gap_fill",
        "gap_filled": True,
        "gap_filled_at": _now().isoformat(),
    })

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
                "value": text,
                "source": "CUSTOMER",
                "verification_status": "CUSTOMER_REPORTED",
            }}},
        )

    await db.proposal_forms.update_one(
        {"id": proposal_id, "user_id": str(user_id)},
        {"$set": {"questions": questions, "updated_at": _now()}},
    )
    return await next_gap_question(db, proposal_id=proposal_id, user_id=user_id)


async def edit_answer(db, *, proposal_id: str, user_id: str, proposal_question_id: str, answer_text: str) -> dict:
    """Review-screen edit. No model call, so saving is instant. Keeps the original source."""
    text = _require_text(answer_text)
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    questions = proposal.get("questions") or []
    q = _find_question(questions, proposal_question_id)
    if q.get("status") == "skipped":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This field is not part of the health review.")
    q["answer"] = text
    q["edited_at"] = _now().isoformat()
    if q.get("status") != "answered":
        q["status"] = "answered"
        q["source"] = "customer_edit"
    update = {"questions": questions, "updated_at": _now()}
    if proposal.get("status") == "ready":
        # Changed after confirmation: the customer has to confirm again.
        update["status"] = "matched"
    await db.proposal_forms.update_one({"id": proposal_id, "user_id": str(user_id)}, {"$set": update})
    return await get_proposal(db, proposal_id=proposal_id, user_id=user_id)


async def confirm_proposal(db, *, proposal_id: str, user_id: str) -> dict:
    """Customer confirms the reviewed answers. Every active question must have a non-empty answer."""
    proposal = await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
    active = [q for q in (proposal.get("questions") or []) if q.get("status") != "skipped"]
    if not active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="There are no questions to confirm.")
    open_items = [q for q in active if q.get("status") != "answered" or not str(q.get("answer") or "").strip()]
    if open_items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{len(open_items)} answer(s) are still missing.")
    await db.proposal_forms.update_one(
        {"id": proposal_id, "user_id": str(user_id)},
        {"$set": {"status": "ready", "confirmed_at": _now(), "updated_at": _now()}},
    )
    logger.info("proposal confirmed id=%s answers=%s", proposal_id, len(active))
    return await get_proposal(db, proposal_id=proposal_id, user_id=user_id)
