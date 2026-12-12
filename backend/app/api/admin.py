"""Administrator endpoints: investigator approval, capacity limits, invitations, and audit logs."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import AuditLog, Role, SystemSetting, User, UserInvitation
from app.database.schemas import (
    AdminInvestigatorLimitRequest,
    AdminInvitationCreateRequest,
    AdminInvitationResponse,
    AdminRoleUpdateRequest,
    UserResponse,
    UserRole,
)
from app.services.auth_service import record_audit_log, require_roles
from app.services.visibility_service import (
    assert_investigator_capacity_available,
    count_active_investigators,
    get_max_investigators_limit,
)

router = APIRouter(prefix="/api/admin", tags=["Administration & Access Control"])


def _hash_invite_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@router.get("/users", response_model=List[UserResponse])
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    return db.query(User).order_by(User.created_at.desc()).all()


@router.post("/users/{user_id}/approve", response_model=UserResponse)
def approve_user(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    target = db.query(User).filter(User.id == user_id).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    effective_role = target.requested_role or target.role
    if effective_role == UserRole.INVESTIGATOR.value:
        assert_investigator_capacity_available(db, exclude_user_id=target.id)

    role_row = db.query(Role).filter(Role.name == effective_role).first()
    target.role = effective_role
    target.requested_role = None
    target.role_id = role_row.id if role_row else target.role_id
    target.approval_status = "approved"
    target.approved_by = current_user.username
    target.approved_at = datetime.now(timezone.utc)
    target.is_active = True
    db.commit()
    db.refresh(target)

    record_audit_log(
        db,
        action="ADMIN_APPROVED_USER",
        resource_type="user",
        resource_id=target.id,
        user=current_user,
        details={"approved_username": target.username, "role": target.role},
    )
    return target


@router.post("/users/{user_id}/reject", response_model=UserResponse)
def reject_user(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    target = db.query(User).filter(User.id == user_id).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    target.approval_status = "rejected"
    target.is_active = False
    db.commit()
    db.refresh(target)

    record_audit_log(
        db,
        action="ADMIN_REJECTED_USER",
        resource_type="user",
        resource_id=target.id,
        user=current_user,
        details={"rejected_username": target.username},
    )
    return target


@router.post("/users/{user_id}/revoke", response_model=UserResponse)
def revoke_user_access(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    if user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot revoke your own administrator access.")
    target = db.query(User).filter(User.id == user_id).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    target.is_active = False
    db.commit()
    db.refresh(target)
    record_audit_log(
        db,
        action="ADMIN_REVOKED_USER",
        resource_type="user",
        resource_id=target.id,
        user=current_user,
        details={"revoked_username": target.username},
    )
    return target


@router.patch("/users/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: str,
    payload: AdminRoleUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    target = db.query(User).filter(User.id == user_id).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if payload.role == UserRole.INVESTIGATOR:
        assert_investigator_capacity_available(db, exclude_user_id=target.id)

    prev_role = target.role
    role_row = db.query(Role).filter(Role.name == payload.role.value).first()
    target.role = payload.role.value
    target.role_id = role_row.id if role_row else target.role_id
    target.approval_status = "approved"
    if payload.is_active is not None:
        target.is_active = payload.is_active
    db.commit()
    db.refresh(target)

    record_audit_log(
        db,
        action="ADMIN_UPDATED_ROLE",
        resource_type="user",
        resource_id=target.id,
        user=current_user,
        details={"target_username": target.username, "previous_role": prev_role, "new_role": target.role},
    )
    return target


@router.get("/settings")
def get_admin_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> Dict[str, Any]:
    return {
        "max_investigators": get_max_investigators_limit(db),
        "active_investigators": count_active_investigators(db),
    }


@router.patch("/settings/investigator-limit")
def update_investigator_limit(
    payload: AdminInvestigatorLimitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> Dict[str, Any]:
    active_count = count_active_investigators(db)
    row = db.query(SystemSetting).filter(SystemSetting.key == "max_investigators").first()
    if row is None:
        row = SystemSetting(key="max_investigators", value=str(payload.max_investigators), updated_by=current_user.username)
        db.add(row)
    else:
        row.value = str(payload.max_investigators)
        row.updated_by = current_user.username
    db.commit()

    record_audit_log(
        db,
        action="ADMIN_UPDATED_INVESTIGATOR_LIMIT",
        resource_type="system_setting",
        resource_id="max_investigators",
        user=current_user,
        details={"max_investigators": payload.max_investigators, "active_investigators": active_count},
    )
    return {
        "max_investigators": payload.max_investigators,
        "active_investigators": active_count,
    }


@router.post("/invitations", response_model=AdminInvitationResponse, status_code=status.HTTP_201_CREATED)
def create_invitation(
    payload: AdminInvitationCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    if payload.role == UserRole.INVESTIGATOR:
        assert_investigator_capacity_available(db)

    raw_token = f"inv_{secrets.token_urlsafe(24)}"
    invite = UserInvitation(
        token_hash=_hash_invite_token(raw_token),
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role.value,
        case_id=payload.case_id,
        created_by=current_user.username,
        expires_at=datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days),
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)

    record_audit_log(
        db,
        action="ADMIN_CREATED_INVITATION",
        resource_type="user_invitation",
        resource_id=invite.id,
        case_id=payload.case_id,
        user=current_user,
        details={"role": payload.role.value},
    )
    return AdminInvitationResponse(
        id=invite.id,
        invitation_token=raw_token,
        email=invite.email,
        full_name=invite.full_name,
        role=UserRole(invite.role),
        case_id=invite.case_id,
        created_by=invite.created_by,
        expires_at=invite.expires_at,
        used_at=invite.used_at,
        used_by=invite.used_by,
        created_at=invite.created_at,
    )


@router.get("/invitations", response_model=List[AdminInvitationResponse])
def list_invitations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    rows = db.query(UserInvitation).order_by(UserInvitation.created_at.desc()).all()
    return [
        AdminInvitationResponse(
            id=r.id,
            invitation_token=None,
            email=r.email,
            full_name=r.full_name,
            role=UserRole(r.role),
            case_id=r.case_id,
            created_by=r.created_by,
            expires_at=r.expires_at,
            used_at=r.used_at,
            used_by=r.used_by,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/audit")
def get_platform_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> List[Dict[str, Any]]:
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "action": l.action,
            "username": l.username,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "case_id": l.case_id,
            "details": l.details,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
