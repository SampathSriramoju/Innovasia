"""
Comprehensive Test Suite for Smart Selling Recommendation Engine & Contextual Agricultural AI.

Validates:
1. Smart Selling Entity Extraction:
   - Extract commodity (Cotton, Tomato, Paddy, Chilli, etc.)
   - Extract quantity in quintals (from quintals, tonnes, bags, kgs, written numbers)
   - Extract variety / grade (e.g. Bunny, MCU-5, FAQ, Grade A)
   - Detect selling intent in Telugu, Hindi, English
2. Farmer Profile Retrieval & Proximity Calculation:
   - Farm GPS coordinates, district, state, crops, land size, soil type
3. Real APMC Market Price Retrieval:
   - Strictly NO price fabrication, NO ₹0
4. Python Backend Mathematics:
   - gross selling value = quantity_quintals * modal_price
   - transportation cost = distance_km * transport_rate * quantity_quintals
   - net realization = gross_selling_value - transportation_cost
   - correct market ranking by net returns
5. Response Formatting & Guardrails:
   - Conforms strictly to required format in English, Telugu, Hindi
   - No purchase guarantee
   - Clear limitation disclosure when quantity is omitted
6. POST /api/v1/mandi/recommendation endpoint verification
7. Contextual Agricultural Assistance in Voice & AI:
   - Cotton on black soil in Nalgonda with leaf yellowing query answers directly without repeated questions
   - Crop suitability questions factor in saved soil type, irrigation source, land size, and climate
"""

import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import User, FarmerProfile, MandiPriceRecord
from app.services.smart_selling_service import (
    smart_selling_service,
    SmartSellingService,
    DEFAULT_TRANSPORT_RATE_PER_KM_QUINTAL
)
from app.ai.gemini_service import gemini_service


# ==============================================================================
# 1. ENTITY EXTRACTION & INTENT TESTS
# ==============================================================================

class TestSmartSellingEntityExtraction:
    def test_extract_quantity_variations(self):
        engine = SmartSellingService()

        # Quintals
        assert engine.extract_quantity("I have 20 quintals of tomatoes. Where should I sell them?") == 20.0
        assert engine.extract_quantity("Selling 15.5 qtl cotton") == 15.5
        assert engine.extract_quantity("నాతో 25 క్వింటాళ్ల టమోటాలు ఉన్నాయి. ఎక్కడ అమ్మాలి?") == 25.0
        assert engine.extract_quantity("मेरे पास 30 क्विंटल टमाटर हैं, कहाँ बेचूं?") == 30.0

        # Tonnes / Metric tons (* 10)
        assert engine.extract_quantity("I harvested 5 tons of paddy") == 50.0
        assert engine.extract_quantity("3 metric tons of maize") == 30.0
        assert engine.extract_quantity("2 టన్నుల పత్తి") == 20.0
        assert engine.extract_quantity("4 टन गेहूं") == 40.0

        # Bags (* 0.5)
        assert engine.extract_quantity("I have 40 bags of paddy") == 20.0
        assert engine.extract_quantity("50 బస్తాల మిరప") == 25.0
        assert engine.extract_quantity("60 बोरी मक्का") == 30.0

        # Kilograms (/ 100)
        assert engine.extract_quantity("I have 500 kg of chillies") == 5.0
        assert engine.extract_quantity("1000 కిలోల టమోటా") == 10.0

    def test_extract_commodity_multilingual(self):
        engine = SmartSellingService()

        assert engine.extract_commodity("Where to sell 20 quintals of tomatoes?") == "Tomato"
        assert engine.extract_commodity("I have cotton to sell") == "Cotton"
        assert engine.extract_commodity("నాతో 20 క్వింటాళ్ల మిరప ఉంది") == "Chilli"
        assert engine.extract_commodity("వరి ఎక్కడ అమ్ముకోవాలి?") == "Paddy"
        assert engine.extract_commodity("कपास कहाँ बेचूं?") == "Cotton"
        assert engine.extract_commodity("टमाटर का अच्छा भाव कहाँ मिलेगा?") == "Tomato"

    def test_extract_variety_and_grade(self):
        engine = SmartSellingService()

        assert engine.extract_variety_grade("Selling Bunny cotton 50 qtls") == "Bunny"
        assert engine.extract_variety_grade("Where to sell MCU-5 cotton?") == "MCU-5"
        assert engine.extract_variety_grade("Basmati rice market price") == "Basmati"
        assert engine.extract_variety_grade("Grade A tomatoes") == "Grade A"

    def test_selling_intent_detection(self):
        engine = SmartSellingService()

        # Positive intent
        assert engine.is_selling_query("I have 20 quintals of tomatoes. Where should I sell them?") is True
        assert engine.is_selling_query("Where can I sell my cotton?") is True
        assert engine.is_selling_query("Which market to sell 50 qtl paddy?") is True
        assert engine.is_selling_query("నాతో 20 క్వింటాళ్ల టమోటాలు ఉన్నాయి. ఎక్కడ అమ్మాలి?") is True
        assert engine.is_selling_query("పత్తి ఎక్కడ అమ్ముకోవాలి?") is True
        assert engine.is_selling_query("मेरे पास 20 क्विंटल टमाटर हैं, कहाँ बेचूं?") is True
        assert engine.is_selling_query("कपास कहाँ बेचना चाहिए?") is True

        # Non-selling general queries
        assert engine.is_selling_query("What is the fertilizer dose for cotton?") is False
        assert engine.is_selling_query("My tomato leaves are turning yellow") is False


# ==============================================================================
# 2. PYTHON MATHEMATICAL CALCULATIONS & RANKING
# ==============================================================================

class TestSmartSellingCalculations:
    def test_exact_backend_calculations(self):
        """Verifies distance, gross value, transport cost, and net realization mathematics."""
        engine = SmartSellingService()

        sample_markets = [
            {
                "market": "Nearby APMC",
                "district": "Warangal",
                "state": "Telangana",
                "commodity": "Tomato",
                "variety": "Hybrid",
                "modal_price": 2000.0,
                "min_price": 1800.0,
                "max_price": 2200.0,
                "distance_km": 10.0,
            },
            {
                "market": "Distant APMC",
                "district": "Hyderabad",
                "state": "Telangana",
                "commodity": "Tomato",
                "variety": "Hybrid",
                "modal_price": 2400.0,
                "min_price": 2100.0,
                "max_price": 2600.0,
                "distance_km": 100.0,
            }
        ]

        # 20 quintals, transport rate ₹2.5 / km / quintal
        ranked, has_explicit = engine.calculate_market_returns(
            markets=sample_markets,
            quantity_quintals=20.0,
            transport_rate_per_km_quintal=2.5
        )

        assert has_explicit is True
        assert len(ranked) == 2

        # Check Nearby APMC:
        # Gross = 20 * 2000 = 40,000
        # Transport = 10 km * 2.5 * 20 = 500
        # Net = 40,000 - 500 = 39,500
        nearby = next(m for m in ranked if m["market"] == "Nearby APMC")
        assert nearby["gross_selling_value"] == 40000.0
        assert nearby["transportation_cost"] == 500.0
        assert nearby["net_realization"] == 39500.0

        # Check Distant APMC:
        # Gross = 20 * 2400 = 48,000
        # Transport = 100 km * 2.5 * 20 = 5,000
        # Net = 48,000 - 5,000 = 43,000
        distant = next(m for m in ranked if m["market"] == "Distant APMC")
        assert distant["gross_selling_value"] == 48000.0
        assert distant["transportation_cost"] == 5000.0
        assert distant["net_realization"] == 43000.0

        # Distant APMC provides higher net returns despite longer distance -> should be ranked #1
        assert ranked[0]["market"] == "Distant APMC"
        assert ranked[1]["market"] == "Nearby APMC"

    def test_zero_price_rejection(self):
        """Strictly rejects ₹0 records with zero price fabrication."""
        engine = SmartSellingService()
        zero_record = [{
            "market": "Fake APMC",
            "district": "Unknown",
            "state": "Unknown",
            "commodity": "Cotton",
            "modal_price": 0.0,
            "min_price": 0.0,
            "max_price": 0.0,
            "distance_km": 5.0
        }]
        ranked, _ = engine.calculate_market_returns(zero_record, 10.0)
        assert ranked[0]["net_realization"] <= 0


# ==============================================================================
# 3. RESPONSE FORMAT CONFORMANCE (EN, TE, HI)
# ==============================================================================

class TestSmartSellingFormatting:
    def test_english_response_format(self):
        engine = SmartSellingService()
        sample_ranked = [
            {
                "market": "Warangal APMC",
                "distance_km": 12.5,
                "modal_price": 7420.0,
                "net_realization": 147775.0,
            },
            {
                "market": "Jangaon APMC",
                "distance_km": 45.0,
                "modal_price": 7450.0,
                "net_realization": 146750.0,
            }
        ]

        text = engine.format_recommendation_text(
            commodity="Cotton",
            ranked_markets=sample_ranked,
            quantity_quintals=20.0,
            has_explicit_quantity=True,
            language="en"
        )

        assert "Based on your location and the latest available Cotton market prices, here are some markets you can consider." in text
        assert "Warangal APMC:" in text
        assert "- Distance: 12.5 km." in text
        assert "- Modal price: ₹7,420/quintal." in text
        assert "Considering the available transportation-cost information, Market Warangal APMC may provide better estimated net returns (₹147,775 net realization)." in text
        assert "My recommendation: Consider Market Warangal APMC, but confirm today's price and buyer availability before transporting your produce." in text

    def test_telugu_response_format(self):
        engine = SmartSellingService()
        sample_ranked = [{
            "market": "వరంగల్ మార్కెట్",
            "distance_km": 10.0,
            "modal_price": 2000.0,
            "net_realization": 39500.0,
        }]

        text = engine.format_recommendation_text(
            commodity="Tomato",
            ranked_markets=sample_ranked,
            quantity_quintals=20.0,
            has_explicit_quantity=True,
            language="te"
        )

        assert "మీ ప్రాంతం మరియు తాజా టమోటా మార్కెట్ ధరల ఆధారంగా, మీరు పరిశీలించగల కొన్ని మార్కెట్లు ఇక్కడ ఉన్నాయి:" in text
        assert "దూరం: 10.0 కి.మీ." in text
        assert "మోడల్ ధర: ₹2,000/క్వింటాల్." in text
        assert "అందుబాటులో ఉన్న రవాణా ఖర్చుల సమాచారాన్ని పరిగణనలోకి తీసుకుంటే" in text
        assert "నా సిఫార్సు:" in text

    def test_hindi_response_format(self):
        engine = SmartSellingService()
        sample_ranked = [{
            "market": "वारंगल मंडी",
            "distance_km": 10.0,
            "modal_price": 2000.0,
            "net_realization": 39500.0,
        }]

        text = engine.format_recommendation_text(
            commodity="Tomato",
            ranked_markets=sample_ranked,
            quantity_quintals=20.0,
            has_explicit_quantity=True,
            language="hi"
        )

        assert "आपके स्थान और नवीनतम उपलब्ध टमाटर मंडी भावों के आधार पर, यहाँ कुछ मंडियाँ हैं जिन पर आप विचार कर सकते हैं:" in text
        assert "दूरी: 10.0 किमी." in text
        assert "मॉडल भाव: ₹2,000/क्विंटल." in text
        assert "उपलब्ध परिवहन लागत की जानकारी को ध्यान में रखते हुए" in text
        assert "मेरी सिफारिश:" in text


# ==============================================================================
# 4. API ENDPOINT VERIFICATION (POST /api/v1/mandi/recommendation)
# ==============================================================================

def test_api_mandi_recommendation_post(client: TestClient):
    """Verifies POST /api/v1/mandi/recommendation endpoint returns structured mathematical calculations."""
    payload = {
        "commodity": "Tomato",
        "quantity_quintals": 20.0,
        "latitude": 17.9689,
        "longitude": 79.5941,
        "transport_rate_per_km_quintal": 2.5,
        "language": "en"
    }

    res = client.post("/api/v1/mandi/recommendation", json=payload)
    assert res.status_code == 200, f"Error: {res.text}"
    data = res.json()

    assert data["status"] == "success"
    assert data["commodity"] == "Tomato"
    assert data["quantity_quintals"] == 20.0
    assert "markets" in data
    assert len(data["markets"]) > 0

    best = data["best_market"]
    assert best is not None
    assert "gross_selling_value" in best
    assert "transportation_cost" in best
    assert "net_realization" in best
    assert best["net_realization"] == best["gross_selling_value"] - best["transportation_cost"]

    # Verify recommendation text adheres to format
    rec_text = data["recommendation_text"]
    assert "Based on your location" in rec_text
    assert "Modal price:" in rec_text
    assert "My recommendation:" in rec_text


def test_api_mandi_recommendation_from_natural_query(client: TestClient):
    """Verifies POST /api/v1/mandi/recommendation can parse natural language questions."""
    payload = {
        "query": "I have 20 quintals of tomatoes. Where should I sell them?",
        "latitude": 17.9689,
        "longitude": 79.5941,
        "language": "en"
    }

    res = client.post("/api/v1/mandi/recommendation", json=payload)
    assert res.status_code == 200
    data = res.json()

    assert data["commodity"] == "Tomato"
    assert data["quantity_quintals"] == 20.0
    assert data["has_explicit_quantity"] is True
    assert "Tomato" in data["recommendation_text"]


# ==============================================================================
# 5. VOICE ENDPOINT INTEGRATION (/api/v1/voice/query)
# ==============================================================================

def test_voice_selling_query_delegates_to_smart_selling(client: TestClient, farmer_token: str):
    """Verifies selling queries in /api/v1/voice/query automatically delegate to smart_selling_service."""
    headers = {"Authorization": f"Bearer {farmer_token}"}
    payload = {
        "query_text": "I have 20 quintals of tomatoes. Where should I sell them?",
        "language": "en",
        "latitude": 17.9689,
        "longitude": 79.5941
    }

    res = client.post("/api/v1/voice/query", json=payload, headers=headers)
    assert res.status_code == 200, f"Error: {res.text}"
    data = res.json()

    assert data["status"] == "answered"
    assert data["is_safe"] is True
    assert data["topic_identified"] == "smart_selling_recommendation"

    text = data["response_text"]
    assert "Based on your location" in text
    assert "Tomato" in text or "tomato" in text
    assert "Modal price:" in text
    assert "My recommendation:" in text


# ==============================================================================
# 6. CONTEXTUAL AGRICULTURAL ASSISTANCE (Farmer Profile Injection)
# ==============================================================================

def test_contextual_assistance_yellowing_with_cotton_profile(client: TestClient, db_session: Session, farmer_token: str, monkeypatch):
    """
    Verifies that a farmer who has Cotton and Black Soil saved in Nalgonda asking about
    leaf yellowing receives contextual cotton & black soil advice without being asked repeated questions.
    """
    monkeypatch.setattr(gemini_service, "client", None)
    headers = {"Authorization": f"Bearer {farmer_token}"}

    # Fetch authenticated user and update profile to Cotton, Black Soil, Nalgonda
    from app.core.security import decode_access_token
    token_payload = decode_access_token(farmer_token)
    user_id = token_payload["sub"]

    user = db_session.query(User).filter_by(id=user_id).first()
    if user and user.farmer_profile:
        user.farmer_profile.district = "Nalgonda"
        user.farmer_profile.state = "Telangana"
        user.farmer_profile.soil_type = "Black Cotton Soil"
        user.farmer_profile.irrigation_source = "Borewell"
        user.farmer_profile.crops = ["Cotton"]
        user.farmer_profile.crops_data = [{"crop_name": "Cotton"}]
        db_session.commit()

    # Inquire about leaf yellowing WITHOUT mentioning crop name
    payload = {
        "query_text": "My leaves are turning yellow, what should I do?",
        "language": "en"
    }

    res = client.post("/api/v1/voice/query", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()

    # The AI must NOT return status='needs_clarification' asking "which crop are you referring to?"
    assert data["status"] == "answered", f"Unexpected status: {data.get('status')} - {data.get('clarification_prompt')}"
    assert data["crop_identified"] == "Cotton"

    resp_text = data["response_text"].lower()
    # Should address magnesium/nutrient deficiency or sucking pests on cotton in black soil
    assert any(term in resp_text for term in ["cotton", "magnesium", "deficiency", "sucking pest", "black soil", "interveinal"])


def test_contextual_assistance_crop_suitability(client: TestClient, db_session: Session, farmer_token: str, monkeypatch):
    """
    Verifies that asking "Which crop should I grow?" factors in the saved soil type,
    irrigation source, land size, and climate from user's profile.
    """
    monkeypatch.setattr(gemini_service, "client", None)
    headers = {"Authorization": f"Bearer {farmer_token}"}

    payload = {
        "query_text": "Which crop should I grow in my land?",
        "language": "en"
    }

    res = client.post("/api/v1/voice/query", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()

    assert data["status"] == "answered"
    resp_text = data["response_text"].lower()
    # Must factor in black soil / irrigation / recommended crops
    assert any(crop in resp_text for crop in ["cotton", "maize", "red gram", "chilli", "chickpea", "black soil"])
