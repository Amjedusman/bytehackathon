import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from app.core.deps import CurrentUser, DbSession
from app.services import proposal_service

router = APIRouter(prefix="/proposals", tags=["proposals"])


def _id(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid id")


@router.post("/upload")
async def upload_proposal(current_user: CurrentUser, db: DbSession, file: UploadFile = File(...)):
    return await proposal_service.create_proposal(db, user_id=str(current_user.id), file=file)


@router.get("/current")
async def get_current_proposal(current_user: CurrentUser, db: DbSession):
    return await proposal_service.get_current_proposal(db, user_id=str(current_user.id))


@router.get("/{proposal_id}")
async def get_proposal(proposal_id: str, current_user: CurrentUser, db: DbSession):
    return await proposal_service.get_proposal(db, proposal_id=_id(proposal_id), user_id=str(current_user.id))


@router.post("/{proposal_id}/extract")
async def extract_questions(proposal_id: str, current_user: CurrentUser, db: DbSession):
    return await proposal_service.extract_questions(db, proposal_id=_id(proposal_id), user_id=str(current_user.id))


@router.post("/{proposal_id}/match")
async def match_questions(proposal_id: str, current_user: CurrentUser, db: DbSession):
    return await proposal_service.match_questions(db, proposal_id=_id(proposal_id), user_id=str(current_user.id))


@router.get("/{proposal_id}/gap-fill/next")
async def next_gap_question(proposal_id: str, current_user: CurrentUser, db: DbSession):
    return await proposal_service.next_gap_question(db, proposal_id=_id(proposal_id), user_id=str(current_user.id))


@router.post("/{proposal_id}/gap-fill/answer")
async def answer_gap_question(
    proposal_id: str,
    current_user: CurrentUser,
    db: DbSession,
    proposal_question_id: str = Form(...),
    answer_text: str = Form(...),
):
    return await proposal_service.answer_gap_question(
        db,
        proposal_id=_id(proposal_id),
        user_id=str(current_user.id),
        proposal_question_id=proposal_question_id,
        answer_text=answer_text,
    )


@router.post("/{proposal_id}/questions/{proposal_question_id}/answer")
async def edit_question_answer(
    proposal_id: str,
    proposal_question_id: str,
    current_user: CurrentUser,
    db: DbSession,
    answer_text: str = Form(...),
):
    return await proposal_service.edit_answer(
        db,
        proposal_id=_id(proposal_id),
        user_id=str(current_user.id),
        proposal_question_id=proposal_question_id,
        answer_text=answer_text,
    )


@router.post("/{proposal_id}/confirm")
async def confirm_proposal(proposal_id: str, current_user: CurrentUser, db: DbSession):
    return await proposal_service.confirm_proposal(db, proposal_id=_id(proposal_id), user_id=str(current_user.id))

