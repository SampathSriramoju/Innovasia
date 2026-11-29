"""
Unit and Integration Test Suite for Bol Kisan Lead Agriculture & AI Intelligence Specialist.
Validates:
1. Short, direct, simple, numbered actionable advice (1., 2., 3.) without fluffy introductions.
2. CIBRC dosage preservation and clear uncertainty expression for unverified facts.
3. Multilingual fluency in Telugu, Hindi, and English.
4. Mandi comparison engine: lowest, highest, modal price, distance, and best market recommendation.
5. Strict zero-zero-price prevention and zero price fabrication.
6. Voice query endpoint accepting coordinates and returning structured mandi comparison directly without asking for location.
7. Offline SLM service prompt engineering and formatting.
"""

import pytest
from datetime import date
from unittest.mock import AsyncMock, patch, MagicMock
from app.ai.gemini_service import gemini_service
from app.services.mandi_price_service import mandi_price_service
from app.ai.offline_slm_service import offline_slm_service
from app.api.v1.endpoints.voice import VoiceQueryRequest, process_voice_query


# =============================================================================
# 1. AI Answer Clarity, Numbered Steps, and Fluff Removal Tests
# =============================================================================

def test_clean_response_text_removes_fluffy_introductions():
    """Verify conversational filler and fluffy introductions are stripped."""
    fluffy_en = "Certainly! Here is the advice: 1. Spray Emamectin Benzoate. 2. Use 200L water."
    cleaned_en = gemini_service._clean_response_text(fluffy_en)
    assert not cleaned_en.startswith("Certainly!")
    assert "1. Spray Emamectin Benzoate." in cleaned_en

    fluffy_te = "ఖచ్చితంగా! ఇక్కడ మీ సమాధానం ఉంది: 1. ఎమామెక్టిన్ బెంజోయేట్ పిచికారీ చేయండి."
    cleaned_te = gemini_service._clean_response_text(fluffy_te)
    assert not cleaned_te.startswith("ఖచ్చితంగా!")
    assert "1. ఎమామెక్టిన్ బెంజోయేట్" in cleaned_te

    fluffy_hi = "ज़रूर! यहाँ उत्तर है: 1. एमामेक्टिन बेंजोएट का छिड़काव करें।"
    cleaned_hi = gemini_service._clean_response_text(fluffy_hi)
    assert not cleaned_hi.startswith("ज़रूर!")
    assert "1. एमामेक्टिन बेंजोएट" in cleaned_hi


def test_grounded_fallback_cibrc_numbered_steps():
    """Verify CIBRC statutory fallback outputs clear numbered steps."""
    safety_context = {
        "approved_product": {
            "target_crop": "Cotton",
            "target_pest": "Pink Bollworm",
            "product_trade_name": "Proclaim 5% SG",
            "active_ingredient": "Emamectin Benzoate 5% SG",
            "dosage_per_acre": "88 g",
            "dilution_water_liters": "200 L",
            "dosage_per_hectare": "220 g",
            "safety_precautions": "Wear mask and rubber gloves",
            "pre_harvest_interval_days": 14,
            "cibrc_registration_number": "CIR-11425/2014"
        }
    }

    # Telugu
    res_te = gemini_service._generate_grounded_fallback(
        query="పత్తిలో గులాబీ రంగు పురుగు నివారణ ఏమిటి?",
        retrieved_contexts=[],
        language="te",
        safety_context=safety_context
    )
    text_te = res_te["text"]
    assert "1. మందు పేరు: Proclaim 5% SG" in text_te
    assert "2. మోతాదు: ఎకరాకు 88 g" in text_te
    assert "4. భద్రతా జాగ్రత్తలు:" in text_te
    assert "5. కోతకు ముందు వేచి ఉండే కాలం (PHI): 14 రోజులు." in text_te

    # Hindi
    res_hi = gemini_service._generate_grounded_fallback(
        query="कपास में गुलाबी सुंडी का उपचार क्या है?",
        retrieved_contexts=[],
        language="hi",
        safety_context=safety_context
    )
    text_hi = res_hi["text"]
    assert "1. दवा का नाम: Proclaim 5% SG" in text_hi
    assert "2. मात्रा: प्रति एकड़ 88 g" in text_hi
    assert "5. कटाई पूर्व प्रतीक्षा अवधि (PHI): 14 दिन।" in text_hi

    # English
    res_en = gemini_service._generate_grounded_fallback(
        query="What is the chemical treatment for pink bollworm in cotton?",
        retrieved_contexts=[],
        language="en",
        safety_context=safety_context
    )
    text_en = res_en["text"]
    assert "1. Product: Proclaim 5% SG" in text_en
    assert "2. Dosage: 88 g per acre in 200 L water" in text_en
    assert "5. Pre-Harvest Interval (PHI): 14 days." in text_en


def test_grounded_fallback_uncertainty_handling():
    """Verify that when information is outside verified database, uncertainty is stated instead of guessing."""
    res_te = gemini_service._generate_grounded_fallback(
        query="ఏదో తెలియని రోగం వచ్చింది",
        retrieved_contexts=[],
        language="te",
        safety_context=None
    )
    assert res_te["status"] == "insufficient_evidence"
    assert "ఖచ్చితమైన సమాచారం ICAR అధికారిక రికార్డులలో అందుబాటులో లేదు" in res_te["text"]
    assert "ఊహించి చెప్పడం పంటకు హానికరం" in res_te["text"]

    res_hi = gemini_service._generate_grounded_fallback(
        query="फसल में अजीब बीमारी है",
        retrieved_contexts=[],
        language="hi",
        safety_context=None
    )
    assert res_hi["status"] == "insufficient_evidence"
    assert "सटीक जानकारी उपलब्ध नहीं है" in res_hi["text"]


# =============================================================================
# 2. Mandi Price Recommendation Engine Tests
# =============================================================================

def test_mandi_recommendation_filtering_zero_prices():
    """Verify that records with price <= 0 are strictly filtered out and never displayed as ₹0."""
    dirty_records = [
        {
            "market": "Broken Market",
            "commodity": "Cotton",
            "min_price": 0.0,
            "max_price": 0.0,
            "modal_price": 0.0,
            "distance_km": 10.0,
            "arrival_date": "2026-11-13"
        },
        {
            "market": "Warangal APMC",
            "commodity": "Cotton",
            "min_price": 6800.0,
            "max_price": 7650.0,
            "modal_price": 7400.0,
            "distance_km": 5.2,
            "arrival_date": "2026-11-13"
        }
    ]

    rec = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=dirty_records,
        language="en"
    )

    assert rec["status"] == "answered"
    assert rec["best_market"] == "Warangal APMC"
    assert rec["lowest_price"] == 6800.0
    assert rec["highest_price"] == 7650.0
    assert rec["best_modal_price"] == 7400.0
    assert "Broken Market" not in rec["text"]
    assert "₹0" not in rec["text"]


def test_mandi_recommendation_transport_cost_factor():
    """
    Verify best market selection factors in distance and transportation cost:
    Market A: ₹7500 modal, distance 100 km -> Transport cost (₹2.5/km) = ₹250 -> Net = ₹7250
    Market B: ₹7400 modal, distance 10 km -> Transport cost (₹2.5/km) = ₹25 -> Net = ₹7375
    Market B gives higher net benefit despite slightly lower nominal modal price!
    """
    records = [
        {
            "market": "Distant APMC",
            "commodity": "Cotton",
            "min_price": 7000.0,
            "max_price": 7600.0,
            "modal_price": 7500.0,
            "distance_km": 100.0,
            "arrival_date": "2026-11-13"
        },
        {
            "market": "Nearby APMC",
            "commodity": "Cotton",
            "min_price": 6900.0,
            "max_price": 7500.0,
            "modal_price": 7400.0,
            "distance_km": 10.0,
            "arrival_date": "2026-11-13"
        }
    ]

    rec = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=records,
        transport_rate_per_km_quintal=2.5,
        language="en"
    )

    assert rec["best_market"] == "Nearby APMC"
    assert rec["lowest_price"] == 6900.0
    assert rec["highest_price"] == 7600.0
    assert "Distance: 10 km" in rec["text"] or "Distance: 10.0 km" in rec["text"]


def test_mandi_recommendation_exact_multilingual_formatting():
    """Verify exact output formatting in Telugu, Hindi, and English as specified in prompt."""
    records = [
        {
            "market": "Warangal APMC",
            "commodity": "Cotton",
            "min_price": 6800.0,
            "max_price": 7650.0,
            "modal_price": 7400.0,
            "distance_km": 12.5,
            "arrival_date": "2026-11-13"
        }
    ]

    # English format
    rec_en = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=records,
        language="en"
    )
    text_en = rec_en["text"]
    assert "Best place to sell your Cotton: Warangal APMC." in text_en
    assert "- Lowest price: ₹6,800/quintal" in text_en
    assert "- Highest price: ₹7,650/quintal" in text_en
    assert "- Best market: Warangal APMC – ₹7,400/quintal" in text_en
    assert "- Distance: 12.5 km" in text_en
    assert "Recommendation: Warangal APMC currently offers the highest reported price." in text_en

    # Telugu format
    rec_te = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=records,
        language="te"
    )
    text_te = rec_te["text"]
    assert "మీ పత్తిను విక్రయించడానికి ఉత్తమ మార్కెట్: Warangal APMC." in text_te
    assert "- కనిష్ట ధర: ₹6,800/క్వింటాల్" in text_te
    assert "- గరిష్ట ధర: ₹7,650/క్వింటాల్" in text_te
    assert "- ఉత్తమ మార్కెట్: Warangal APMC – ₹7,400/క్వింటాల్" in text_te
    assert "- దూరం: 12.5 కి.మీ." in text_te
    assert "సిఫార్సు: ప్రస్తుత నివేదిక ప్రకారం Warangal APMCలో అత్యధిక ధర లభిస్తోంది." in text_te

    # Hindi format
    rec_hi = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=records,
        language="hi"
    )
    text_hi = rec_hi["text"]
    assert "अपनी कपास बेचने के लिए सर्वोत्तम मंडी: Warangal APMC।" in text_hi
    assert "- न्यूनतम भाव: ₹6,800/क्विंटल" in text_hi
    assert "- अधिकतम भाव: ₹7,650/क्विंटल" in text_hi
    assert "- सर्वोत्तम मंडी: Warangal APMC – ₹7,400/क्विंटल" in text_hi
    assert "- दूरी: 12.5 किमी" in text_hi
    assert "सुझाव: वर्तमान रिपोर्ट के अनुसार Warangal APMC में सबसे अच्छा भाव मिल रहा है।" in text_hi


@pytest.mark.asyncio
async def test_gemini_generate_mandi_response_integration():
    """Verify gemini_service.generate_mandi_response returns the structured recommendation."""
    records = [
        {
            "market": "Warangal APMC",
            "commodity": "Paddy",
            "min_price": 2183.0,
            "max_price": 2450.0,
            "modal_price": 2350.0,
            "distance_km": 8.0,
            "arrival_date": "2026-11-13"
        }
    ]

    res = await gemini_service.generate_mandi_response(
        query="Where can I sell my paddy for best price?",
        mandi_records=records,
        commodity="Paddy",
        language="en",
        user_latitude=17.9689,
        user_longitude=79.5941
    )

    assert res["status"] == "answered"
    assert "Best place to sell your Paddy: Warangal APMC." in res["text"]
    assert "₹2,350/quintal" in res["text"]
    assert "8.0 km" in res["text"] or "8 km" in res["text"]


# =============================================================================
# 3. Voice Query Endpoint Tests (Coordinates & Zero Location Prompting)
# =============================================================================

@pytest.mark.asyncio
async def test_voice_query_mandi_does_not_ask_location(db_session, farmer_token):
    """
    Verify that when farmer asks 'Where can I sell my cotton nearby?':
    - Endpoint does NOT respond with 'Please tell me your location'!
    - Uses passed latitude/longitude coordinates.
    - Returns structured mandi comparison directly.
    """
    payload = VoiceQueryRequest(
        query_text="Where can I sell my cotton nearby?",
        language="en",
        latitude=17.9689,
        longitude=79.5941
    )

    mock_user_payload = {"sub": "user-test-farmer-01", "role": "farmer"}

    response = await process_voice_query(
        payload=payload,
        current_user=mock_user_payload,
        db=db_session
    )

    resp_text = response["response_text"]
    assert "Please tell me your location" not in resp_text
    assert "మీ లొకేషన్ చెప్పండి" not in resp_text
    assert "अपना स्थान बताएं" not in resp_text
    assert "Best place to sell your Cotton:" in resp_text
    assert "- Lowest price:" in resp_text
    assert "- Highest price:" in resp_text
    assert "- Best market:" in resp_text
    assert "- Distance:" in resp_text


# =============================================================================
# 4. Offline SLM Service Tests
# =============================================================================

def test_offline_slm_service_prompt_building():
    """Verify offline SLM prompt enforces numbered steps, no fluff, and CIBRC knapsack dosage."""
    prompt_te = offline_slm_service.build_grounded_prompt(
        query="పత్తిలో తెల్లదోమ ఎలా నివారించాలి?",
        context_text="Whitefly: Spray Flonicamid 50% WG @ 60g/acre (4.5g per 15L pump).",
        language="te"
    )
    assert "ఎటువంటి పరిచయ వాక్యాలు లేకుండా" in prompt_te
    assert "3 నుండి 5 స్పష్టమైన, సంఖ్యలతో కూడిన ఆచరణాత్మక అంశాలలో (1., 2., 3.)" in prompt_te
    assert "15 లీటర్ల చేతి పంపుకు" in prompt_te

    prompt_en = offline_slm_service.build_grounded_prompt(
        query="How to manage whitefly in cotton?",
        context_text="Whitefly: Spray Flonicamid 50% WG @ 60g/acre.",
        language="en"
    )
    assert "Start immediately with the action" in prompt_en
    assert "clear numbered actionable steps (1., 2., 3.)" in prompt_en


def test_offline_slm_service_formatting():
    """Verify offline SLM advisory formatting cleans jargon and numbers steps."""
    raw = "Pectinophora gossypiella attack on bolls. Spray Proclaim 5% SG. Wear mask and gloves."
    formatted = offline_slm_service.format_offline_advisory(
        raw_text=raw,
        crop="Cotton",
        language="en",
        source_citation="ICAR-CICR 2024"
    )
    assert "Pectinophora gossypiella" not in formatted
    assert "Pink Bollworm" in formatted
    assert "1." in formatted
    assert "📚 Source Citation: ICAR-CICR 2024" in formatted
