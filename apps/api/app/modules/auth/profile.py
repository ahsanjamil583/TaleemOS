"""Self-service user profile and avatar endpoints (no DB migration required)."""

from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from app.modules.auth.models import UserSession
from app.modules.auth.router import require_verified_session
from app.modules.auth.service import get_identity_adapter
from app.modules.files.scanner import detect_magic_content_type
from app.modules.files.storage import atomic_write_bytes, safe_resolve
from app.modules.tenancy.models import User

MAX_AVATAR_BYTES = 2 * 1024 * 1024
ALLOWED_AVATAR_TYPES = frozenset({"image/png", "image/jpeg"})

router = APIRouter(prefix="/me", tags=["auth"])


class UserProfileOut(BaseModel):
    user_id: str
    full_name: str
    email: str | None = None
    phone: str | None = None
    email_verified: bool = False
    phone_verified: bool = False
    mfa_enabled: bool = False
    has_avatar: bool = False
    avatar_url: str | None = None
    updated_at: datetime | None = None


class UserProfileUpdateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)


class AvatarUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=120)
    content_base64: str = Field(min_length=1)


def _avatar_paths(storage_root: str, user_id: str) -> tuple[Path | None, Path | None]:
    root = Path(storage_root)
    return (
        safe_resolve(root, "avatars", f"{user_id}.img"),
        safe_resolve(root, "avatars", f"{user_id}.type"),
    )


def _profile_out(user: User, storage_root: str) -> UserProfileOut:
    img_path, _ = _avatar_paths(storage_root, str(user.id))
    has_avatar = bool(img_path is not None and img_path.is_file())
    mtime = int(img_path.stat().st_mtime) if has_avatar and img_path is not None else 0
    return UserProfileOut(
        user_id=str(user.id),
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        email_verified=user.email_verified_at is not None,
        phone_verified=user.phone_verified_at is not None,
        mfa_enabled=bool(user.mfa_enabled),
        has_avatar=has_avatar,
        avatar_url=f"/api/v1/me/avatar?v={mtime}" if has_avatar else None,
        updated_at=user.updated_at,
    )


@router.get("/profile", response_model=UserProfileOut, operation_id="getMyProfile")
async def get_my_profile(
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> UserProfileOut:
    _, user = verified
    return _profile_out(user, request.app.state.settings.local_storage_root)


@router.patch("/profile", response_model=UserProfileOut, operation_id="updateMyProfile")
async def update_my_profile(
    body: UserProfileUpdateRequest,
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> UserProfileOut:
    _, auth_user = verified
    clean_name = body.full_name.strip()
    if len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Full name must be at least 2 characters.",
        )
    clean_phone = body.phone.strip() if body.phone and body.phone.strip() else None

    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        async with db.begin():
            user = await db.get(User, auth_user.id)
            if user is None:
                raise HTTPException(status_code=404, detail="User not found")
            if clean_phone and clean_phone != user.phone:
                dup = await db.scalar(
                    select(User.id).where(User.phone == clean_phone, User.id != user.id)
                )
                if dup is not None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="This phone number is already linked to another account.",
                    )
            user.full_name = clean_name
            user.phone = clean_phone
            await db.flush()
            await db.refresh(user)
            return _profile_out(user, request.app.state.settings.local_storage_root)


@router.post("/avatar", response_model=UserProfileOut, operation_id="uploadMyAvatar")
async def upload_my_avatar(
    body: AvatarUploadRequest,
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> UserProfileOut:
    _, user = verified
    declared = body.content_type.strip().lower()
    if declared not in ALLOWED_AVATAR_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Please upload a PNG or JPEG image.",
        )
    try:
        raw_bytes = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid image data.",
        )
    if len(raw_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Image file is empty.",
        )
    if len(raw_bytes) > MAX_AVATAR_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Profile image must be 2 MB or smaller.",
        )
    detected = detect_magic_content_type(raw_bytes, declared)
    if detected not in ALLOWED_AVATAR_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file is not a valid PNG or JPEG image.",
        )

    storage_root = request.app.state.settings.local_storage_root
    img_path, type_path = _avatar_paths(storage_root, str(user.id))
    if img_path is None or type_path is None:
        raise HTTPException(status_code=500, detail="Unable to resolve avatar storage path.")
    atomic_write_bytes(img_path, raw_bytes)
    atomic_write_bytes(type_path, detected.encode("ascii"))
    return _profile_out(user, storage_root)


@router.get("/avatar", operation_id="getMyAvatar")
async def get_my_avatar(
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> Response:
    _, user = verified
    img_path, type_path = _avatar_paths(
        request.app.state.settings.local_storage_root, str(user.id)
    )
    if img_path is None or not img_path.is_file():
        raise HTTPException(status_code=404, detail="No profile image uploaded")
    media_type = "image/png"
    if type_path is not None and type_path.is_file():
        raw_type = type_path.read_text(encoding="ascii", errors="ignore").strip()
        if raw_type in ALLOWED_AVATAR_TYPES:
            media_type = raw_type
    return Response(
        content=img_path.read_bytes(),
        media_type=media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=60",
        },
    )


@router.delete("/avatar", status_code=status.HTTP_204_NO_CONTENT, operation_id="deleteMyAvatar")
async def delete_my_avatar(
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> Response:
    _, user = verified
    img_path, type_path = _avatar_paths(
        request.app.state.settings.local_storage_root, str(user.id)
    )
    if img_path is not None:
        img_path.unlink(missing_ok=True)
    if type_path is not None:
        type_path.unlink(missing_ok=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=255)
    new_password: str = Field(min_length=8, max_length=255)


class ChangePasswordResponse(BaseModel):
    password_changed: bool = True
    other_sessions_revoked: int = 0


class ActiveSessionOut(BaseModel):
    id: str
    is_current: bool
    audience: str
    active_context_type: str | None = None
    created_at: datetime | None = None
    expires_at: datetime


class RevokeOtherSessionsResponse(BaseModel):
    revoked_count: int


@router.post("/password", response_model=ChangePasswordResponse, operation_id="changeMyPassword")
async def change_my_password(
    body: ChangePasswordRequest,
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> ChangePasswordResponse:
    current_session, auth_user = verified
    if body.new_password == body.current_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="New password must be different from your current password.",
        )

    adapter = get_identity_adapter(request.app.state.settings)
    if not auth_user.password_hash or not adapter.verify_password(
        body.current_password, auth_user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your current password is incorrect.",
        )

    new_hash = adapter.hash_password(body.new_password)
    now = datetime.now(timezone.utc)
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        async with db.begin():
            user = await db.get(User, auth_user.id)
            if user is None:
                raise HTTPException(status_code=404, detail="User not found")
            user.password_hash = new_hash
            res = await db.execute(
                update(UserSession)
                .where(
                    UserSession.user_id == auth_user.id,
                    UserSession.id != current_session.id,
                    UserSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            revoked = int(res.rowcount or 0)
    return ChangePasswordResponse(password_changed=True, other_sessions_revoked=revoked)


@router.get("/sessions", response_model=list[ActiveSessionOut], operation_id="listMyActiveSessions")
async def list_my_sessions(
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> list[ActiveSessionOut]:
    current_session, auth_user = verified
    now = datetime.now(timezone.utc)
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        rows = list(
            await db.scalars(
                select(UserSession)
                .where(
                    UserSession.user_id == auth_user.id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now,
                )
                .order_by(UserSession.expires_at.desc())
            )
        )
    return [
        ActiveSessionOut(
            id=str(s.id),
            is_current=s.id == current_session.id,
            audience=s.audience,
            active_context_type=s.active_context_type,
            created_at=getattr(s, "created_at", None),
            expires_at=s.expires_at,
        )
        for s in rows
    ]


@router.post(
    "/sessions/revoke-others",
    response_model=RevokeOtherSessionsResponse,
    operation_id="revokeMyOtherSessions",
)
async def revoke_my_other_sessions(
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> RevokeOtherSessionsResponse:
    current_session, auth_user = verified
    now = datetime.now(timezone.utc)
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        async with db.begin():
            res = await db.execute(
                update(UserSession)
                .where(
                    UserSession.user_id == auth_user.id,
                    UserSession.id != current_session.id,
                    UserSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            return RevokeOtherSessionsResponse(revoked_count=int(res.rowcount or 0))
