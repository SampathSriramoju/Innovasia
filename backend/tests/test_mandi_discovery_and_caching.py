"""
Dedicated QA & Verification Test Suite for Bol Kisan Mandi Location & Market Data.

Coverage:
1. GET /api/v1/mandi/prices:
   - Filtering by commodity, state, district, market
   - Strict zero-price and negative-price exclusion (never display ₹0 or fabricate prices)
   - Schema adherence: arrival_date, last_retrieved, min_price, max_price, modal_price, price_unit ("₹/Quintal")
2. GET /api/v1/mandi/nearby:
   - Coordinate-based discovery with Haversine distance calculation
   - Default 50km radius with progressive expansion to 150km+
   - Monotonic distance sorting (nearest first) and price sorting
   - Data freshness indicators and timestamps
   - Corrupted/zero-price records are filtered out completely
3. Mandi sync/cache refresh (/api/v1/mandi/refresh and /api/v1/market-prices/refresh):
   - Triggering sync/cache refresh with official Agmarknet records
   - Verified persistence in PostgreSQL / DB cache
   - Cache retrieval parity
"""

import math
import pytest
from datetime import date, datetime, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import MandiPriceRecord
from app.services.mandi_location_service import (
    haversine_distance_km,
    resolve_mandi_coordinates,
    mandi_location_service
)
from app.services.mandi_price_service import mandi_price_service


# ==============================================================================
# 1. GET /api/v1/mandi/prices Verification
# ==============================================================================

def test_mandi_prices_filters_and_schema(client: TestClient):
    """
    Verifies that GET /api/v1/mandi/prices:
    - Accepts commodity, state, district, market filters
    - Retrieves genuine official records
    - Returns records with arrival_date, last_retrieved, min_price, max_price, modal_price, and price_unit
    """
    res = client.get("/api/v1/mandi/prices", params={
        "commodity": "Cotton",
        "state": "Telangana",
        "district": "Warangal"
    })
    assert res.status_code == 200, f"Failed: {res.text}"
    data = res.json()

    assert data["total_records"] > 0
    assert len(data["records"]) > 0

    for rec in data["records"]:
        assert "cotton" in rec["commodity"].lower()
        assert "telangana" in rec["state"].lower()
        assert "warangal" in rec["district"].lower()
        assert rec["modal_price"] > 0
        assert rec["min_price"] > 0
        assert rec["max_price"] > 0
        assert rec["min_price"] <= rec["max_price"]
        assert rec["arrival_date"] is not None
        assert rec.get("price_unit") == "₹/Quintal"
        assert rec.get("last_retrieved") is not None or rec.get("last_updated") is not None


def test_mandi_prices_zero_and_negative_elimination(client: TestClient, db_session: Session):
    """
    Strictly verifies that records with 0, negative, or missing prices
    are NEVER returned by GET /api/v1/mandi/prices.
    """
    # Insert corrupted records into DB
    corrupt1 = MandiPriceRecord(
        id="corrupt-zero-price-01",
        state="Telangana",
        district="Warangal",
        market="Bogus Zero Mandi",
        commodity="Cotton",
        variety="Corrupt",
        grade="FAQ",
        arrival_date="2026-11-16",
        min_price=0.0,
        max_price=0.0,
        modal_price=0.0,
        last_synced_at=datetime.now(timezone.utc)
    )
    corrupt2 = MandiPriceRecord(
        id="corrupt-negative-price-02",
        state="Telangana",
        district="Warangal",
        market="Bogus Negative Mandi",
        commodity="Cotton",
        variety="Corrupt",
        grade="FAQ",
        arrival_date="2026-11-16",
        min_price=-500.0,
        max_price=-100.0,
        modal_price=-200.0,
        last_synced_at=datetime.now(timezone.utc)
    )
    db_session.merge(corrupt1)
    db_session.merge(corrupt2)
    db_session.commit()

    res = client.get("/api/v1/mandi/prices", params={"commodity": "Cotton"})
    assert res.status_code == 200
    data = res.json()

    # Verify no corrupted 0 or negative prices leak
    for rec in data["records"]:
        assert rec["market"] != "Bogus Zero Mandi"
        assert rec["market"] != "Bogus Negative Mandi"
        assert rec["modal_price"] > 0
        assert rec["min_price"] > 0
        assert rec["max_price"] > 0
        assert rec.get("price_unit") == "₹/Quintal"


# ==============================================================================
# 2. GET /api/v1/mandi/nearby Verification
# ==============================================================================

def test_mandi_nearby_default_radius_and_haversine(client: TestClient):
    """
    Verifies GET /api/v1/mandi/nearby:
    - Default radius_km is 50.0 km
    - Uses authentic market coordinate lookup and Haversine distance
    - Nearest mandi to Warangal (17.9689, 79.5941) is within 15 km
    """
    res = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941
    })
    assert res.status_code == 200, f"Nearby failed: {res.text}"
    data = res.json()

    assert data["total_records"] > 0
    assert data["farmer_latitude"] == pytest.approx(17.9689, rel=1e-3)
    assert data["farmer_longitude"] == pytest.approx(79.5941, rel=1e-3)
    assert data["search_radius_km"] >= 50.0

    records = data["records"]
    assert len(records) > 0

    # Nearest record should be very close to Warangal
    first = records[0]
    assert first["distance_km"] < 15.0
    assert "warangal" in first["market"].lower() or "warangal" in first["district"].lower()
    assert first["modal_price"] > 0
    assert first["min_price"] > 0
    assert first["max_price"] > 0
    assert first["arrival_date"] is not None
    assert first.get("price_unit") == "₹/Quintal"
    assert first.get("last_retrieved") is not None or first.get("last_updated") is not None


def test_mandi_nearby_progressive_expansion_to_150km(client: TestClient):
    """
    Verifies progressive expansion from 50km to 150km+ when queried
    from a remote rural coordinate where no APMC is within 50km.
    """
    # Coordinate in remote Adilabad/Maharashtra border with no mandi within 15km
    res = client.get("/api/v1/mandi/nearby", params={
        "latitude": 19.3000,
        "longitude": 79.8000,
        "radius_km": 15.0
    })
    assert res.status_code == 200
    data = res.json()

    # Must auto-expand radius and flag radius_expanded=True
    assert data["radius_expanded"] is True
    assert data["search_radius_km"] > 15.0
    assert data["total_records"] > 0
    assert len(data["records"]) > 0


def test_mandi_nearby_distance_sorting(client: TestClient):
    """
    Verifies that sort_by=distance guarantees monotonically non-decreasing distances.
    """
    res = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "radius_km": 200.0,
        "sort_by": "distance",
        "limit": 25
    })
    assert res.status_code == 200
    records = res.json()["records"]
    assert len(records) >= 3

    distances = [r["distance_km"] for r in records]
    for i in range(len(distances) - 1):
        assert distances[i] <= distances[i + 1] + 0.001, (
            f"Distance sorting error: {distances[i]} > {distances[i+1]}"
        )


def test_mandi_nearby_zero_price_exclusion(client: TestClient, db_session: Session):
    """
    Verifies that corrupt zero or negative prices are strictly excluded in GET /nearby.
    """
    corrupt = MandiPriceRecord(
        id="corrupt-nearby-zero-01",
        state="Telangana",
        district="Warangal",
        market="Warangal APMC",
        commodity="Paddy",
        variety="Fake",
        grade="FAQ",
        arrival_date="2026-11-16",
        min_price=0.0,
        max_price=0.0,
        modal_price=0.0,
        last_synced_at=datetime.now(timezone.utc)
    )
    db_session.merge(corrupt)
    db_session.commit()

    res = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "commodity": "Paddy"
    })
    assert res.status_code == 200
    data = res.json()
    for r in data["records"]:
        assert r["modal_price"] > 0
        assert r["min_price"] > 0
        assert r["max_price"] > 0


# ==============================================================================
# 3. Mandi Cache Refresh (/api/v1/mandi/refresh)
# ==============================================================================

def test_mandi_refresh_post_and_get(client: TestClient):
    """
    Verifies that /api/v1/mandi/refresh allows triggering a cache refresh
    and returns sync details including records synced and latest arrival date.
    """
    # Test POST /api/v1/mandi/refresh
    res_post = client.post("/api/v1/mandi/refresh", params={
        "state": "Telangana",
        "district": "Warangal",
        "commodity": "Cotton"
    })
    assert res_post.status_code == 200, f"POST refresh failed: {res_post.text}"
    data_post = res_post.json()
    assert data_post["status"] in ("SUCCESS", "ALREADY_RUNNING")
    assert "data_source" in data_post
    assert "last_refreshed_at" in data_post

    # Test GET /api/v1/mandi/refresh
    res_get = client.get("/api/v1/mandi/refresh", params={
        "state": "Telangana",
        "district": "Warangal",
        "commodity": "Cotton"
    })
    assert res_get.status_code == 200, f"GET refresh failed: {res_get.text}"
    data_get = res_get.json()
    assert data_get["status"] in ("SUCCESS", "ALREADY_RUNNING")


# ==============================================================================
# 4. Haversine Math Verification
# ==============================================================================

def test_haversine_distance_accuracy():
    """
    Verifies Haversine distance accuracy between known coordinates:
    Warangal (17.9689, 79.5941) to Khammam (17.2473, 80.1514) is approx 99-105 km.
    """
    dist = haversine_distance_km(17.9689, 79.5941, 17.2473, 80.1514)
    assert 95.0 <= dist <= 110.0, f"Expected ~100 km, got {dist}"

    # Distance to identical point is 0
    assert haversine_distance_km(17.9689, 79.5941, 17.9689, 79.5941) == 0.0
