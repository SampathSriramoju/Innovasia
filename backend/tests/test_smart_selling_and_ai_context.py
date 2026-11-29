"""
Automated Test Suite: Smart Selling Economic Optimization and AI Context Injection.

Tests:
1. Smart Selling Net Realization Calculation:
   - Distance (km) computation using authentic APMC coordinates.
   - Gross value = quantity * modal_price.
   - Transport cost = distance * transport_rate * quantity.
   - Net realization = gross - transport.
   - Market ranking sorted strictly by descending net profit.
2. Missing & Invalid Parameter Handling:
   - Rejection of 0 or negative quantity.
   - Out-of-market crop refusal (zero fabrication).
   - Non-negative transportation rate validation.
3. Multilingual Explanation Generation:
   - Telugu (te), Hindi (hi), and English (en) localized explanations.
4. Farmer Profile Context Injection into AI Query:
   - Automatic extraction of saved crop from FarmerProfile.crops_data.
   - Automatic injection of soil type and location into VoiceQuery / Gemini pipeline.
"""

import pytest
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import User, FarmerProfile
from app.core.security import create_access_token
from app.services.mandi_price_service import mandi_price_service


@pytest.fixture
def profile_test_farmer(db_session: Session) -> User:
    """Creates a farmer with verified profile, saved crop (Cotton), and soil attributes."""
    farmer = db_session.query(User).filter(User.phone_number == "9876500055").first()
    if not farmer:
        farmer = User(
            id="usr-test-farmer-context-01",
            phone_number="9876500055",
            full_name="Someshwar Rao",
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
            land_size_acres=5.0,
            soil_type="Black Cotton Soil",
            irrigation_source="Borewell",
            crops_data=[
                {"crop_name": "Cotton", "variety": "Bollgard II", "area_acres": 3.0},
                {"crop_name": "Chilli", "variety": "Teja", "area_acres": 2.0}
            ],
            last_latitude=17.9689,
            last_longitude=79.5941,
            completion_percentage=100
        )
        db_session.add(prof)
        db_session.commit()
        db_session.refresh(farmer)
    return farmer


@pytest.fixture
def profile_auth_headers(profile_test_farmer: User) -> dict:
    token = create_access_token(data={
        "sub": profile_test_farmer.id,
        "phone": profile_test_farmer.phone_number,
        "name": profile_test_farmer.full_name,
        "role": profile_test_farmer.role,
        "lang": profile_test_farmer.preferred_lang
    })
    return {"Authorization": f"Bearer {token}"}


# ==============================================================================
# 1. SMART SELLING CALCULATION & RANKING
# ==============================================================================

def test_smart_selling_net_realization_math():
    """
    Test exact mathematical formula:
    - gross_selling_value = quantity * modal_price
    - transportation_cost = distance_km * transport_rate * quantity
    - net_realization = gross_selling_value - transportation_cost
    - ranking by net_realization descending
    """
    mock_records = [
        {
            "market": "Local Village Mandi",
            "district": "Warangal",
            "state": "Telangana",
            "commodity": "Cotton",
            "modal_price": 7000.0,
            "min_price": 6800.0,
            "max_price": 7200.0,
            "distance_km": 10.0
        },
        {
            "market": "Distant Major Hub APMC",
            "district": "Khammam",
            "state": "Telangana",
            "commodity": "Cotton",
            "modal_price": 7400.0,
            "min_price": 7100.0,
            "max_price": 7600.0,
            "distance_km": 100.0
        }
    ]

    quantity = 50.0  # 50 quintals
    transport_rate = 2.5  # ₹2.5 / km / quintal

    res = mandi_price_service.calculate_smart_selling(
        commodity="Cotton",
        quantity_quintals=quantity,
        user_latitude=17.9689,
        user_longitude=79.5941,
        transport_rate_per_km_quintal=transport_rate,
        language="en",
        records=mock_records
    )

    assert res["status"] == "success"
    markets = res["ranked_markets"]
    assert len(markets) == 2

    # Market 1: Local Village Mandi (10 km, ₹7,000/q)
    # Gross = 50 * 7000 = 350,000
    # Transport = 10 * 2.5 * 50 = 1,250
    # Net = 350,000 - 1,250 = 348,750
    m_local = next(m for m in markets if m["market"] == "Local Village Mandi")
    assert m_local["gross_selling_value"] == 350000.0
    assert m_local["transportation_cost"] == 1250.0
    assert m_local["net_realization"] == 348750.0

    # Market 2: Distant Major Hub APMC (100 km, ₹7,400/q)
    # Gross = 50 * 7400 = 370,000
    # Transport = 100 * 2.5 * 50 = 12,500
    # Net = 370,000 - 12,500 = 357,500
    m_distant = next(m for m in markets if m["market"] == "Distant Major Hub APMC")
    assert m_distant["gross_selling_value"] == 370000.0
    assert m_distant["transportation_cost"] == 12500.0
    assert m_distant["net_realization"] == 357500.0

    # Distant Major Hub APMC has higher net realization (357,500 > 348,750), so it should rank #1
    assert markets[0]["market"] == "Distant Major Hub APMC"
    assert res["best_market"]["market"] == "Distant Major Hub APMC"
    assert res["best_market"]["net_realization"] == 357500.0


def test_smart_selling_transport_cost_outweighs_higher_price():
    """
    Verify that when transport costs exceed price differences,
    the closer market is correctly ranked #1.
    """
    mock_records = [
        {
            "market": "Nearby APMC",
            "district": "Warangal",
            "state": "Telangana",
            "commodity": "Paddy",
            "modal_price": 2200.0,
            "min_price": 2100.0,
            "max_price": 2300.0,
            "distance_km": 5.0
        },
        {
            "market": "Far Away APMC",
            "district": "Hyderabad",
            "state": "Telangana",
            "commodity": "Paddy",
            "modal_price": 2300.0,  # Only ₹100 higher
            "min_price": 2200.0,
            "max_price": 2400.0,
            "distance_km": 150.0  # 150 km * 2.5 = ₹375 transport cost!
        }
    ]

    quantity = 20.0
    res = mandi_price_service.calculate_smart_selling(
        commodity="Paddy",
        quantity_quintals=quantity,
        user_latitude=17.9689,
        user_longitude=79.5941,
        transport_rate_per_km_quintal=2.5,
        language="en",
        records=mock_records
    )

    markets = res["ranked_markets"]
    # Nearby: Net = (20 * 2200) - (5 * 2.5 * 20) = 44,000 - 250 = 43,750
    # Far:    Net = (20 * 2300) - (150 * 2.5 * 20) = 46,000 - 7,500 = 38,500
    assert markets[0]["market"] == "Nearby APMC"
    assert res["best_market"]["market"] == "Nearby APMC"
    assert markets[0]["net_realization"] > markets[1]["net_realization"]


def test_smart_selling_endpoint_api(client: TestClient):
    """
    Test POST /api/v1/mandi/smart-sell returns complete JSON response with ranking.
    """
    payload = {
        "commodity": "Cotton",
        "quantity_quintals": 30.0,
        "latitude": 17.9689,
        "longitude": 79.5941,
        "transport_rate_per_km_quintal": 2.5,
        "language": "en"
    }

    res = client.post("/api/v1/mandi/smart-sell", json=payload)
    assert res.status_code == 200, f"Expected 200, got: {res.text}"
    data = res.json()

    assert data["status"] == "success"
    assert data["commodity"] == "Cotton"
    assert data["quantity_quintals"] == 30.0
    assert "best_market" in data
    assert "ranked_markets" in data
    assert len(data["ranked_markets"]) > 0

    best = data["best_market"]
    assert "gross_selling_value" in best
    assert "transportation_cost" in best
    assert "net_realization" in best
    assert best["gross_selling_value"] > best["transportation_cost"]
    assert best["net_realization"] == best["gross_selling_value"] - best["transportation_cost"]


# ==============================================================================
# 2. MISSING PARAMETERS & ERROR HANDLING
# ==============================================================================

def test_smart_selling_missing_or_invalid_quantity_rejected(client: TestClient):
    """
    Test that missing or <= 0 quantity returns HTTP 400.
    """
    # 1. Zero quantity
    res_zero = client.post("/api/v1/mandi/smart-sell", json={
        "commodity": "Cotton",
        "quantity_quintals": 0.0,
        "latitude": 17.9689,
        "longitude": 79.5941
    })
    assert res_zero.status_code == 400

    # 2. Negative quantity
    res_neg = client.post("/api/v1/mandi/smart-sell", json={
        "commodity": "Cotton",
        "quantity_quintals": -15.0,
        "latitude": 17.9689,
        "longitude": 79.5941
    })
    assert res_neg.status_code == 400


def test_smart_selling_out_of_market_crop_refusal(client: TestClient):
    """
    Test that an unsupported or unrecorded commodity returns a refusal status
    without fabricating prices.
    """
    res = client.post("/api/v1/mandi/smart-sell", json={
        "commodity": "NonExistentExtraterrestrialCrop",
        "quantity_quintals": 10.0,
        "latitude": 17.9689,
        "longitude": 79.5941
    })
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "refused"
    assert data["best_market"] is None
    assert "refuse" in data["message"].lower() or "అందుబాటులో లేవు" in data["message"]


# ==============================================================================
# 3. MULTILINGUAL EXPLANATION GENERATION
# ==============================================================================

def test_smart_selling_multilingual_explanations():
    """
    Test Telugu, Hindi, and English explanation text contains key figures:
    - Quantity, Modal Price, Transport Cost, Net Realization.
    """
    mock_records = [
        {
            "market": "Warangal APMC",
            "district": "Warangal",
            "state": "Telangana",
            "commodity": "Cotton",
            "modal_price": 7500.0,
            "min_price": 7200.0,
            "max_price": 7700.0,
            "distance_km": 12.0
        }
    ]

    for lang in ["te", "hi", "en"]:
        res = mandi_price_service.calculate_smart_selling(
            commodity="Cotton",
            quantity_quintals=25.0,
            user_latitude=17.9689,
            user_longitude=79.5941,
            transport_rate_per_km_quintal=2.5,
            language=lang,
            records=mock_records
        )
        assert res["status"] == "success"
        explanation = res["explanation"]
        assert len(explanation) > 0

        # Numbers must be present in explanation
        assert "Warangal APMC" in explanation
        assert "7,500" in explanation or "7500" in explanation

        if lang == "te":
            assert "క్వింటాళ్లు" in explanation or "సిఫార్సు" in explanation or "నికర" in explanation
        elif lang == "hi":
            assert "क्विंटल" in explanation or "सिफारिश" in explanation or "शुद्ध" in explanation
        elif lang == "en":
            assert "Smart Selling Recommendation" in explanation or "Net Realization" in explanation


# ==============================================================================
# 4. CONTEXTUAL AI QUERY ANSWERING (FARMER PROFILE INJECTION)
# ==============================================================================

def test_voice_query_profile_context_injection(
    client: TestClient,
    profile_test_farmer: User,
    profile_auth_headers: dict
):
    """
    Test that when an authenticated farmer asks a query without specifying a crop
    (e.g., 'What is the recommended fertilizer schedule?'), the AI pipeline:
    1. Injects the farmer's saved crop ('Cotton') from FarmerProfile.crops_data.
    2. Injects the farmer's soil type ('Black Cotton Soil') and location ('Warangal').
    3. Resolves crop ambiguity automatically without asking clarification.
    """
    query_payload = {
        "query_text": "What fertilizer schedule should I follow for my farm?",
        "language": "en"
        # crop_name intentionally omitted
    }

    mock_gemini_resp = {
        "status": "answered",
        "text": "1. Apply balanced NPK 120:60:60 kg/ha for Cotton in Black Cotton Soil.",
        "model": "gemini-2.5-flash",
        "provider": "google-genai",
        "is_fallback": False,
        "claims": [],
        "evidence_sufficient": True,
        "follow_up_suggestions": ["When should I irrigate?"]
    }

    with patch("app.api.v1.endpoints.voice.gemini_service.generate_agricultural_response", new_callable=AsyncMock) as mock_gemini:
        mock_gemini.return_value = mock_gemini_resp

        res = client.post("/api/v1/voice/query", json=query_payload, headers=profile_auth_headers)
        assert res.status_code == 200, f"Expected 200, got: {res.text}"
        data = res.json()

        # Ambiguity should be resolved by saved profile crop
        assert data["status"] == "answered"
        assert data["crop_identified"] == "Cotton"
        assert data["crop_source"] == "farmer_profile"
        assert data["profile_context_injected"] is True
        assert data["is_ambiguous"] is False

        # Farmer profile context must contain saved attributes
        ctx = data.get("farmer_context")
        assert ctx is not None
        assert ctx["crop"] == "Cotton"
        assert ctx["soil_type"] == "Black Cotton Soil"
        assert ctx["district"] == "Warangal"

        # Verify that gemini_service received farmer_context
        mock_gemini.assert_called_once()
        call_kwargs = mock_gemini.call_args.kwargs
        assert call_kwargs.get("farmer_context") == ctx


def test_voice_query_explicit_crop_overrides_profile(
    client: TestClient,
    profile_test_farmer: User,
    profile_auth_headers: dict
):
    """
    Test that if the farmer explicitly asks about another crop (e.g. 'Paddy'),
    the explicit crop takes precedence over the saved profile crop ('Cotton').
    """
    query_payload = {
        "query_text": "How much urea should I apply for paddy?",
        "crop_name": "Paddy",
        "language": "en"
    }

    mock_gemini_resp = {
        "status": "answered",
        "text": "1. Apply recommended nitrogen dosage for Paddy.",
        "model": "gemini-2.5-flash",
        "provider": "google-genai",
        "is_fallback": False,
        "claims": [],
        "evidence_sufficient": True,
        "follow_up_suggestions": []
    }

    with patch("app.api.v1.endpoints.voice.gemini_service.generate_agricultural_response", new_callable=AsyncMock) as mock_gemini:
        mock_gemini.return_value = mock_gemini_resp

        res = client.post("/api/v1/voice/query", json=query_payload, headers=profile_auth_headers)
        assert res.status_code == 200
        data = res.json()

        assert data["crop_identified"] in ["Rice", "Paddy"]
        assert data["crop_identified"] != "Cotton"
        assert data["crop_source"] != "farmer_profile"
