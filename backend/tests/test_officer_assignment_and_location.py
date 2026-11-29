import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import User, FarmerProfile, ExtensionOfficer, AgriculturalTicket
from app.services.officer_assignment_service import (
    haversine_distance,
    assign_ticket_to_nearest_officer,
    find_best_officer_for_ticket,
    sync_officer_workload,
    reassign_pending_tickets
)


def test_haversine_formula():
    # Warangal (17.9689, 79.5941) to Geesugonda (17.9500, 79.6200) ~ 3.4 km
    d1 = haversine_distance(17.9689, 79.5941, 17.9500, 79.6200)
    assert 2.0 < d1 < 5.0

    # Warangal to Hyderabad (17.3850, 78.4867) ~ 130 km
    d2 = haversine_distance(17.9689, 79.5941, 17.3850, 78.4867)
    assert 120.0 < d2 < 160.0


def setup_sample_officers_and_farmer(db: Session):
    u_near = User(
        id="usr-test-near-sample",
        phone_number="9900112233",
        full_name="Local Officer AEO",
        role="extension_officer",
        preferred_lang="te",
        is_active=True,
        is_verified=True
    )
    u_far = User(
        id="usr-test-far-sample",
        phone_number="9900112244",
        full_name="Far Officer AEO",
        role="extension_officer",
        preferred_lang="te",
        is_active=True,
        is_verified=True
    )
    farmer = User(
        id="usr-test-farmer-sample",
        phone_number="9876543201",
        full_name="Geesugonda Farmer",
        role="farmer",
        preferred_lang="te"
    )
    db.add_all([u_near, u_far, farmer])
    db.flush()

    off_near = ExtensionOfficer(
        id="off-near-sample",
        user_id=u_near.id,
        officer_code="AEO-TEST-NEAR",
        designation="AEO",
        department="Agri",
        assigned_state="Telangana",
        assigned_district="Warangal",
        assigned_mandals=["Geesugonda"],
        approval_status="APPROVED",
        latitude=17.9500,
        longitude=79.6200,
        availability_status="AVAILABLE",
        is_online=True,
        active_ticket_count=0,
        max_workload=20
    )
    off_far = ExtensionOfficer(
        id="off-far-sample",
        user_id=u_far.id,
        officer_code="AEO-TEST-FAR",
        designation="AEO",
        department="Agri",
        assigned_state="Andhra Pradesh",
        assigned_district="Guntur",
        assigned_mandals=["Tenali"],
        approval_status="APPROVED",
        latitude=16.2400,
        longitude=80.6400,
        availability_status="AVAILABLE",
        is_online=True,
        active_ticket_count=0,
        max_workload=20
    )
    db.add_all([off_near, off_far])
    db.flush()
    return off_near, off_far, farmer


def test_nearest_officer_assignment_logic(db_session: Session):
    off_near, off_far, farmer = setup_sample_officers_and_farmer(db_session)

    ticket = AgriculturalTicket(
        ticket_number="BK-TEST-001",
        farmer_id=farmer.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        status="PENDING",
        priority="high",
        escalation_reason="Severe pest attack on cotton",
        original_question_transcript="Cotton crop pest issue",
        farmer_latitude=17.9689,
        farmer_longitude=79.5941
    )
    db_session.add(ticket)
    db_session.flush()

    assigned = assign_ticket_to_nearest_officer(ticket, db=db_session, commit=True)
    assert assigned is not None
    officer, dist = assigned

    # Must be assigned to local Warangal officer
    assert officer.officer_code == "AEO-TEST-NEAR"
    assert ticket.assigned_officer_id == off_near.user_id
    assert ticket.status == "ASSIGNED"
    assert ticket.assigned_distance_km is not None
    assert ticket.assigned_distance_km < 10.0
    assert officer.active_ticket_count == 1


def test_fallback_to_nearest_when_local_offline(db_session: Session):
    off_near, off_far, farmer = setup_sample_officers_and_farmer(db_session)
    # Set the local officer offline
    off_near.availability_status = "BUSY"
    off_near.is_online = False
    db_session.commit()

    ticket2 = AgriculturalTicket(
        ticket_number="BK-TEST-002",
        farmer_id=farmer.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        status="PENDING",
        priority="high",
        escalation_reason="Chilli leaf curl virus",
        original_question_transcript="Chilli leaf problem",
        farmer_latitude=17.9689,
        farmer_longitude=79.5941
    )
    db_session.add(ticket2)
    db_session.flush()

    # Should fallback to next available officer (AEO-TEST-FAR)
    assigned = assign_ticket_to_nearest_officer(ticket2, db=db_session, commit=True)
    assert assigned is not None
    officer, dist = assigned
    assert officer.officer_code == "AEO-TEST-FAR"
    assert ticket2.status == "ASSIGNED"


def test_reassignment_when_officer_becomes_available(db_session: Session):
    off_near, off_far, farmer = setup_sample_officers_and_farmer(db_session)
    # Set all officers BUSY
    off_near.availability_status = "BUSY"
    off_far.availability_status = "BUSY"
    db_session.commit()

    pending_ticket = AgriculturalTicket(
        ticket_number="BK-TEST-PENDING",
        farmer_id=farmer.id,
        state="Telangana",
        district="Warangal",
        mandal="Geesugonda",
        village="Dharmaram",
        status="PENDING",
        priority="high",
        escalation_reason="Waiting for available officer",
        original_question_transcript="Pending inquiry",
        farmer_latitude=17.9689,
        farmer_longitude=79.5941
    )
    db_session.add(pending_ticket)
    db_session.flush()

    # Cannot assign since all busy
    res = assign_ticket_to_nearest_officer(pending_ticket, db=db_session, commit=True)
    assert res is None
    assert pending_ticket.status == "PENDING"
    assert pending_ticket.assigned_officer_id is None

    # Now officer becomes AVAILABLE
    off_near.availability_status = "AVAILABLE"
    off_near.is_online = True
    off_near.active_ticket_count = 0
    db_session.commit()

    reassigned = reassign_pending_tickets(db_session, off_near.user_id)
    assert len(reassigned) >= 1
    assert pending_ticket.status == "ASSIGNED"
    assert pending_ticket.assigned_officer_id == off_near.user_id


def test_officers_directory_and_nearby_api(client: TestClient, officer_token: str):
    headers = {"Authorization": f"Bearer {officer_token}"}

    # 1. Directory endpoint
    res_dir = client.get("/api/v1/officers/directory")
    assert res_dir.status_code == 200
    dir_data = res_dir.json()
    assert isinstance(dir_data, list)
    assert len(dir_data) > 0
    first_off = dir_data[0]
    assert "availability_status" in first_off
    assert "latitude" in first_off
    assert "longitude" in first_off
    assert "assigned_district" in first_off or "district" in first_off

    # 2. Nearby endpoint
    res_nearby = client.get("/api/v1/officers/nearby?latitude=17.9689&longitude=79.5941&radius_km=300")
    assert res_nearby.status_code == 200
    nearby_data = res_nearby.json()
    assert nearby_data["total_found"] > 0
    assert "officers" in nearby_data
    # First officer should have distance_km
    assert nearby_data["officers"][0]["distance_km"] >= 0

    # 3. Status update endpoint
    officer_code = first_off["officer_code"]
    res_status = client.put(
        f"/api/v1/officers/{officer_code}/status",
        json={"availability_status": "BUSY", "latitude": 17.9711, "longitude": 79.5988}
    )
    assert res_status.status_code == 200
    st_data = res_status.json()
    assert st_data["success"] is True
    assert st_data["status"] == "BUSY"


def test_farmer_location_api(client: TestClient, farmer_token: str):
    headers = {"Authorization": f"Bearer {farmer_token}"}

    payload = {
        "latitude": 17.9855,
        "longitude": 79.6120,
        "accuracy": 12.5,
        "village": "Dharmaram Field North",
        "mandal": "Geesugonda",
        "district": "Warangal",
        "state": "Telangana"
    }

    # Post location update
    res = client.post("/api/v1/farmers/location", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["latitude"] == 17.9855
    assert data["longitude"] == 79.6120
    assert data["accuracy"] == 12.5
    assert data["village"] == "Dharmaram Field North"

    # Verify profile endpoint returns updated coordinates
    res_prof = client.get("/api/v1/farmers/profile", headers=headers)
    assert res_prof.status_code == 200
    prof = res_prof.json()
    assert prof["last_latitude"] == 17.9855
    assert prof["last_longitude"] == 79.6120
    assert prof["location_accuracy"] == 12.5


def test_ticket_creation_with_coordinates_and_exif(client: TestClient, farmer_token: str, officer_token: str):
    farmer_headers = {"Authorization": f"Bearer {farmer_token}"}
    officer_headers = {"Authorization": f"Bearer {officer_token}"}

    payload = {
        "crop_name": "Cotton",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "escalation_reason": "Boll rot observation",
        "original_question_transcript": "Cotton boll rot with field location",
        "priority": "high",
        "latitude": 17.9750,
        "longitude": 79.6050,
        "location_accuracy": 8.0
    }

    res = client.post("/api/v1/tickets/escalate", json=payload, headers=farmer_headers)
    assert res.status_code == 200
    data = res.json()
    ticket_id = data["ticket_id"]
    assert data["farmer_latitude"] == 17.9750
    assert data["farmer_longitude"] == 79.6050

    # Retrieve ticket detail
    res_detail = client.get(f"/api/v1/tickets/{ticket_id}", headers=officer_headers)
    assert res_detail.status_code == 200
    detail = res_detail.json()

    assert detail["farmer_latitude"] == 17.9750
    assert detail["farmer_longitude"] == 79.6050
    assert detail["farmer_location_accuracy"] == 8.0
    assert detail["exif_verification"] is not None
    assert detail["exif_verification"]["latitude"] == 17.9750
    assert detail["exif_verification"]["longitude"] == 79.6050
    assert detail["exif_verification"]["is_gps_verified"] is True
