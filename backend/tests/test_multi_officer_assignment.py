"""
Automated Test Suite for Multi-Officer Spatial Assignment & Fallback Routing.
Coverage:
1. Multiple extension officers seeded with distinct coordinates, jurisdictions, and availability states.
2. Nearest officer assignment based on Haversine geodetic distance when multiple officers are available.
3. Fallback to next nearest officer when nearest officer is BUSY or OFFLINE.
4. Pending unassigned queue when all matching officers are BUSY or OFFLINE.
5. Automatic re-assignment of queued tickets when an officer becomes AVAILABLE.
6. Mathematical validation of Haversine distance monotonicity.
"""

import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session
from app.database.models import User, ExtensionOfficer, AgriculturalTicket, FarmerProfile
from app.services.officer_assignment_service import (
    haversine_distance,
    assign_ticket_to_nearest_officer,
    find_best_officer_for_ticket,
    reassign_pending_tickets,
    sync_officer_workload
)


@pytest.fixture
def multi_officers_seed(db_session: Session):
    """
    Seeds 3 distinct extension officers with varying spatial distances from Geesugonda (17.9689, 79.5941):
    - Officer A: Rythu Vedika Geesugonda (17.9800, 79.6000) ~ 1.38 km (Nearest)
    - Officer B: Mandal Complex Wardhannapet (17.7600, 79.6200) ~ 23.4 km (Mid-range)
    - Officer C: KVK Scientist Narsampet (17.9250, 79.8900) ~ 31.7 km (Far)
    """
    officers = []

    # Officer A: Closest (Geesugonda)
    user_a = User(
        id="usr-officer-a-geesugonda",
        phone_number="9123400001",
        full_name="Dr. Srinivas Rao",
        role="extension_officer",
        preferred_lang="te",
        is_active=True,
        is_verified=True
    )
    db_session.add(user_a)
    off_a = ExtensionOfficer(
        id="off-rec-001",
        user_id=user_a.id,
        officer_code="AGRI-TS-WGL-01",
        designation="Mandal Agricultural Officer",
        department="Dept of Agriculture, Telangana",
        assigned_state="Telangana",
        assigned_district="Warangal",
        assigned_mandals=["Geesugonda", "Wardhannapet"],
        approval_status="APPROVED",
        latitude=17.9800,
        longitude=79.6000,
        availability_status="AVAILABLE",
        is_online=True,
        active_ticket_count=0,
        max_workload=5
    )
    db_session.add(off_a)
    officers.append(off_a)

    # Officer B: Mid-distance (Wardhannapet)
    user_b = User(
        id="usr-officer-b-wardhannapet",
        phone_number="9123400002",
        full_name="Smt. P. Madhavi Latha",
        role="extension_officer",
        preferred_lang="te",
        is_active=True,
        is_verified=True
    )
    db_session.add(user_b)
    off_b = ExtensionOfficer(
        id="off-rec-002",
        user_id=user_b.id,
        officer_code="AGRI-TS-WGL-02",
        designation="Agricultural Extension Officer",
        department="Dept of Agriculture, Telangana",
        assigned_state="Telangana",
        assigned_district="Warangal",
        assigned_mandals=["Geesugonda", "Wardhannapet"],
        approval_status="APPROVED",
        latitude=17.7600,
        longitude=79.6200,
        availability_status="AVAILABLE",
        is_online=True,
        active_ticket_count=0,
        max_workload=5
    )
    db_session.add(off_b)
    officers.append(off_b)

    # Officer C: Furthest (Narsampet)
    user_c = User(
        id="usr-officer-c-narsampet",
        phone_number="9123400003",
        full_name="Dr. E. Ram Mohan",
        role="extension_officer",
        preferred_lang="te",
        is_active=True,
        is_verified=True
    )
    db_session.add(user_c)
    off_c = ExtensionOfficer(
        id="off-rec-003",
        user_id=user_c.id,
        officer_code="KVK-TS-WGL-03",
        designation="KVK Subject Matter Specialist",
        department="PJTSAU, Warangal",
        assigned_state="Telangana",
        assigned_district="Warangal",
        assigned_mandals=["Geesugonda", "Narsampet"],
        approval_status="APPROVED",
        latitude=17.9250,
        longitude=79.8900,
        availability_status="AVAILABLE",
        is_online=True,
        active_ticket_count=0,
        max_workload=5
    )
    db_session.add(off_c)
    officers.append(off_c)

    db_session.commit()
    for o in officers:
        db_session.refresh(o)
    return officers


@pytest.fixture
def test_farmer_with_coords(db_session: Session):
    user = User(
        id="usr-farmer-geesugonda-field",
        phone_number="9876540099",
        full_name="Mallesh Goud",
        role="farmer",
        preferred_lang="te",
        is_active=True,
        is_verified=True
    )
    db_session.add(user)
    prof = FarmerProfile(
        user_id=user.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        last_latitude=17.9689,
        last_longitude=79.5941,
        location_accuracy=10.0
    )
    db_session.add(prof)
    db_session.commit()
    db_session.refresh(user)
    return user


def test_haversine_distance_ordering(multi_officers_seed):
    """
    Verifies that spatial distances from farmer field (17.9689, 79.5941)
    satisfy: dist(Officer A) < dist(Officer B) < dist(Officer C).
    """
    farmer_lat, farmer_lng = 17.9689, 79.5941
    off_a, off_b, off_c = multi_officers_seed

    dist_a = haversine_distance(farmer_lat, farmer_lng, off_a.latitude, off_a.longitude)
    dist_b = haversine_distance(farmer_lat, farmer_lng, off_b.latitude, off_b.longitude)
    dist_c = haversine_distance(farmer_lat, farmer_lng, off_c.latitude, off_c.longitude)

    assert dist_a < 5.0, f"Officer A should be within 5km, got {dist_a} km"
    assert dist_a < dist_b < dist_c, f"Expected A < B < C order, got A={dist_a}, B={dist_b}, C={dist_c}"


def test_nearest_officer_assignment_when_multiple_available(
    db_session: Session,
    multi_officers_seed,
    test_farmer_with_coords: User
):
    """
    Test nearest officer assignment when all 3 officers are AVAILABLE.
    The system must strictly assign the nearest officer (Officer A).
    """
    off_a, off_b, off_c = multi_officers_seed

    ticket = AgriculturalTicket(
        ticket_number="BK-TEST-MULTI-01",
        farmer_id=test_farmer_with_coords.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        farmer_latitude=17.9689,
        farmer_longitude=79.5941,
        escalation_reason="Cotton boll rot query",
        original_question_transcript="పత్తి కాయలు కుళ్ళిపోతున్నాయి.",
        priority="high"
    )
    db_session.add(ticket)
    db_session.flush()

    assigned_officer, distance_km = assign_ticket_to_nearest_officer(ticket, db=db_session, commit=True)

    assert assigned_officer is not None
    assert assigned_officer.user_id == off_a.user_id
    assert assigned_officer.officer_code == "AGRI-TS-WGL-01"
    assert ticket.status == "ASSIGNED"
    assert ticket.assigned_officer_id == off_a.user_id
    assert ticket.assigned_distance_km == pytest.approx(distance_km, rel=1e-2)
    assert ticket.assigned_distance_km < 5.0

    # Workload incremented
    db_session.refresh(off_a)
    assert off_a.active_ticket_count == 1


def test_fallback_to_next_nearest_when_nearest_is_busy_or_offline(
    db_session: Session,
    multi_officers_seed,
    test_farmer_with_coords: User
):
    """
    Test fallback to next nearest officer when Officer A is BUSY.
    The system must skip Officer A and assign Officer B.
    """
    off_a, off_b, off_c = multi_officers_seed

    # Mark Officer A as BUSY
    off_a.availability_status = "BUSY"
    db_session.commit()

    ticket = AgriculturalTicket(
        ticket_number="BK-TEST-MULTI-02",
        farmer_id=test_farmer_with_coords.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        farmer_latitude=17.9689,
        farmer_longitude=79.5941,
        escalation_reason="Chilli leaf curl virus",
        original_question_transcript="మిరపలో ఆకు ముడుత వచ్చింది.",
        priority="high"
    )
    db_session.add(ticket)
    db_session.flush()

    assigned_officer, distance_km = assign_ticket_to_nearest_officer(ticket, db=db_session, commit=True)

    assert assigned_officer is not None
    # Nearest was BUSY, so assigned to Officer B
    assert assigned_officer.user_id == off_b.user_id
    assert assigned_officer.officer_code == "AGRI-TS-WGL-02"
    assert ticket.status == "ASSIGNED"
    assert ticket.assigned_officer_id == off_b.user_id
    assert ticket.assigned_distance_km > 20.0

    # Also test when Officer B is OFFLINE
    off_b.is_online = False
    db_session.commit()

    ticket_3 = AgriculturalTicket(
        ticket_number="BK-TEST-MULTI-03",
        farmer_id=test_farmer_with_coords.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        farmer_latitude=17.9689,
        farmer_longitude=79.5941,
        escalation_reason="Paddy stem borer outbreak",
        original_question_transcript="వరి కాండం తొలుచు పురుగు నివారణ.",
        priority="emergency"
    )
    db_session.add(ticket_3)
    db_session.flush()

    assigned_3, dist_3 = assign_ticket_to_nearest_officer(ticket_3, db=db_session, commit=True)

    # Both A (BUSY) and B (OFFLINE) skipped -> falls back to Officer C
    assert assigned_3 is not None
    assert assigned_3.user_id == off_c.user_id
    assert assigned_3.officer_code == "KVK-TS-WGL-03"
    assert ticket_3.assigned_officer_id == off_c.user_id


def test_pending_unassigned_queue_when_all_officers_busy_or_offline(
    db_session: Session,
    multi_officers_seed,
    test_farmer_with_coords: User
):
    """
    Test behavior when ALL officers are either BUSY or OFFLINE.
    The ticket must enter the pending unassigned queue (status='PENDING', assigned_officer_id=None).
    """
    off_a, off_b, off_c = multi_officers_seed

    off_a.availability_status = "BUSY"
    off_b.availability_status = "BUSY"
    off_c.is_online = False
    db_session.commit()

    ticket = AgriculturalTicket(
        ticket_number="BK-TEST-MULTI-04",
        farmer_id=test_farmer_with_coords.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        farmer_latitude=17.9689,
        farmer_longitude=79.5941,
        escalation_reason="Urgent fertilizer deficiency query",
        original_question_transcript="ఎరువుల మోతాదు ఎంత వాడాలి?",
        priority="high"
    )
    db_session.add(ticket)
    db_session.flush()

    res = assign_ticket_to_nearest_officer(ticket, db=db_session, commit=True)

    assert res is None, "Should return None when all officers are unavailable"
    assert ticket.assigned_officer_id is None
    assert ticket.assigned_distance_km is None
    assert ticket.status == "PENDING"


def test_automatic_reassignment_when_officer_becomes_available(
    db_session: Session,
    multi_officers_seed,
    test_farmer_with_coords: User
):
    """
    Test automatic re-assignment:
    1. A ticket is queued as PENDING because no officer is available.
    2. Officer A switches status back to AVAILABLE.
    3. reassign_pending_tickets() is triggered.
    4. The pending ticket is automatically assigned to Officer A.
    """
    off_a, off_b, off_c = multi_officers_seed

    # Keep all busy
    off_a.availability_status = "BUSY"
    off_b.availability_status = "BUSY"
    off_c.availability_status = "OFFLINE"
    db_session.commit()

    # Create unassigned ticket
    pending_ticket = AgriculturalTicket(
        ticket_number="BK-TEST-MULTI-QUEUE-01",
        farmer_id=test_farmer_with_coords.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        farmer_latitude=17.9689,
        farmer_longitude=79.5941,
        escalation_reason="Queued emergency inquiry",
        original_question_transcript="రైతు అత్యవసర సమాచారం కావాలి.",
        priority="emergency",
        status="PENDING"
    )
    db_session.add(pending_ticket)
    db_session.commit()

    assert pending_ticket.status == "PENDING"
    assert pending_ticket.assigned_officer_id is None

    # Officer A becomes AVAILABLE
    off_a.availability_status = "AVAILABLE"
    off_a.active_ticket_count = 0
    off_a.is_online = True
    db_session.commit()

    # Trigger automatic reassignment
    reassigned = reassign_pending_tickets(db=db_session)

    assert len(reassigned) >= 1
    db_session.refresh(pending_ticket)
    assert pending_ticket.status == "ASSIGNED"
    assert pending_ticket.assigned_officer_id == off_a.user_id
    assert pending_ticket.assigned_distance_km < 5.0
