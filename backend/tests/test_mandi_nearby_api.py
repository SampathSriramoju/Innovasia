"""
Backend QA Test Suite for Automatic Location-Based APMC Mandi Discovery API.
Tests GET /api/v1/mandi/nearby and GET /api/v1/market-prices/nearby:
1. Discovery with coordinates (Warangal: 17.9689, 79.5941)
2. Haversine distance accuracy and proximity bounds
3. Sorting logic:
   - 'distance' (nearest first, monotonic asc distance)
   - 'price_desc' (highest modal price first, monotonic desc price)
   - 'price_asc' (lowest modal price first, monotonic asc price)
4. Commodity filtering (Cotton, Chilli, Paddy, Maize)
5. Dynamic radius expansion (when initial radius yields no mandis)
6. Direct alias endpoint (/api/v1/market-prices/nearby)
7. Validation & Edge cases (missing coords, out-of-range lat/lon, invalid limits)
"""

import pytest
from fastapi.testclient import TestClient


def test_nearby_mandis_warangal_coordinates(client: TestClient):
    """
    Test 1: GET /api/v1/mandi/nearby with Warangal coordinates (17.9689, 79.5941).
    Verifies that nearby mandis are returned with complete metadata including
    latitude, longitude, and calculated distance in km.
    """
    response = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "radius_km": 150.0,
        "limit": 20
    })

    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
    data = response.json()

    assert "total_records" in data
    assert data["total_records"] > 0, "Should return nearby mandis for Warangal coordinates"
    assert data["farmer_latitude"] == pytest.approx(17.9689, rel=1e-3)
    assert data["farmer_longitude"] == pytest.approx(79.5941, rel=1e-3)
    assert data["search_radius_km"] >= 150.0

    records = data["records"]
    assert len(records) > 0

    first = records[0]
    assert "market" in first
    assert "district" in first
    assert "state" in first
    assert "commodity" in first
    assert "modal_price_inr" in first
    assert "distance_km" in first
    assert "latitude" in first
    assert "longitude" in first
    assert first["distance_km"] >= 0.0

    # The nearest mandi to Warangal coordinates should be Warangal APMC (< 15 km)
    warangal_mandis = [r for r in records if "warangal" in r["market"].lower()]
    assert len(warangal_mandis) > 0, "Warangal APMC must be present in nearby results"
    assert warangal_mandis[0]["distance_km"] < 15.0, f"Warangal APMC distance too large: {warangal_mandis[0]['distance_km']}"


def test_nearby_mandis_sorting_by_distance(client: TestClient):
    """
    Test 2: Verify sorting by distance ('sort_by=distance').
    Distances must be monotonically non-decreasing.
    """
    response = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "radius_km": 300.0,
        "sort_by": "distance",
        "limit": 30
    })

    assert response.status_code == 200
    data = response.json()
    records = data["records"]
    assert len(records) >= 3

    distances = [r["distance_km"] for r in records if r.get("distance_km") is not None]
    assert len(distances) == len(records)

    for i in range(len(distances) - 1):
        assert distances[i] <= distances[i + 1] + 0.001, (
            f"Distance sorting violation at index {i}: {distances[i]} > {distances[i+1]}"
        )


def test_nearby_mandis_sorting_by_price_desc(client: TestClient):
    """
    Test 3: Verify sorting by modal price descending ('sort_by=price_desc').
    Modal prices must be monotonically non-increasing.
    """
    response = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "radius_km": 300.0,
        "sort_by": "price_desc",
        "limit": 30
    })

    assert response.status_code == 200
    data = response.json()
    records = data["records"]
    assert len(records) >= 3

    prices = [r["modal_price_inr"] for r in records]
    for i in range(len(prices) - 1):
        assert prices[i] >= prices[i + 1] - 0.001, (
            f"Price desc sorting violation at index {i}: {prices[i]} < {prices[i+1]}"
        )


def test_nearby_mandis_sorting_by_price_asc(client: TestClient):
    """
    Test 4: Verify sorting by modal price ascending ('sort_by=price_asc').
    Modal prices must be monotonically non-decreasing.
    """
    response = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "radius_km": 300.0,
        "sort_by": "price_asc",
        "limit": 30
    })

    assert response.status_code == 200
    data = response.json()
    records = data["records"]
    assert len(records) >= 3

    prices = [r["modal_price_inr"] for r in records]
    for i in range(len(prices) - 1):
        assert prices[i] <= prices[i + 1] + 0.001, (
            f"Price asc sorting violation at index {i}: {prices[i]} > {prices[i+1]}"
        )


def test_nearby_mandis_commodity_filter(client: TestClient):
    """
    Test 5: Verify commodity filtering (Cotton, Chilli, Paddy).
    Every returned record must match the filtered commodity.
    """
    for crop in ["Cotton", "Chilli", "Paddy"]:
        response = client.get("/api/v1/mandi/nearby", params={
            "latitude": 17.9689,
            "longitude": 79.5941,
            "radius_km": 200.0,
            "commodity": crop,
            "limit": 20
        })

        assert response.status_code == 200
        data = response.json()
        assert data["filters_applied"]["commodity"].lower() == crop.lower()
        records = data["records"]
        assert len(records) > 0, f"Expected records for commodity {crop}"

        for r in records:
            assert crop.lower() in r["commodity"].lower(), (
                f"Record commodity {r['commodity']} does not match filter {crop}"
            )


def test_nearby_mandis_radius_expansion(client: TestClient):
    """
    Test 6: Verify automatic radius expansion when no mandis are in small radius.
    Using a very small radius (e.g. 1.0 km) where no APMC is located within 1 km,
    the service must auto-expand the radius to find mandis and flag radius_expanded=True.
    """
    # Coordinates in remote area of Telangana where no mandi is within 1 km
    response = client.get("/api/v1/mandi/nearby", params={
        "latitude": 18.2500,
        "longitude": 79.8000,
        "radius_km": 1.0,
        "limit": 10
    })

    assert response.status_code == 200
    data = response.json()
    assert data["radius_expanded"] is True, "Radius must be auto-expanded when initial radius is empty"
    assert data["search_radius_km"] > 1.0, "Effective search radius must be expanded beyond 1 km"
    assert len(data["records"]) > 0, "Must return mandis after expansion"


def test_nearby_mandis_direct_alias_endpoint(client: TestClient):
    """
    Test 7: Direct endpoint alias /api/v1/market-prices/nearby parity check.
    """
    res1 = client.get("/api/v1/mandi/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "commodity": "Cotton",
        "limit": 10
    })
    res2 = client.get("/api/v1/market-prices/nearby", params={
        "latitude": 17.9689,
        "longitude": 79.5941,
        "commodity": "Cotton",
        "limit": 10
    })

    assert res1.status_code == 200
    assert res2.status_code == 200
    data1 = res1.json()
    data2 = res2.json()

    assert data1["total_records"] == data2["total_records"]
    assert len(data1["records"]) == len(data2["records"])
    if data1["records"] and data2["records"]:
        assert data1["records"][0]["market"] == data2["records"][0]["market"]
        assert data1["records"][0]["modal_price_inr"] == data2["records"][0]["modal_price_inr"]


def test_nearby_mandis_invalid_edge_cases(client: TestClient):
    """
    Test 8: Error handling & validation on invalid/edge-case lat/lon parameters.
    """
    # Missing latitude
    res_no_lat = client.get("/api/v1/mandi/nearby", params={"longitude": 79.5941})
    assert res_no_lat.status_code == 422, "Missing latitude must return 422"

    # Missing longitude
    res_no_lon = client.get("/api/v1/mandi/nearby", params={"latitude": 17.9689})
    assert res_no_lon.status_code == 422, "Missing longitude must return 422"

    # Non-numeric latitude
    res_non_num = client.get("/api/v1/mandi/nearby", params={"latitude": "invalid", "longitude": 79.5941})
    assert res_non_num.status_code == 422, "Non-numeric latitude must return 422"

    # Out-of-range latitude (> 90.0)
    res_lat_high = client.get("/api/v1/mandi/nearby", params={"latitude": 95.5, "longitude": 79.5941})
    assert res_lat_high.status_code == 422, "Latitude > 90 must return 422"

    # Out-of-range latitude (< -90.0)
    res_lat_low = client.get("/api/v1/mandi/nearby", params={"latitude": -95.5, "longitude": 79.5941})
    assert res_lat_low.status_code == 422, "Latitude < -90 must return 422"

    # Out-of-range longitude (> 180.0)
    res_lon_high = client.get("/api/v1/mandi/nearby", params={"latitude": 17.9689, "longitude": 185.0})
    assert res_lon_high.status_code == 422, "Longitude > 180 must return 422"

    # Out-of-range longitude (< -180.0)
    res_lon_low = client.get("/api/v1/mandi/nearby", params={"latitude": 17.9689, "longitude": -185.0})
    assert res_lon_low.status_code == 422, "Longitude < -180 must return 422"

    # Invalid limit (0 or negative)
    res_zero_lim = client.get("/api/v1/mandi/nearby", params={"latitude": 17.9689, "longitude": 79.5941, "limit": 0})
    assert res_zero_lim.status_code == 422, "Limit < 1 must return 422"

    # Invalid radius (0 or negative)
    res_zero_rad = client.get("/api/v1/mandi/nearby", params={"latitude": 17.9689, "longitude": 79.5941, "radius_km": 0})
    assert res_zero_rad.status_code == 422, "Radius < 1 must return 422"
