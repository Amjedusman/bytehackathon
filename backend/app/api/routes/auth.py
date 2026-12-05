import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, status
from pymongo.errors import DuplicateKeyError

from app.core.deps import CurrentUser, DbSession
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    refresh_token_expiry,
    verify_password,
)
from app.models.user import User
from app.models.user_profile import UserProfile
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _normalize_username(username: str) -> str:
    return username.strip()


async def _load_profile(db, user_id: str) -> UserProfile | None:
    doc = await db.user_profiles.find_one({"user_id": user_id})
    return UserProfile.from_doc(doc)


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        username=user.username,
        name=user.name,
        is_active=user.is_active,
        created_at=user.created_at,
        basic_details_completed=user.profile is not None,
    )


async def _issue_tokens(db, user: User, request: Request) -> tuple[str, str]:
    access_token = create_access_token(subject=str(user.id))
    raw_refresh = generate_refresh_token()
    token_doc = {
        "id": str(uuid.uuid4()),
        "user_id": str(user.id),
        "token_hash": hash_refresh_token(raw_refresh),
        "expires_at": refresh_token_expiry(),
        "revoked_at": None,
        "replaced_by_id": None,
        "created_at": _now(),
        "user_agent": request.headers.get("user-agent"),
        "ip_address": request.client.host if request.client else None,
    }
    await db.refresh_tokens.insert_one(token_doc)
    return access_token, raw_refresh


def _auth_response(user: User, access_token: str, refresh_token: str) -> AuthResponse:
    return AuthResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        user=_user_out(user),
    )


async def _get_user_by_email(db, email: str) -> User | None:
    doc = await db.users.find_one({"email": email})
    user = User.from_doc(doc)
    if user:
        user.profile = await _load_profile(db, user.id)
    return user


async def _get_user_by_id(db, user_id: str) -> User | None:
    doc = await db.users.find_one({"id": user_id})
    user = User.from_doc(doc)
    if user:
        user.profile = await _load_profile(db, user.id)
    return user


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, request: Request, db: DbSession) -> AuthResponse:
    email = _normalize_email(str(payload.email))
    username = _normalize_username(payload.username)

    existing = await db.users.find_one({"$or": [{"email": email}, {"username": username}]})
    if existing:
        if existing.get("email") == email:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already taken")

    now = _now()
    user = User(
        id=str(uuid.uuid4()),
        email=email,
        username=username,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
        created_at=now,
        updated_at=now,
        profile=None,
    )
    try:
        await db.users.insert_one(user.to_doc())
    except DuplicateKeyError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email or username already exists")

    access_token, refresh_token = await _issue_tokens(db, user, request)
    return _auth_response(user, access_token, refresh_token)


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest, request: Request, db: DbSession) -> AuthResponse:
    email = _normalize_email(str(payload.email))
    user = await _get_user_by_email(db, email)

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive")

    access_token, refresh_token = await _issue_tokens(db, user, request)
    return _auth_response(user, access_token, refresh_token)


@router.post("/refresh", response_model=AuthResponse)
async def refresh_tokens(payload: RefreshRequest, request: Request, db: DbSession) -> AuthResponse:
    token_hash = hash_refresh_token(payload.refresh_token)
    stored = await db.refresh_tokens.find_one({"token_hash": token_hash})

    if stored is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    now = _now()
    if stored.get("revoked_at") is not None:
        # Token reuse / revoked token. Revoke all active tokens for this user.
        await db.refresh_tokens.update_many(
            {"user_id": stored["user_id"], "revoked_at": None},
            {"$set": {"revoked_at": now}},
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has been revoked")

    expires_at = stored["expires_at"]
    if hasattr(expires_at, "tzinfo") and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        await db.refresh_tokens.update_one({"id": stored["id"]}, {"$set": {"revoked_at": now}})
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = await _get_user_by_id(db, stored["user_id"])
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    # Rotate: revoke old token and issue a new one.
    new_raw_refresh = generate_refresh_token()
    new_token_doc = {
        "id": str(uuid.uuid4()),
        "user_id": str(user.id),
        "token_hash": hash_refresh_token(new_raw_refresh),
        "expires_at": refresh_token_expiry(),
        "revoked_at": None,
        "replaced_by_id": None,
        "created_at": now,
        "user_agent": request.headers.get("user-agent"),
        "ip_address": request.client.host if request.client else None,
    }
    await db.refresh_tokens.insert_one(new_token_doc)
    await db.refresh_tokens.update_one(
        {"id": stored["id"]},
        {"$set": {"revoked_at": now, "replaced_by_id": new_token_doc["id"]}},
    )

    access_token = create_access_token(subject=str(user.id))
    return _auth_response(user, access_token, new_raw_refresh)


@router.post("/logout", response_model=MessageResponse)
async def logout(payload: LogoutRequest, current_user: CurrentUser, db: DbSession) -> MessageResponse:
    token_hash = hash_refresh_token(payload.refresh_token)
    stored = await db.refresh_tokens.find_one({"token_hash": token_hash, "user_id": str(current_user.id)})
    if stored is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Refresh token not found")

    if stored.get("revoked_at") is None:
        await db.refresh_tokens.update_one({"id": stored["id"]}, {"$set": {"revoked_at": _now()}})

    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserOut)
async def me(current_user: CurrentUser) -> UserOut:
    return _user_out(current_user)
