import pytest
from datetime import datetime, timezone, timedelta
from app.core.config import settings
from app.core.security import decode_access_token, create_access_token
from app.database.models import User, FarmerProfile
from app.database.base import auto_migrate_db
from app.api.v1.endpoints.auth import LIVE_OTP_STORE, OTPRecord
from app.api.v1.endpoints.farmers import calculate_profile_completion

def test_request_otp_and_verify_token_payload(client, db_session):
    # Request OTP
    req = client.post("/api/v1/auth/request-otp", json={"phone_number": "9876543210"})
    assert req.status_code == 200
    otp = req.json()["dev_otp"]

    # Verify OTP
    res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "9876543210",
        "otp": otp,
        "preferred_lang": "te",
        "full_name": "Rao Bahadur"
    })
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    token = data["access_token"]

    payload = decode_access_token(token)
    assert payload is not None
    assert payload.get("farmer_id") is not None
    assert payload.get("lang") == "te"
    assert payload.get("role") == "farmer"

def test_verify_otp_rate_limiting_max_5_failed_attempts(client):
    req = client.post("/api/v1/auth/request-otp", json={"phone_number": "9777666555"})
    assert req.status_code == 200

    # 4 failed attempts
    for _ in range(4):
        bad_res = client.post("/api/v1/auth/verify-otp", json={
            "phone_number": "9777666555",
            "otp": "000000"
        })
        assert bad_res.status_code == 400
        assert "Invalid OTP code" in bad_res.json()["detail"]

    # 5th failed attempt triggers too many failed attempts
    fifth_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "9777666555",
        "otp": "000000"
    })
    assert fifth_res.status_code == 400
    assert "Too many failed attempts" in fifth_res.json()["detail"]

    # Subsequent attempt fails because OTP record was invalidated
    subsequent_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "9777666555",
        "otp": "123456"
    })
    assert subsequent_res.status_code == 400
    assert "No active OTP request found" in subsequent_res.json()["detail"]

def test_verify_otp_expired(client):
    # Set an already expired OTP
    phone = "9666555444"
    LIVE_OTP_STORE[phone] = OTPRecord(
        otp="123456",
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
        attempts=0
    )

    res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": phone,
        "otp": "123456"
    })
    assert res.status_code == 400
    assert "OTP code has expired" in res.json()["detail"]

def test_logout_endpoint(client):
    res = client.post("/api/v1/auth/logout")
    assert res.status_code == 200
    assert res.json() == {
        "status": "success",
        "message": "Logged out successfully"
    }

def test_auth_register_endpoint(client, db_session):
    phone = "9555444333"
    res = client.post("/api/v1/auth/register", json={
        "name": "Sita Devi",
        "phone": phone,
        "language": "te",
        "state": "Telangana",
        "district": "Warangal",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "land_size_acres": 5.0,
        "soil_type": "Black soil",
        "irrigation_source": "Borewell",
        "current_season": "Kharif",
        "crops": [
            {"name": "Cotton", "variety": "Bunny Bt-II", "season": "Kharif", "sowing_date": "2026-06-15"}
        ]
    })
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert "access_token" in data
    assert data["user"]["full_name"] == "Sita Devi"
    assert data["user"]["preferred_lang"] == "te"
    assert data["user"]["profile"]["land_size_acres"] == 5.0
    assert data["user"]["profile"]["soil_type"] == "Black soil"
    assert data["user"]["profile"]["irrigation_source"] == "Borewell"
    assert data["user"]["profile"]["current_season"] == "Kharif"
    assert len(data["user"]["profile"]["crops"]) == 1
    # Full profile completion: 40 + 20 + 20 + 20 = 100
    assert data["user"]["profile"]["completion_percentage"] == 100

def test_farmer_profile_get_and_alias(client, farmer_token):
    headers = {"Authorization": f"Bearer {farmer_token}"}

    # Test /api/v1/farmers/profile
    res1 = client.get("/api/v1/farmers/profile", headers=headers)
    assert res1.status_code == 200
    p1 = res1.json()
    assert "full_name" in p1
    assert "phone_number" in p1
    assert "state" in p1
    assert "district" in p1
    assert "mandal" in p1
    assert "village" in p1
    assert "crops" in p1
    assert "completion_percentage" in p1

    # Test /api/v1/farmer/profile alias
    res2 = client.get("/api/v1/farmer/profile", headers=headers)
    assert res2.status_code == 200
    p2 = res2.json()
    assert p2["full_name"] == p1["full_name"]
    assert p2["id"] == p1["id"]

def test_farmer_profile_put_and_completion_stages(client, farmer_token, db_session):
    headers = {"Authorization": f"Bearer {farmer_token}"}

    # 1. Update with only base personal info, clear land/crops
    put1 = client.put("/api/v1/farmers/profile", json={
        "full_name": "Ramu K",
        "state": "Telangana",
        "district": "Warangal",
        "mandal": "Geesugonda",
        "village": "Dharmaram",
        "land_size_acres": 0.0,
        "soil_type": None,
        "irrigation_source": None,
        "crops": []
    }, headers=headers)
    assert put1.status_code == 200
    d1 = put1.json()
    assert d1["full_name"] == "Ramu K"
    assert d1["crops"] == []
    # Base info only: 40%
    assert d1["completion_percentage"] == 40

    # 2. Add land size and soil type -> +20% (total 60%)
    put2 = client.put("/api/v1/farmer/profile", json={
        "land_size_acres": 4.5,
        "soil_type": "Red soil"
    }, headers=headers)
    assert put2.status_code == 200
    d2 = put2.json()
    assert d2["land_size_acres"] == 4.5
    assert d2["soil_type"] == "Red soil"
    assert d2["completion_percentage"] == 60

    # 3. Add irrigation source -> +20% (total 80%)
    put3 = client.put("/api/v1/farmers/profile", json={
        "irrigation_source": "Canal"
    }, headers=headers)
    assert put3.status_code == 200
    d3 = put3.json()
    assert d3["irrigation_source"] == "Canal"
    assert d3["completion_percentage"] == 80

    # 4. Add crops list -> +20% (total 100%)
    crops_payload = [
        {"name": "Cotton", "variety": "Bunny", "season": "Kharif", "sowing_date": "2026-06-15"},
        {"name": "Chilli", "variety": "Teja", "season": "Kharif", "sowing_date": "2026-07-01"}
    ]
    put4 = client.put("/api/v1/farmer/profile", json={
        "crops": crops_payload,
        "current_season": "Kharif"
    }, headers=headers)
    assert put4.status_code == 200
    d4 = put4.json()
    assert len(d4["crops"]) == 2
    assert d4["crops"][0]["name"] == "Cotton"
    assert d4["crops"][1]["variety"] == "Teja"
    assert d4["current_season"] == "Kharif"
    assert d4["completion_percentage"] == 100

def test_database_auto_migration_idempotent(db_engine):
    # Calling auto_migrate_db multiple times must be completely safe and zero-downtime
    auto_migrate_db(db_engine)
    auto_migrate_db(db_engine)
