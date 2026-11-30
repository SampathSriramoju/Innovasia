"""
Smart Selling Recommendation Engine for Bol Kisan.
Helps farmers answer: "I have X quintals of [Crop]. Where should I sell them?"
Implements:
1. Entity extraction: commodity, quantity in quintals, variety/grade, and selling intent.
2. Farmer profile retrieval: farm location (lat, lon, district, state), land size, crops.
3. Matching nearby AGMARKNET APMC mandis.
4. Real price retrieval (modal, min, max, arrival date) - strictly NO price fabrication, NO ₹0.
5. Python-executed backend calculations: distance (km), gross selling value, transportation cost (₹/q/km), net realization.
6. Market ranking by net returns.
7. Multilingual, structured recommendation delivery (Telugu, Hindi, English).
"""

import re
import logging
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session

from app.services.mandi_location_service import (
    mandi_location_service,
    haversine_distance_km,
    resolve_mandi_coordinates,
    canonical_commodity
)

logger = logging.getLogger(__name__)

# Default transport cost rate in INR per km per quintal
DEFAULT_TRANSPORT_RATE_PER_KM_QUINTAL = 2.5

# Multilingual keywords for commodities
COMMODITY_MAPPINGS: List[Tuple[str, List[str]]] = [
    ("Tomato", ["tomato", "tomatoes", "tamatar", "టమోటా", "టమాటా", "టమోటాలు", "టమాటాలు", "टमाटर"]),
    ("Cotton", ["cotton", "kapas", "patti", "pratti", "పత్తి", "ప్రత్తి", "కపాస్", "कपास"]),
    ("Paddy", ["paddy", "rice", "vari", "dhan", "వరి", "ధాన్యం", "వరిపంట", "వడ్లు", "धान", "चावल"]),
    ("Chilli", ["chilli", "chili", "mirchi", "mirapa", "మిరప", "మిర్చి", "మిరపకాయ", "मिर्च", "मिर्ची"]),
    ("Maize", ["maize", "corn", "makka", "mokkajonna", "మొక్కజొన్న", "మక్క", "मक्का", "मक्के"]),
    ("Wheat", ["wheat", "gehun", "godhumalu", "గోధుమ", "గేహూ", "गेहूं"]),
    ("Soybean", ["soybean", "soya", "సోయాబీన్", "సోయా", "सोयाबीन"]),
    ("Chickpea", ["chickpea", "bengal gram", "chana", "senagalu", "శనగ", "చన", "चना"]),
    ("Groundnut", ["groundnut", "peanut", "palli", "వేరుశనగ", "పల్లీ", "मूंगफली"]),
    ("Turmeric", ["turmeric", "pasupu", "haldi", "పసుపు", "हल्दी"]),
    ("Onion", ["onion", "ulli", "pyaz", "ఉల్లి", "ఉల్లిపాయ", "प्याज"]),
    ("Potato", ["potato", "aloo", "bangaladumpa", "బంగాళాదుంప", "ఆలూ", "आलू"]),
]

# Multilingual selling intent keywords
SELLING_INTENT_PATTERNS = [
    # English
    r"\b(?:where|which|best)\s+(?:can|should|to|mandi|market)\s+(?:i\s+)?(?:sell|market)\b",
    r"\b(?:where\s+should\s+i\s+sell|where\s+can\s+i\s+sell|where\s+to\s+sell|where\s+to\s+market)\b",
    r"\b(?:best\s+place\s+to\s+sell|best\s+market\s+to\s+sell|best\s+mandi\s+to\s+sell)\b",
    r"\b(?:sell\s+my|sell\s+them|selling|want\s+to\s+sell|wish\s+to\s+sell|ready\s+to\s+sell)\b",
    r"\b(?:how\s+much\s+can\s+i\s+get\s+for|best\s+price\s+to\s+sell)\b",
    # Telugu
    r"(?:ఎక్కడ\s*(?:అమ్మాలి|అమ్ముకోవాలి|విక్రయించాలి|అమ్మడం))",
    r"(?:అమ్మాలి|అమ్ముకోవాలి|విక్రయించడానికి|అమ్మకానికి|అమ్మేందుకు|ఎక్కడ\s*మంచి\s*ధర)",
    # Hindi
    r"(?:कहाँ|कहा)\s*(?:बेचूं|बेचूँ|बेचे|बेचना|बिक्री)",
    r"(?:बेचना\s*चाहता|बेचने\s*के\s*लिए|कहाँ\s*अच्छा\s*भाव|कहाँ\s*ज्यादा\s*भाव|सबसे\s*अच्छी\s*मंडी)",
]

# Word numbers in EN / TE / HI for numbers under 100
NUMBER_WORDS: Dict[str, float] = {
    "one": 1.0, "two": 2.0, "three": 3.0, "four": 4.0, "five": 5.0,
    "ten": 10.0, "fifteen": 15.0, "twenty": 20.0, "twenty five": 25.0,
    "thirty": 30.0, "forty": 40.0, "fifty": 50.0, "hundred": 100.0,
    "ఒకటి": 1.0, "రెండు": 2.0, "మూడు": 3.0, "నాలుగు": 4.0, "ఐదు": 5.0,
    "పది": 10.0, "పదిహేను": 15.0, "ఇరవై": 20.0, "ఇరవై ఐదు": 25.0, "ముప్పై": 30.0, "యాభై": 50.0,
    "एक": 1.0, "दो": 2.0, "तीन": 3.0, "चार": 4.0, "पाँच": 5.0, "पांच": 5.0,
    "दस": 10.0, "पंद्रह": 15.0, "बीस": 20.0, "पच्चीस": 25.0, "तीस": 30.0, "पचास": 50.0, "सौ": 100.0,
}


class SmartSellingService:
    """
    Intelligent Selling Recommendation Engine for Farmers.
    Calculates gross value, transport cost, and net realization strictly in Python backend.
    """

    def is_selling_query(self, query: str) -> bool:
        """Determines whether a farmer's natural query expresses a selling decision intent."""
        if not query:
            return False
        q_lower = query.lower()

        # Check regex intent patterns
        for pattern in SELLING_INTENT_PATTERNS:
            if re.search(pattern, q_lower):
                return True

        # Check combo of selling word + crop or quantity
        has_sell_word = any(w in q_lower for w in [
            "sell", "selling", "ammali", "ammukovali", "bechna", "bechu", "bechein",
            "అమ్మాలి", "అమ్ముకోవాలి", "విక్రయ", "बेचना", "बेचूं", "बेचे"
        ])
        has_qty_or_place = any(w in q_lower for w in [
            "quintal", "quintals", "qtl", "ton", "tonne", "bags", "where", "which",
            "క్వింటాల్", "క్వింటాలు", "క్వింటాళ్ల", "ఎక్కడ", "క్వింటల్", "कहाँ", "कहा"
        ])
        if has_sell_word and has_qty_or_place:
            return True

        return False

    def extract_quantity(self, query: str) -> Optional[float]:
        """
        Extracts produce quantity converted to quintals from text.
        Handles:
        - Quintals (e.g. '20 quintals', '20 qtl', '20 క్వింటాళ్లు', '20 क्विंटल')
        - Metric tons / tonnes (* 10)
        - Kilograms / kg (/ 100)
        - Bags / sacks (assumed 50 kg = 0.5 quintal)
        """
        if not query:
            return None
        q = query.lower()

        # 1. Direct quintals regex (most common in agriculture)
        qtl_match = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:quintals?|qtls?|qtl|q\b|క్వింటాళ్ల|క్వింటాలు|క్వింటాల్|క్వింటాళ్ళు|క్వింటాళ్ళ|क्विंटल|क्विंटलों|क्विंटल)",
            q
        )
        if qtl_match:
            try:
                val = float(qtl_match.group(1))
                if val > 0:
                    return val
            except ValueError:
                pass

        # 2. Metric tons / tonnes
        ton_match = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:metric\s+tons?|tonnes?|tons?|టన్నులు|టన్నుల|టన్ను|टन)",
            q
        )
        if ton_match:
            try:
                val = float(ton_match.group(1)) * 10.0
                if val > 0:
                    return val
            except ValueError:
                pass

        # 3. Bags / Sacks (standard 50 kg = 0.5 quintal)
        bag_match = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:bags?|sacks?|బస్తాలు|బస్తాల|బోరాలు|बोरी|बोरियां)",
            q
        )
        if bag_match:
            try:
                val = float(bag_match.group(1)) * 0.5
                if val > 0:
                    return val
            except ValueError:
                pass

        # 4. Kilograms / KG
        kg_match = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:kilograms?|kilos?|kgs?|kg\b|కిలోలు|కిలో|किलो|किग्रा)",
            q
        )
        if kg_match:
            try:
                val = float(kg_match.group(1)) / 100.0
                if val > 0:
                    return val
            except ValueError:
                pass

        # 5. Check word numbers before quintal/ton keywords
        for word, num in NUMBER_WORDS.items():
            if f"{word} quintal" in q or f"{word} qtl" in q or f"{word} క్వింటా" in q or f"{word} क्विंटल" in q:
                return num
            if f"{word} ton" in q or f"{word} టన్ను" in q or f"{word} टन" in q:
                return num * 10.0

        # 6. Fallback: isolated number preceding crop if selling context
        fallback_match = re.search(r"\b(\d{1,4})\s+(?:quintal|qtl|ton)\b", q)
        if fallback_match:
            try:
                return float(fallback_match.group(1))
            except ValueError:
                pass

        return None

    def extract_commodity(self, query: str, fallback: Optional[str] = None) -> Optional[str]:
        """Extracts canonical commodity name from query text."""
        if not query:
            return canonical_commodity(fallback)

        q_lower = query.lower()
        for canonical_name, keywords in COMMODITY_MAPPINGS:
            for kw in keywords:
                if ord(kw[0]) > 127:
                    # Non-ASCII (Telugu / Hindi) substring match
                    if kw in q_lower:
                        return canonical_name
                else:
                    # ASCII word boundary match
                    if re.search(r"\b" + re.escape(kw) + r"\b", q_lower):
                        return canonical_name

        return canonical_commodity(fallback)

    def extract_variety_grade(self, query: str) -> Optional[str]:
        """Extracts crop variety or grade if mentioned in query."""
        if not query:
            return None
        q_lower = query.lower()
        known_varieties = [
            ("Bunny", ["bunny"]),
            ("MCU-5", ["mcu-5", "mcu 5", "mcu5"]),
            ("DCH-32", ["dch-32", "dch 32", "dch32"]),
            ("Basmati", ["basmati", "బాస్మతి", "बासमती"]),
            ("BPT-5204", ["bpt-5204", "bpt 5204", "samba mahsuri"]),
            ("Teja", ["teja", "తేజ", "तेजा"]),
            ("Grade A", ["grade a", "గ్రేడ్ ఎ", "ग्रेड ए"]),
            ("FAQ", ["faq", "standard", "సాధారణ", "सामान्य"]),
            ("Medium Staple", ["medium staple"]),
            ("Long Staple", ["long staple"]),
            ("Desi", ["desi", "దేసి", "देशी"]),
            ("Hybrid", ["hybrid", "హైబ్రిడ్", "हाइब्रिड"]),
        ]
        for name, kws in known_varieties:
            for kw in kws:
                if kw in q_lower:
                    return name
        return None

    def extract_transport_rate(self, query: str):
        if not query:
            return None
        import re
        q = query.lower()
        patterns = [
            r"(?:transport|freight|auto|lorry|tempo|vehicle|diesel)\s*(?:cost|rate|fare|charge)?\s*(?:is|of|@)?\s*₹?\s*(\d+(?:\.\d+)?)\s*(?:rs|rupees|inr|per|\/)",
            r"(?:₹|rs\.?|rupees)\s*(\d+(?:\.\d+)?)\s*(?:per|\/)?\s*(?:km|kilometer|quintal|qtl)",
            r"(\d+(?:\.\d+)?)\s*(?:rs|rupees|₹)\s*(?:per|\/)?\s*(?:km|kilometer|quintal)",
            r"(?:రవాణా|కిరాయి|లారీ|ఆటో)\s*ఖర్చు\s*(?:సుమారుగా)?\s*(\d+(?:\.\d+)?)\s*(?:రూపాయలు|రూ)",
            r"(?:किराया|भाड़ा|परिवहन)\s*(?:लगभग)?\s*(\d+(?:\.\d+)?)\s*(?:रुपये|रु)",
        ]
        for pat in patterns:
            m = re.search(pat, q)
            if m:
                try:
                    val = float(m.group(1))
                    if 0.1 <= val <= 100.0:
                        return val
                except ValueError:
                    continue
        return None

    def get_farmer_context(
        self,
        user_id: Optional[str] = None,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Retrieves farmer's saved profile context: farm GPS coordinates,
        district, state, land size, crops, and soil type.
        """
        context = {
            "user_id": user_id,
            "latitude": None,
            "longitude": None,
            "district": "Warangal",
            "state": "Telangana",
            "mandal": None,
            "village": None,
            "land_size_acres": 0.0,
            "soil_type": None,
            "irrigation_source": None,
            "crops": [],
        }

        if not user_id or not db:
            # Fallback default centroid for Warangal APMC
            context["latitude"] = 17.9689
            context["longitude"] = 79.5941
            return context

        try:
            from app.database.models import User
            user = db.query(User).filter(User.id == user_id).first()
            if user and user.farmer_profile:
                fp = user.farmer_profile
                context["state"] = fp.state or "Telangana"
                context["district"] = fp.district or "Warangal"
                context["mandal"] = fp.mandal
                context["village"] = fp.village
                context["land_size_acres"] = float(fp.land_size_acres or 0.0)
                context["soil_type"] = fp.soil_type
                context["irrigation_source"] = fp.irrigation_source
                context["latitude"] = fp.last_latitude
                context["longitude"] = fp.last_longitude

                # Extract crops
                crops_list = []
                if hasattr(fp, "crops") and fp.crops:
                    if isinstance(fp.crops, list):
                        crops_list.extend(fp.crops)
                    elif isinstance(fp.crops, str):
                        crops_list.append(fp.crops)
                if hasattr(fp, "crops_data") and fp.crops_data and not crops_list:
                    if isinstance(fp.crops_data, list):
                        for item in fp.crops_data:
                            if isinstance(item, str):
                                crops_list.append(item)
                            elif isinstance(item, dict) and "name" in item:
                                crops_list.append(item["name"])
                context["crops"] = crops_list

            # If GPS coordinates not stored, resolve from district
            if context["latitude"] is None or context["longitude"] is None:
                dist = context["district"] or "Warangal"
                st = context["state"] or "Telangana"
                lat, lng = resolve_mandi_coordinates(dist, dist, st)
                context["latitude"] = lat
                context["longitude"] = lng

        except Exception as e:
            logger.warning(f"Error retrieving farmer context for {user_id}: {e}")
            if context["latitude"] is None or context["longitude"] is None:
                context["latitude"] = 17.9689
                context["longitude"] = 79.5941

        return context

    def find_suitable_markets(
        self,
        latitude: float,
        longitude: float,
        commodity: str,
        db: Optional[Session] = None,
        radius_km: float = 200.0,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Retrieves real nearby APMC markets matching commodity from verified AGMARKNET data.
        Strictly enforces:
        - NO price fabrication
        - NO ₹0 modal, min, or max prices
        """
        nearby_data = mandi_location_service.get_nearby_mandis(
            latitude=latitude,
            longitude=longitude,
            radius_km=radius_km,
            commodity=commodity,
            sort_by="distance",
            limit=limit * 2,
            db=db
        )

        raw_records = nearby_data.get("records", [])
        valid_records: List[Dict[str, Any]] = []

        for r in raw_records:
            modal = float(r.get("modal_price", 0.0) or 0.0)
            min_p = float(r.get("min_price", 0.0) or 0.0)
            max_p = float(r.get("max_price", 0.0) or 0.0)

            # Strictly reject zero or fabricated records
            if modal <= 0 or min_p <= 0 or max_p <= 0:
                continue

            dist = r.get("distance_km")
            if dist is None or dist < 0:
                m_lat = r.get("latitude")
                m_lon = r.get("longitude")
                if m_lat is not None and m_lon is not None:
                    dist = haversine_distance_km(latitude, longitude, m_lat, m_lon)
                else:
                    dist = 25.0

            valid_records.append({
                "market": r.get("market"),
                "district": r.get("district"),
                "state": r.get("state"),
                "commodity": r.get("commodity", commodity),
                "variety": r.get("variety", "Standard"),
                "modal_price": modal,
                "min_price": min_p,
                "max_price": max_p,
                "distance_km": round(float(dist), 1) if dist is not None else None,
                "distance_type": "straight_line_estimate" if dist is not None else "unknown",
                "is_road_distance": False,
                "arrival_date": r.get("arrival_date", ""),
                "arrival_quantity_quintals": float(r.get("arrival_quantity_quintals", 0.0) or 0.0),
                "data_source": r.get("data_source", "AGMARKNET / data.gov.in"),
            })

        # Deduplicate by market name, keeping best/latest
        deduped: Dict[str, Dict[str, Any]] = {}
        for rec in valid_records:
            m_name = rec["market"]
            if m_name not in deduped:
                deduped[m_name] = rec
            else:
                if rec["modal_price"] > deduped[m_name]["modal_price"]:
                    deduped[m_name] = rec

        return list(deduped.values())[:limit]

    def calculate_market_returns(
        self,
        markets: List[Dict[str, Any]],
        quantity_quintals: Optional[float],
        transport_rate_per_km_quintal: Optional[float] = DEFAULT_TRANSPORT_RATE_PER_KM_QUINTAL,
        farmer_custom_transport_rate: Optional[float] = None
    ) -> Tuple[List[Dict[str, Any]], bool]:
        """
        Executes transparent cost model calculations:
        - Gross selling value = quantity_quintals * modal_price
        - Transportation cost = distance_km * transport_rate * quantity_quintals
        - Estimated net realization = gross_selling_value - transportation_cost
        
        Cost Model Principles:
        1. Accepts farmer-provided transport cost if available.
        2. Clearly identifies estimated costs (is_cost_estimated = True/False).
        3. Identifies straight-line distance estimates vs actual road distance.
        4. Does NOT invent missing expenses.
        5. Shows gross selling value separately from estimated net realization.
        6. If essential cost info is missing (no distance or rate is None), do NOT rank by net profit;
           rank by modal price and state that transportation costs are not accounted for.
        
        Returns:
            (ranked_markets_list, has_explicit_quantity)
        """
        has_explicit_quantity = bool(quantity_quintals and quantity_quintals > 0)
        qty = quantity_quintals if has_explicit_quantity else 1.0

        # Determine rate and whether cost is estimated or farmer-provided
        if farmer_custom_transport_rate is not None and float(farmer_custom_transport_rate) > 0:
            rate = float(farmer_custom_transport_rate)
            is_cost_estimated = False
            cost_basis = "farmer_provided_rate"
        elif transport_rate_per_km_quintal is not None and float(transport_rate_per_km_quintal) > 0:
            rate = float(transport_rate_per_km_quintal)
            is_cost_estimated = True
            cost_basis = f"estimated_standard_rate_inr_{rate}_per_km_qtl"
        else:
            rate = None
            is_cost_estimated = False
            cost_basis = "missing_cost_information"

        calculated = []
        has_essential_cost_info = True

        for m in markets:
            dist = m.get("distance_km")
            modal = float(m["modal_price"])
            gross_value = round(qty * modal, 2)
            dist_type = m.get("distance_type", "straight_line_estimate" if dist is not None else "unknown")

            # Check if essential cost info is missing for this market
            if dist is None or dist < 0 or rate is None:
                has_essential_cost_info = False
                calc_item = dict(m)
                calc_item.update({
                    "quantity_quintals": qty,
                    "transport_rate_per_km_quintal": None,
                    "gross_selling_value": gross_value,
                    "transportation_cost": None,
                    "net_realization": None,
                    "net_realization_per_quintal": None,
                    "is_cost_estimated": False,
                    "cost_information_available": False,
                    "cost_basis": "transport_cost_not_accounted_for",
                    "distance_type": dist_type,
                })
                calculated.append(calc_item)
            else:
                dist_val = float(dist)
                transport_cost = round(dist_val * rate * qty, 2)
                net_realization = round(gross_value - transport_cost, 2)
                net_per_qtl = round(modal - (dist_val * rate), 2)

                calc_item = dict(m)
                calc_item.update({
                    "quantity_quintals": qty,
                    "transport_rate_per_km_quintal": rate,
                    "gross_selling_value": gross_value,
                    "transportation_cost": transport_cost,
                    "net_realization": net_realization,
                    "net_realization_per_quintal": net_per_qtl,
                    "is_cost_estimated": is_cost_estimated,
                    "cost_information_available": True,
                    "cost_basis": cost_basis,
                    "distance_type": dist_type,
                })
                calculated.append(calc_item)

        # Ranking logic:
        # If any essential cost info is missing or rate is None, rank by modal price descending
        # Otherwise rank by estimated net realization descending
        if not has_essential_cost_info or rate is None or any(c.get("net_realization") is None for c in calculated):
            ranked = sorted(
                calculated,
                key=lambda x: (
                    x["modal_price"],
                    x.get("max_price", 0.0),
                    -(x.get("distance_km") or 9999.0)
                ),
                reverse=True
            )
        else:
            ranked = sorted(
                calculated,
                key=lambda x: (
                    x["net_realization"],
                    -float(x["distance_km"])
                ),
                reverse=True
            )

        return ranked, has_explicit_quantity

    def format_recommendation_text(
        self,
        commodity: str,
        ranked_markets: List[Dict[str, Any]],
        quantity_quintals: Optional[float],
        has_explicit_quantity: bool,
        language: str = "en"
    ) -> str:
        """
        Formulates clear, structured response strictly matching the required format:
        
        "Based on your location and the latest available [Crop] market prices, here are some markets you can consider.
        Market A:
        - Distance: X km.
        - Modal price: ₹Y/quintal.
        Market B:
        ...
        Considering the available transportation-cost information, Market [Best] may provide better estimated net returns (₹Z net realization).
        My recommendation: Consider Market [Best], but confirm today's price and buyer availability before transporting your produce."
        """
        if not ranked_markets:
            if language == "te":
                return (
                    f"మీ ప్రాంతం సమీపంలో {commodity} పంటకు సంబంధించి ప్రస్తుతం ఎటువంటి అధికారిక మార్కెట్ ధరల రికార్డులు అందుబాటులో లేవు. "
                    f"దయచేసి స్థానిక మార్కెట్ కమిటీని లేదా వ్యవసాయ అధికారిని సంప్రదించండి."
                )
            elif language == "hi":
                return (
                    f"आपके क्षेत्र के निकट {commodity} के लिए वर्तमान में कोई आधिकारिक मंडी भाव उपलब्ध नहीं है। "
                    f"कृपया स्थानीय कृषि उपज मंडी समिति या कृषि अधिकारी से संपर्क करें।"
                )
            else:
                return (
                    f"No verified official AGMARKNET mandi price records are currently available for {commodity} near your location. "
                    f"Please consult your local APMC market committee or Agriculture Officer."
                )

        best_market = ranked_markets[0]
        best_name = best_market["market"]
        has_cost_info = best_market.get("net_realization") is not None
        best_net = best_market.get("net_realization")
        best_net_formatted = f"{best_net:,.0f}" if best_net is not None else "N/A"

        # Localized commodity names
        crop_names = {
            "te": {
                "Tomato": "టమోటా", "Cotton": "పత్తి", "Paddy": "వరి", "Chilli": "మిరప",
                "Maize": "మొక్కజొన్న", "Wheat": "గోధుమ", "Soybean": "సోయాబీన్",
                "Chickpea": "శనగ", "Groundnut": "వేరుశనగ", "Turmeric": "పసుపు", "Onion": "ఉల్లి"
            },
            "hi": {
                "Tomato": "टमाटर", "Cotton": "कपास", "Paddy": "धान", "Chilli": "मिर्च",
                "Maize": "मक्का", "Wheat": "गेहूं", "Soybean": "सोयाबीन",
                "Chickpea": "चना", "Groundnut": "मूंगफली", "Turmeric": "हल्दी", "Onion": "प्याज"
            }
        }
        localized_crop = crop_names.get(language, {}).get(commodity, commodity)

        # Select top markets to present (up to 3)
        display_markets = ranked_markets[:3]

        if language == "te":
            lines = [
                f"మీ ప్రాంతం మరియు తాజా {localized_crop} మార్కెట్ ధరల ఆధారంగా, మీరు పరిశీలించగల కొన్ని మార్కెట్లు ఇక్కడ ఉన్నాయి:"
            ]
            for m in display_markets:
                m_name = m["market"]
                dist = m.get("distance_km")
                modal = f"{m['modal_price']:,.0f}"
                dist_str = f"{dist} కి.మీ." if dist is not None else "తెలియదు"
                entry = f"{m_name}:\n- దూరం: {dist_str}\n- మోడల్ ధర: ₹{modal}/క్వింటాల్."
                if m.get("gross_selling_value") is not None:
                    entry += f"\n- స్థూల అమ్మకపు విలువ: ₹{m['gross_selling_value']:,.0f}."
                if m.get("transportation_cost") is not None:
                    if float(m["transportation_cost"]) <= 0:
                        entry += "\n- రవాణా ఖర్చు: స్థానిక మార్కెట్ (తక్కువ రవాణా ఖర్చు)."
                    else:
                        entry += f"\n- అంచనా రవాణా ఖర్చు: ₹{m['transportation_cost']:,.0f}."
                if m.get("net_realization") is not None:
                    entry += f"\n- అంచనా నికర రాబడి: ₹{m['net_realization']:,.0f}."
                lines.append(entry)

            if has_cost_info:
                summary_paragraph = (
                    f"అందుబాటులో ఉన్న రవాణా ఖర్చుల సమాచారాన్ని పరిగణనలోకి తీసుకుంటే, "
                    f"{best_name} మార్కెట్ మెరుగైన అంచనా నికర రాబడిని అందించవచ్చు (₹{best_net_formatted} నికర రాబడి)."
                )
                recommendation_line = (
                    f"నా సిఫార్సు: {best_name} మార్కెట్‌ను పరిశీలించండి, "
                    f"కానీ మీ పంటను రవాణా చేయడానికి ముందు నేటి ధర మరియు కొనుగోలుదారుల లభ్యతను నిర్ధారించుకోండి."
                )
            else:
                summary_paragraph = (
                    f"గమనిక: అవసరమైన రవాణా ఖర్చుల సమాచారం అందుబాటులో లేదు. "
                    f"మార్కెట్లు మోడల్ ధర ఆధారంగా మాత్రమే క్రమబద్ధీకరించబడ్డాయి; రవాణా ఖర్చులు లెక్కించబడలేదు."
                )
                recommendation_line = (
                    f"నా సిఫార్సు: అత్యధిక మోడల్ ధర కలిగిన {best_name} మార్కెట్‌ను పరిశీలించండి, "
                    f"కానీ మీ స్థానిక రవాణా ఖర్చులు మరియు నేటి కొనుగోలుదారుల లభ్యతను నిర్ధారించుకోండి."
                )
            lines.append(summary_paragraph)
            lines.append(recommendation_line)

            if has_cost_info and not has_explicit_quantity:
                lines.append("గమనిక: పంట పరిమాణం పేర్కొనబడలేదు. అంచనా నికర రాబడి 1 క్వింటాల్ మరియు ₹2.5/కి.మీ/క్వింటాల్ ప్రామాణిక రవాణా రేటు ఆధారంగా లెక్కించబడింది.")

            return "\n\n".join(lines)

        elif language == "hi":
            lines = [
                f"आपके स्थान और नवीनतम उपलब्ध {localized_crop} मंडी भावों के आधार पर, यहाँ कुछ मंडियाँ हैं जिन पर आप विचार कर सकते हैं:"
            ]
            for m in display_markets:
                m_name = m["market"]
                dist = m.get("distance_km")
                modal = f"{m['modal_price']:,.0f}"
                dist_str = f"{dist} किमी." if dist is not None else "अज्ञात"
                entry = f"{m_name}:\n- दूरी: {dist_str}\n- मॉडल भाव: ₹{modal}/क्विंटल."
                if m.get("gross_selling_value") is not None:
                    entry += f"\n- कुल बिक्री मूल्य: ₹{m['gross_selling_value']:,.0f}."
                if m.get("transportation_cost") is not None:
                    if float(m["transportation_cost"]) <= 0:
                        entry += "\n- परिवहन खर्च: स्थानीय मंडी (न्यूनतम परिवहन खर्च)।"
                    else:
                        entry += f"\n- अनुमानित परिवहन खर्च: ₹{m['transportation_cost']:,.0f}."
                if m.get("net_realization") is not None:
                    entry += f"\n- अनुमानित शुद्ध प्राप्ति: ₹{m['net_realization']:,.0f}."
                lines.append(entry)

            if has_cost_info:
                summary_paragraph = (
                    f"उपलब्ध परिवहन लागत की जानकारी को ध्यान में रखते हुए, "
                    f"{best_name} मंडी बेहतर अनुमानित शुद्ध लाभ (₹{best_net_formatted} शुद्ध प्राप्ति) प्रदान कर सकती है।"
                )
                recommendation_line = (
                    f"मेरी सिफारिश: {best_name} मंडी पर विचार करें, "
                    f"लेकिन अपनी उपज ले जाने से पहले आज के भाव और खरीदार की उपलब्धता की पुष्टि अवश्य कर लें।"
                )
            else:
                summary_paragraph = (
                    f"सूचना: आवश्यक परिवहन लागत की जानकारी उपलब्ध नहीं है। "
                    f"मंडियों को केवल मॉडल भाव के आधार पर क्रमबद्ध किया गया है; परिवहन खर्च शामिल नहीं है।"
                )
                recommendation_line = (
                    f"मेरी सिफारिश: उच्चतम मॉडल भाव वाली {best_name} मंडी पर विचार करें, "
                    f"लेकिन अपने स्थानीय परिवहन भाड़े और आज के खरीदार की उपलब्धता की पुष्टि कर लें।"
                )
            lines.append(summary_paragraph)
            lines.append(recommendation_line)

            if has_cost_info and not has_explicit_quantity:
                lines.append("नोट: उपज की मात्रा निर्दिष्ट नहीं की गई थी। अनुमानित शुद्ध लाभ 1 क्विंटल और ₹2.5/किमी/क्विंटल मानक परिवहन दर के आधार पर आंका गया है।")

            return "\n\n".join(lines)

        else:
            # English (Default)
            lines = [
                f"Based on your location and the latest available {commodity} market prices, here are some markets you can consider."
            ]
            for m in display_markets:
                m_name = m["market"]
                dist = m.get("distance_km")
                modal = f"{m['modal_price']:,.0f}"
                dist_str = f"{dist} km." if dist is not None else "unknown."
                entry = f"{m_name}:\n- Distance: {dist_str}\n- Modal price: ₹{modal}/quintal."
                if m.get("gross_selling_value") is not None:
                    entry += f"\n- Gross selling value: ₹{m['gross_selling_value']:,.0f}."
                if m.get("transportation_cost") is not None:
                    if float(m["transportation_cost"]) <= 0:
                        entry += "\n- Estimated transport cost: Local market (minimal transport cost)."
                    else:
                        entry += f"\n- Estimated transport cost: ₹{m['transportation_cost']:,.0f}."
                if m.get("net_realization") is not None:
                    entry += f"\n- Estimated net realization: ₹{m['net_realization']:,.0f}."
                lines.append(entry)

            if has_cost_info:
                summary_paragraph = (
                    f"Considering the available transportation-cost information, "
                    f"Market {best_name} may provide better estimated net returns (₹{best_net_formatted} net realization)."
                )
                recommendation_line = (
                    f"My recommendation: Consider Market {best_name}, "
                    f"but confirm today's price and buyer availability before transporting your produce."
                )
            else:
                summary_paragraph = (
                    f"Notice: Essential transportation-cost information is unavailable. "
                    f"Markets are ranked by modal price only, and transportation costs are not accounted for."
                )
                recommendation_line = (
                    f"My recommendation: Consider Market {best_name} with the highest modal price, "
                    f"but confirm local transportation freight, today's price, and buyer availability before transporting your produce."
                )
            lines.append(summary_paragraph)
            lines.append(recommendation_line)

            if has_cost_info and not has_explicit_quantity:
                lines.append("Note: Produce quantity was not specified. Estimated net returns are calculated based on 1 quintal at ₹2.5/km/quintal standard transport rate.")

            return "\n\n".join(lines)

    def get_recommendation(
        self,
        query: Optional[str] = None,
        commodity: Optional[str] = None,
        quantity_quintals: Optional[float] = None,
        variety: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        transport_rate_per_km_quintal: float = DEFAULT_TRANSPORT_RATE_PER_KM_QUINTAL,
        language: str = "en",
        user_id: Optional[str] = None,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        End-to-end execution of the Smart Selling Recommendation Engine:
        1. Understand question & extract entities
        2. Retrieve farmer profile context
        3. Match nearby APMC mandis
        4. Retrieve actual prices (NO fabrication)
        5. Exact backend calculations in Python
        6. Rank markets by net returns
        7. Formulate structured localized recommendation
        """
        # Step 1: Extract entities if query provided
        detected_qty = None
        detected_comm = None
        detected_var = None
        detected_rate = None

        if query:
            detected_qty = self.extract_quantity(query)
            detected_comm = self.extract_commodity(query)
            detected_var = self.extract_variety_grade(query)
            detected_rate = self.extract_transport_rate(query)

        final_qty = quantity_quintals if quantity_quintals is not None else detected_qty
        final_variety = variety or detected_var

        # Step 2: Retrieve farmer profile context
        farmer_context = self.get_farmer_context(user_id=user_id, db=db)

        # Coordinate fallback: request coordinates > profile coordinates > district centroid > default Warangal
        final_lat = latitude if latitude is not None else farmer_context.get("latitude")
        final_lng = longitude if longitude is not None else farmer_context.get("longitude")

        if final_lat is None or final_lng is None:
            dist = farmer_context.get("district") or "Warangal"
            st = farmer_context.get("state") or "Telangana"
            final_lat, final_lng = resolve_mandi_coordinates(dist, dist, st)

        # Commodity fallback: explicit > extracted > farmer profile crop > default Cotton
        profile_crops = farmer_context.get("crops") or []
        fallback_crop = profile_crops[0] if profile_crops else "Cotton"
        final_comm = commodity or detected_comm or fallback_crop
        final_comm = canonical_commodity(final_comm) or "Cotton"

        rate = float(transport_rate_per_km_quintal if transport_rate_per_km_quintal is not None else DEFAULT_TRANSPORT_RATE_PER_KM_QUINTAL)

        # Step 3 & 4: Retrieve verified APMC mandis and actual prices
        markets = self.find_suitable_markets(
            latitude=final_lat,
            longitude=final_lng,
            commodity=final_comm,
            db=db,
            radius_km=250.0,
            limit=10
        )

        # Filter by variety if specified
        if final_variety and markets:
            var_filtered = [m for m in markets if final_variety.lower() in m.get("variety", "").lower()]
            if var_filtered:
                markets = var_filtered

        # Step 5 & 6: Compare markets with transparent cost model
        farmer_rate = detected_rate
        ranked_markets, has_explicit_qty = self.calculate_market_returns(
            markets=markets,
            quantity_quintals=final_qty,
            transport_rate_per_km_quintal=rate if farmer_rate is None else None,
            farmer_custom_transport_rate=farmer_rate
        )

        # Step 7: Formulate localized response
        norm_lang = (language or "en").strip().lower()
        if norm_lang not in ("te", "hi", "en"):
            norm_lang = "en"

        recommendation_text = self.format_recommendation_text(
            commodity=final_comm,
            ranked_markets=ranked_markets,
            quantity_quintals=final_qty,
            has_explicit_quantity=has_explicit_qty,
            language=norm_lang
        )

        best_market = ranked_markets[0] if ranked_markets else None

        return {
            "status": "success",
            "commodity": final_comm,
            "quantity_quintals": final_qty if has_explicit_qty else 1.0,
            "has_explicit_quantity": has_explicit_qty,
            "variety": final_variety,
            "farmer_location": {
                "latitude": final_lat,
                "longitude": final_lng,
                "district": farmer_context.get("district"),
                "state": farmer_context.get("state"),
                "mandal": farmer_context.get("mandal"),
                "village": farmer_context.get("village"),
            },
            "transport_rate_per_km_quintal": rate,
            "total_markets_analyzed": len(ranked_markets),
            "markets": ranked_markets,
            "best_market": best_market,
            "recommendation_text": recommendation_text,
            "language": norm_lang,
            "disclaimer": (
                "Estimated net returns are indicative and computed in Python based on straight-line Haversine distance "
                "and average transportation rates. Prices fluctuate daily. Confirm today's spot rate and buyer availability "
                "before dispatching produce. Bol Kisan does not guarantee purchase or prices."
            )
        }


# Global singleton instance
smart_selling_service = SmartSellingService()
