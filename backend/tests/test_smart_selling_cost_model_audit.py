"""
Audit Verification for Smart Selling Cost Model Transparency (Requirement 5):
1. Accepts farmer-provided transport cost if available.
2. Identifies straight-line distance estimates.
3. Clearly identifies estimated costs vs farmer-provided costs.
4. Does not invent missing expenses.
5. Shows gross selling value separately from estimated net realization.
6. If essential cost info is missing, does NOT rank by net profit — ranks by modal price and states costs are not accounted for.
"""

import pytest
from app.services.smart_selling_service import SmartSellingService

def test_farmer_provided_custom_transport_cost():
    engine = SmartSellingService()
    markets = [
        {
            "market": "Local APMC",
            "distance_km": 20.0,
            "modal_price": 5000.0,
            "distance_type": "straight_line_estimate"
        },
        {
            "market": "Distant APMC",
            "distance_km": 100.0,
            "modal_price": 5500.0,
            "distance_type": "straight_line_estimate"
        }
    ]

    # Farmer provides custom transport rate: 5.0 INR/km/quintal
    ranked, has_qty = engine.calculate_market_returns(
        markets=markets,
        quantity_quintals=10.0,
        farmer_custom_transport_rate=5.0
    )

    # Local APMC:
    # Gross: 10 * 5000 = 50,000
    # Trans: 20 km * 5.0 * 10 = 1,000
    # Net: 49,000
    # Distant APMC:
    # Gross: 10 * 5500 = 55,000
    # Trans: 100 km * 5.0 * 10 = 5,000
    # Net: 50,000
    assert ranked[0]["market"] == "Distant APMC"
    assert ranked[0]["gross_selling_value"] == 55000.0
    assert ranked[0]["transportation_cost"] == 5000.0
    assert ranked[0]["net_realization"] == 50000.0
    assert ranked[0]["is_cost_estimated"] is False
    assert ranked[0]["cost_basis"] == "farmer_provided_rate"

def test_missing_essential_cost_info_ranks_by_modal_price_not_net_profit():
    engine = SmartSellingService()
    # Distance is missing/unknown for one or both markets
    markets = [
        {
            "market": "High Price Distant Market",
            "distance_km": None, # Missing distance!
            "modal_price": 6200.0,
            "max_price": 6500.0,
        },
        {
            "market": "Moderate Price Market",
            "distance_km": 15.0,
            "modal_price": 5400.0,
            "max_price": 5600.0,
        }
    ]

    ranked, _ = engine.calculate_market_returns(
        markets=markets,
        quantity_quintals=20.0,
        transport_rate_per_km_quintal=2.5
    )

    # Must NOT invent fake net profit!
    # Must rank strictly by modal price descending!
    assert ranked[0]["market"] == "High Price Distant Market"
    assert ranked[0]["modal_price"] == 6200.0
    assert ranked[0]["net_realization"] is None
    assert ranked[0]["transportation_cost"] is None
    assert ranked[0]["gross_selling_value"] == 124000.0

    # Text formatting must state that transportation costs are not accounted for
    text_en = engine.format_recommendation_text(
        commodity="Cotton",
        ranked_markets=ranked,
        quantity_quintals=20.0,
        has_explicit_quantity=True,
        language="en"
    )
    assert "Notice: Essential transportation-cost information is unavailable" in text_en
    assert "transportation costs are not accounted for" in text_en

    text_te = engine.format_recommendation_text(
        commodity="Cotton",
        ranked_markets=ranked,
        quantity_quintals=20.0,
        has_explicit_quantity=True,
        language="te"
    )
    assert "రవాణా ఖర్చుల సమాచారం అందుబాటులో లేదు" in text_te

    text_hi = engine.format_recommendation_text(
        commodity="Cotton",
        ranked_markets=ranked,
        quantity_quintals=20.0,
        has_explicit_quantity=True,
        language="hi"
    )
    assert "परिवहन लागत की जानकारी उपलब्ध नहीं है" in text_hi

def test_query_extracts_farmer_transport_rate():
    engine = SmartSellingService()
    rate1 = engine.extract_transport_rate("I have 20 quintals of cotton and my transport cost is 3.5 rs per km. Where should I sell?")
    assert rate1 == 3.5

    rate2 = engine.extract_transport_rate("రవాణా ఖర్చు 4 రూపాయలు అవుతుంది ఎక్కడ అమ్మాలి")
    assert rate2 == 4.0

    rate3 = engine.extract_transport_rate("किराया 3 रुपये प्रति किमी है कहां बेचूं")
    assert rate3 == 3.0
