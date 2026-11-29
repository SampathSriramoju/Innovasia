"""
Automated Test Suite for Farmer Location Telemetry and Ticket Geolocation Synchronization.
Tests:
1. POST /api/v1/farmers/location saving GPS coordinates, accuracy, and geocoded administrative info.
2. Persistence of GPS coordinates in the FarmerProfile database table.
3. GET /api/v1/farmers/location retrieving the synchronized location.
4. Ticket creation with explicit GPS snapshot coordinates.
5. Ticket creation adopting GPS coordinates from farmer's synced profile when omitted in payload.
6. Verified coordinates and EXIF geolocation metadata appearing in GET /api/v1/tickets/{ticket_id}.
"""

import pytest
from datetime import datetime, timezone
from starlette.testclient import TestClient
from sqlalchemy.orm import Session
from app.database.models import User, FarmerProfile, AgriculturalTicket


@pytest.fixture
def test_farmer(db_session: Session):
    """Creates a distinct test farmer in the database."""
    farmer = db_session.query(User).filter(User.phone_number == "9876500001").first()
    if not farmer:
        farmer = User(
            id="usr-test-loc-farmer-01",
            phone_number="9876500001",
            full_name="Balaram Reddy",
            role="farmer",
            preferred_lang="te",
            is_active=True,
            is_verified=True
        )
        db_session.add(farmer)
        profile = FarmerProfile(
            user_id=farmer.id,
            state="Telangana",
            district="Warangal",
            mandal="Geesugonda",
            village="Dharmaram",
            land_size_acres=4.0
        )
        db_session.add(profile)
        db_session.commit()
        db_session.refresh(farmer)
    return farmer


@pytest.fixture
def farmer_auth_headers(test_farmer: User):
    from app.core.security import create_access_token
    payload = {
        "sub": test_farmer.id,
        "phone": test_farmer.phone_number,
        "name": test_farmer.full_name,
        "role": "farmer",
        "lang": "te"
    }
    token = create_access_token(data=payload)
    return {"Authorization": f"Bearer {token}"}


def test_post_farmer_location_saves_coordinates_and_geocoded_info(
    client: TestClient,
    db_session: Session,
    test_farmer: User,
    farmer_auth_headers: dict
):
    """
    Test 1: POST /api/v1/farmers/location saves GPS coordinates and reverse-geocoded info
    into FarmerProfile in the database.
    """
    loc_payload = {
        "latitude": 17.9812,
        "longitude": 79.6105,
        "accuracy": 12.5,
        "timestamp": int(datetime.now(timezone.utc).timestamp() * 1000),
        "village": "Dharmaram",
        "mandal": "Geesugonda",
        "district": "Warangal",
        "state": "Telangana",
        "pincode": "506330"
    }

    res = client.post("/api/v1/farmers/location", json=loc_payload, headers=farmer_auth_headers)
    assert res.status_code == 200, f"Expected 200, got: {res.text}"
    data = res.json()

    assert data["status"] == "success"
    assert "synchronized successfully" in data["message"]
    assert data["user_id"] == test_farmer.id
    assert data["location"]["latitude"] == pytest.approx(17.9812, rel=1e-4)
    assert data["location"]["longitude"] == pytest.approx(79.6105, rel=1e-4)
    assert data["location"]["accuracy"] == 12.5
    assert data["location"]["village"] == "Dharmaram"
    assert data["location"]["district"] == "Warangal"

    # Verify directly in the DB session
    db_session.expire_all()
    profile = db_session.query(FarmerProfile).filter(FarmerProfile.user_id == test_farmer.id).first()
    assert profile is not None
    assert profile.last_latitude == pytest.approx(17.9812, rel=1e-4)
    assert profile.last_longitude == pytest.approx(79.6105, rel=1e-4)
    assert profile.location_accuracy == 12.5
    assert profile.last_location_updated_at is not None
    assert profile.village == "Dharmaram"
    assert profile.district == "Warangal"
    assert profile.state == "Telangana"


def test_get_farmer_location_retrieves_saved_coordinates(
    client: TestClient,
    farmer_auth_headers: dict
):
    """
    Test 2: GET /api/v1/farmers/location retrieves the saved coordinates for the authenticated farmer.
    """
    loc_payload = {
        "latitude": 17.9812,
        "longitude": 79.6105,
        "accuracy": 12.5,
        "village": "Dharmaram",
        "district": "Warangal",
        "state": "Telangana"
    }
    client.post("/api/v1/farmers/location", json=loc_payload, headers=farmer_auth_headers)

    res = client.get("/api/v1/farmers/location", headers=farmer_auth_headers)
    assert res.status_code == 200
    data = res.json()

    assert data["latitude"] == pytest.approx(17.9812, rel=1e-4)
    assert data["longitude"] == pytest.approx(79.6105, rel=1e-4)
    assert data["accuracy"] == 12.5
    assert data["village"] == "Dharmaram"
    assert data["district"] == "Warangal"
    assert data["state"] == "Telangana"


def test_ticket_creation_with_explicit_gps_snapshot(
    client: TestClient,
    db_session: Session,
    farmer_auth_headers: dict
):
    """
    Test 3: Ticket creation where the request payload explicitly provides GPS snapshot.
    Verifies that the ticket records these exact coordinates.
    """
    ticket_payload = {
        "crop_name": "Cotton",
        "state": "Telangana",
        "district": "Warangal",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "escalation_reason": "Cotton whitefly attack requiring chemical dosage recommendation",
        "original_question_transcript": "నా పత్తి పంటలో తెల్లదోమ ఎక్కువగా ఉంది, తగిన పురుగుమందు చెప్పండి.",
        "latitude": 17.9945,
        "longitude": 79.5820,
        "location_accuracy": 8.0,
        "priority": "high"
    }

    res = client.post("/api/v1/tickets/", json=ticket_payload, headers=farmer_auth_headers)
    assert res.status_code == 200, f"Ticket creation failed: {res.text}"
    ticket_data = res.json()
    ticket_id = ticket_data["id"]

    db_session.expire_all()
    ticket = db_session.query(AgriculturalTicket).filter(AgriculturalTicket.id == ticket_id).first()
    assert ticket is not None
    assert ticket.farmer_latitude == pytest.approx(17.9945, rel=1e-4)
    assert ticket.farmer_longitude == pytest.approx(79.5820, rel=1e-4)
    assert ticket.farmer_location_accuracy == 8.0
    assert ticket.farmer_location_timestamp is not None


def test_ticket_creation_adopts_profile_location_when_omitted(
    client: TestClient,
    db_session: Session,
    farmer_auth_headers: dict
):
    """
    Test 4: Ticket creation where coordinates are omitted in the payload.
    The system must automatically adopt the GPS snapshot from the farmer's synced profile.
    """
    # First sync location to profile
    loc_payload = {
        "latitude": 17.9812,
        "longitude": 79.6105,
        "accuracy": 12.5,
        "village": "Dharmaram",
        "district": "Warangal",
        "state": "Telangana"
    }
    client.post("/api/v1/farmers/location", json=loc_payload, headers=farmer_auth_headers)

    ticket_payload = {
        "crop_name": "Chilli",
        "state": "Telangana",
        "district": "Warangal",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "escalation_reason": "Chilli thrips leaf curl advisory",
        "original_question_transcript": "మిరప ఆకులు ముడుచుకుపోతున్నాయి, తామర పురుగు మందుల వివరాలు ఇవ్వండి.",
        "priority": "high"
        # latitude and longitude omitted
    }

    res = client.post("/api/v1/tickets/", json=ticket_payload, headers=farmer_auth_headers)
    assert res.status_code == 200
    ticket_id = res.json()["id"]

    db_session.expire_all()
    ticket = db_session.query(AgriculturalTicket).filter(AgriculturalTicket.id == ticket_id).first()
    assert ticket is not None
    # Must have adopted profile coordinates (17.9812, 79.6105)
    assert ticket.farmer_latitude == pytest.approx(17.9812, rel=1e-4)
    assert ticket.farmer_longitude == pytest.approx(79.6105, rel=1e-4)
    assert ticket.farmer_location_accuracy == 12.5


def test_verified_coordinates_appear_in_ticket_detail(
    client: TestClient,
    farmer_auth_headers: dict
):
    """
    Test 5: Verified GPS coordinates and EXIF verification appear in GET /api/v1/tickets/{ticket_id}.
    """
    # Create ticket with specific coordinates
    ticket_payload = {
        "crop_name": "Paddy",
        "state": "Telangana",
        "district": "Warangal",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "escalation_reason": "Brown planthopper in paddy field",
        "original_question_transcript": "వరి చేనులో సుడిదోమ ఆశించింది.",
        "latitude": 17.9750,
        "longitude": 79.6010,
        "location_accuracy": 10.0,
        "priority": "emergency"
    }

    create_res = client.post("/api/v1/tickets/", json=ticket_payload, headers=farmer_auth_headers)
    assert create_res.status_code == 200
    ticket_id = create_res.json()["id"]

    # Fetch ticket details
    detail_res = client.get(f"/api/v1/tickets/{ticket_id}", headers=farmer_auth_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()

    # Assert top-level coordinate attributes
    assert detail["farmer_latitude"] == pytest.approx(17.9750, rel=1e-4)
    assert detail["farmer_longitude"] == pytest.approx(79.6010, rel=1e-4)
    assert detail["farmer_location_accuracy"] == 10.0
    assert detail["farmer_village"] == "Dharmaram"
    assert detail["farmer_district"] == "Warangal"

    # Assert EXIF verification payload
    exif = detail["exif_verification"]
    assert exif is not None
    assert exif["latitude"] == pytest.approx(17.9750, rel=1e-4)
    assert exif["longitude"] == pytest.approx(79.6010, rel=1e-4)
    assert exif["is_gps_verified"] is True
    assert "Dharmaram" in exif["location_name"]
    assert "Geesugonda" in exif["location_name"]
    assert exif["tamper_check_status"] == "passed"
