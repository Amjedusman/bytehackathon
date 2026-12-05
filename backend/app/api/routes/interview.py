import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from app.core.deps import CurrentUser, DbSession
from app.services import declare_interview_service

router = APIRouter(prefix="/interview", tags=["interview"])


def _parse_uuid(value: str, name: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid {name}")


@router.post("/start")
async def start_interview(current_user: CurrentUser, db: DbSession):
    return await declare_interview_service.start_or_resume_interview(db, user_id=current_user.id)


@router.get("/{session_id}")
async def get_interview(session_id: str, current_user: CurrentUser, db: DbSession):
    sid = _parse_uuid(session_id, "session_id")
    return await declare_interview_service.get_session_state(db, session_id=sid, user_id=current_user.id)


@router.post("/{session_id}/answer")
async def answer_interview(
    session_id: str,
    current_user: CurrentUser,
    db: DbSession,
    turn_id: str = Form(...),
    answer_text: str | None = Form(None),
    image: UploadFile | None = File(None),
):
    sid = _parse_uuid(session_id, "session_id")
    tid = _parse_uuid(turn_id, "turn_id")
    return await declare_interview_service.submit_answer(
        db,
        session_id=sid,
        user_id=current_user.id,
        turn_id=tid,
        answer_text=answer_text,
        image=image,
    )


@router.post("/{session_id}/summary")
async def create_summary(session_id: str, current_user: CurrentUser, db: DbSession):
    sid = _parse_uuid(session_id, "session_id")
    return await declare_interview_service.generate_summary(db, session_id=sid, user_id=current_user.id)


@router.get("/{session_id}/summary")
async def read_summary(session_id: str, current_user: CurrentUser, db: DbSession):
    sid = _parse_uuid(session_id, "session_id")
    return await declare_interview_service.get_summary(db, session_id=sid, user_id=current_user.id)


@router.post("/{session_id}/confirm-summary")
async def confirm_summary(session_id: str, current_user: CurrentUser, db: DbSession):
    sid = _parse_uuid(session_id, "session_id")
    return await declare_interview_service.confirm_summary(db, session_id=sid, user_id=current_user.id)
