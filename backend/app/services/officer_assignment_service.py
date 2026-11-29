"""
Automatic Nearest-Officer Assignment Service for Bol Kisan.
Computes geodetic distance (Haversine formula), respects administrative jurisdictions
(mandal and district preferences), manages officer active workload capacity,
and auto-assigns tickets to the nearest available Extension Officer.
"""

import math
import logging
from datetime import datetime, timezone
from typing import Optional, Tuple, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database.models import ExtensionOfficer, AgriculturalTicket, User, FarmerProfile

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Computes the great-circle distance between two geographic points
    using the Haversine formula in kilometers, rounded to 2 decimal places.
    """
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(earth_radius_km * c, 2)


def get_available_officers(db: Session) -> List[ExtensionOfficer]:
    """
    Retrieve all approved, online, available officers who have not exceeded max workload.
    """
    return db.query(ExtensionOfficer).filter(
        ExtensionOfficer.approval_status == "APPROVED",
        ExtensionOfficer.is_online == True,
        ExtensionOfficer.availability_status == "AVAILABLE",
        ExtensionOfficer.active_ticket_count < ExtensionOfficer.max_workload
    ).all()


def officer_covers_mandal(officer: ExtensionOfficer, mandal: Optional[str]) -> bool:
    if not mandal or not officer.assigned_mandals:
        return False
    m_clean = mandal.strip().lower()
    mandals = officer.assigned_mandals if isinstance(officer.assigned_mandals, list) else []
    return any(str(x).strip().lower() == m_clean for x in mandals)


def officer_covers_district(officer: ExtensionOfficer, district: Optional[str]) -> bool:
    if not district or not officer.assigned_district:
        return False
    return officer.assigned_district.strip().lower() == district.strip().lower()


def find_best_officer_for_ticket(
    district: Optional[str],
    mandal: Optional[str],
    state: Optional[str],
    farmer_lat: Optional[float],
    farmer_lng: Optional[float],
    db: Session
) -> Optional[Tuple[ExtensionOfficer, Optional[float]]]:
    """
    Finds the optimal Extension Officer based on:
    1. Mandatory criteria: APPROVED, is_online=True, AVAILABLE, workload < max_workload
    2. Administrative preference: same mandal > same district > fallback to nearest available
    3. Geodetic distance: shortest Haversine distance from farmer's location
    4. Workload balancing: lowest active_ticket_count on ties
    """
    officers = get_available_officers(db)
    if not officers:
        logger.info("No approved, online, available officers found with capacity.")
        return None

    # Partition by jurisdiction priority
    mandal_officers = [
        o for o in officers
        if officer_covers_mandal(o, mandal) and officer_covers_district(o, district)
    ]
    district_officers = [
        o for o in officers
        if officer_covers_district(o, district) and o not in mandal_officers
    ]
    fallback_officers = [
        o for o in officers
        if o not in mandal_officers and o not in district_officers
    ]

    # Select candidate pool by preference hierarchy
    candidate_pool = []
    if mandal_officers:
        candidate_pool = mandal_officers
    elif district_officers:
        candidate_pool = district_officers
    else:
        candidate_pool = fallback_officers

    def score_officer(off: ExtensionOfficer) -> Tuple[float, int, str]:
        # Compute distance if both coords available
        if (
            farmer_lat is not None
            and farmer_lng is not None
            and off.latitude is not None
            and off.longitude is not None
        ):
            d = haversine_distance(farmer_lat, farmer_lng, off.latitude, off.longitude)
        else:
            d = 99999.0
        return (d, off.active_ticket_count or 0, off.officer_code or off.id)

    best_officer = min(candidate_pool, key=score_officer)

    # Calculate actual distance for record
    distance_km = None
    if (
        farmer_lat is not None
        and farmer_lng is not None
        and best_officer.latitude is not None
        and best_officer.longitude is not None
    ):
        distance_km = haversine_distance(
            farmer_lat, farmer_lng, best_officer.latitude, best_officer.longitude
        )

    return best_officer, distance_km


def assign_ticket_to_nearest_officer(
    ticket: AgriculturalTicket,
    db: Session,
    commit: bool = True
) -> Optional[Tuple[ExtensionOfficer, Optional[float]]]:
    """
    Attempts to assign an AgriculturalTicket to the nearest available Extension Officer.
    If no officer is available, ticket remains unassigned in PENDING status.
    """
    # If already assigned, return assigned officer
    if ticket.assigned_officer_id:
        existing_officer = db.query(ExtensionOfficer).filter(
            ExtensionOfficer.user_id == ticket.assigned_officer_id
        ).first()
        if existing_officer:
            return existing_officer, ticket.assigned_distance_km

    # Ensure farmer coordinates are populated if available on profile
    lat = ticket.farmer_latitude
    lng = ticket.farmer_longitude
    if lat is None or lng is None:
        farmer_user = db.query(User).filter(User.id == ticket.farmer_id).first()
        if farmer_user and farmer_user.farmer_profile:
            prof = farmer_user.farmer_profile
            if prof.last_latitude is not None and prof.last_longitude is not None:
                lat = prof.last_latitude
                lng = prof.last_longitude
                ticket.farmer_latitude = lat
                ticket.farmer_longitude = lng
                ticket.farmer_location_accuracy = prof.location_accuracy
                ticket.farmer_location_timestamp = prof.last_location_updated_at

    result = find_best_officer_for_ticket(
        district=ticket.district,
        mandal=ticket.mandal,
        state=ticket.state,
        farmer_lat=lat,
        farmer_lng=lng,
        db=db
    )

    if not result:
        ticket.assigned_officer_id = None
        ticket.assigned_distance_km = None
        ticket.status = "PENDING"
        if commit:
            db.commit()
        logger.info(f"Ticket {ticket.ticket_number} remains PENDING (no officer available).")
        return None

    officer, distance_km = result

    ticket.assigned_officer_id = officer.user_id
    ticket.assigned_distance_km = distance_km
    ticket.status = "ASSIGNED"
    officer.active_ticket_count = (officer.active_ticket_count or 0) + 1

    if officer.active_ticket_count >= officer.max_workload:
        officer.availability_status = "BUSY"

    if commit:
        db.commit()
        db.refresh(ticket)
        db.refresh(officer)

    logger.info(
        f"Ticket {ticket.ticket_number} assigned to Officer {officer.officer_code} "
        f"(Distance: {distance_km} km, Workload: {officer.active_ticket_count}/{officer.max_workload})"
    )
    return officer, distance_km


def sync_officer_workload(officer: ExtensionOfficer, db: Session, commit: bool = True) -> int:
    """
    Recalculates active ticket count for an officer from open/assigned tickets
    and restores AVAILABLE status if below max_workload.
    """
    active_count = db.query(func.count(AgriculturalTicket.id)).filter(
        AgriculturalTicket.assigned_officer_id == officer.user_id,
        AgriculturalTicket.status.in_(["ASSIGNED", "IN_REVIEW", "WAITING_FOR_FARMER", "RESPONDED"])
    ).scalar() or 0

    officer.active_ticket_count = active_count
    if officer.active_ticket_count < officer.max_workload and officer.availability_status == "BUSY":
        officer.availability_status = "AVAILABLE"

    if commit:
        db.commit()
        db.refresh(officer)

    return active_count


def reassign_pending_tickets(db: Session, officer_id: Optional[str] = None) -> List[AgriculturalTicket]:
    """
    Scans for pending unassigned tickets and assigns them to available officers.
    Called when an officer resolves a ticket or toggles status to AVAILABLE.
    """
    pending_tickets = db.query(AgriculturalTicket).filter(
        AgriculturalTicket.assigned_officer_id.is_(None),
        AgriculturalTicket.status == "PENDING"
    ).order_by(
        AgriculturalTicket.priority.desc(),
        AgriculturalTicket.created_at.asc()
    ).all()

    assigned_tickets = []
    for ticket in pending_tickets:
        res = assign_ticket_to_nearest_officer(ticket, db=db, commit=False)
        if res:
            assigned_tickets.append(ticket)

    if assigned_tickets:
        db.commit()
        logger.info(f"Reassigned {len(assigned_tickets)} pending tickets to available officers.")

    return assigned_tickets
