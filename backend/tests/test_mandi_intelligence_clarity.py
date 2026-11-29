"""
Automated Test Suite for Mandi Price Intelligence, Economic Comparison & AI Clarity.
Coverage:
1. Strict 5-point Mandi Price Comparison Format:
   - Best place / Best market
   - Lowest price
   - Highest price
   - Best market & modal price
   - Distance in kilometers
   - Actionable farmer recommendation
2. Strict Zero-Rupee and Zero-Fabrication Prevention:
   - Zero-rupee records (min_price=0, modal_price=0) are strictly eliminated.
   - The system never outputs '₹0', '₹0/quintal', or 'రూ. 0'.
   - When no records exist, system returns explicit refusal without inventing imaginary prices.
   - All reported prices match authentic AGMARKNET / DB records with zero hallucination.
3. Multilingual Clarity & Anti-Jargon Verification:
   - Formatted in Telugu (te), Hindi (hi), and English (en).
   - Free of complex econometric / statistical jargon (e.g., standard deviation, econometric, stochastic, arbitrage).
   - Simple, concise, farmer-friendly delivery.
4. Voice Query End-to-End Integration (/api/v1/voice/query) returning structured comparison advice.
"""

import re
import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session
from datetime import datetime, timezone, date

from app.database.models import MandiPriceRecord, User, FarmerProfile
from app.services.mandi_price_service import MandiPriceService, mandi_price_service
from app.ai.gemini_service import gemini_service


# Jargon blacklist that should NEVER appear in simple farmer-facing advisories
JARGON_BLACKLIST = [
    "heteroskedasticity",
    "standard deviation",
    "econometric",
    "stochastic",
    "arbitrage",
    "regression coefficient",
    "covariance",
    "asymptotic",
    "volatility index",
    "kurtosis",
    "beta coefficient"
]


@pytest.fixture
def mandi_test_records():
    """Sample authentic mandi price records across three nearby APMC markets."""
    return [
        {
            "market": "Warangal APMC",
            "district": "Warangal",
            "state": "Telangana",
            "commodity": "Cotton",
            "variety": "Bunny",
            "grade": "FAQ",
            "min_price": 6800.0,
            "max_price": 7650.0,
            "modal_price": 7420.0,
            "arrival_date": "2026-11-12",
            "distance_km": 8.5
        },
        {
            "market": "Badepally APMC",
            "district": "Mahabubnagar",
            "state": "Telangana",
            "commodity": "Cotton",
            "variety": "Bunny",
            "grade": "FAQ",
            "min_price": 6600.0,
            "max_price": 7350.0,
            "modal_price": 7180.0,
            "arrival_date": "2026-11-12",
            "distance_km": 42.0
        },
        {
            "market": "Khammam APMC",
            "district": "Khammam",
            "state": "Telangana",
            "commodity": "Cotton",
            "variety": "Bunny",
            "grade": "FAQ",
            "min_price": 6700.0,
            "max_price": 7500.0,
            "modal_price": 7300.0,
            "arrival_date": "2026-11-12",
            "distance_km": 68.0
        }
    ]


# ==============================================================================
# 1. MANDI PRICE COMPARISON FORMAT VALIDATION (ENGLISH, TELUGU, HINDI)
# ==============================================================================

def test_mandi_comparison_format_english(mandi_test_records):
    """
    Test English mandi comparison format:
    Must contain:
    - Best place: [Market]
    - Lowest price: ₹[min]/quintal
    - Highest price: ₹[max]/quintal
    - Best market: [Market] – ₹[modal]/quintal
    - Distance: [km]
    - Recommendation: [Guidance]
    """
    res = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=mandi_test_records,
        language="en"
    )

    assert res["status"] == "answered"
    assert res["best_market"] == "Warangal APMC"
    assert res["lowest_price"] == 6600.0
    assert res["highest_price"] == 7650.0
    assert res["best_modal_price"] == 7420.0
    assert res["distance_km"] == 8.5

    text = res["text"]
    assert "Best place to sell your Cotton: Warangal APMC" in text
    assert "- Lowest price: ₹6,600/quintal" in text
    assert "- Highest price: ₹7,650/quintal" in text
    assert "- Best market: Warangal APMC – ₹7,420/quintal" in text
    assert "- Distance: 8.5 km" in text
    assert "Recommendation:" in text
    assert "Warangal APMC" in text


def test_mandi_comparison_format_telugu(mandi_test_records):
    """
    Test Telugu mandi comparison format:
    Must contain:
    - ఉత్తమ మార్కెట్
    - కనిష్ట ధర
    - గరిష్ట ధర
    - దూరం
    - సిఫార్సు
    """
    res = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=mandi_test_records,
        language="te"
    )

    assert res["status"] == "answered"
    assert res["best_market"] == "Warangal APMC"

    text = res["text"]
    assert "మీ పత్తిను విక్రయించడానికి ఉత్తమ మార్కెట్: Warangal APMC" in text or "ఉత్తమ మార్కెట్" in text
    assert "కనిష్ట ధర: ₹6,600/క్వింటాల్" in text
    assert "గరిష్ట ధర: ₹7,650/క్వింటాల్" in text
    assert "Warangal APMC – ₹7,420/క్వింటాల్" in text
    assert "దూరం: 8.5 కి.మీ." in text
    assert "సిఫార్సు:" in text


def test_mandi_comparison_format_hindi(mandi_test_records):
    """
    Test Hindi mandi comparison format:
    Must contain:
    - सर्वोत्तम मंडी
    - न्यूनतम भाव
    - अधिकतम भाव
    - दूरी
    - सुझाव
    """
    res = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=mandi_test_records,
        language="hi"
    )

    assert res["status"] == "answered"
    assert res["best_market"] == "Warangal APMC"

    text = res["text"]
    assert "अपनी कपास बेचने के लिए सर्वोत्तम मंडी: Warangal APMC" in text or "सर्वोत्तम मंडी" in text
    assert "न्यूनतम भाव: ₹6,600/क्विंटल" in text
    assert "अधिकतम भाव: ₹7,650/क्विंटल" in text
    assert "Warangal APMC – ₹7,420/क्विंटल" in text
    assert "दूरी: 8.5 किमी" in text
    assert "सुझाव:" in text


# ==============================================================================
# 2. STRICT ZERO-RUPEE & PRICE FABRICATION ELIMINATION
# ==============================================================================

def test_zero_rupee_records_strictly_filtered_out():
    """
    Test that corrupted, missing, or zero-rupee records (e.g., min_price=0, modal_price=0)
    are strictly filtered out and NEVER displayed as ₹0.
    """
    corrupted_records = [
        {
            "market": "Corrupted Mandi 1",
            "district": "Nowhere",
            "state": "Telangana",
            "commodity": "Chilli",
            "min_price": 0.0,
            "max_price": 0.0,
            "modal_price": 0.0,
            "distance_km": 10.0
        },
        {
            "market": "Corrupted Mandi 2",
            "district": "Nowhere",
            "state": "Telangana",
            "commodity": "Chilli",
            "min_price": -50.0,
            "max_price": 0.0,
            "modal_price": 0.0,
            "distance_km": 12.0
        },
        {
            "market": "Warangal APMC",
            "district": "Warangal",
            "state": "Telangana",
            "commodity": "Chilli",
            "min_price": 14500.0,
            "max_price": 18200.0,
            "modal_price": 16800.0,
            "distance_km": 9.0
        }
    ]

    res = mandi_price_service.generate_mandi_recommendation(
        commodity="Chilli",
        records=corrupted_records,
        language="en"
    )

    assert res["status"] == "answered"
    # Corrupted zero-rupee records must have been pruned
    assert res["records_compared"] == 1
    assert res["best_market"] == "Warangal APMC"
    assert res["lowest_price"] == 14500.0
    assert res["highest_price"] == 18200.0

    text = res["text"]
    assert "₹0" not in text
    assert "₹0/quintal" not in text
    assert "₹ 0" not in text
    assert "₹16,800/quintal" in text


def test_zero_fabrication_on_unknown_crop():
    """
    When no records exist for a crop, the system MUST return 'no_record_available'
    and strictly refrain from inventing any monetary price figures.
    """
    empty_records = []
    res = mandi_price_service.generate_mandi_recommendation(
        commodity="Martian Dragonfruit",
        records=empty_records,
        language="en"
    )

    assert res["status"] == "no_record_available"
    assert res["best_market"] is None
    assert res["lowest_price"] is None
    assert res["highest_price"] is None

    # Verify no fabricated rupee numbers in the refusal message
    text = res["text"]
    assert not re.search(r"₹\s*\d+", text), f"Fabricated price detected: {text}"
    assert "strictly do not fabricate" in text.lower()


# ==============================================================================
# 3. ANTI-JARGON AND CONCISE CLARITY VERIFICATION
# ==============================================================================

@pytest.mark.parametrize("lang", ["en", "te", "hi"])
def test_no_jargon_in_mandi_advisory(mandi_test_records, lang):
    """
    Verifies that the generated advisory in all 3 languages is completely free
    of statistical, econometric, and financial engineering jargon.
    """
    res = mandi_price_service.generate_mandi_recommendation(
        commodity="Cotton",
        records=mandi_test_records,
        language=lang
    )

    text_lower = res["text"].lower()
    for jargon in JARGON_BLACKLIST:
        assert jargon not in text_lower, f"Jargon '{jargon}' detected in {lang} advisory: {res['text']}"


def test_gemini_service_mandi_advisory_clarity(mandi_test_records):
    """
    Tests gemini_service.generate_mandi_response() synthesis for clarity,
    conciseness, and strict numerical adherence to Agmarknet records.
    """
    import asyncio

    res = asyncio.run(
        gemini_service.generate_mandi_response(
            query="వరంగల్ చుట్టుపక్కల పత్తి ధర ఎంత ఉంది?",
            mandi_records=mandi_test_records,
            commodity="Cotton",
            district="Warangal",
            language="te",
            user_latitude=17.9689,
            user_longitude=79.5941
        )
    )

    assert res["status"] == "answered"
    assert res["is_safe"] is True
    text = res["text"]

    # Must contain genuine numbers from records
    assert "7,420" in text or "7420" in text
    assert "6,600" in text or "6600" in text
    assert "7,650" in text or "7650" in text

    # No zero-price leaks
    assert "₹0" not in text
    assert "రూ. 0" not in text

    # No technical jargon
    for jargon in JARGON_BLACKLIST:
        assert jargon not in text.lower()


# ==============================================================================
# 4. VOICE API INTEGRATION TEST (/api/v1/voice/query)
# ==============================================================================

def test_voice_query_mandi_price_comparison(client: TestClient, db_session: Session, farmer_token: str):
    """
    Tests POST /api/v1/voice/query for a farmer inquiring about cotton mandi prices.
    Verifies that the structured comparison advisory is returned.
    """
    headers = {"Authorization": f"Bearer {farmer_token}"}

    # Ensure a Cotton MandiPriceRecord is present
    today_str = date.today().isoformat()
    record = MandiPriceRecord(
        id="voice-mandi-test-rec-01",
        state="Telangana",
        district="Warangal",
        market="Warangal APMC",
        commodity="Cotton",
        variety="Bunny",
        grade="FAQ",
        arrival_date=today_str,
        min_price=6800.0,
        max_price=7650.0,
        modal_price=7420.0,
        arrival_quantity_tonnes=250.0,
        source_portal="data.gov.in / Agmarknet",
        last_synced_at=datetime.now(timezone.utc)
    )
    db_session.merge(record)
    db_session.commit()

    query_payload = {
        "query_text": "What is the best market to sell my cotton near Warangal?",
        "language": "en",
        "crop_name": "Cotton",
        "district": "Warangal",
        "state": "Telangana"
    }

    res = client.post("/api/v1/voice/query", json=query_payload, headers=headers)
    assert res.status_code == 200, f"Voice query failed: {res.text}"
    data = res.json()

    assert data["status"] == "answered"
    assert data["is_safe"] is True
    resp_text = data["response_text"]

    # Must mention Warangal APMC and price range
    assert "Warangal" in resp_text
    assert "7,420" in resp_text or "7420" in resp_text
    assert "₹0" not in resp_text
