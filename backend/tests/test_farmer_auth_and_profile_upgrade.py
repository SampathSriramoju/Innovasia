"""
Comprehensive Automated Test Suite: Farmer Authentication, Registration, and Profile Upgrade.

Tests:
1. OTP Request, Dev Mode Seeds, Rate Limiting (5 failed attempts), and Expiry Handling.
2. Farmer Profile Retrieval (GET /api/v1/farmers/profile).
3. Farmer Profile Update (PUT /api/v1/farmers/profile) with multi-crop persistence, soil/irrigation attributes, and dynamic completion percentage.
4. Session Logout (POST /api/v1/auth/logout).
"""

import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import User, FarmerProfile
from app.core.security import create_access_token
from app.api.v1.endpoints.auth import LIVE_OTP_STORE, OTPRecord, DEV_SEED_OTPS


@pytest.fixture
def clean_otp_store():
    """Ensure clean OTP store before and after tests."""
    LIVE_OTP_STORE.clear()
    yield
    LIVE_OTP_STORE.clear()


@pytest.fixture
def authenticated_farmer(db_session: Session) -> User:
    """Fixture providing a verified test farmer with an initial profile."""
    farmer = db_session.query(User).filter(User.phone_number == "9876543299").first()
    if not farmer:
        farmer = User(
            id="usr-test-farmer-upgrade-01",
            phone_number="9876543299",
            full_name="Rameshwar Rao",
            role="farmer",
            preferred_lang="te",
            is_active=True,
            is_verified=True
        )
        db_session.add(farmer)
        prof = FarmerProfile(
            user_id=farmer.id,
            state="Telangana",
            district="Warangal",
            mandal="Geesugonda",
            village="Dharmaram",
            pincode="506330",
            land_size_acres=0.0,
            soil_type=None,
            irrigation_source=None,
            crops_data=[],
            completion_percentage=40
        )
        db_session.add(prof)
        db_session.commit()
        db_session.refresh(farmer)
    return farmer


@pytest.fixture
def farmer_auth_headers(authenticated_farmer: User) -> dict:
    """JWT bearer authorization header for the test farmer."""
    token = create_access_token(data={
        "sub": authenticated_farmer.id,
        "phone": authenticated_farmer.phone_number,
        "name": authenticated_farmer.full_name,
        "role": authenticated_farmer.role,
        "lang": authenticated_farmer.preferred_lang
    })
    return {"Authorization": f"Bearer {token}"}


# ==============================================================================
# 1. OTP REQUEST, DEV SEEDS, EXPIRY, AND RATE LIMITING TESTS
# ==============================================================================

def test_otp_request_dev_seed_and_response(client: TestClient, clean_otp_store):
    """
    Test OTP generation for registered dev test numbers.
    Verifies that the deterministic seed OTP is provided in development mode.
    """
    phone = "9876543210"
    res = client.post("/api/v1/auth/request-otp", json={"phone_number": phone})
    assert res.status_code == 200, f"Expected 200, got: {res.text}"
    data = res.json()
    assert data["status"] == "success"
    assert "dev_otp" in data
    assert data["dev_otp"] == DEV_SEED_OTPS[phone]
    assert phone in LIVE_OTP_STORE


def test_otp_request_random_number_generation(client: TestClient, clean_otp_store):
    """
    Test OTP generation for a new arbitrary phone number.
    Verifies that a 6-digit cryptographic OTP is generated and stored.
    """
    phone = "9199887766"
    res = client.post("/api/v1/auth/request-otp", json={"phone_number": phone})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert "dev_otp" in data
    assert len(data["dev_otp"]) == 6
    assert data["dev_otp"].isdigit()


def test_otp_verification_success_and_jwt_generation(client: TestClient, clean_otp_store, db_session: Session):
    """
    Test OTP verification flow resulting in valid JWT access token and user info.
    """
    phone = "9876543210"
    # Step 1: Request OTP
    req = client.post("/api/v1/auth/request-otp", json={"phone_number": phone})
    assert req.status_code == 200
    otp = req.json()["dev_otp"]

    # Step 2: Verify OTP
    verify_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": phone,
        "otp": otp,
        "full_name": "Kishan Rao",
        "preferred_lang": "te"
    })
    assert verify_res.status_code == 200, f"Expected 200, got: {verify_res.text}"
    data = verify_res.json()
    assert "access_token" in data
    assert data["token_type"].lower() == "bearer"
    assert data["user"]["phone_number"] == phone
    assert data["user"]["role"] == "farmer"

    # Step 3: Single-use check - OTP should be consumed and removed from store
    assert phone not in LIVE_OTP_STORE


def test_otp_expiry_enforcement(client: TestClient, clean_otp_store):
    """
    Test that an expired OTP is rejected with HTTP 400 Bad Request.
    """
    phone = "9871112233"
    # Simulate an expired OTP record in store
    expired_time = datetime.now(timezone.utc) - timedelta(minutes=1)
    LIVE_OTP_STORE[phone] = OTPRecord(otp="889900", expires_at=expired_time, attempts=0)

    res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": phone,
        "otp": "889900"
    })
    assert res.status_code == 400
    assert "expired" in res.json()["detail"].lower()
    # Expired record must be cleaned up
    assert phone not in LIVE_OTP_STORE


def test_otp_rate_limiting_after_5_failed_attempts(client: TestClient, clean_otp_store):
    """
    Test strict brute-force protection:
    5 incorrect attempts must lock out the OTP and reject further attempts.
    """
    phone = "9872223344"
    valid_otp = "445566"
    future_expiry = datetime.now(timezone.utc) + timedelta(minutes=5)
    LIVE_OTP_STORE[phone] = OTPRecord(otp=valid_otp, expires_at=future_expiry, attempts=0)

    # Make 4 failed attempts
    for attempt in range(1, 5):
        fail_res = client.post("/api/v1/auth/verify-otp", json={
            "phone_number": phone,
            "otp": "000000"
        })
        assert fail_res.status_code == 400
        assert "Invalid OTP code" in fail_res.json()["detail"]
        assert LIVE_OTP_STORE[phone].attempts == attempt

    # 5th attempt with wrong OTP -> Triggers rate limit lockout
    fifth_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": phone,
        "otp": "000000"
    })
    assert fifth_res.status_code == 400

    # 6th attempt -> OTP store is purged, too many attempts message returned
    sixth_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": phone,
        "otp": valid_otp
    })
    assert sixth_res.status_code == 400
    assert "too many failed attempts" in sixth_res.json()["detail"].lower() or "no active otp" in sixth_res.json()["detail"].lower()


# ==============================================================================
# 2. FARMER PROFILE RETRIEVAL AND UPDATE TESTS
# ==============================================================================

def test_get_farmer_profile_unauthenticated_rejected(client: TestClient):
    """
    Test that unauthenticated requests to GET /api/v1/farmers/profile are rejected with 401.
    """
    res = client.get("/api/v1/farmers/profile")
    assert res.status_code == 401


def test_get_farmer_profile_authenticated(client: TestClient, authenticated_farmer: User, farmer_auth_headers: dict):
    """
    Test GET /api/v1/farmers/profile returns complete profile attributes.
    """
    res = client.get("/api/v1/farmers/profile", headers=farmer_auth_headers)
    assert res.status_code == 200, f"Expected 200, got: {res.text}"
    data = res.json()
    assert data["id"] == authenticated_farmer.id
    assert data["full_name"] == authenticated_farmer.full_name
    assert data["phone_number"] == authenticated_farmer.phone_number
    assert data["state"] == "Telangana"
    assert data["district"] == "Warangal"
    assert "completion_percentage" in data
    assert isinstance(data["crops_data"], list)


def test_put_farmer_profile_multi_crop_persistence_and_dynamic_completion(
    client: TestClient,
    authenticated_farmer: User,
    farmer_auth_headers: dict,
    db_session: Session
):
    """
    Test PUT /api/v1/farmers/profile updates:
    - land_size_acres
    - soil_type
    - irrigation_source
    - multiple crops (crops_data)
    - dynamic completion percentage progression to 100%
    """
    crops_payload = [
        {"crop_name": "Cotton", "variety": "Bollgard II", "area_acres": 2.5, "season": "Kharif"},
        {"crop_name": "Maize", "variety": "DHM-117", "area_acres": 1.5, "season": "Rabi"}
    ]

    update_payload = {
        "full_name": "Rameshwar Rao Goud",
        "land_size_acres": 4.0,
        "soil_type": "Black Cotton Soil (Regur)",
        "irrigation_source": "Borewell & Canal",
        "current_season": "Kharif 2026",
        "crops_data": crops_payload,
        "village": "Dharmaram",
        "mandal": "Geesugonda",
        "district": "Warangal",
        "state": "Telangana",
        "latitude": 17.9812,
        "longitude": 79.6105,
        "accuracy": 8.5
    }

    res = client.put("/api/v1/farmers/profile", json=update_payload, headers=farmer_auth_headers)
    assert res.status_code == 200, f"Expected 200, got: {res.text}"
    data = res.json()

    # Verify persisted attributes in response
    assert data["full_name"] == "Rameshwar Rao Goud"
    assert data["land_size_acres"] == 4.0
    assert data["soil_type"] == "Black Cotton Soil (Regur)"
    assert data["irrigation_source"] == "Borewell & Canal"
    assert len(data["crops_data"]) == 2
    assert data["crops_data"][0]["crop_name"] == "Cotton"
    assert data["crops_data"][1]["crop_name"] == "Maize"

    # Verify dynamic completion percentage calculation:
    # Personal (40%) + Land & Soil (20%) + Irrigation (20%) + Active Crops (20%) = 100%
    assert data["completion_percentage"] == 100

    # Verify GPS snapshot updated
    assert data["latitude"] == pytest.approx(17.9812, rel=1e-3)
    assert data["longitude"] == pytest.approx(79.6105, rel=1e-3)
    assert data["accuracy"] == 8.5

    # Verify database persistence via a fresh GET query
    get_res = client.get("/api/v1/farmers/profile", headers=farmer_auth_headers)
    assert get_res.status_code == 200
    saved_data = get_res.json()
    assert saved_data["completion_percentage"] == 100
    assert len(saved_data["crops_data"]) == 2
    assert saved_data["land_size_acres"] == 4.0


def test_profile_completion_intermediate_calculation(
    client: TestClient,
    farmer_auth_headers: dict
):
    """
    Test dynamic completion percentage recalculation when only partial fields are filled:
    e.g. land size only without irrigation or crops.
    """
    partial_payload = {
        "land_size_acres": 2.5,
        "soil_type": None,
        "irrigation_source": None,
        "crops_data": []
    }
    res = client.put("/api/v1/farmers/profile", json=partial_payload, headers=farmer_auth_headers)
    assert res.status_code == 200
    data = res.json()
    # Personal info intact (40%) + land size without soil (10%) = 50%
    assert 40 <= data["completion_percentage"] < 100


# ==============================================================================
# 3. LOGOUT ENDPOINT TESTS
# ==============================================================================

def test_farmer_logout_endpoint(client: TestClient, farmer_auth_headers: dict):
    """
    Test POST /api/v1/auth/logout terminates session cleanly.
    """
    res = client.post("/api/v1/auth/logout", headers=farmer_auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert "logged out" in data["message"].lower()
