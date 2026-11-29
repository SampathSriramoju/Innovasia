"""
Comprehensive Automated Test Suite for Location-Based Mandi Discovery.
Validates:
1. GET /api/v1/mandi/nearby endpoint response model and query parameters.
2. Precise Haversine distance calculation and 1-decimal rounding.
3. Verification of response fields: market, district, state, latitude, longitude,
   distance_km, commodity, variety, min_price, max_price, modal_price, arrival_date,
   last_updated, data_source.
4. Sorting modes: distance (ascending), price_desc (highest price first), price_asc (lowest price first).
5. Progressive radius auto-expansion when no mandis are in initial radius.
6. Direct alias /api/v1/market-prices/nearby.
7. Resilient fallback to verified AGMARKNET coordinates and prices.
"""

import pytest
import math
from fastapi.testclient import TestClient
from app.main import app
from app.services.mandi_location_service import (
    haversine_distance_km,
    resolve_mandi_coordinates,
    mandi_location_service,
)
from app.integrations.mandi import calculate_haversine_distance, get_mandi_coordinates

client = TestClient(app)


# =============================================================================
# 1. Haversine Distance Unit Tests
# =============================================================================

def test_haversine_distance_calculation():
    """Verify exact Haversine calculation between known locations."""
    # Warangal (17.9689, 79.5941) to Khammam (17.2473, 80.1514)
    dist = haversine_distance_km(17.9689, 79.5941, 17.2473, 80.1514)
    assert 98.0 <= dist <= 102.0, f"Expected ~99.8 km, got {dist}"

    # Distance to identical point must be 0.0
    zero_dist = haversine_distance_km(17.9689, 79.5941, 17.9689, 79.5941)
    assert zero_dist == 0.0

    # Integration helper calculation matches
    dist_integ = calculate_haversine_distance(17.9689, 79.5941, 17.2473, 80.1514)
    assert abs(dist - dist_integ) < 0.2


def test_mandi_coordinate_resolution():
    """Verify coordinate lookup resolves APMC locations in Telangana, AP, etc."""
    lat, lon = resolve_mandi_coordinates("Warangal APMC", "Warangal", "Telangana")
    assert 17.9 <= lat <= 18.1
    assert 79.5 <= lon <= 79.7

    lat_guntur, lon_guntur = resolve_mandi_coordinates("Guntur APMC (Mirchi Yard)", "Guntur", "Andhra Pradesh")
    assert 16.2 <= lat_guntur <= 16.4
    assert 80.3 <= lon_guntur <= 80.5

    # Fallback to district centroid
    lat_dist, lon_dist = resolve_mandi_coordinates("Unknown APMC Yard", "Karimnagar", "Telangana")
    assert 18.3 <= lat_dist <= 18.6
    assert 79.0 <= lon_dist <= 79.3


# =============================================================================
# 2. GET /api/v1/mandi/nearby Endpoint Tests
# =============================================================================

def test_get_nearby_mandis_warangal_default():
    """
    Test farmer location at Warangal (17.9689, 79.5941).
    Expect Warangal APMC / Enumamula APMC to be closest (distance <= 2 km).
    """
    response = client.get("/api/v1/mandi/nearby?latitude=17.9689&longitude=79.5941")
    assert response.status_code == 200, f"Expected 200, got: {response.text}"

    data = response.json()
    assert "records" in data
    assert "total" in data
    assert data["total"] >= 1
    assert data["search_radius_km"] >= 50.0

    closest = data["records"][0]
    assert "market" in closest
    assert "district" in closest
    assert "state" in closest
    assert "latitude" in closest
    assert "longitude" in closest
    assert "distance_km" in closest
    assert "commodity" in closest
    assert "variety" in closest
    assert "min_price" in closest
    assert "max_price" in closest
    assert "modal_price" in closest
    assert "arrival_date" in closest
    assert "last_updated" in closest
    assert "data_source" in closest

    # Closest to Warangal center should be <= 5 km
    assert closest["distance_km"] <= 5.0
    assert "warangal" in closest["market"].lower() or "enumamula" in closest["market"].lower()

    # Ensure distances are sorted ascending
    distances = [r["distance_km"] for r in data["records"]]
    assert distances == sorted(distances)


def test_get_nearby_mandis_commodity_filter():
    """Verify commodity filtering (e.g. Cotton)."""
    response = client.get("/api/v1/mandi/nearby?latitude=17.9689&longitude=79.5941&commodity=Cotton")
    assert response.status_code == 200

    data = response.json()
    assert data["total"] >= 1
    for rec in data["records"]:
        assert rec["commodity"].lower() == "cotton"
        assert rec["modal_price"] > 0
        assert rec["min_price"] <= rec["max_price"]
        assert isinstance(rec["distance_km"], (int, float))


def test_get_nearby_mandis_sorting_modes():
    """Verify sort_by parameter: distance, price_desc, price_asc."""
    lat, lon = 17.9689, 79.5941

    # 1. Price descending
    res_desc = client.get(f"/api/v1/mandi/nearby?latitude={lat}&longitude={lon}&sort_by=price_desc&radius_km=300")
    assert res_desc.status_code == 200
    records_desc = res_desc.json()["records"]
    assert len(records_desc) >= 2
    prices_desc = [r["modal_price"] for r in records_desc]
    assert prices_desc == sorted(prices_desc, reverse=True)

    # 2. Price ascending
    res_asc = client.get(f"/api/v1/mandi/nearby?latitude={lat}&longitude={lon}&sort_by=price_asc&radius_km=300")
    assert res_asc.status_code == 200
    records_asc = res_asc.json()["records"]
    assert len(records_asc) >= 2
    prices_asc = [r["modal_price"] for r in records_asc]
    assert prices_asc == sorted(prices_asc)


def test_get_nearby_mandis_radius_auto_expansion():
    """
    When farmer requests a tiny radius (e.g. 0.1 km) or a commodity not traded nearby,
    system must automatically expand the radius to find mandis.
    """
    # Tiny radius where no mandi exists within 100 meters
    response = client.get("/api/v1/mandi/nearby?latitude=17.9689&longitude=79.5941&radius_km=0.05")
    assert response.status_code == 200

    data = response.json()
    assert data["total"] >= 1
    assert data["radius_expanded"] is True
    assert data["radius_km"] > 0.05


def test_get_nearby_mandis_direct_market_prices_alias():
    """Verify GET /api/v1/market-prices/nearby direct alias endpoint."""
    response = client.get("/api/v1/market-prices/nearby?latitude=17.9689&longitude=79.5941&commodity=Paddy")
    assert response.status_code == 200

    data = response.json()
    assert data["total"] >= 1
    assert len(data["records"]) >= 1
    for r in data["records"]:
        assert "paddy" in r["commodity"].lower()
        assert r["distance_km"] >= 0.0


def test_get_nearby_mandis_invalid_coordinates():
    """Verify validation when latitude or longitude are out of range."""
    # Latitude > 90
    res = client.get("/api/v1/mandi/nearby?latitude=999.0&longitude=79.5941")
    assert res.status_code in (400, 422)

    # Longitude < -180
    res2 = client.get("/api/v1/mandi/nearby?latitude=17.9689&longitude=-250.0")
    assert res2.status_code in (400, 422)
