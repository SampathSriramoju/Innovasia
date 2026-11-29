"""
Automated Test Suite: Dynamic APMC Mandi Discovery, AGMARKNET Integration, and Grounded Price Integrity.

Tests:
1. GET /api/v1/mandi/prices:
   - Fetches authentic AGMARKNET mandi records.
   - Filters by commodity, district, and state.
   - Enforces pagination limits and responses.
2. GET /api/v1/mandi/nearby:
   - Discovers nearby APMC markets based on GPS latitude and longitude.
   - Calculates Haversine distance in km for each mandi.
   - Verifies sorting options (distance ascending, price descending, price ascending).
   - Verifies progressive radius expansion when nearby radius has no markets.
3. Zero-Price Filtering & Price Authenticity:
   - Strictly enforces NO ₹0 prices, NO negative prices, and NO fabricated values.
   - Invariant: 0 < min_price <= modal_price <= max_price.
   - Verifies data freshness timestamp (as_of_date) and arrival_date.
"""

import pytest
from datetime import datetime, date
from fastapi.testclient import TestClient
from app.integrations.mandi import mandi_service, AUTHENTIC_AGMARKNET_DATA


# ==============================================================================
# 1. GET /api/v1/mandi/prices ENDPOINT TESTS
# ==============================================================================

def test_get_mandi_prices_general(client: TestClient):
    """
    Test GET /api/v1/mandi/prices returns authentic AGMARKNET records with metadata.
    """
    res = client.get("/api/v1/mandi/prices", params={"limit": 20})
    assert res.status_code == 200, f"Expected 200, got: {res.text}"
    data = res.json()

    assert "total_records" in data
    assert data["total_records"] > 0
    assert "data_source" in data
    assert "as_of_date" in data
    assert "records" in data
    assert len(data["records"]) <= 20

    first = data["records"][0]
    assert "commodity" in first
    assert "market" in first
    assert "district" in first
    assert "state" in first
    assert "arrival_date" in first
    assert "modal_price_inr" in first


def test_get_mandi_prices_commodity_filter(client: TestClient):
    """
    Test filtering by commodity (e.g. 'Cotton', 'Chilli', 'Paddy').
    """
    for crop in ["Cotton", "Chilli", "Paddy"]:
        res = client.get("/api/v1/mandi/prices", params={"commodity": crop, "limit": 10})
        assert res.status_code == 200
        data = res.json()
        records = data["records"]
        assert len(records) > 0, f"Should return records for {crop}"
        for r in records:
            assert crop.lower() in r["commodity"].lower()


def test_get_mandi_prices_district_filter(client: TestClient):
    """
    Test filtering by district (e.g. 'Warangal').
    """
    res = client.get("/api/v1/mandi/prices", params={"district": "Warangal", "limit": 20})
    assert res.status_code == 200
    data = res.json()
    records = data["records"]
    assert len(records) > 0
    for r in records:
        assert r["district"].lower() == "warangal"


# ==============================================================================
# 2. GET /api/v1/mandi/nearby ENDPOINT TESTS
# ==============================================================================

def test_get_mandi_nearby_warangal_coordinates(client: TestClient):
    """
    Test GET /api/v1/mandi/nearby with Warangal coordinates (17.9689, 79.5941).
    Verifies that distances are calculated and markets are returned within search radius.
    """
    lat, lng = 17.9689, 79.5941
    res = client.get("/api/v1/mandi/nearby", params={
        "latitude": lat,
        "longitude": lng,
        "radius_km": 150.0,
        "limit": 25
    })
    assert res.status_code == 200, f"Expected 200, got: {res.text}"
    data = res.json()

    assert data["farmer_latitude"] == pytest.approx(lat, rel=1e-3)
    assert data["farmer_longitude"] == pytest.approx(lng, rel=1e-3)
    assert data["total_records"] > 0
    records = data["records"]

    # All returned mandis must have distance_km >= 0
    for r in records:
        assert "distance_km" in r
        assert r["distance_km"] >= 0.0
        assert "latitude" in r
        assert "longitude" in r

    # Default sort is distance ascending: verify monotonic distance
    distances = [r["distance_km"] for r in records]
    assert distances == sorted(distances), "Records must be sorted by distance ascending"


def test_get_mandi_nearby_sorting_options(client: TestClient):
    """
    Test sort_by options:
    - 'distance': nearest mandi first.
    - 'price_desc': highest modal price first.
    - 'price_asc': lowest modal price first.
    """
    lat, lng = 17.9689, 79.5941

    # 1. Sort by price descending
    res_desc = client.get("/api/v1/mandi/nearby", params={
        "latitude": lat,
        "longitude": lng,
        "radius_km": 300.0,
        "sort_by": "price_desc",
        "limit": 20
    })
    assert res_desc.status_code == 200
    prices_desc = [r["modal_price_inr"] for r in res_desc.json()["records"]]
    assert len(prices_desc) >= 2
    assert prices_desc == sorted(prices_desc, reverse=True), "Records must be sorted by modal price descending"

    # 2. Sort by price ascending
    res_asc = client.get("/api/v1/mandi/nearby", params={
        "latitude": lat,
        "longitude": lng,
        "radius_km": 300.0,
        "sort_by": "price_asc",
        "limit": 20
    })
    assert res_asc.status_code == 200
    prices_asc = [r["modal_price_inr"] for r in res_asc.json()["records"]]
    assert len(prices_asc) >= 2
    assert prices_asc == sorted(prices_asc), "Records must be sorted by modal price ascending"


def test_get_mandi_nearby_radius_auto_expansion(client: TestClient):
    """
    Test progressive radius auto-expansion when a small initial radius (e.g. 2 km)
    contains no APMC mandi yard. The system must expand to discover regional mandis.
    """
    # Coordinates in rural area far from mandi yard center
    res = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.5000,
        "longitude": 79.2000,
        "radius_km": 2.0,  # Unusually small radius
        "commodity": "Cotton"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["total_records"] > 0
    # Search radius should have expanded beyond the initial 2.0 km
    assert data["search_radius_km"] > 2.0


# ==============================================================================
# 3. STRICT ZERO-PRICE FILTERING & DATA FRESHNESS
# ==============================================================================

def test_zero_price_filtering_in_all_mandi_endpoints(client: TestClient):
    """
    CRITICAL STATUTORY AUDIT:
    Under NO circumstances should any market record report ₹0, negative prices,
    or inverted price ranges (min > max).
    Tests across /prices, /nearby, and raw records.
    """
    # 1. Audit /prices endpoint
    res_prices = client.get("/api/v1/mandi/prices", params={"limit": 100})
    assert res_prices.status_code == 200
    for r in res_prices.json()["records"]:
        min_p = r["min_price_inr"]
        max_p = r["max_price_inr"]
        modal_p = r["modal_price_inr"]

        assert min_p > 0, f"Violation: min_price ₹{min_p} must be strictly positive in {r['market']}"
        assert max_p > 0, f"Violation: max_price ₹{max_p} must be strictly positive in {r['market']}"
        assert modal_p > 0, f"Violation: modal_price ₹{modal_p} must be strictly positive in {r['market']}"
        assert min_p <= modal_p <= max_p, f"Violation: Inconsistent price band [{min_p}, {modal_p}, {max_p}] in {r['market']}"

    # 2. Audit /nearby endpoint
    res_nearby = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "radius_km": 200.0,
        "limit": 50
    })
    assert res_nearby.status_code == 200
    for r in res_nearby.json()["records"]:
        min_p = r["min_price_inr"]
        max_p = r["max_price_inr"]
        modal_p = r["modal_price_inr"]

        assert min_p > 0
        assert max_p > 0
        assert modal_p > 0
        assert min_p <= modal_p <= max_p


def test_mandi_data_freshness_and_arrival_dates(client: TestClient):
    """
    Test that returned records contain valid ISO arrival dates and recent timestamps.
    """
    res = client.get("/api/v1/mandi/prices", params={"limit": 20})
    assert res.status_code == 200
    data = res.json()

    # as_of_date must be present and parseable
    as_of = data.get("as_of_date")
    assert as_of is not None
    # Validate date format (YYYY-MM-DD)
    parsed_as_of = date.fromisoformat(as_of[:10])
    assert parsed_as_of.year >= 2026

    # Arrival dates in records
    for r in data["records"]:
        arr_date = r.get("arrival_date")
        assert arr_date is not None
        parsed_arr = date.fromisoformat(arr_date[:10])
        assert parsed_arr.year >= 2026
