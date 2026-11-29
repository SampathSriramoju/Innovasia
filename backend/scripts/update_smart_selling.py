import re
import os

target_path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "smart_selling_service.py")
with open(target_path, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Add extract_transport_rate
old_part_1 = """    def extract_variety_grade(self, query: str) -> Optional[str]:
        \"\"\"Extracts crop variety or grade if mentioned in query.\"\"\"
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
            ("Desi", ["desi", "దేశీ", "देशी"]),
        ]
        for var_name, triggers in known_varieties:
            for trig in triggers:
                if trig in q_lower:
                    return var_name
        return None"""

new_part_1 = """    def extract_variety_grade(self, query: str) -> Optional[str]:
        \"\"\"Extracts crop variety or grade if mentioned in query.\"\"\"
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
            ("Desi", ["desi", "దేశీ", "देशी"]),
        ]
        for var_name, triggers in known_varieties:
            for trig in triggers:
                if trig in q_lower:
                    return var_name
        return None

    def extract_transport_rate(self, query: str) -> Optional[float]:
        \"\"\"
        Extracts farmer-provided transport cost/rate from natural language query.
        Examples:
        - 'transport is 3 rs per km' -> 3.0
        - 'freight is 2.8 per km per quintal' -> 2.8
        - 'transport cost 4 rupees' -> 4.0
        - 'రవాణా ఖర్చు 3 రూపాయలు' -> 3.0
        - 'किराया 3 रुपये प्रति किमी' -> 3.0
        \"\"\"
        if not query:
            return None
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
        return None"""

if old_part_1 in content:
    content = content.replace(old_part_1, new_part_1, 1)
    print("Part 1 replaced.")
else:
    print("Part 1 already present or mismatch.")

# 2. Update find_suitable_markets distance metadata
old_part_2 = """            valid_records.append({
                "market": r.get("market"),
                "district": r.get("district"),
                "state": r.get("state"),
                "commodity": r.get("commodity", commodity),
                "variety": r.get("variety", "Standard"),
                "modal_price": modal,
                "min_price": min_p,
                "max_price": max_p,
                "distance_km": round(float(dist), 1),
                "arrival_date": r.get("arrival_date", ""),
                "arrival_quantity_quintals": float(r.get("arrival_quantity_quintals", 0.0) or 0.0),
                "data_source": r.get("data_source", "AGMARKNET / data.gov.in"),
            })"""

new_part_2 = """            valid_records.append({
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
            })"""

if old_part_2 in content:
    content = content.replace(old_part_2, new_part_2, 1)
    print("Part 2 replaced.")
else:
    print("Part 2 already present or mismatch.")

# 3. Update calculate_market_returns to implement transparent cost model
old_part_3 = """    def calculate_market_returns(
        self,
        markets: List[Dict[str, Any]],
        quantity_quintals: Optional[float],
        transport_rate_per_km_quintal: float = DEFAULT_TRANSPORT_RATE_PER_KM_QUINTAL
    ) -> Tuple[List[Dict[str, Any]], bool]:
        \"\"\"
        Executes strict Python calculations for:
        - Estimated gross selling value = quantity_quintals * modal_price
        - Transportation cost = distance_km * transport_rate_per_km_quintal * quantity_quintals
        - Estimated net realization = gross_selling_value - transportation_cost
        
        Returns:
            (ranked_markets_list, has_explicit_quantity)
        \"\"\"
        has_explicit_quantity = bool(quantity_quintals and quantity_quintals > 0)
        qty = quantity_quintals if has_explicit_quantity else 1.0
        rate = float(transport_rate_per_km_quintal if transport_rate_per_km_quintal is not None else DEFAULT_TRANSPORT_RATE_PER_KM_QUINTAL)

        calculated = []
        for m in markets:
            dist = float(m["distance_km"])
            modal = float(m["modal_price"])

            gross_value = round(qty * modal, 2)
            transport_cost = round(dist * rate * qty, 2)
            net_realization = round(gross_value - transport_cost, 2)
            net_per_qtl = round(modal - (dist * rate), 2)

            calc_item = dict(m)
            calc_item.update({
                "quantity_quintals": qty,
                "transport_rate_per_km_quintal": rate,
                "gross_selling_value": gross_value,
                "transportation_cost": transport_cost,
                "net_realization": net_realization,
                "net_realization_per_quintal": net_per_qtl,
            })
            calculated.append(calc_item)

        # Rank markets by estimated net returns (descending net_realization, then closest distance)
        ranked = sorted(calculated, key=lambda x: (x["net_realization"], -x["distance_km"]), reverse=True)
        return ranked, has_explicit_quantity"""

new_part_3 = """    def calculate_market_returns(
        self,
        markets: List[Dict[str, Any]],
        quantity_quintals: Optional[float],
        transport_rate_per_km_quintal: Optional[float] = DEFAULT_TRANSPORT_RATE_PER_KM_QUINTAL,
        farmer_custom_transport_rate: Optional[float] = None
    ) -> Tuple[List[Dict[str, Any]], bool]:
        \"\"\"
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
        \"\"\"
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

        return ranked, has_explicit_quantity"""

if old_part_3 in content:
    content = content.replace(old_part_3, new_part_3, 1)
    print("Part 3 replaced.")
else:
    print("Part 3 already present or mismatch.")

# 4. Update format_recommendation_text to show gross and net separately and handle missing cost info
old_part_4 = """        best_market = ranked_markets[0]
        best_name = best_market["market"]
        best_net = best_market["net_realization"]
        best_net_formatted = f"{best_net:,.0f}"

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
                dist = m["distance_km"]
                modal = f"{m['modal_price']:,.0f}"
                lines.append(f"{m_name}:\\n- దూరం: {dist} కి.మీ.\\n- మోడల్ ధర: ₹{modal}/క్వింటాల్.")

            summary_paragraph = (
                f"అందుబాటులో ఉన్న రవాణా ఖర్చుల సమాచారాన్ని పరిగణనలోకి తీసుకుంటే, "
                f"{best_name} మార్కెట్ మెరుగైన అంచనా నికర రాబడిని అందించవచ్చు (₹{best_net_formatted} నికర రాబడి)."
            )
            recommendation_line = (
                f"నా సిఫార్సు: {best_name} మార్కెట్‌ను పరిశీలించండి, "
                f"కానీ మీ పంటను రవాణా చేయడానికి ముందు నేటి ధర మరియు కొనుగోలుదారుల లభ్యతను నిర్ధారించుకోండి."
            )
            lines.append(summary_paragraph)
            lines.append(recommendation_line)

            if not has_explicit_quantity:
                lines.append("గమనిక: పంట పరిమాణం పేర్కొనబడలేదు. అంచనా నికర రాబడి 1 క్వింటాల్ మరియు ₹2.5/కి.మీ/క్వింటాల్ ప్రామాణిక రవాణా రేటు ఆధారంగా లెక్కించబడింది.")

            return "\\n\\n".join(lines)

        elif language == "hi":
            lines = [
                f"आपके स्थान और नवीनतम उपलब्ध {localized_crop} मंडी भावों के आधार पर, यहाँ कुछ मंडियाँ हैं जिन पर आप विचार कर सकते हैं:"
            ]
            for m in display_markets:
                m_name = m["market"]
                dist = m["distance_km"]
                modal = f"{m['modal_price']:,.0f}"
                lines.append(f"{m_name}:\\n- दूरी: {dist} किमी.\\n- मॉडल भाव: ₹{modal}/क्विंटल.")

            summary_paragraph = (
                f"उपलब्ध परिवहन लागत की जानकारी को ध्यान में रखते हुए, "
                f"{best_name} मंडी बेहतर अनुमानित शुद्ध लाभ (₹{best_net_formatted} शुद्ध प्राप्ति) प्रदान कर सकती है।"
            )
            recommendation_line = (
                f"मेरी सिफारिश: {best_name} मंडी पर विचार करें, "
                f"लेकिन अपनी उपज ले जाने से पहले आज के भाव और खरीदार की उपलब्धता की पुष्टि अवश्य कर लें।"
            )
            lines.append(summary_paragraph)
            lines.append(recommendation_line)

            if not has_explicit_quantity:
                lines.append("नोट: उपज की मात्रा निर्दिष्ट नहीं की गई थी। अनुमानित शुद्ध लाभ 1 क्विंटल और ₹2.5/किमी/क्विंटल मानक परिवहन दर के आधार पर आंका गया है।")

            return "\\n\\n".join(lines)

        else:
            # English (Default)
            lines = [
                f"Based on your location and the latest available {commodity} market prices, here are some markets you can consider."
            ]
            for m in display_markets:
                m_name = m["market"]
                dist = m["distance_km"]
                modal = f"{m['modal_price']:,.0f}"
                lines.append(f"{m_name}:\\n- Distance: {dist} km.\\n- Modal price: ₹{modal}/quintal.")

            summary_paragraph = (
                f"Considering the available transportation-cost information, "
                f"Market {best_name} may provide better estimated net returns (₹{best_net_formatted} net realization)."
            )
            recommendation_line = (
                f"My recommendation: Consider Market {best_name}, "
                f"but confirm today's price and buyer availability before transporting your produce."
            )
            lines.append(summary_paragraph)
            lines.append(recommendation_line)

            if not has_explicit_quantity:
                lines.append("Note: Produce quantity was not specified. Estimated net returns are calculated based on 1 quintal at ₹2.5/km/quintal standard transport rate.")

            return "\\n\\n".join(lines)"""

new_part_4 = """        best_market = ranked_markets[0]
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
                entry = f"{m_name}:\\n- దూరం: {dist_str}\\n- మోడల్ ధర: ₹{modal}/క్వింటాల్."
                if m.get("gross_selling_value") is not None:
                    entry += f"\\n- స్థూల అమ్మకపు విలువ: ₹{m['gross_selling_value']:,.0f}."
                if m.get("transportation_cost") is not None:
                    entry += f"\\n- అంచనా రవాణా ఖర్చు: ₹{m['transportation_cost']:,.0f}."
                if m.get("net_realization") is not None:
                    entry += f"\\n- అంచనా నికర రాబడి: ₹{m['net_realization']:,.0f}."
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

            return "\\n\\n".join(lines)

        elif language == "hi":
            lines = [
                f"आपके स्थान और नवीनतम उपलब्ध {localized_crop} मंडी भावों के आधार पर, यहाँ कुछ मंडियाँ हैं जिन पर आप विचार कर सकते हैं:"
            ]
            for m in display_markets:
                m_name = m["market"]
                dist = m.get("distance_km")
                modal = f"{m['modal_price']:,.0f}"
                dist_str = f"{dist} किमी." if dist is not None else "अज्ञात"
                entry = f"{m_name}:\\n- दूरी: {dist_str}\\n- मॉडल भाव: ₹{modal}/क्विंटल."
                if m.get("gross_selling_value") is not None:
                    entry += f"\\n- कुल बिक्री मूल्य: ₹{m['gross_selling_value']:,.0f}."
                if m.get("transportation_cost") is not None:
                    entry += f"\\n- अनुमानित परिवहन खर्च: ₹{m['transportation_cost']:,.0f}."
                if m.get("net_realization") is not None:
                    entry += f"\\n- अनुमानित शुद्ध प्राप्ति: ₹{m['net_realization']:,.0f}."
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

            return "\\n\\n".join(lines)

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
                entry = f"{m_name}:\\n- Distance: {dist_str}\\n- Modal price: ₹{modal}/quintal."
                if m.get("gross_selling_value") is not None:
                    entry += f"\\n- Gross selling value: ₹{m['gross_selling_value']:,.0f}."
                if m.get("transportation_cost") is not None:
                    entry += f"\\n- Estimated transport cost: ₹{m['transportation_cost']:,.0f}."
                if m.get("net_realization") is not None:
                    entry += f"\\n- Estimated net realization: ₹{m['net_realization']:,.0f}."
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

            return "\\n\\n".join(lines)"""

if old_part_4 in content:
    content = content.replace(old_part_4, new_part_4, 1)
    print("Part 4 replaced.")
else:
    print("Part 4 already present or mismatch.")

# 5. Update get_recommendation signature and implementation to wire farmer_custom_transport_rate
old_part_5 = """        # Step 1: Extract entities if query provided
        detected_qty = None
        detected_comm = None
        detected_var = None

        if query:
            detected_qty = self.extract_quantity(query)
            detected_comm = self.extract_commodity(query)
            detected_var = self.extract_variety_grade(query)"""

new_part_5 = """        # Step 1: Extract entities if query provided
        detected_qty = None
        detected_comm = None
        detected_var = None
        detected_rate = None

        if query:
            detected_qty = self.extract_quantity(query)
            detected_comm = self.extract_commodity(query)
            detected_var = self.extract_variety_grade(query)
            detected_rate = self.extract_transport_rate(query)"""

if old_part_5 in content:
    content = content.replace(old_part_5, new_part_5, 1)
    print("Part 5 replaced.")
else:
    print("Part 5 already present or mismatch.")

old_part_6 = """        # Step 5 & 6: Compare markets & rank by net realization
        ranked_markets, has_explicit_qty = self.calculate_market_returns(
            markets=markets,
            quantity_quintals=final_qty,
            transport_rate_per_km_quintal=rate
        )"""

new_part_6 = """        # Step 5 & 6: Compare markets with transparent cost model
        farmer_rate = detected_rate
        ranked_markets, has_explicit_qty = self.calculate_market_returns(
            markets=markets,
            quantity_quintals=final_qty,
            transport_rate_per_km_quintal=rate if farmer_rate is None else None,
            farmer_custom_transport_rate=farmer_rate
        )"""

if old_part_6 in content:
    content = content.replace(old_part_6, new_part_6, 1)
    print("Part 6 replaced.")
else:
    print("Part 6 already present or mismatch.")

with open(target_path, "w", encoding="utf-8") as f:
    f.write(content)
print("smart_selling_service.py update completed successfully!")
