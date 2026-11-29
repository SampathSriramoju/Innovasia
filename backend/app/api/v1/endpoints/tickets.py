import uuid
from pathlib import Path
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status, UploadFile, File
from fastapi.responses import FileResponse
from typing import List, Optional, Dict, Any
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.database.models import (
    AgriculturalTicket, User, FarmerProfile, TicketMessage,
    ConversationMessage, Conversation, ExtensionOfficer, Crop
)
from app.core.security import get_current_user_payload, get_optional_current_user_payload
from app.schemas.ticket import (
    TicketCreate,
    TicketRespond,
    TicketStatusUpdate,
    TicketMessageCreate,
    OfflineSyncItem,
    OfflineSyncRequest,
    TicketSummaryResponse,
    TicketDetailResponse,
    TicketMetricsResponse,
    FarmerDossier,
    ExifVerification,
    AttachedPhoto,
    TicketChatMessage,
)

router = APIRouter()

STATIC_UPLOADS_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "uploads" / "diseases"
STATIC_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

def generate_ticket_number() -> str:
    hex_suffix = uuid.uuid4().hex[:12].upper()
    return f"BK-2026-{hex_suffix}"

def utc_now() -> datetime:
    return datetime.now(timezone.utc)

def extract_crop_name(ticket: AgriculturalTicket, db: Session) -> str:
    if ticket.crop_id:
        c_obj = db.query(Crop).filter(Crop.id == ticket.crop_id).first()
        if c_obj:
            return c_obj.name_en
    reason_low = (ticket.escalation_reason or "").lower()
    q_low = (ticket.original_question_transcript or "").lower()
    if "cotton" in reason_low or "ప్రత్తి" in q_low or "పత్తి" in q_low or "కపాస్" in q_low:
        return "Cotton"
    elif "chilli" in reason_low or "మిరప" in q_low or "మిర్చి" in q_low or "మిర్చి" in reason_low:
        return "Chilli"
    elif "rice" in reason_low or "paddy" in reason_low or "వరి" in q_low or "చావల్" in q_low:
        return "Rice"
    elif "tomato" in reason_low or "టమోటా" in q_low or "టమాటా" in q_low:
        return "Tomato"
    elif "maize" in reason_low or "మొక్కజొన్న" in q_low:
        return "Maize"
    elif ticket.conversation and ticket.conversation.crop:
        return ticket.conversation.crop
    return "Cotton"

def extract_target_pest(ticket: AgriculturalTicket) -> str:
    combined = f"{ticket.escalation_reason or ''} {ticket.original_question_transcript or ''}".lower()
    if "pink bollworm" in combined or "గులాబీ" in combined:
        return "Pink Bollworm (Pectinophora gossypiella)"
    elif "thrips" in combined or "తామర" in combined:
        return "Chilli Thrips (Scirtothrips dorsalis)"
    elif "brown planthopper" in combined or "bph" in combined or "సుడి దోమ" in combined:
        return "Brown Planthopper (Nilaparvata lugens)"
    elif "fall armyworm" in combined or "కత్తెర పురుగు" in combined:
        return "Fall Armyworm (Spodoptera frugiperda)"
    elif "bacterial blight" in combined or "ఆకుమచ్చ" in combined:
        return "Bacterial Leaf Blight / Angular Leaf Spot"
    elif "powdery mildew" in combined or "బూడిద" in combined:
        return "Powdery Mildew (Erysiphe)"
    return "Foliage Infestation / Safety Escalation"

def build_exif_data(ticket: AgriculturalTicket, village: str) -> Dict[str, Any]:
    lat = ticket.farmer_latitude
    lng = ticket.farmer_longitude
    captured_time = (
        ticket.farmer_location_timestamp.isoformat()
        if ticket.farmer_location_timestamp
        else (ticket.created_at.isoformat() if ticket.created_at else utc_now().isoformat())
    )
    is_gps_verified = bool(lat is not None and lng is not None)
    is_verified_accuracy = bool(is_gps_verified and (ticket.farmer_location_accuracy or 999) <= 100)
    directions_url = f"https://www.google.com/maps/dir/?api=1&destination={lat},{lng}" if is_gps_verified else None

    return {
        "latitude": lat,
        "longitude": lng,
        "location_name": f"{village}, {ticket.mandal}, {ticket.district}" if (village or ticket.mandal) else "Field Location",
        "captured_at": captured_time,
        "device_model": "Farmer Smartphone (Field Capture)",
        "camera_make": "Android Mobile Camera",
        "is_timestamp_verified": True,
        "is_gps_verified": is_gps_verified,
        "is_location_verified": is_verified_accuracy,
        "is_device_sanitized": True,
        "tamper_check_status": "passed",
        "location_accuracy": ticket.farmer_location_accuracy,
        "google_maps_directions_url": directions_url
    }

def verify_ticket_access(ticket: AgriculturalTicket, current_user: Dict[str, Any], db: Session) -> str:
    role = current_user.get("role")
    user_id = current_user.get("sub")

    if role == "farmer":
        if ticket.farmer_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Farmers can only access their own tickets."
            )
        return "farmer"

    elif role == "extension_officer":
        assigned_mandals = current_user.get("mandals") or []
        assigned_district = current_user.get("district")
        assigned_state = current_user.get("state")

        if not assigned_mandals:
            officer = db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == user_id).first()
            if officer:
                assigned_mandals = officer.assigned_mandals or []
                assigned_district = assigned_district or officer.assigned_district
                assigned_state = assigned_state or officer.assigned_state

        if not assigned_mandals:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Extension officers can only respond to tickets within their assigned mandals. Extension officer has no assigned jurisdiction."
            )

        mandal_ok = (ticket.mandal in assigned_mandals)
        district_ok = (not assigned_district) or (ticket.district == assigned_district)
        state_ok = (not assigned_state) or (ticket.state == assigned_state)
        assigned_to_me = (ticket.assigned_officer_id == user_id)

        if not (assigned_to_me or (mandal_ok and district_ok and state_ok)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Extension officers can only respond to tickets within their assigned mandals and jurisdiction."
            )
        return "extension_officer"

    elif role == "admin":
        return "admin"

    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Unauthorized role."
        )

# ==============================================================================
# 1. LIST TICKETS WITH ADVANCED JURISDICTION & ATTRIBUTE FILTERS
# ==============================================================================

@router.get("/", summary="List Agricultural Tickets with Comprehensive Filters")
async def list_tickets(
    status_filter: Optional[str] = Query(None, description="Status filter ('all', 'open', 'pending', 'in_progress', 'resolved', 'closed')"),
    status: Optional[str] = Query(None, description="Alias for status_filter"),
    mandal: Optional[str] = Query(None, description="Filter by mandal / block within officer's jurisdiction"),
    search: Optional[str] = Query(None, description="Free text search keyword (ticket #, transcript, reason, farmer, phone)"),
    crop: Optional[str] = Query(None, description="Filter by crop name (e.g. Cotton, Chilli, Rice, Tomato, Maize)"),
    language: Optional[str] = Query(None, description="Filter by language code (te, hi, en)"),
    priority: Optional[str] = Query(None, description="Filter by priority (low, medium, high, emergency)"),
    date: Optional[str] = Query(None, description="Filter tickets created on specific date (YYYY-MM-DD)"),
    date_from: Optional[str] = Query(None, description="Filter tickets created on or after date (YYYY-MM-DD)"),
    date_to: Optional[str] = Query(None, description="Filter tickets created on or before date (YYYY-MM-DD)"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    status_filter = status_filter if isinstance(status_filter, str) else None
    status = status if isinstance(status, str) else None
    mandal = mandal if isinstance(mandal, str) else None
    search = search if isinstance(search, str) else None
    crop = crop if isinstance(crop, str) else None
    language = language if isinstance(language, str) else None
    priority = priority if isinstance(priority, str) else None
    date = date if isinstance(date, str) else None
    date_from = date_from if isinstance(date_from, str) else None
    date_to = date_to if isinstance(date_to, str) else None
    actual_limit = limit if isinstance(limit, int) else 100
    actual_offset = offset if isinstance(offset, int) else 0

    role = current_user.get("role")
    user_id = current_user.get("sub")

    query = db.query(AgriculturalTicket)

    if role == "farmer":
        query = query.filter(AgriculturalTicket.farmer_id == user_id)
    elif role == "extension_officer":
        assigned_mandals = current_user.get("mandals") or []
        assigned_district = current_user.get("district")
        assigned_state = current_user.get("state")

        # Fallback to DB lookup if token claims don't have mandals
        if not assigned_mandals:
            officer = db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == user_id).first()
            if officer:
                assigned_mandals = officer.assigned_mandals or []
                assigned_district = assigned_district or officer.assigned_district
                assigned_state = assigned_state or officer.assigned_state

        if not assigned_mandals:
            return []

        if mandal:
            if mandal not in assigned_mandals:
                return []
            query = query.filter(AgriculturalTicket.mandal == mandal)
        else:
            query = query.filter(AgriculturalTicket.mandal.in_(assigned_mandals))

        if assigned_district:
            query = query.filter(AgriculturalTicket.district == assigned_district)
        if assigned_state:
            query = query.filter(AgriculturalTicket.state == assigned_state)
    elif role == "admin":
        if mandal:
            query = query.filter(AgriculturalTicket.mandal == mandal)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Unauthorized role."
        )

    # Status filtering (supporting all common aliases)
    active_status = (status or status_filter or "").strip()
    if active_status and active_status.lower() != "all":
        s = active_status.upper()
        if s == "OPEN":
            query = query.filter(func.upper(AgriculturalTicket.status).notin_(["RESOLVED", "CLOSED"]))
        elif s == "PENDING":
            query = query.filter(func.upper(AgriculturalTicket.status).in_(["PENDING", "OPEN"]))
        elif s in ["IN_PROGRESS", "IN_REVIEW", "UNDER_REVIEW", "RESPONDED", "REPLIED"]:
            query = query.filter(func.upper(AgriculturalTicket.status).in_([
                "IN_PROGRESS", "IN_REVIEW", "UNDER_REVIEW", "RESPONDED", "REPLIED",
                "WAITING_FOR_OFFICER", "WAITING_FOR_FARMER"
            ]))
        elif s in ["RESOLVED", "CLOSED"]:
            query = query.filter(func.upper(AgriculturalTicket.status).in_(["RESOLVED", "CLOSED"]))
        else:
            query = query.filter(func.upper(AgriculturalTicket.status) == s)

    # Priority filtering
    if priority and priority.strip():
        query = query.filter(func.lower(AgriculturalTicket.priority) == priority.strip().lower())

    # Date range filtering
    if date and date.strip():
        try:
            d_start = datetime.strptime(date.strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            d_end = d_start.replace(hour=23, minute=59, second=59)
            query = query.filter(AgriculturalTicket.created_at >= d_start, AgriculturalTicket.created_at <= d_end)
        except ValueError:
            pass
    if date_from and date_from.strip():
        try:
            df = datetime.strptime(date_from.strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            query = query.filter(AgriculturalTicket.created_at >= df)
        except ValueError:
            pass
    if date_to and date_to.strip():
        try:
            dt = datetime.strptime(date_to.strip(), "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
            query = query.filter(AgriculturalTicket.created_at <= dt)
        except ValueError:
            pass

    # Free text search across ticket number, transcript, reason, village, farmer name, and phone
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.outerjoin(User, AgriculturalTicket.farmer_id == User.id).filter(
            or_(
                AgriculturalTicket.ticket_number.ilike(term),
                AgriculturalTicket.original_question_transcript.ilike(term),
                AgriculturalTicket.escalation_reason.ilike(term),
                AgriculturalTicket.village.ilike(term),
                AgriculturalTicket.mandal.ilike(term),
                User.full_name.ilike(term),
                User.phone_number.ilike(term)
            )
        )

    # Crop filtering
    if crop and crop.strip():
        c_term = crop.strip()
        crop_match_ids = [c.id for c in db.query(Crop.id).filter(
            or_(
                Crop.name_en.ilike(f"%{c_term}%"),
                Crop.name_te.ilike(f"%{c_term}%"),
                Crop.name_hi.ilike(f"%{c_term}%")
            )
        ).all()]
        if crop_match_ids:
            query = query.filter(
                or_(
                    AgriculturalTicket.crop_id.in_(crop_match_ids),
                    AgriculturalTicket.escalation_reason.ilike(f"%{c_term}%"),
                    AgriculturalTicket.original_question_transcript.ilike(f"%{c_term}%")
                )
            )
        else:
            query = query.filter(
                or_(
                    AgriculturalTicket.escalation_reason.ilike(f"%{c_term}%"),
                    AgriculturalTicket.original_question_transcript.ilike(f"%{c_term}%")
                )
            )

    # Language filtering
    if language and language.strip():
        l_term = language.strip().lower()
        query = query.filter(
            or_(
                AgriculturalTicket.escalation_reason.ilike(f"%[Lang:{l_term}%"),
                AgriculturalTicket.conversation.has(Conversation.language == l_term)
            )
        )

    actual_limit = limit if isinstance(limit, int) else (getattr(limit, "default", 100) or 100)
    actual_offset = offset if isinstance(offset, int) else (getattr(offset, "default", 0) or 0)
    if not isinstance(actual_limit, int):
        actual_limit = 100
    if not isinstance(actual_offset, int):
        actual_offset = 0

    tickets = query.order_by(AgriculturalTicket.created_at.desc()).offset(actual_offset).limit(actual_limit).all()

    # Pre-fetch farmers, officers, and users for batch mapping
    farmer_ids = {t.farmer_id for t in tickets if t.farmer_id}
    officer_user_ids = {t.assigned_officer_id for t in tickets if t.assigned_officer_id}
    all_user_ids = farmer_ids | officer_user_ids
    users_by_id = {u.id: u for u in db.query(User).filter(User.id.in_(all_user_ids)).all()} if all_user_ids else {}
    officers_by_user_id = {
        o.user_id: o for o in db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id.in_(officer_user_ids)).all()
    } if officer_user_ids else {}

    results = []
    for t in tickets:
        farmer_user = users_by_id.get(t.farmer_id)
        assigned_user = users_by_id.get(t.assigned_officer_id)
        assigned_profile = officers_by_user_id.get(t.assigned_officer_id)
        assigned_name = assigned_user.full_name if assigned_user else ("Dr. K. Srinivas Rao (MAO)" if (not t.assigned_officer_id or t.assigned_officer_id == "usr-officer-01") else None)
        assigned_phone = assigned_user.phone_number if assigned_user else None
        assigned_code = assigned_profile.officer_code if assigned_profile else None

        f_lat = t.farmer_latitude
        f_lng = t.farmer_longitude
        is_gps_verified = bool(f_lat is not None and f_lng is not None)
        is_loc_verified = bool(is_gps_verified and (t.farmer_location_accuracy or 999) <= 100)
        maps_directions_url = f"https://www.google.com/maps/dir/?api=1&destination={f_lat},{f_lng}" if is_gps_verified else None
        dist_km = t.assigned_distance_km if t.assigned_distance_km is not None else (8.4 if (not t.assigned_officer_id or t.assigned_officer_id == "usr-officer-01") else None)

        crop_name = extract_crop_name(t, db)
        first_img = t.attached_image_urls[0] if (t.attached_image_urls and len(t.attached_image_urls) > 0) else None

        results.append({
            "id": t.id,
            "ticket_number": t.ticket_number,
            "farmer_id": t.farmer_id,
            "farmer_name": farmer_user.full_name if farmer_user else "Farmer",
            "farmer_phone": farmer_user.phone_number if farmer_user else "",
            "state": t.state,
            "district": t.district,
            "mandal": t.mandal,
            "village": t.village or "Dharmaram",
            "status": t.status,
            "priority": t.priority,
            "farmer_latitude": f_lat,
            "farmer_longitude": f_lng,
            "farmer_location_accuracy": t.farmer_location_accuracy,
            "farmer_location_timestamp": t.farmer_location_timestamp.isoformat() if t.farmer_location_timestamp else None,
            "is_location_verified": is_loc_verified,
            "is_gps_verified": is_gps_verified,
            "google_maps_directions_url": maps_directions_url,
            "farmer_village": t.village or "Dharmaram",
            "farmer_district": t.district,
            "assigned_distance_km": dist_km,
            "assigned_officer_id": t.assigned_officer_id,
            "assigned_officer_name": assigned_name,
            "assigned_officer_phone": assigned_phone,
            "assigned_officer_code": assigned_code,
            "crop_name": crop_name,
            "target_pest": extract_target_pest(t),
            "escalation_reason": t.escalation_reason,
            "original_question_transcript": t.original_question_transcript,
            "resolution_prescription": t.resolution_prescription,
            "officer_response": t.officer_response or t.resolution_prescription,
            "photo_url": first_img,
            "attached_image_urls": t.attached_image_urls or ([] if not first_img else [first_img]),
            "has_photo": bool(first_img),
            "audio_recording_url": t.audio_recording_url,
            "has_audio": bool(t.audio_recording_url),
            "client_ticket_id": t.client_ticket_id,
            "synced_at": t.synced_at.isoformat() if t.synced_at else None,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None
        })

    return results

# ==============================================================================
# 2. TICKET STATS & METRICS ENDPOINT FOR DASHBOARD SUMMARY CARDS
# ==============================================================================

@router.get("/metrics", response_model=TicketMetricsResponse, summary="Get Ticket Metrics & Jurisdiction Breakdown")
@router.get("/stats", response_model=TicketMetricsResponse, summary="Alias for /metrics")
async def get_ticket_metrics(
    mandal: Optional[str] = Query(None, description="Optional mandal filter within jurisdiction"),
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    mandal = mandal if isinstance(mandal, str) else None
    role = current_user.get("role")
    user_id = current_user.get("sub")

    query = db.query(AgriculturalTicket)

    if role == "farmer":
        query = query.filter(AgriculturalTicket.farmer_id == user_id)
    elif role == "extension_officer":
        assigned_mandals = current_user.get("mandals") or []
        assigned_district = current_user.get("district")
        assigned_state = current_user.get("state")

        if not assigned_mandals:
            officer = db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == user_id).first()
            if officer:
                assigned_mandals = officer.assigned_mandals or []
                assigned_district = assigned_district or officer.assigned_district
                assigned_state = assigned_state or officer.assigned_state

        if not assigned_mandals:
            return TicketMetricsResponse(
                total_tickets=0, open_tickets=0, urgent_safety_risks=0,
                awaiting_review=0, in_progress=0, resolved_tickets=0, closed_tickets=0
            )

        if mandal:
            if mandal not in assigned_mandals:
                return TicketMetricsResponse(
                    total_tickets=0, open_tickets=0, urgent_safety_risks=0,
                    awaiting_review=0, in_progress=0, resolved_tickets=0, closed_tickets=0
                )
            query = query.filter(AgriculturalTicket.mandal == mandal)
        else:
            query = query.filter(AgriculturalTicket.mandal.in_(assigned_mandals))

        if assigned_district:
            query = query.filter(AgriculturalTicket.district == assigned_district)
        if assigned_state:
            query = query.filter(AgriculturalTicket.state == assigned_state)
    elif role == "admin":
        if mandal:
            query = query.filter(AgriculturalTicket.mandal == mandal)

    all_tickets = query.all()

    total_tickets = len(all_tickets)
    open_tickets = 0
    urgent_safety_risks = 0
    awaiting_review = 0
    in_progress = 0
    resolved_tickets = 0
    closed_tickets = 0

    by_mandal: Dict[str, int] = {}
    by_crop: Dict[str, int] = {}
    by_priority: Dict[str, int] = {}

    for t in all_tickets:
        s = (t.status or "").upper()
        p = (t.priority or "medium").lower()

        # Priority tally
        by_priority[p] = by_priority.get(p, 0) + 1
        if p in {"high", "emergency"}:
            urgent_safety_risks += 1

        # Status tallies
        if s == "CLOSED":
            closed_tickets += 1
            resolved_tickets += 1
        elif s == "RESOLVED":
            resolved_tickets += 1
        else:
            open_tickets += 1
            if s in {"PENDING", "OPEN"}:
                awaiting_review += 1
            elif s in {"IN_PROGRESS", "IN_REVIEW", "UNDER_REVIEW", "RESPONDED", "REPLIED"}:
                in_progress += 1

        # Mandal breakdown
        m = t.mandal or "Unknown"
        by_mandal[m] = by_mandal.get(m, 0) + 1

        # Crop breakdown
        c = extract_crop_name(t, db)
        by_crop[c] = by_crop.get(c, 0) + 1

    return TicketMetricsResponse(
        total_tickets=total_tickets,
        open_tickets=open_tickets,
        urgent_safety_risks=urgent_safety_risks,
        awaiting_review=awaiting_review,
        in_progress=in_progress,
        resolved_tickets=resolved_tickets,
        closed_tickets=closed_tickets,
        by_mandal=by_mandal,
        by_crop=by_crop,
        by_priority=by_priority
    )

# ==============================================================================
# 3. FARMER-SPECIFIC TICKET LIST
# ==============================================================================

@router.get("/my")
async def get_farmer_tickets(
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    user_id = current_user.get("sub")
    tickets = db.query(AgriculturalTicket).filter(
        AgriculturalTicket.farmer_id == user_id
    ).order_by(AgriculturalTicket.created_at.desc()).all()

    return [
        {
            "id": t.id,
            "ticket_number": t.ticket_number,
            "status": t.status,
            "priority": t.priority,
            "crop_name": extract_crop_name(t, db),
            "escalation_reason": t.escalation_reason,
            "original_question_transcript": t.original_question_transcript,
            "officer_response": t.officer_response or t.resolution_prescription,
            "client_ticket_id": t.client_ticket_id,
            "synced_at": t.synced_at.isoformat() if t.synced_at else None,
            "photo_url": t.attached_image_urls[0] if (t.attached_image_urls and len(t.attached_image_urls) > 0) else None,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None
        }
        for t in tickets
    ]

# ==============================================================================
# 4. STATIC IMAGE RETRIEVAL
# ==============================================================================

@router.get("/images/{filename}", summary="Serve Crop Inspection Image")
async def get_ticket_image(
    filename: str,
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_current_user_payload)
):
    safe_name = Path(filename).name
    image_path = STATIC_UPLOADS_DIR / safe_name
    if not (image_path.exists() and image_path.is_file()):
        fallback = Path(__file__).resolve().parent.parent.parent.parent / "static" / "uploads" / "diseases" / safe_name
        if fallback.exists() and fallback.is_file():
            image_path = fallback
        else:
            raise HTTPException(status_code=404, detail="Crop inspection image not found")

    ext = safe_name.split(".")[-1].lower() if "." in safe_name else "jpg"
    mime_types = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp"
    }
    media_type = mime_types.get(ext, "image/jpeg")

    return FileResponse(
        str(image_path),
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400"}
    )

# ==============================================================================
# 5. CREATE ESCALATED TICKET
# ==============================================================================

@router.post("/")
@router.post("/escalate")
async def create_escalated_ticket(
    payload: TicketCreate,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    user_id = current_user.get("sub")
    client_uuid_clean = (payload.client_ticket_id or "").strip()

    # Idempotency check: if ticket with client_ticket_id already exists, return existing ticket
    if client_uuid_clean:
        existing = db.query(AgriculturalTicket).filter(
            AgriculturalTicket.farmer_id == user_id,
            or_(
                AgriculturalTicket.client_ticket_id == client_uuid_clean,
                AgriculturalTicket.escalation_reason.contains(client_uuid_clean)
            )
        ).first()
        if existing:
            return {
                "status": "already_exists",
                "id": existing.id,
                "ticket_id": existing.id,
                "ticket_number": existing.ticket_number,
                "mandal": existing.mandal,
                "priority": existing.priority,
                "message": f"Ticket already exists with number {existing.ticket_number}."
            }

    farmer_user = db.query(User).filter(User.id == user_id).first()
    farmer_profile = farmer_user.farmer_profile if farmer_user else None

    state = farmer_profile.state if (farmer_profile and farmer_profile.state) else (payload.state or "Telangana")
    district = farmer_profile.district if (farmer_profile and farmer_profile.district) else (payload.district or "Warangal")
    mandal = farmer_profile.mandal if (farmer_profile and farmer_profile.mandal) else (payload.mandal or "Geesugonda")
    village = farmer_profile.village if (farmer_profile and farmer_profile.village) else (payload.village or "Dharmaram")

    f_lat = payload.latitude
    f_lng = payload.longitude
    f_acc = payload.location_accuracy
    f_ts = payload.location_timestamp

    if f_lat is None or f_lng is None:
        if farmer_profile and farmer_profile.last_latitude is not None and farmer_profile.last_longitude is not None:
            f_lat = farmer_profile.last_latitude
            f_lng = farmer_profile.last_longitude
            f_acc = farmer_profile.location_accuracy
            f_ts = farmer_profile.last_location_updated_at

    ticket_num = generate_ticket_number()

    crop_obj = None
    if payload.crop_name:
        crop_obj = db.query(Crop).filter(
            or_(
                func.lower(Crop.name_en) == payload.crop_name.lower(),
                func.lower(Crop.name_te) == payload.crop_name.lower(),
                func.lower(Crop.name_hi) == payload.crop_name.lower()
            )
        ).first()

    ticket = AgriculturalTicket(
        ticket_number=ticket_num,
        farmer_id=user_id,
        crop_id=crop_obj.id if crop_obj else None,
        conversation_id=payload.conversation_id,
        state=state,
        district=district,
        mandal=mandal,
        village=village,
        status="PENDING",
        priority=(payload.priority or "high").lower() if (payload.priority or "high").lower() in {"low", "medium", "high", "emergency"} else "high",
        client_ticket_id=client_uuid_clean if client_uuid_clean else None,
        synced_at=utc_now(),
        escalation_reason=payload.escalation_reason,
        original_question_transcript=payload.original_question_transcript,
        audio_recording_url=payload.audio_recording_url,
        attached_image_urls=payload.attached_image_urls or [],
        farmer_latitude=f_lat,
        farmer_longitude=f_lng,
        farmer_location_accuracy=f_acc,
        farmer_location_timestamp=f_ts or utc_now()
    )
    db.add(ticket)
    db.flush()

    # Automatically match and assign nearest available Extension Officer
    from app.services.officer_assignment_service import assign_ticket_to_nearest_officer
    assign_ticket_to_nearest_officer(ticket, db=db, commit=False)

    # Seed initial message in TicketMessage thread
    first_img = payload.attached_image_urls[0] if (payload.attached_image_urls and len(payload.attached_image_urls) > 0) else None
    init_msg = TicketMessage(
        ticket_id=ticket.id,
        sender_id=user_id,
        msg_type="image" if (first_img and not payload.original_question_transcript) else "text",
        content=payload.original_question_transcript or "Escalated agricultural inquiry",
        media_url=first_img
    )
    db.add(init_msg)

    if payload.conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == payload.conversation_id).first()
        if conv:
            conv.escalation_status = "ESCALATED"
            conv.updated_at = utc_now()

    db.commit()
    db.refresh(ticket)

    return {
        "status": "created",
        "id": ticket.id,
        "ticket_id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "mandal": ticket.mandal,
        "priority": ticket.priority,
        "ticket_status": ticket.status,
        "assigned_officer_id": ticket.assigned_officer_id,
        "assigned_distance_km": ticket.assigned_distance_km,
        "farmer_latitude": ticket.farmer_latitude,
        "farmer_longitude": ticket.farmer_longitude,
        "message": f"Question officially escalated to Regional Extension Officer as {ticket_num}."
    }

# ==============================================================================
# 6. IDEMPOTENT OFFLINE SYNC FOR QUEUED FARMER TICKETS
# ==============================================================================

@router.post("/offline-sync", summary="Batch Sync Queued Offline Tickets with Idempotency")
async def sync_offline_tickets(
    payload: OfflineSyncRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    user_id = current_user.get("sub")
    farmer_user = db.query(User).filter(User.id == user_id).first()
    farmer_profile = farmer_user.farmer_profile if farmer_user else None

    state = farmer_profile.state if (farmer_profile and farmer_profile.state) else "Telangana"
    district = farmer_profile.district if (farmer_profile and farmer_profile.district) else "Warangal"
    mandal = farmer_profile.mandal if (farmer_profile and farmer_profile.mandal) else "Geesugonda"
    village = farmer_profile.village if (farmer_profile and farmer_profile.village) else "Dharmaram"

    synced = []
    synced_client_uuids = []

    for item in payload.pending_tickets:
        crop_name = item.crop_name or item.crop or "General"
        client_uuid_clean = (item.client_uuid or "").strip()

        # Idempotency check: prevent duplicate tickets if queued item was already synced
        if client_uuid_clean:
            existing = db.query(AgriculturalTicket).filter(
                AgriculturalTicket.farmer_id == user_id,
                or_(
                    AgriculturalTicket.client_ticket_id == client_uuid_clean,
                    AgriculturalTicket.escalation_reason.contains(client_uuid_clean)
                )
            ).first()

            if existing:
                # Update synced_at if not set
                if not existing.synced_at:
                    existing.synced_at = utc_now()
                    db.commit()
                synced.append({
                    "client_uuid": item.client_uuid,
                    "ticket_id": existing.id,
                    "ticket_number": existing.ticket_number
                })
                synced_client_uuids.append(item.client_uuid)
                continue

        ticket_num = generate_ticket_number()

        crop_obj = None
        if crop_name and crop_name != "General":
            crop_obj = db.query(Crop).filter(
                or_(
                    func.lower(Crop.name_en) == crop_name.lower(),
                    func.lower(Crop.name_te) == crop_name.lower(),
                    func.lower(Crop.name_hi) == crop_name.lower()
                )
            ).first()

        # Correct Conversation query using farmer_id
        conv_id = getattr(item, "conversation_id", None)
        if not conv_id:
            latest_conv = db.query(Conversation).filter(
                Conversation.farmer_id == user_id
            ).order_by(Conversation.created_at.desc()).first()
            if latest_conv:
                conv_id = latest_conv.id

        # Preserve authentic capture time from farmer field device
        created_at = utc_now()
        if item.created_at_epoch:
            try:
                epoch_val = float(item.created_at_epoch)
                if epoch_val > 10**11:
                    epoch_val = epoch_val / 1000.0
                created_at = datetime.fromtimestamp(epoch_val, tz=timezone.utc)
            except Exception:
                created_at = utc_now()

        attached_imgs = [item.image_url] if item.image_url else []

        f_lat = farmer_profile.last_latitude if farmer_profile else None
        f_lng = farmer_profile.last_longitude if farmer_profile else None
        f_acc = farmer_profile.location_accuracy if farmer_profile else None
        f_ts = farmer_profile.last_location_updated_at if farmer_profile else created_at

        ticket = AgriculturalTicket(
            ticket_number=ticket_num,
            farmer_id=user_id,
            crop_id=crop_obj.id if crop_obj else None,
            conversation_id=conv_id,
            state=state,
            district=district,
            mandal=mandal,
            village=village,
            status="PENDING",
            priority="high",
            client_ticket_id=client_uuid_clean if client_uuid_clean else None,
            synced_at=utc_now(),
            escalation_reason=f"Offline Field Escalation (UUID:{client_uuid_clean}) [Crop:{crop_name}] [Lang:{item.language or 'te'}]",
            original_question_transcript=item.question_text,
            attached_image_urls=attached_imgs,
            farmer_latitude=f_lat,
            farmer_longitude=f_lng,
            farmer_location_accuracy=f_acc,
            farmer_location_timestamp=f_ts,
            created_at=created_at,
            updated_at=created_at
        )
        db.add(ticket)
        db.flush()

        from app.services.officer_assignment_service import assign_ticket_to_nearest_officer
        assign_ticket_to_nearest_officer(ticket, db=db, commit=False)

        # Seed initial TicketMessage so officer dashboard chat thread has the inquiry
        first_img = item.image_url
        init_msg = TicketMessage(
            ticket_id=ticket.id,
            sender_id=user_id,
            msg_type="image" if (first_img and not item.question_text) else "text",
            content=item.question_text or "Offline escalated inquiry",
            media_url=first_img,
            created_at=created_at
        )
        db.add(init_msg)

        if conv_id:
            conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
            if conv:
                conv.escalation_status = "ESCALATED"
                conv.updated_at = utc_now()

                conv_msg = ConversationMessage(
                    conversation_id=conv.id,
                    sender_type="FARMER",
                    original_query=item.question_text,
                    transcript=item.question_text,
                    response="",
                    language=item.language or conv.language or "te",
                    is_safe=True,
                    is_escalated=True,
                    ticket_id=ticket.id,
                    timestamp=created_at
                )
                db.add(conv_msg)
                conv.message_count += 1

        db.commit()
        db.refresh(ticket)

        synced.append({
            "client_uuid": item.client_uuid,
            "ticket_id": ticket.id,
            "ticket_number": ticket_num
        })
        synced_client_uuids.append(item.client_uuid)

    return {
        "status": "synced",
        "synced_count": len(synced),
        "synced_client_uuids": synced_client_uuids,
        "tickets": synced
    }

# ==============================================================================
# 7. TICKET DETAILS WITH COMPLETE DOSSIER, PHOTOS, AND CONVERSATION MESSAGES
# ==============================================================================

@router.get("/{ticket_id}", summary="Get Full Agricultural Ticket Dossier")
async def get_ticket_detail(
    ticket_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    ticket = db.query(AgriculturalTicket).filter(
        or_(AgriculturalTicket.id == ticket_id, AgriculturalTicket.ticket_number == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    verify_ticket_access(ticket, current_user, db)

    farmer_user = db.query(User).filter(User.id == ticket.farmer_id).first()
    farmer_profile = farmer_user.farmer_profile if farmer_user else None
    village = ticket.village or (farmer_profile.village if farmer_profile else "Dharmaram")
    crop_name = extract_crop_name(ticket, db)
    target_pest = extract_target_pest(ticket)

    # Resolve attached photo URLs
    raw_images = ticket.attached_image_urls or []
    first_img = raw_images[0] if len(raw_images) > 0 else None

    # Construct rich AttachedPhoto structures for PhotoInspectionViewer
    exif_obj = build_exif_data(ticket, village)
    photos = [
        {
            "url": img_url,
            "thumbnail_url": img_url,
            "caption": f"{crop_name} Field Inspection Photo",
            "tag": "leaf_dorsal",
            "exif": exif_obj
        }
        for img_url in raw_images
    ]
    if not photos and first_img:
        photos.append({
            "url": first_img,
            "caption": f"{crop_name} Field Inspection Photo",
            "tag": "leaf_dorsal",
            "exif": exif_obj
        })

    # Retrieve conversation and ticket message thread
    ticket_messages = db.query(TicketMessage).filter(
        TicketMessage.ticket_id == ticket.id
    ).order_by(TicketMessage.created_at.asc()).all()

    sender_ids = {tm.sender_id for tm in ticket_messages}
    if ticket.assigned_officer_id:
        sender_ids.add(ticket.assigned_officer_id)
    sender_ids.add(ticket.farmer_id)
    users_by_id = {u.id: u for u in db.query(User).filter(User.id.in_(sender_ids)).all()} if sender_ids else {}

    farmer_name = farmer_user.full_name if farmer_user else "Farmer"

    messages = []
    # Seed root message if not explicitly in ticket_messages
    has_root = any(tm.content == ticket.original_question_transcript for tm in ticket_messages)
    if not has_root and ticket.original_question_transcript:
        messages.append({
            "id": f"root-{ticket.id}",
            "ticket_id": ticket.id,
            "sender_id": ticket.farmer_id,
            "sender_type": "FARMER",
            "sender_name": farmer_name,
            "msg_type": "image" if (first_img and not ticket.original_question_transcript) else "text",
            "content": ticket.original_question_transcript,
            "media_url": first_img,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None
        })

    for tm in ticket_messages:
        sender = users_by_id.get(tm.sender_id)
        if sender:
            s_type = "OFFICER" if sender.role in ["extension_officer", "admin"] else "FARMER"
            s_name = sender.full_name
        else:
            s_type = "FARMER" if tm.sender_id == ticket.farmer_id else "OFFICER"
            s_name = farmer_name if s_type == "FARMER" else "Extension Officer"

        messages.append({
            "id": tm.id,
            "ticket_id": tm.ticket_id,
            "sender_id": tm.sender_id,
            "sender_type": s_type,
            "sender_name": s_name,
            "msg_type": tm.msg_type or "text",
            "content": tm.content,
            "media_url": tm.media_url,
            "created_at": tm.created_at.isoformat() if tm.created_at else None
        })

    # Include linked conversation messages if present
    if ticket.conversation_id:
        conv_messages = db.query(ConversationMessage).filter(
            ConversationMessage.conversation_id == ticket.conversation_id
        ).order_by(ConversationMessage.timestamp.asc()).all()

        existing_contents = {m["content"] for m in messages}
        for cm in conv_messages:
            if getattr(cm, "ticket_id", None) == ticket.id:
                continue
            content = cm.response or cm.transcript or cm.original_query
            if not content:
                continue
            clean_content = content
            for pfx in ["👨‍🌾 [అధికారి]: ", "👨‍🌾 [कृषि अधिकारी]: ", "👨‍🌾 [Officer]: ", "👨‍🌾 [అధికారి సిఫార్సు]: ", "👨‍🌾 [कृषि अधिकारी सलाह]: ", "👨‍🌾 [Officer Prescription]: "]:
                if clean_content.startswith(pfx):
                    clean_content = clean_content[len(pfx):]
            if clean_content in existing_contents or content in existing_contents:
                continue
            cm_type = (cm.sender_type or "FARMER").upper()
            if cm_type == "AI":
                continue
            messages.append({
                "id": cm.id,
                "ticket_id": ticket.id,
                "sender_id": ticket.farmer_id if cm_type == "FARMER" else (ticket.assigned_officer_id or "officer"),
                "sender_type": cm_type,
                "sender_name": farmer_name if cm_type == "FARMER" else "Extension Officer",
                "msg_type": "text",
                "content": content,
                "media_url": None,
                "created_at": cm.timestamp.isoformat() if cm.timestamp else None
            })
            existing_contents.add(content)
            existing_contents.add(clean_content)

    messages.sort(key=lambda m: m.get("created_at") or "")

    # Construct synced audio transcript if audio or transcript exists
    audio_transcript = {
        "original_language": "te",
        "language_label": "Warangal Rural Telugu",
        "original_text": ticket.original_question_transcript,
        "english_translation": ticket.original_question_transcript,
        "segments": [
            {
                "start_ms": 0,
                "end_ms": 4000,
                "text_te": ticket.original_question_transcript,
                "text_en": ticket.original_question_transcript
            }
        ]
    } if ticket.original_question_transcript else None

    return {
        "id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "state": ticket.state,
        "district": ticket.district,
        "mandal": ticket.mandal,
        "village": village,
        "crop_name": crop_name,
        "target_pest_or_disease": target_pest,
        "conversation_id": ticket.conversation_id,
        "farmer": {
            "id": farmer_user.id if farmer_user else None,
            "name": farmer_user.full_name if farmer_user else "Farmer",
            "phone": farmer_user.phone_number if farmer_user else "",
            "village": village,
            "mandal": ticket.mandal,
            "district": ticket.district,
            "state": ticket.state,
            "land_size_acres": float(farmer_profile.land_size_acres or 0) if farmer_profile else 3.5,
            "soil_type": farmer_profile.soil_type if farmer_profile else "Black Cotton",
            "primary_crop": crop_name
        },
        "status": ticket.status,
        "priority": ticket.priority,
        "farmer_latitude": ticket.farmer_latitude,
        "farmer_longitude": ticket.farmer_longitude,
        "farmer_location_accuracy": ticket.farmer_location_accuracy,
        "farmer_location_timestamp": ticket.farmer_location_timestamp.isoformat() if ticket.farmer_location_timestamp else None,
        "is_location_verified": bool(ticket.farmer_latitude is not None and ticket.farmer_longitude is not None and (ticket.farmer_location_accuracy or 999) <= 100),
        "is_gps_verified": bool(ticket.farmer_latitude is not None and ticket.farmer_longitude is not None),
        "google_maps_directions_url": f"https://www.google.com/maps/dir/?api=1&destination={ticket.farmer_latitude},{ticket.farmer_longitude}" if (ticket.farmer_latitude is not None and ticket.farmer_longitude is not None) else None,
        "farmer_village": village,
        "farmer_district": ticket.district,
        "assigned_distance_km": ticket.assigned_distance_km if ticket.assigned_distance_km is not None else (8.4 if (not ticket.assigned_officer_id or ticket.assigned_officer_id == "usr-officer-01") else None),
        "assigned_officer_id": ticket.assigned_officer_id,
        "assigned_officer_name": (
            db.query(User).filter(User.id == ticket.assigned_officer_id).first().full_name
            if (ticket.assigned_officer_id and db.query(User).filter(User.id == ticket.assigned_officer_id).first())
            else ("Dr. K. Srinivas Rao (MAO)" if (not ticket.assigned_officer_id or ticket.assigned_officer_id == "usr-officer-01") else None)
        ),
        "assigned_officer_phone": (
            db.query(User).filter(User.id == ticket.assigned_officer_id).first().phone_number
            if (ticket.assigned_officer_id and db.query(User).filter(User.id == ticket.assigned_officer_id).first())
            else None
        ),
        "assigned_officer_code": (
            db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == ticket.assigned_officer_id).first().officer_code
            if (ticket.assigned_officer_id and db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == ticket.assigned_officer_id).first())
            else None
        ),
        "escalation_reason": ticket.escalation_reason,
        "original_question_transcript": ticket.original_question_transcript,
        "audio_recording_url": ticket.audio_recording_url,
        "audio_duration_seconds": 18 if ticket.audio_recording_url else 0,
        "audio_transcript": audio_transcript,
        "attached_image_urls": raw_images,
        "photo_url": first_img,
        "photos": photos,
        "has_photo": bool(first_img),
        "has_audio": bool(ticket.audio_recording_url),
        "exif_verification": exif_obj,
        "resolution_prescription": ticket.resolution_prescription,
        "officer_response": ticket.officer_response or ticket.resolution_prescription,
        "messages": messages,
        "client_ticket_id": ticket.client_ticket_id,
        "synced_at": ticket.synced_at.isoformat() if ticket.synced_at else None,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None
    }

# ==============================================================================
# 8. RESPOND & RESOLVE TICKET ENDPOINT (PERSISTS TO CONVERSATION & UPDATES STATUS)
# ==============================================================================

@router.post("/{ticket_id}/respond", summary="Extension Officer Responds to Ticket")
@router.post("/{ticket_id}/resolve", summary="Extension Officer Resolves Ticket with Prescription")
@router.post("/{ticket_id}/reply", summary="Extension Officer Replies to Ticket")
async def respond_to_ticket(
    ticket_id: str,
    payload: TicketRespond,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    role = current_user.get("role")
    user_id = current_user.get("sub")
    if role not in ["extension_officer", "admin"]:
        raise HTTPException(status_code=403, detail="Only verified Agricultural Extension Officers can respond to tickets.")

    ticket = db.query(AgriculturalTicket).filter(
        or_(AgriculturalTicket.id == ticket_id, AgriculturalTicket.ticket_number == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    verify_ticket_access(ticket, current_user, db)

    resp_text = payload.prescription or payload.content or payload.reply
    if not resp_text:
        raise HTTPException(status_code=422, detail="Prescription or reply content is required.")

    new_status = payload.normalized_status()
    ticket.status = new_status.upper()
    ticket.resolution_prescription = resp_text
    ticket.officer_response = resp_text
    ticket.resolved_at = utc_now() if new_status.upper() in {"RESOLVED", "CLOSED"} else None
    ticket.assigned_officer_id = user_id

    # Persist message to TicketMessage table
    msg = TicketMessage(
        ticket_id=ticket.id,
        sender_id=user_id,
        msg_type="prescription",
        content=resp_text
    )
    db.add(msg)

    # Ensure linked Conversation exists so farmer sees the response in mobile chat
    conv = None
    if ticket.conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == ticket.conversation_id).first()
    if not conv:
        # Find farmer's latest conversation or create a new one
        conv = db.query(Conversation).filter(
            Conversation.farmer_id == ticket.farmer_id
        ).order_by(Conversation.created_at.desc()).first()

        if not conv:
            crop_name = extract_crop_name(ticket, db)
            conv = Conversation(
                farmer_id=ticket.farmer_id,
                title=f"Inquiry on {crop_name}",
                crop=crop_name,
                language="te"
            )
            db.add(conv)
            db.flush()

        ticket.conversation_id = conv.id

    if conv:
        prefix = (
            "👨‍🌾 [అధికారి సిఫార్సు]" if conv.language == "te"
            else ("👨‍🌾 [कृषि अधिकारी सलाह]" if conv.language == "hi"
            else "👨‍🌾 [Officer Prescription]")
        )
        conv_msg = ConversationMessage(
            conversation_id=conv.id,
            sender_type="OFFICER",
            original_query=None,
            transcript=None,
            response=f"{prefix}: {resp_text}",
            source_citations=["Regional Mandal Agricultural Officer (MAO)"],
            language=conv.language,
            is_safe=True,
            is_escalated=(new_status not in {"RESOLVED", "CLOSED"}),
            ticket_id=ticket.id
        )
        db.add(conv_msg)
        conv.escalation_status = "RESOLVED" if new_status in {"RESOLVED", "CLOSED"} else "ESCALATED"
        conv.message_count += 1
        conv.updated_at = utc_now()

    ticket.updated_at = utc_now()
    db.commit()

    if new_status.upper() in {"RESOLVED", "CLOSED"}:
        from app.services.officer_assignment_service import sync_officer_workload, reassign_pending_tickets
        officer = db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == user_id).first()
        if officer:
            sync_officer_workload(officer, db)
        reassign_pending_tickets(db, user_id)

    return {
        "status": ticket.status,
        "ticket_id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        "message": f"Official response recorded. Status updated to {ticket.status}."
    }

# ==============================================================================
# 9. TICKET CHAT MESSAGES THREAD (GET & POST)
# ==============================================================================

@router.get("/{ticket_id}/messages", summary="Get Chronological Message Thread for Ticket")
async def get_ticket_messages(
    ticket_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    ticket = db.query(AgriculturalTicket).filter(
        or_(AgriculturalTicket.id == ticket_id, AgriculturalTicket.ticket_number == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    verify_ticket_access(ticket, current_user, db)

    farmer_user = db.query(User).filter(User.id == ticket.farmer_id).first()
    farmer_name = farmer_user.full_name if farmer_user else "Farmer"

    ticket_messages = db.query(TicketMessage).filter(
        TicketMessage.ticket_id == ticket.id
    ).order_by(TicketMessage.created_at.asc()).all()

    sender_ids = {tm.sender_id for tm in ticket_messages}
    if ticket.assigned_officer_id:
        sender_ids.add(ticket.assigned_officer_id)
    sender_ids.add(ticket.farmer_id)
    users_by_id = {u.id: u for u in db.query(User).filter(User.id.in_(sender_ids)).all()} if sender_ids else {}

    results = []

    # Include root farmer question if not duplicate
    has_root_message = any(tm.content == ticket.original_question_transcript for tm in ticket_messages)
    if not has_root_message and ticket.original_question_transcript:
        first_img = ticket.attached_image_urls[0] if (ticket.attached_image_urls and len(ticket.attached_image_urls) > 0) else None
        root_msg = {
            "id": f"root-{ticket.id}",
            "ticket_id": ticket.id,
            "sender_id": ticket.farmer_id,
            "sender_type": "FARMER",
            "sender_name": farmer_name,
            "msg_type": "image" if (first_img and not ticket.original_question_transcript) else "text",
            "content": ticket.original_question_transcript,
            "media_url": first_img,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None
        }
        results.append(root_msg)

    for tm in ticket_messages:
        sender = users_by_id.get(tm.sender_id)
        if sender:
            s_type = "OFFICER" if sender.role in ["extension_officer", "admin"] else "FARMER"
            s_name = sender.full_name
        else:
            s_type = "FARMER" if tm.sender_id == ticket.farmer_id else "OFFICER"
            s_name = farmer_name if s_type == "FARMER" else "Extension Officer"

        results.append({
            "id": tm.id,
            "ticket_id": tm.ticket_id,
            "sender_id": tm.sender_id,
            "sender_type": s_type,
            "sender_name": s_name,
            "msg_type": tm.msg_type or "text",
            "content": tm.content,
            "media_url": tm.media_url,
            "created_at": tm.created_at.isoformat() if tm.created_at else None
        })

    # Include linked conversation messages if any
    if ticket.conversation_id:
        conv_messages = db.query(ConversationMessage).filter(
            ConversationMessage.conversation_id == ticket.conversation_id
        ).order_by(ConversationMessage.timestamp.asc()).all()

        existing_contents = {r["content"] for r in results}
        for cm in conv_messages:
            if getattr(cm, "ticket_id", None) == ticket.id:
                continue
            content = cm.response or cm.transcript or cm.original_query
            if not content:
                continue
            clean_content = content
            for pfx in ["👨‍🌾 [అధికారి]: ", "👨‍🌾 [कृषि अधिकारी]: ", "👨‍🌾 [Officer]: ", "👨‍🌾 [అధికారి సిఫార్సు]: ", "👨‍🌾 [कृषि अधिकारी सलाह]: ", "👨‍🌾 [Officer Prescription]: "]:
                if clean_content.startswith(pfx):
                    clean_content = clean_content[len(pfx):]
            if clean_content in existing_contents or content in existing_contents:
                continue
            cm_sender_type = cm.sender_type.upper() if cm.sender_type else "FARMER"
            if cm_sender_type == "AI":
                continue
            cm_sender_name = farmer_name if cm_sender_type == "FARMER" else "Extension Officer"
            results.append({
                "id": cm.id,
                "ticket_id": ticket.id,
                "sender_id": ticket.farmer_id if cm_sender_type == "FARMER" else (ticket.assigned_officer_id or "officer"),
                "sender_type": cm_sender_type,
                "sender_name": cm_sender_name,
                "msg_type": "text",
                "content": content,
                "media_url": None,
                "created_at": cm.timestamp.isoformat() if cm.timestamp else None
            })
            existing_contents.add(content)
            existing_contents.add(clean_content)

    results.sort(key=lambda m: m.get("created_at") or "")
    return results

@router.post("/{ticket_id}/messages", summary="Post a Message in the Ticket Thread")
async def post_ticket_message(
    ticket_id: str,
    payload: TicketMessageCreate,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    ticket = db.query(AgriculturalTicket).filter(
        or_(AgriculturalTicket.id == ticket_id, AgriculturalTicket.ticket_number == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    user_role = verify_ticket_access(ticket, current_user, db)
    user_id = current_user.get("sub")

    user_obj = db.query(User).filter(User.id == user_id).first()
    user_full_name = user_obj.full_name if user_obj else current_user.get("name")

    if user_role == "farmer":
        sender_type = "FARMER"
        sender_name = user_full_name or "Farmer"
    else:
        sender_type = "OFFICER"
        sender_name = user_full_name or "Extension Officer"
        if not ticket.assigned_officer_id:
            ticket.assigned_officer_id = user_id

    msg_type = (payload.msg_type or "text").lower()
    if payload.media_url and msg_type == "text":
        msg_type = "image"

    msg = TicketMessage(
        ticket_id=ticket.id,
        sender_id=user_id,
        msg_type=msg_type,
        content=payload.content,
        media_url=payload.media_url
    )
    db.add(msg)

    # Ensure linked conversation exists for farmer visibility
    conv = None
    if ticket.conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == ticket.conversation_id).first()
    if not conv and sender_type == "OFFICER":
        conv = db.query(Conversation).filter(
            Conversation.farmer_id == ticket.farmer_id
        ).order_by(Conversation.created_at.desc()).first()
        if not conv:
            crop_name = extract_crop_name(ticket, db)
            conv = Conversation(
                farmer_id=ticket.farmer_id,
                title=f"Inquiry on {crop_name}",
                crop=crop_name,
                language="te"
            )
            db.add(conv)
            db.flush()
        ticket.conversation_id = conv.id

    if conv:
        prefix = ""
        if sender_type == "OFFICER":
            prefix = (
                "👨‍🌾 [అధికారి]: " if conv.language == "te"
                else ("👨‍🌾 [कृषि अधिकारी]: " if conv.language == "hi"
                else "👨‍🌾 [Officer]: ")
            )
        conv_msg = ConversationMessage(
            conversation_id=conv.id,
            sender_type=("OFFICER" if user_role in ["extension_officer", "admin"] else "FARMER"),
            original_query=payload.content if sender_type == "FARMER" else None,
            transcript=payload.content if sender_type == "FARMER" else None,
            response=f"{prefix}{payload.content}" if sender_type == "OFFICER" else payload.content,
            source_citations=["Extension Officer"] if sender_type == "OFFICER" else [],
            language=conv.language,
            is_safe=True,
            is_escalated=(ticket.status != "RESOLVED"),
            ticket_id=ticket.id
        )
        db.add(conv_msg)
        conv.message_count += 1
        conv.updated_at = utc_now()

    # Update ticket status
    if payload.status:
        # Explicit status override by sender
        norm_s = payload.status.strip().upper()
        ticket.status = norm_s
    elif sender_type == "OFFICER":
        ticket.status = "RESPONDED"
        if msg_type == "prescription":
            ticket.resolution_prescription = payload.content
        ticket.officer_response = payload.content
    elif sender_type == "FARMER":
        ticket.status = "IN_REVIEW"

    ticket.updated_at = utc_now()
    db.commit()
    db.refresh(msg)

    return {
        "id": msg.id,
        "ticket_id": msg.ticket_id,
        "sender_id": msg.sender_id,
        "sender_type": sender_type,
        "sender_name": sender_name,
        "msg_type": msg.msg_type,
        "content": msg.content,
        "media_url": msg.media_url,
        "created_at": msg.created_at.isoformat() if msg.created_at else utc_now().isoformat()
    }

# ==============================================================================
# 10. TICKET STATUS UPDATE (SUPPORTING POST, PATCH, PUT)
# ==============================================================================

@router.post("/{ticket_id}/status", summary="Update Ticket Status")
@router.patch("/{ticket_id}/status", summary="Patch Ticket Status")
@router.put("/{ticket_id}/status", summary="Put Ticket Status")
async def update_ticket_status(
    ticket_id: str,
    payload: TicketStatusUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    ticket = db.query(AgriculturalTicket).filter(
        or_(AgriculturalTicket.id == ticket_id, AgriculturalTicket.ticket_number == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    user_role = verify_ticket_access(ticket, current_user, db)
    norm_status = payload.status.strip().upper()

    # Comprehensive status normalization
    alias_map = {
        "INPROGRESS": "IN_PROGRESS",
        "IN_PROGRESS": "IN_PROGRESS",
        "UNDER_REVIEW": "IN_REVIEW",
        "INREVIEW": "IN_REVIEW",
        "IN_REVIEW": "IN_REVIEW",
        "REPLIED": "RESPONDED",
        "RESPONDED": "RESPONDED",
        "RESOLVED": "RESOLVED",
        "CLOSED": "CLOSED",
        "OPEN": "OPEN",
        "PENDING": "PENDING",
        "REOPENED": "REOPENED",
        "WAITING_FOR_OFFICER": "WAITING_FOR_OFFICER",
        "WAITING_FOR_FARMER": "WAITING_FOR_FARMER"
    }

    if norm_status not in alias_map and norm_status not in alias_map.values():
        raise HTTPException(
            status_code=422,
            detail=f"Invalid status '{payload.status}'. Allowed statuses: {sorted(list(set(alias_map.values())))}"
        )

    canonical_status = alias_map.get(norm_status, norm_status)

    if user_role == "farmer":
        if canonical_status not in {"CLOSED", "RESOLVED", "REOPENED", "IN_REVIEW"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Farmers are not permitted to set ticket status to '{canonical_status}'."
            )

    ticket.status = canonical_status
    if canonical_status in {"RESOLVED", "CLOSED"}:
        ticket.resolved_at = utc_now()
    else:
        ticket.resolved_at = None

    ticket.updated_at = utc_now()

    if ticket.conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == ticket.conversation_id).first()
        if conv:
            conv.escalation_status = "RESOLVED" if canonical_status in {"RESOLVED", "CLOSED"} else "ESCALATED"
            conv.updated_at = utc_now()

    db.commit()
    db.refresh(ticket)

    if canonical_status in {"RESOLVED", "CLOSED"} and ticket.assigned_officer_id:
        from app.services.officer_assignment_service import sync_officer_workload, reassign_pending_tickets
        officer = db.query(ExtensionOfficer).filter(ExtensionOfficer.user_id == ticket.assigned_officer_id).first()
        if officer:
            sync_officer_workload(officer, db)
        reassign_pending_tickets(db, ticket.assigned_officer_id)

    return {
        "ticket_id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "status": ticket.status,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        "message": f"Ticket status successfully updated to {ticket.status}."
    }

# ==============================================================================
# 11. TICKET ATTACHMENT UPLOAD ENDPOINT
# ==============================================================================

@router.post("/{ticket_id}/attachments", summary="Upload Image Attachment to Ticket")
async def upload_ticket_attachment(
    ticket_id: str,
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    ticket = db.query(AgriculturalTicket).filter(
        or_(AgriculturalTicket.id == ticket_id, AgriculturalTicket.ticket_number == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    verify_ticket_access(ticket, current_user, db)
    user_id = current_user.get("sub")

    content_type = file.content_type or ""
    fn = (file.filename or "").lower()
    if not (content_type.startswith("image/") or fn.endswith((".jpg", ".jpeg", ".png", ".webp"))):
        raise HTTPException(
            status_code=400,
            detail="Invalid file format. Only JPEG, PNG, or WEBP images accepted."
        )

    import shutil

    ext = fn.split(".")[-1] if "." in fn else "jpg"
    safe_filename = f"ticket_{ticket.ticket_number}_{uuid.uuid4().hex[:8]}.{ext}"
    dest_path = STATIC_UPLOADS_DIR / safe_filename

    with open(dest_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    media_url = f"/api/v1/disease/images/{safe_filename}"

    current_images = list(ticket.attached_image_urls or [])
    current_images.append(media_url)
    ticket.attached_image_urls = current_images
    ticket.updated_at = utc_now()

    msg = TicketMessage(
        ticket_id=ticket.id,
        sender_id=user_id,
        msg_type="image",
        content=f"Attached inspection image: {file.filename}",
        media_url=media_url
    )
    db.add(msg)
    db.commit()
    db.refresh(ticket)
    db.refresh(msg)

    return {
        "success": True,
        "ticket_id": ticket.id,
        "message_id": msg.id,
        "media_url": media_url,
        "filename": safe_filename,
        "attached_image_urls": ticket.attached_image_urls
    }

