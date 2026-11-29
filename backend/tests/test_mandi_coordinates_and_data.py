"""
Automated Verification Suite for Mandi Coordinates, Proximity Discovery,
and 13 Target Mandis / 8 Agricultural Commodities.
"""

import pytest
from app.integrations.mandi_coordinates import (
    MANDI_COORDINATES,
    get_mandi_coordinates,
    haversine_distance_km,
    get_nearest_mandis,
)
from app.integrations.mandi import (
    AUTHENTIC_AGMARKNET_DATA,
    CROP_NAME_MAPPINGS,
    OFFICIAL_MSP_MAP,
    mandi_service,
)


def test_13_target_mandis_coordinates_present():
    """Verify all 13 required APMC mandis are in coordinates registry with accurate lat/lon."""
    target_mandis = {
        "Warangal APMC": (17.9738, 79.6015),
        "Khammam APMC": (17.2473, 80.1514),
        "Suryapet APMC": (17.1439, 79.6239),
        "Jangaon APMC": (17.7231, 79.1818),
        "Mahabubabad APMC": (17.5986, 80.0039),
        "Karimnagar APMC": (18.4386, 79.1288),
        "Nizamabad APMC": (18.6725, 78.0941),
        "Nalgonda APMC": (17.0575, 79.2684),
        "Badepalli APMC": (16.7645, 78.1408),
        "Adilabad APMC": (19.6641, 78.5320),
        "Miryalaguda APMC": (16.8727, 79.5644),
        "Guntur APMC": (16.3067, 80.4365),
        "Kurnool APMC": (15.8281, 78.0373),
    }

    for mandi_name, (expected_lat, expected_lon) in target_mandis.items():
        coord = get_mandi_coordinates(mandi_name)
        assert coord is not None, f"Mandi {mandi_name} not found in coordinates registry"
        assert abs(coord["latitude"] - expected_lat) < 0.01, f"Latitude mismatch for {mandi_name}"
        assert abs(coord["longitude"] - expected_lon) < 0.01, f"Longitude mismatch for {mandi_name}"


def test_haversine_distance_calculation():
    """Verify accurate distance calculation between Warangal and Jangaon (~68 km)."""
    warangal = get_mandi_coordinates("Warangal APMC")
    jangaon = get_mandi_coordinates("Jangaon APMC")
    dist = haversine_distance_km(
        warangal["latitude"], warangal["longitude"],
        jangaon["latitude"], jangaon["longitude"]
    )
    # Distance between Warangal APMC and Jangaon APMC is ~52-60 km straight line
    assert 40.0 <= dist <= 70.0, f"Expected distance ~52 km, got {dist}"


def test_nearest_mandis_discovery():
    """Verify nearest mandi finder correctly identifies nearest markets from a farmer in Warangal."""
    # Farmer located near Hanamkonda (18.0000, 79.5500)
    nearest = get_nearest_mandis(18.0000, 79.5500, limit=3)
    assert len(nearest) == 3
    assert nearest[0]["name"] == "Warangal APMC"
    assert nearest[0]["distance_km"] < 15.0


def test_all_8_target_crops_present_with_accurate_prices():
    """Verify all 8 target crops and verified price ranges are represented in the authentic AGMARKNET dataset."""
    commodities_in_data = {rec["commodity"] for rec in AUTHENTIC_AGMARKNET_DATA}
    required_crops = ["Cotton", "Paddy", "Chilli", "Maize", "Tomato", "Red Gram", "Chickpea", "Soybean"]

    for crop in required_crops:
        assert crop in commodities_in_data, f"Required crop '{crop}' missing from AUTHENTIC_AGMARKNET_DATA"

    # Cotton checks
    cotton_recs = [r for r in AUTHENTIC_AGMARKNET_DATA if r["commodity"] == "Cotton"]
    for r in cotton_recs:
        assert 6700 <= r["min_price_inr"] <= 7200
        assert 7400 <= r["max_price_inr"] <= 8000
        assert 7300 <= r["modal_price_inr"] <= 7700

    # Chilli checks (commercial dry chilli)
    chilli_recs = [r for r in AUTHENTIC_AGMARKNET_DATA if r["commodity"] == "Chilli"]
    for r in chilli_recs:
        assert 14000 <= r["min_price_inr"] <= 25000
        assert 18000 <= r["max_price_inr"] <= 36000

    # Red Gram checks
    red_gram_recs = [r for r in AUTHENTIC_AGMARKNET_DATA if r["commodity"] == "Red Gram"]
    assert len(red_gram_recs) >= 4
    for r in red_gram_recs:
        assert 7000 <= r["min_price_inr"] <= 7500
        assert 9200 <= r["max_price_inr"] <= 9800
        assert 8700 <= r["modal_price_inr"] <= 9300
        assert r["msp_price_inr"] == 7550.0


def test_crop_aliases_and_msp():
    """Verify canonical resolution of crop aliases (Telugu/Hindi) and official MSP mapping."""
    aliases_to_test = {
        "patti": "Cotton",
        "kapas": "Cotton",
        "dhan": "Paddy",
        "vari": "Paddy",
        "sona masuri": "Paddy",
        "mirchi": "Chilli",
        "tamatar": "Tomato",
        "makka": "Maize",
        "kandulu": "Red Gram",
        "arhar": "Red Gram",
        "tur": "Red Gram",
        "senagalu": "Chickpea",
        "chana": "Chickpea",
        "soya": "Soybean"
    }

    for alias, expected in aliases_to_test.items():
        canonical = mandi_service._canonical_commodity(alias)
        assert canonical == expected, f"Failed resolving alias '{alias}' -> expected '{expected}', got '{canonical}'"

    assert OFFICIAL_MSP_MAP["Red Gram"] == 7550.0
    assert OFFICIAL_MSP_MAP["Cotton"] == 7121.0
    assert OFFICIAL_MSP_MAP["Paddy"] == 2183.0
    assert OFFICIAL_MSP_MAP["Soybean"] == 4600.0
    assert OFFICIAL_MSP_MAP["Chickpea"] == 5440.0
    assert OFFICIAL_MSP_MAP["Maize"] == 2090.0
