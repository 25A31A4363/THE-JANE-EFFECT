"""Authentication, refresh token, logout, and user profile endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.connection import get_db
from app.database.models import CaseMembership, Role, User, UserInvitation
from app.database.schemas import (
    RefreshTokenRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    UserRole,
)
from app.services.auth_service import (
    create_access_token,
    create_refresh_token,
    get_current_user,
    hash_password,
    record_audit_log,
    revoke_refresh_token,
    rotate_refresh_token,
    verify_password,
)
from app.services.visibility_service import assert_investigator_capacity_available

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if payload.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration with 'admin' role is not permitted.",
        )

    existing = db.query(User).filter(User.username == payload.username).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already registered.",
        )
    if payload.email:
        email_exists = db.query(User).filter(User.email == payload.email).first()
        if email_exists is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email is already registered.",
            )

    invite: UserInvitation | None = None
    if payload.invitation_token:
        tok_hash = hashlib.sha256(payload.invitation_token.encode("utf-8")).hexdigest()
        invite = db.query(UserInvitation).filter(UserInvitation.token_hash == tok_hash).first()
        if invite is None or invite.used_at is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or already redeemed invitation token.",
            )
        exp = invite.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invitation token has expired.",
            )

    requested_role = invite.role if invite is not None else payload.role.value
    if requested_role == UserRole.INVESTIGATOR.value and settings.require_investigator_approval and invite is None:
        # Pending approval: user cannot self-grant active investigator privileges
        role_row = db.query(Role).filter(Role.name == UserRole.VIEWER.value).first()
        user = User(
            username=payload.username,
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            role=UserRole.VIEWER.value,
            requested_role=UserRole.INVESTIGATOR.value,
            approval_status="pending",
            role_id=role_row.id if role_row else None,
            is_active=False,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        record_audit_log(
            db,
            action="USER_REGISTERED",
            resource_type="user",
            resource_id=user.id,
            user=user,
            details={"role": user.role, "requested_role": "investigator", "approval_status": "pending"},
        )
        return user

    if requested_role == UserRole.INVESTIGATOR.value:
        assert_investigator_capacity_available(db)

    role_row = db.query(Role).filter(Role.name == requested_role).first()
    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=requested_role,
        requested_role=None,
        approval_status="approved",
        approved_by=invite.created_by if invite is not None else None,
        approved_at=datetime.now(timezone.utc) if invite is not None else None,
        role_id=role_row.id if role_row else None,
        is_active=True,
    )
    db.add(user)
    db.flush()

    if invite is not None:
        invite.used_at = datetime.now(timezone.utc)
        invite.used_by = user.username
        if invite.case_id:
            db.add(
                CaseMembership(
                    case_id=invite.case_id,
                    user_id=user.id,
                    case_role=requested_role,
                    granted_by=invite.created_by,
                )
            )

    db.commit()
    db.refresh(user)

    record_audit_log(
        db,
        action="USER_REGISTERED",
        resource_type="user",
        resource_id=user.id,
        user=user,
        details={"role": user.role, "via_invitation": invite is not None},
    )
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    user = db.query(User).filter(User.username == payload.username).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        record_audit_log(
            db,
            action="LOGIN_FAILED",
            resource_type="user",
            details={"username": payload.username},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.approval_status == "pending":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Investigator registration is pending administrator approval.",
        )
    if user.approval_status == "rejected":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User registration was rejected by administrator.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )

    access_token = create_access_token(user)
    refresh_token = create_refresh_token(db, user)
    record_audit_log(
        db,
        action="LOGIN_SUCCESS",
        resource_type="user",
        resource_id=user.id,
        user=user,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=UserResponse.model_validate(user),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    user, new_refresh = rotate_refresh_token(db, payload.refresh_token)
    new_access = create_access_token(user)
    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    revoke_refresh_token(db, payload.refresh_token)
    record_audit_log(
        db,
        action="LOGOUT",
        resource_type="user",
        resource_id=current_user.id,
        user=current_user,
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user
