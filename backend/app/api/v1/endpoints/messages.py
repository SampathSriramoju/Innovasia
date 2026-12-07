import html
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.security import decode_access_token, get_current_user_payload
from app.database.models import (
    AgriculturalTicket,
    DeviceToken,
    DirectConversation,
    DirectMessage,
    ExtensionOfficer,
    FarmerProfile,
    User,
    UserNotification,
)
from app.database.session import get_db
from app.services.notification_service import notify_new_message, ws_manager

router = APIRouter()

MAX_MESSAGE_LENGTH = 4000
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def sanitize_message_text(raw_text: str) -> str:
    """Strips dangerous control characters/HTML tags and normalizes whitespace."""
    cleaned = _CONTROL_CHARS_RE.sub("", raw_text or "")
    cleaned = _HTML_TAG_RE.sub("", cleaned)
    cleaned = html.unescape(cleaned).strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Message text cannot be empty.",
        )
    if len(cleaned) > MAX_MESSAGE_LENGTH:
        cleaned = cleaned[:MAX_MESSAGE_LENGTH]
    return cleaned


def _require_officer(payload: Dict[str, Any]) -> None:
    if payload.get("role") not in ("extension_officer", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authorized agricultural officers can access this resource.",
        )


def _require_participant(conv: DirectConversation, user_id: str) -> None:
    if user_id not in (conv.farmer_id, conv.officer_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this conversation.",
        )


def _serialize_message(msg: DirectMessage) -> Dict[str, Any]:
    return {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "sender_id": msg.sender_id,
        "sender_role": msg.sender_role,
        "message_text": msg.message_text,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
        "delivered_at": msg.delivered_at.isoformat() if msg.delivered_at else None,
        "read_at": msg.read_at.isoformat() if msg.read_at else None,
    }


def _build_farmer_summary(
    user: User,
    profile: Optional[FarmerProfile],
    existing_conv_id: Optional[str] = None,
) -> Dict[str, Any]:
    crops = profile.crops if profile else []
    primary_crop = None
    if crops:
        first = crops[0]
        if isinstance(first, dict):
            primary_crop = first.get("crop_name") or first.get("name") or first.get("crop")
        else:
            primary_crop = str(first)
    return {
        "id": user.id,
        "full_name": user.full_name or "Farmer",
        "phone_number": user.phone_number,
        "preferred_lang": user.preferred_lang,
        "state": profile.state if profile else None,
        "district": profile.district if profile else None,
        "mandal": profile.mandal if profile else None,
        "village": profile.village if profile else None,
        "soil_type": profile.soil_type if profile else None,
        "irrigation_source": profile.irrigation_source if profile else None,
        "land_size_acres": float(profile.land_size_acres) if profile and profile.land_size_acres is not None else None,
        "primary_crop": primary_crop,
        "crops": crops,
        "existing_conversation_id": existing_conv_id,
    }


def _serialize_conversation(
    db: Session,
    conv: DirectConversation,
    viewer_id: str,
    viewer_role: str,
) -> Dict[str, Any]:
    last_msg = (
        db.query(DirectMessage)
        .filter(DirectMessage.conversation_id == conv.id)
        .order_by(DirectMessage.created_at.desc())
        .first()
    )
    unread_count = (
        db.query(func.count(DirectMessage.id))
        .filter(
            DirectMessage.conversation_id == conv.id,
            DirectMessage.sender_id != viewer_id,
            DirectMessage.read_at.is_(None),
        )
        .scalar()
        or 0
    )

    ticket_number = None
    if conv.related_ticket_id:
        t = db.query(AgriculturalTicket).filter(AgriculturalTicket.id == conv.related_ticket_id).first()
        if t:
            ticket_number = t.ticket_number

    if viewer_role == "farmer":
        officer_user = db.query(User).filter(User.id == conv.officer_id).first()
        officer_prof = db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == conv.officer_id).first()
        other_party = {
            "id": conv.officer_id,
            "name": (officer_user.full_name if officer_user else None) or "Agricultural Officer",
            "role": "extension_officer",
            "designation": (officer_prof.designation if officer_prof else None) or "Mandal Agricultural Officer (MAO)",
            "department": officer_prof.department if officer_prof else "Department of Agriculture",
            "district": officer_prof.assigned_district if officer_prof else None,
            "officer_code": officer_prof.officer_code if officer_prof else None,
            "is_online": ws_manager.is_user_online(conv.officer_id) or bool(officer_prof and officer_prof.is_online),
        }
    else:
        farmer_user = db.query(User).filter(User.id == conv.farmer_id).first()
        farmer_prof = db.query(FarmerProfile).filter(FarmerProfile.user_id == conv.farmer_id).first()
        summary = _build_farmer_summary(farmer_user, farmer_prof, conv.id) if farmer_user else {
            "id": conv.farmer_id,
            "full_name": "Farmer",
            "phone_number": None,
        }
        other_party = {
            "id": conv.farmer_id,
            "name": summary["full_name"],
            "role": "farmer",
            "phone_number": summary.get("phone_number"),
            "village": summary.get("village"),
            "mandal": summary.get("mandal"),
            "district": summary.get("district"),
            "state": summary.get("state"),
            "primary_crop": summary.get("primary_crop"),
            "soil_type": summary.get("soil_type"),
            "land_size_acres": summary.get("land_size_acres"),
            "is_online": ws_manager.is_user_online(conv.farmer_id),
        }

    farmer_recently_contacted = bool(
        last_msg and last_msg.sender_role == "farmer"
    )

    return {
        "id": conv.id,
        "farmer_id": conv.farmer_id,
        "officer_id": conv.officer_id,
        "related_ticket_id": conv.related_ticket_id,
        "related_ticket_number": ticket_number,
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
        "updated_at": conv.updated_at.isoformat() if conv.updated_at else None,
        "last_message_at": conv.last_message_at.isoformat() if conv.last_message_at else None,
        "last_message": _serialize_message(last_msg) if last_msg else None,
        "unread_count": int(unread_count),
        "farmer_recently_contacted": farmer_recently_contacted,
        "other_party": other_party,
    }


# ---------- Pydantic Schemas ----------

class StartConversationRequest(BaseModel):
    farmer_id: Optional[str] = None
    officer_id: Optional[str] = None
    related_ticket_id: Optional[str] = None


class SendMessageRequest(BaseModel):
    message_text: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)


class RegisterDeviceTokenRequest(BaseModel):
    token: str = Field(..., min_length=8, max_length=512)
    platform: str = Field(default="android")


# ---------- Officer Farmer Search & Profile Endpoints ----------

@router.get("/farmers/search")
def search_farmers(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=20, ge=1, le=50),
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    _require_officer(payload)
    officer_id = payload["sub"]
    term = (q or "").strip()

    query = (
        db.query(User, FarmerProfile)
        .outerjoin(FarmerProfile, FarmerProfile.user_id == User.id)
        .filter(User.role == "farmer", User.is_active.is_(True))
    )
    if term:
        like_term = f"%{term}%"
        query = query.filter(
            or_(
                User.full_name.ilike(like_term),
                User.phone_number.ilike(like_term),
                FarmerProfile.village.ilike(like_term),
                FarmerProfile.mandal.ilike(like_term),
            )
        )

    rows = query.order_by(User.created_at.desc()).limit(limit).all()
    existing_convs = {
        c.farmer_id: c.id
        for c in db.query(DirectConversation)
        .filter(DirectConversation.officer_id == officer_id)
        .all()
    }
    return {
        "farmers": [
            _build_farmer_summary(u, prof, existing_convs.get(u.id))
            for u, prof in rows
        ]
    }


@router.get("/farmers/{farmer_id}")
def get_farmer_profile_for_officer(
    farmer_id: str,
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    _require_officer(payload)
    officer_id = payload["sub"]

    farmer_user = db.query(User).filter(User.id == farmer_id, User.role == "farmer").first()
    if not farmer_user:
        raise HTTPException(status_code=404, detail="Farmer not found.")

    farmer_prof = db.query(FarmerProfile).filter(FarmerProfile.user_id == farmer_id).first()
    conv = (
        db.query(DirectConversation)
        .filter(
            DirectConversation.farmer_id == farmer_id,
            DirectConversation.officer_id == officer_id,
        )
        .first()
    )
    return _build_farmer_summary(farmer_user, farmer_prof, conv.id if conv else None)


# ---------- Conversation & Messaging Endpoints ----------

@router.post("/conversations")
def start_or_get_conversation(
    body: StartConversationRequest,
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    caller_role = payload.get("role")

    if caller_role in ("extension_officer", "admin"):
        farmer_id = body.farmer_id
        officer_id = caller_id
        if not farmer_id:
            raise HTTPException(status_code=422, detail="farmer_id is required when an officer starts a conversation.")
    elif caller_role == "farmer":
        farmer_id = caller_id
        officer_id = body.officer_id
        if not officer_id:
            raise HTTPException(status_code=422, detail="officer_id is required when a farmer starts a conversation.")
    else:
        raise HTTPException(status_code=403, detail="Unauthorized role for direct messaging.")

    farmer_user = db.query(User).filter(User.id == farmer_id, User.role == "farmer", User.is_active.is_(True)).first()
    if not farmer_user:
        raise HTTPException(status_code=404, detail="Farmer account not found.")

    officer_user = db.query(User).filter(
        User.id == officer_id,
        User.role.in_(("extension_officer", "admin")),
        User.is_active.is_(True),
    ).first()
    if not officer_user:
        raise HTTPException(status_code=404, detail="Officer account not found.")

    if body.related_ticket_id:
        ticket = db.query(AgriculturalTicket).filter(AgriculturalTicket.id == body.related_ticket_id).first()
        if not ticket or ticket.farmer_id != farmer_id:
            raise HTTPException(status_code=404, detail="Related ticket not found for this farmer.")

    conv = (
        db.query(DirectConversation)
        .filter(
            DirectConversation.farmer_id == farmer_id,
            DirectConversation.officer_id == officer_id,
        )
        .first()
    )
    created = False
    if not conv:
        now = utc_now()
        conv = DirectConversation(
            farmer_id=farmer_id,
            officer_id=officer_id,
            related_ticket_id=body.related_ticket_id,
            created_at=now,
            updated_at=now,
            last_message_at=now,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        created = True
    elif body.related_ticket_id and not conv.related_ticket_id:
        conv.related_ticket_id = body.related_ticket_id
        conv.updated_at = utc_now()
        db.commit()
        db.refresh(conv)

    return {
        "created": created,
        "conversation": _serialize_conversation(db, conv, caller_id, caller_role),
    }


@router.get("/conversations")
def list_conversations(
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    caller_role = payload.get("role")

    if caller_role == "farmer":
        convs = (
            db.query(DirectConversation)
            .filter(DirectConversation.farmer_id == caller_id)
            .order_by(DirectConversation.last_message_at.desc())
            .all()
        )
    elif caller_role in ("extension_officer", "admin"):
        convs = (
            db.query(DirectConversation)
            .filter(DirectConversation.officer_id == caller_id)
            .order_by(DirectConversation.last_message_at.desc())
            .all()
        )
    else:
        raise HTTPException(status_code=403, detail="Unauthorized role.")

    # Mark incoming undelivered messages as delivered when the recipient fetches their inbox
    if convs:
        conv_ids = [c.id for c in convs]
        now = utc_now()
        updated = (
            db.query(DirectMessage)
            .filter(
                DirectMessage.conversation_id.in_(conv_ids),
                DirectMessage.sender_id != caller_id,
                DirectMessage.delivered_at.is_(None),
            )
            .update({DirectMessage.delivered_at: now}, synchronize_session=False)
        )
        if updated:
            db.commit()

    return {
        "conversations": [
            _serialize_conversation(db, c, caller_id, caller_role)
            for c in convs
        ]
    }


@router.get("/conversations/{conversation_id}/messages")
async def get_conversation_messages(
    conversation_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    conv = db.query(DirectConversation).filter(DirectConversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _require_participant(conv, caller_id)

    # Mark undelivered messages from the other party as delivered
    now = utc_now()
    newly_delivered = (
        db.query(DirectMessage)
        .filter(
            DirectMessage.conversation_id == conversation_id,
            DirectMessage.sender_id != caller_id,
            DirectMessage.delivered_at.is_(None),
        )
        .update({DirectMessage.delivered_at: now}, synchronize_session=False)
    )
    if newly_delivered:
        db.commit()
        other_id = conv.officer_id if caller_id == conv.farmer_id else conv.farmer_id
        await ws_manager.send_to_user(
            other_id,
            {
                "event": "messages_delivered",
                "conversation_id": conversation_id,
                "delivered_at": now.isoformat(),
            },
        )

    total = (
        db.query(func.count(DirectMessage.id))
        .filter(DirectMessage.conversation_id == conversation_id)
        .scalar()
        or 0
    )

    # Fetch newest-first slice by offset/limit, then reverse so client gets chronological order
    rows = (
        db.query(DirectMessage)
        .filter(DirectMessage.conversation_id == conversation_id)
        .order_by(DirectMessage.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    rows.reverse()

    return {
        "conversation_id": conversation_id,
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "has_more": (offset + len(rows)) < int(total),
        "messages": [_serialize_message(m) for m in rows],
    }


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    body: SendMessageRequest,
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    caller_role = payload.get("role")
    caller_name = payload.get("name") or ("Officer" if caller_role != "farmer" else "Farmer")

    conv = db.query(DirectConversation).filter(DirectConversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _require_participant(conv, caller_id)

    clean_text = sanitize_message_text(body.message_text)
    now = utc_now()
    recipient_id = conv.officer_id if caller_id == conv.farmer_id else conv.farmer_id
    delivered_at = now if ws_manager.is_user_online(recipient_id) else None

    msg = DirectMessage(
        conversation_id=conv.id,
        sender_id=caller_id,
        sender_role=caller_role,
        message_text=clean_text,
        created_at=now,
        delivered_at=delivered_at,
        read_at=None,
    )
    conv.last_message_at = now
    conv.updated_at = now
    db.add(msg)
    db.commit()
    db.refresh(msg)

    serialized = _serialize_message(msg)

    if caller_role == "farmer":
        notif_title = f"New reply from {caller_name}"
    else:
        officer_prof = db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == caller_id).first()
        desig = (officer_prof.designation if officer_prof else None) or "Agricultural Officer"
        notif_title = f"Message from {caller_name} ({desig})"

    await notify_new_message(
        db=db,
        recipient_id=recipient_id,
        title=notif_title,
        body=clean_text[:160],
        conversation_id=conv.id,
        message_payload=serialized,
    )

    return {"message": serialized}


@router.post("/conversations/{conversation_id}/read")
async def mark_conversation_read(
    conversation_id: str,
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    conv = db.query(DirectConversation).filter(DirectConversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    _require_participant(conv, caller_id)

    now = utc_now()
    marked_count = (
        db.query(DirectMessage)
        .filter(
            DirectMessage.conversation_id == conversation_id,
            DirectMessage.sender_id != caller_id,
            DirectMessage.read_at.is_(None),
        )
        .update(
            {
                DirectMessage.read_at: now,
                DirectMessage.delivered_at: func.coalesce(DirectMessage.delivered_at, now),
            },
            synchronize_session=False,
        )
    )
    db.query(UserNotification).filter(
        UserNotification.user_id == caller_id,
        UserNotification.conversation_id == conversation_id,
        UserNotification.is_read.is_(False),
    ).update({UserNotification.is_read: True}, synchronize_session=False)
    db.commit()

    if marked_count:
        other_id = conv.officer_id if caller_id == conv.farmer_id else conv.farmer_id
        await ws_manager.send_to_user(
            other_id,
            {
                "event": "messages_read",
                "conversation_id": conversation_id,
                "read_by": caller_id,
                "read_at": now.isoformat(),
            },
        )

    return {"conversation_id": conversation_id, "marked_read": int(marked_count)}


@router.get("/unread-count")
def get_unread_count(
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    caller_role = payload.get("role")

    if caller_role == "farmer":
        conv_ids = [
            c.id for c in db.query(DirectConversation.id).filter(DirectConversation.farmer_id == caller_id).all()
        ]
    else:
        conv_ids = [
            c.id for c in db.query(DirectConversation.id).filter(DirectConversation.officer_id == caller_id).all()
        ]

    unread_messages = 0
    if conv_ids:
        unread_messages = (
            db.query(func.count(DirectMessage.id))
            .filter(
                DirectMessage.conversation_id.in_(conv_ids),
                DirectMessage.sender_id != caller_id,
                DirectMessage.read_at.is_(None),
            )
            .scalar()
            or 0
        )

    unread_notifications = (
        db.query(func.count(UserNotification.id))
        .filter(UserNotification.user_id == caller_id, UserNotification.is_read.is_(False))
        .scalar()
        or 0
    )

    return {
        "unread_count": int(unread_messages),
        "unread_notifications": int(unread_notifications),
    }


@router.get("/notifications")
def list_notifications(
    limit: int = Query(default=20, ge=1, le=50),
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    rows = (
        db.query(UserNotification)
        .filter(UserNotification.user_id == caller_id)
        .order_by(UserNotification.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "notifications": [
            {
                "id": n.id,
                "type": n.type,
                "title": n.title,
                "body": n.body,
                "conversation_id": n.conversation_id,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in rows
        ]
    }


@router.post("/notifications/read")
def mark_all_notifications_read(
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    updated = (
        db.query(UserNotification)
        .filter(UserNotification.user_id == caller_id, UserNotification.is_read.is_(False))
        .update({UserNotification.is_read: True}, synchronize_session=False)
    )
    db.commit()
    return {"marked_read": int(updated)}


@router.post("/device-token")
def register_device_token(
    body: RegisterDeviceTokenRequest,
    payload: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db),
):
    caller_id = payload["sub"]
    existing = db.query(DeviceToken).filter(DeviceToken.token == body.token).first()
    if existing:
        existing.user_id = caller_id
        existing.platform = body.platform
        existing.updated_at = utc_now()
    else:
        db.add(DeviceToken(user_id=caller_id, token=body.token, platform=body.platform))
    db.commit()
    return {"status": "registered"}


@router.websocket("/ws")
async def messaging_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    if not token:
        await websocket.close(code=4001)
        return
    try:
        decoded = decode_access_token(token)
        user_id = decoded.get("sub")
        user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
        if not user:
            await websocket.close(code=4001)
            return
    except Exception:
        await websocket.close(code=4001)
        return

    await ws_manager.connect(user.id, websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(user.id, websocket)
    except Exception:
        ws_manager.disconnect(user.id, websocket)
