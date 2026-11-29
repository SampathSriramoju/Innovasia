"""
Centralized FastAPI Dependency Injection Module for Authentication & RBAC.
Provides typed user and officer dependencies across all API v1 endpoints.
"""

from typing import Dict, Any, Optional, List
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.database.models import User, ExtensionOfficer
from app.core.security import (
    get_current_user_payload,
    RoleChecker,
    security_scheme,
    create_access_token,
    decode_access_token
)


async def get_current_user(
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
) -> User:
    """
    Extracts and returns the active User ORM model from the validated JWT payload.
    """
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Subject identifier missing from token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account does not exist or has been removed",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive or disabled",
        )

    return user


async def get_current_officer(
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
) -> ExtensionOfficer:
    """
    Ensures the caller has the 'extension_officer' (or 'admin') role and has an approved officer profile.
    Returns the ExtensionOfficer model with verified jurisdiction.
    """
    role = payload.get("role")
    user_id = payload.get("sub")

    if role not in ("extension_officer", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: Officer privileges required, caller has role '{role}'."
        )

    officer = db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == user_id).first()
    if not officer:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Officer profile record not found for authenticated account."
        )

    if officer.approval_status != "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Officer account is not approved (status: {officer.approval_status})."
        )

    return officer


async def get_current_farmer(
    user: User = Depends(get_current_user)
) -> User:
    """
    Ensures the authenticated caller is a farmer.
    """
    if user.role != "farmer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: Farmer account required, caller has role '{user.role}'."
        )
    return user


async def get_current_admin(
    payload: Dict[str, Any] = Depends(RoleChecker(["admin"])),
    db: Session = Depends(get_db)
) -> User:
    """
    Ensures the caller is an active administrator.
    """
    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Administrator privileges required."
        )
    return user
