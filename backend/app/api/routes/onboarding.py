import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status

from app.core.deps import CurrentUser, DbSession
from app.models.user_profile import UserProfile
from app.schemas.onboarding import BasicDetailsIn, BasicDetailsOut

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("/basic-details", response_model=BasicDetailsOut)
async def get_basic_details(current_user: CurrentUser, db: DbSession) -> BasicDetailsOut:
    doc = await db.user_profiles.find_one({"user_id": str(current_user.id)})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Basic details not found")
    profile = UserProfile.from_doc(doc)
    return BasicDetailsOut(
        date_of_birth=profile.date_of_birth if hasattr(profile.date_of_birth, "isoformat") else str(profile.date_of_birth),
        gender=profile.gender,
        completed=True,
    )


@router.put("/basic-details", response_model=BasicDetailsOut)
async def upsert_basic_details(
    payload: BasicDetailsIn,
    current_user: CurrentUser,
    db: DbSession,
) -> BasicDetailsOut:
    now = datetime.now(timezone.utc)
    existing = await db.user_profiles.find_one({"user_id": str(current_user.id)})
    dob = payload.date_of_birth.isoformat()
    if existing is None:
        doc = {
            "id": str(uuid.uuid4()),
            "user_id": str(current_user.id),
            "date_of_birth": dob,
            "gender": payload.gender,
            "created_at": now,
            "updated_at": now,
        }
        await db.user_profiles.insert_one(doc)
    else:
        await db.user_profiles.update_one(
            {"user_id": str(current_user.id)},
            {"$set": {"date_of_birth": dob, "gender": payload.gender, "updated_at": now}},
        )

    return BasicDetailsOut(date_of_birth=payload.date_of_birth, gender=payload.gender, completed=True)
