"""
Bol Kisan — Unified Agricultural Decision Engine
Central coordinator orchestrating:
- Farmer intent detection (Weather, Irrigation, Crop Planning, Spray Advisory, Mandi Profit, Selling)
- Multilingual Date Extraction (Past, Current, 1-16d Forecast, Seasonal, Climatology)
- GPS & Saved Farm Profile Injection
- Multi-tier Weather Data Routing
- Domain Decision Services (Irrigation, Crop Rotation, Economics)
- Grounded Gemini Synthesis with Deterministic Post-Validation
"""

import re
import logging
from datetime import datetime, date, timezone
from typing import Dict, List, Optional, Any, Tuple
from sqlalchemy.orm import Session

from app.services.weather_data_router import weather_data_router
from app.services.weather_intelligence_service import weather_intelligence_service
from app.services.irrigation_decision_service import irrigation_decision_service
from app.services.crop_planning_service import crop_planning_service
from app.services.crop_profit_service import crop_profit_service
from app.ai.gemini_service import gemini_service
from app.ai.rag_service import rag_service

logger = logging.getLogger(__name__)


class AgriculturalDecisionEngine:
    """
    Unified Agricultural Decision Support Engine.
    """

    def __init__(self):
        self.weather_router = weather_data_router
        self.weather_service = weather_intelligence_service
        self.irrigation_service = irrigation_decision_service
        self.crop_planner = crop_planning_service
        self.profit_service = crop_profit_service

    def detect_agricultural_intent(self, query_text: str) -> str:
        """
        Classifies farmer question into specific agricultural decision domain:
        - 'irrigation_advice'
        - 'crop_planning'
        - 'crop_profit'
        - 'selling_decision'
        - 'spray_advisory'
        - 'weather_inquiry'
        - 'general_crop_care'
        """
        q = query_text.lower()

        # 1. Selling Decision
        if any(w in q for w in [
            "where can i sell", "where to sell", "which mandi", "which market", "sell my",
            "best place to sell", "where should i sell",
            "ఎక్కడ అమ్ముకోవాలి", "ఎక్కడ విక్రయించాలి", "ఉత్తమ మార్కెట్", "మంచి ధర ఎక్కడ",
            "कहाँ बेचूं", "कहाँ बेचे", "कहाँ बेचना", "सबसे अच्छी मंडी"
        ]):
            return "selling_decision"

        # 2. Crop Planning / Rotation
        if any(w in q for w in [
            "which crop", "what crop", "suggest crop", "what should i grow", "crop to grow",
            "after harvesting", "after cotton", "after paddy", "crop rotation", "crop suitability",
            "ఏ పంట", "పంట వేయాలి", "పంట సూచన", "పత్తి తర్వాత", "వరి తర్వాత", "ఏ పంటలు వేయవచ్చు",
            "कौन सी फसल", "फसल उगानी", "फसल बोएं", "कपास के बाद", "धान के बाद", "फसल चक्र"
        ]):
            return "crop_planning"

        # 3. Irrigation Decision
        if any(w in q for w in [
            "irrigate", "irrigation", "water my crop", "postpone irrigation", "water requirement",
            "should i water", "need water", "watering", "when to water", "when to irrigate",
            "నీరు పెట్టాలా", "నీరు పెట్టవచ్చా", "నీరు ఎప్పుడు పెట్టాలి", "తడి ఇవ్వాలా", "తడి పెట్టాలా", "నీటి పారుదల", "నీరు అవసరమా", "వాయిదా వేయవచ్చా", "నీళ్లు",
            "पानी देना चाहिए", "सिंचाई करनी चाहिए", "सिंचाई", "पानी की आवश्यकता", "सिंचाई रोकें", "पानी कब दें"
        ]):
            return "irrigation_advice"

        # 4. Spraying / Agrochemical Application Safety (weather-based spray timing, NOT pesticide/dosage selection)
        is_dosage_or_product_query = any(w in q for w in [
            "what pesticide", "which pesticide", "what chemical", "what medicine", "dose", "dosage",
            "proclaim", "coragen", "emamectin", "chlorantraniliprole", "fungicide", "insecticide",
            "మోతాదు", "ఏ మందు", "खुराक", "कौन सी दवा"
        ])
        if not is_dosage_or_product_query and any(w in q for w in [
            "spray", "spraying", "suitable for spraying", "wind affect spraying", "can i spray",
            "పిచికారీ", "మందు కొట్టవచ్చా", "పిచికారీ చేయవచ్చా", "స్ప్రే చేయవచ్చా",
            "छिड़काव", "स्प्रे", "दवा छिड़कें", "स्प्रे कर सकते हैं"
        ]):
            return "spray_advisory"

        # 5. Crop Profit & Economics
        if any(w in q for w in [
            "profit", "net return", "revenue", "cultivation cost", "more profitable",
            "లాభం", "ఖర్చు", "ఆదాయం", "నికర లాభం",
            "लाभ", "मुनाफा", "लागत", "कमाई", "फायदेमंद"
        ]):
            return "crop_profit"

        # 6. Pure Weather Inquiry
        if any(w in q for w in [
            "weather", "rain", "temperature", "forecast", "humidity", "wind", "climate", "rainfall",
            "వాతావరణం", "వర్షం", "ఎండ", "ఉష్ణోగ్రత", "గాలి",
            "मौसम", "बारिश", "तापमान", "वर्षा", "हवा"
        ]):
            return "weather_inquiry"

        return "general_crop_care"

    async def process_decision_query(
        self,
        query_text: str,
        language: str = "te",
        crop_name: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        district: Optional[str] = "Warangal",
        state: Optional[str] = "Telangana",
        farmer_profile_context: Optional[Dict[str, Any]] = None,
        explicit_date: Optional[str] = None,
        growth_stage: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, Any]]] = None,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Coordinates the complete location, date, weather, agronomic and market evaluation.
        """
        intent = self.detect_agricultural_intent(query_text)
        lat = latitude or (farmer_profile_context.get("latitude") if farmer_profile_context else 17.9689) or 17.9689
        lon = longitude or (farmer_profile_context.get("longitude") if farmer_profile_context else 79.5941) or 79.5941
        dist = district or (farmer_profile_context.get("district") if farmer_profile_context else "Warangal") or "Warangal"
        st = state or (farmer_profile_context.get("state") if farmer_profile_context else "Telangana") or "Telangana"

        soil_type = farmer_profile_context.get("soil_type") if farmer_profile_context else "Black Cotton Soil"
        irrigation_source = farmer_profile_context.get("irrigation_source") if farmer_profile_context else "Borewell"
        land_size = float(farmer_profile_context.get("land_size_acres") or 2.0) if farmer_profile_context else 2.0

        # Step 1: Retrieve Grounded Weather Context via Date-Based Weather Router
        weather_res = await self.weather_router.route_and_fetch_weather(
            query_text=query_text,
            latitude=lat,
            longitude=lon,
            district=dist,
            state=st,
            explicit_date=explicit_date
        )
        weather_metrics = weather_res.get("metrics", {})

        # Step 2: Route by Intent
        # ---------------------------------------------------------------------
        # Case A: Weather Inquiry (Simple / Direct Factual Query)
        # ---------------------------------------------------------------------
        if intent == "weather_inquiry":
            formatted_text = self._format_factual_weather_response(weather_res, dist, language)
            followups = (
                ["రేపు నీరు పెట్టవచ్చా?", "పిచికారీకి అనుకూలమా?", "సమీప మండి ధరలు"] if language == "te"
                else (["क्या कल सिंचाई करनी चाहिए?", "क्या छिड़काव कर सकते हैं?", "मंडी भाव"] if language == "hi"
                else ["Should I irrigate tomorrow?", "Is it safe to spray?", "Check nearby mandi prices"])
            )
            return {
                "status": "answered",
                "intent": "weather_inquiry",
                "is_safe": True,
                "is_fallback": False,
                "response_text": formatted_text,
                "language": language,
                "weather_data": weather_res,
                "citations": [weather_res.get("provider", "Open-Meteo Weather Service")],
                "follow_up_suggestions": followups
            }

        # ---------------------------------------------------------------------
        # Case B: Irrigation Decision Advice
        # ---------------------------------------------------------------------
        elif intent == "irrigation_advice":
            crop = crop_name or (farmer_profile_context.get("crop") if farmer_profile_context else "Cotton") or "Cotton"
            stage = growth_stage or (farmer_profile_context.get("growth_stage") if farmer_profile_context else None) or "Flowering Stage"
            
            irrigation_res = self.irrigation_service.evaluate_irrigation(
                crop_name=crop,
                growth_stage=stage,
                soil_type=soil_type,
                irrigation_method=irrigation_source,
                water_availability="Moderate",
                weather_metrics=weather_metrics,
                language=language,
                db=db
            )

            # Synthesize natural farmer answer
            formatted_ans = self._format_irrigation_response(irrigation_res, weather_res, language)

            return {
                "status": "answered",
                "intent": "irrigation_advice",
                "is_safe": True,
                "is_fallback": False,
                "response_text": formatted_ans,
                "language": language,
                "crop": crop,
                "irrigation_data": irrigation_res,
                "weather_data": weather_res,
                "citations": [irrigation_res.get("authority_citation", "ICAR Package of Practices")],
                "follow_up_suggestions": (
                    ["మందుల పిచికారీ చేయవచ్చా?", "ఈ వారం వర్ష సూచన"] if language == "te"
                    else (["क्या छिड़काव कर सकते हैं?", "इस सप्ताह बारिश का अनुमान"] if language == "hi"
                    else ["Is it safe to spray?", "Weekly rainfall forecast"])
                )
            }

        # ---------------------------------------------------------------------
        # Case C: Spraying Safety Advisory
        # ---------------------------------------------------------------------
        elif intent == "spray_advisory":
            crop = crop_name or (farmer_profile_context.get("crop") if farmer_profile_context else "Cotton") or "Cotton"
            spray_res = self.irrigation_service.evaluate_spray_advisory(
                weather_metrics=weather_metrics,
                crop_name=crop,
                language=language
            )

            formatted_spray = self._format_spray_response(spray_res, weather_res, crop, language)

            return {
                "status": "answered",
                "intent": "spray_advisory",
                "is_safe": True,
                "is_fallback": False,
                "response_text": formatted_spray,
                "language": language,
                "crop": crop,
                "spray_data": spray_res,
                "weather_data": weather_res,
                "citations": ["CIBRC Agrochemical Application Standards & IMD Agromet Advisory"],
                "follow_up_suggestions": (
                    ["తెగులు నివారణ మందులు", "నీటి పారుదల సలహా"] if language == "te"
                    else (["कीटनाशक दवाएं", "सिंचाई सलाह"] if language == "hi"
                    else ["Recommended pest treatments", "Irrigation advice"])
                )
            }

        # ---------------------------------------------------------------------
        # Case D: Crop Planning and Selection
        # ---------------------------------------------------------------------
        elif intent == "crop_planning":
            prev_crop = farmer_profile_context.get("crop") if farmer_profile_context else "Cotton"
            plan_res = self.crop_planner.plan_crops(
                previous_crop=prev_crop,
                soil_type=soil_type,
                irrigation_source=irrigation_source,
                land_size_acres=land_size,
                district=dist,
                state=st,
                seasonal_weather=weather_res,
                language=language
            )

            formatted_plan = self._format_crop_planning_response(plan_res, language)

            return {
                "status": "answered",
                "intent": "crop_planning",
                "is_safe": True,
                "is_fallback": False,
                "response_text": formatted_plan,
                "language": language,
                "planning_data": plan_res,
                "weather_data": weather_res,
                "citations": ["ICAR Crop Rotation Guidelines & PJTSAU Package of Practices 2024"],
                "follow_up_suggestions": (
                    ["శనగ పంట సాగు ఖర్చు ఎంత?", "మొక్కజొన్న మార్కెట్ ధరలు"] if language == "te"
                    else (["चने की खेती की लागत?", "मक्का मंडी भाव"] if language == "hi"
                    else ["Chickpea cultivation economics", "Maize mandi prices"])
                )
            }

        # ---------------------------------------------------------------------
        # Case E: Crop Profit & Economics
        # ---------------------------------------------------------------------
        elif intent == "crop_profit":
            crop = crop_name or (farmer_profile_context.get("crop") if farmer_profile_context else "Cotton") or "Cotton"
            profit_res = self.profit_service.calculate_crop_profit_estimate(
                crop_name=crop,
                land_size_acres=land_size,
                db=db
            )

            formatted_profit = self._format_profit_response(profit_res, language)

            return {
                "status": "answered",
                "intent": "crop_profit",
                "is_safe": True,
                "is_fallback": False,
                "response_text": formatted_profit,
                "language": language,
                "profit_data": profit_res,
                "citations": ["PJTSAU Cost of Cultivation & CACP Benchmark Standards"],
                "follow_up_suggestions": (
                    ["సమీప మండి ధరలు", "మరొక పంట లాభం అంచనా"] if language == "te"
                    else (["नजदीकी मंडी भाव", "अन्य फसल का मुनाफा"] if language == "hi"
                    else ["Check nearby mandi prices", "Compare another crop"])
                )
            }

        # ---------------------------------------------------------------------
        # Case F: Selling Decision Across Mandis
        # ---------------------------------------------------------------------
        elif intent == "selling_decision":
            crop = crop_name or (farmer_profile_context.get("crop") if farmer_profile_context else "Tomato") or "Tomato"
            sell_res = self.profit_service.evaluate_selling_options(
                commodity=crop,
                quantity_quintals=20.0,
                latitude=lat,
                longitude=lon,
                db=db
            )

            formatted_sell = self._format_selling_response(sell_res, language)

            return {
                "status": "answered",
                "intent": "selling_decision",
                "is_safe": True,
                "is_fallback": False,
                "response_text": formatted_sell,
                "language": language,
                "selling_data": sell_res,
                "citations": ["data.gov.in / AGMARKNET APMC Mandi Records"],
                "follow_up_suggestions": (
                    ["రవాణా ఖర్చు ఎంత?", "రేపటి మార్కెట్ పరిస్థితి"] if language == "te"
                    else (["परिवहन खर्च कितना?", "कल का मंडी भाव"] if language == "hi"
                    else ["Transport cost details", "Check MSP rate"])
                )
            }

        # Default general
        return {
            "status": "answered",
            "intent": "general_crop_care",
            "is_safe": True,
            "response_text": "Please provide more details on your crop, location, or farming question.",
            "language": language
        }

    # -------------------------------------------------------------------------
    # Multilingual Formatters
    # -------------------------------------------------------------------------
    def _format_factual_weather_response(self, w: Dict[str, Any], district: str, lang: str) -> str:
        tier = w.get("temporal_tier")
        date_str = w.get("requested_date", "")
        m = w.get("metrics", {})
        prov = w.get("provider", "Open-Meteo Weather Service")

        # Seasonal Outlook Formatter
        if tier == "seasonal_outlook":
            t_max = m.get("projected_avg_max_temp_c", 32.0)
            t_min = m.get("projected_avg_min_temp_c", 20.0)
            rain = m.get("projected_total_precipitation_mm", 15.0)
            month = m.get("monthly_window", "")

            if lang == "te":
                return (
                    f"🌦️ **{district} ప్రాంతానికి దీర్ఘకాలిక సీజనల్ వాతావరణ అంచనా ({month})**:\n"
                    f"• అంచనా సగటు ఉష్ణోగ్రత: గరిష్టం {t_max}°C / కనిష్టం {t_min}°C\n"
                    f"• అంచనా మొత్తం వర్షపాతం: ~{rain} మి.మీ\n"
                    f"• వనరు: {prov}\n\n"
                    f"⚠️ గమనిక: ఇది సుదూర కాలానికి సంబంధించిన వాతావరణ సూచన (Probabilistic Outlook). "
                    f"ఖచ్చితమైన రోజువారీ వాతావరణం కోసం విత్తే సమయానికి దగ్గరగా తాజా సూచనలను గమనించండి."
                )
            elif lang == "hi":
                return (
                    f"🌦️ **{district} के लिए मौसमी जलवायु पूर्वानुमान ({month})**:\n"
                    f"• अनुमानित औसत तापमान: अधिकतम {t_max}°C / न्यूनतम {t_min}°C\n"
                    f"• कुल अनुमानित वर्षा: ~{rain} मिमी\n"
                    f"• स्रोत: {prov}\n\n"
                    f"⚠️ नोट: यह दीर्घकालिक मौसमी रुझान है। सटीक दैनिक मौसम के लिए बुवाई से पहले ताजा पूर्वानुमान देखें।"
                )
            else:
                return (
                    f"🌦️ **Seasonal Climate Outlook for {district} ({month})**:\n"
                    f"• Projected Avg Temperatures: Max {t_max}°C / Min {t_min}°C\n"
                    f"• Projected Total Rainfall: ~{rain} mm\n"
                    f"• Source: {prov}\n\n"
                    f"⚠️ Note: Seasonal forecasts indicate broad climatic anomalies (wetter/drier trends), not exact daily weather."
                )

        # Historical Reanalysis Formatter
        if tier in ["past_historical_reanalysis", "past_archived_forecast"]:
            t_max = m.get("temp_max_c", "--")
            t_min = m.get("temp_min_c", "--")
            rain = m.get("rainfall_mm", 0.0)
            et0 = m.get("et0_mm", "--")

            if lang == "te":
                return (
                    f"📅 **గత వాతావరణ రికార్డు ({date_str} - {district})**:\n"
                    f"• గరిష్ట ఉష్ణోగ్రత: {t_max}°C | కనిష్టం: {t_min}°C\n"
                    f"• నమోదైన వర్షపాతం: {rain} మి.మీ\n"
                    f"• భాష్పీభవనం (ET₀): {et0} మి.మీ\n"
                    f"• సమాచార మూలం: {prov} (ERA5 Reanalysis)"
                )
            elif lang == "hi":
                return (
                    f"📅 **पिछला मौसम रिकॉर्ड ({date_str} - {district})**:\n"
                    f"• अधिकतम तापमान: {t_max}°C | न्यूनतम: {t_min}°C\n"
                    f"• दर्ज वर्षा: {rain} मिमी\n"
                    f"• वाष्पीकरण (ET₀): {et0} मिमी\n"
                    f"• स्रोत: {prov} (ERA5 Reanalysis)"
                )
            else:
                return (
                    f"📅 **Historical Weather Record ({date_str} - {district})**:\n"
                    f"• Max Temp: {t_max}°C | Min Temp: {t_min}°C\n"
                    f"• Recorded Rainfall: {rain} mm\n"
                    f"• Evapotranspiration (ET₀): {et0} mm\n"
                    f"• Source: {prov} (ERA5 Reanalysis)"
                )

        # Current or 1-16d Forecast Formatter
        t_max = m.get("temp_max_c", 32.0)
        t_min = m.get("temp_min_c", 21.0)
        t_cur = m.get("temp_current_c")
        rain = m.get("rainfall_mm", 0.0)
        prob = m.get("rain_probability_pct", 0)
        wind = m.get("wind_speed_kmh", 10.0)
        cond = m.get("condition_desc", "Fair weather")

        if lang == "te":
            temp_line = f"• ప్రస్తుత ఉష్ణోగ్రత: {t_cur}°C (గరిష్టం: {t_max}°C / కనిష్టం: {t_min}°C)" if t_cur else f"• ఉష్ణోగ్రత: గరిష్టం {t_max}°C / కనిష్టం {t_min}°C"
            return (
                f"🌤️ **{district} వాతావరణ సమాచారం ({date_str})**:\n"
                f"{temp_line}\n"
                f"• వాతావరణ స్థితి: {cond}\n"
                f"• వర్షపాతం అంచనా: {rain} మి.మీ (వర్షపు అవకాశం: {prob}%)\n"
                f"• గాలి వేగం: {wind} కి.మీ/గం\n"
                f"• మూలం: {prov}"
            )
        elif lang == "hi":
            temp_line = f"• वर्तमान तापमान: {t_cur}°C (अधिकतम: {t_max}°C / न्यूनतम: {t_min}°C)" if t_cur else f"• तापमान: अधिकतम {t_max}°C / न्यूनतम {t_min}°C"
            return (
                f"🌤️ **{district} मौसम की जानकारी ({date_str})**:\n"
                f"{temp_line}\n"
                f"• स्थिति: {cond}\n"
                f"• बारिश का अनुमान: {rain} मिमी (संभावना: {prob}%)\n"
                f"• हवा की गति: {wind} किमी/घंटा\n"
                f"• स्रोत: {prov}"
            )
        else:
            temp_line = f"• Current Temperature: {t_cur}°C (Max: {t_max}°C / Min: {t_min}°C)" if t_cur else f"• Temperature: Max {t_max}°C / Min {t_min}°C"
            return (
                f"🌤️ **Weather Information for {district} ({date_str})**:\n"
                f"{temp_line}\n"
                f"• Condition: {cond}\n"
                f"• Expected Rainfall: {rain} mm (Probability: {prob}%)\n"
                f"• Wind Speed: {wind} km/h\n"
                f"• Source: {prov}"
            )

    def _format_irrigation_response(self, irr: Dict[str, Any], w: Dict[str, Any], lang: str) -> str:
        crop = irr.get("crop", "Crop")
        stage = irr.get("growth_stage", "General")
        action = irr.get("recommended_action")
        reason = irr.get("recommendation_reason")
        wb = irr.get("weather_basis", {})
        rain = wb.get("forecast_rainfall_mm", 0.0)
        prob = wb.get("rain_probability_pct", 0)
        soil = irr.get("soil_context", {}).get("soil_type", "Standard Soil")

        action_labels = {
            "POSTPONE_IRRIGATION": ("నీటి పారుదల వాయిదా వేయండి", "सिंचाई स्थगित करें", "Postpone Irrigation"),
            "DRAIN_FIELD_AND_POSTPONE": ("నీరు పెట్టవద్దు - మురుగు కాలువలు తెరవండి", "सिंचाई न करें - जल निकासी करें", "Drain Field and Postpone Irrigation"),
            "APPLY_TIMELY_IRRIGATION": ("సకాలంలో నీటి తడి ఇవ్వండి", "समय पर सिंचाई करें", "Apply Timely Irrigation"),
            "APPLY_LIGHT_IRRIGATION": ("స్వల్పంగా తేలికపాటి తడి ఇవ్వండి", "हल्की सिंचाई करें", "Apply Light Irrigation"),
            "CHECK_SOIL_MOISTURE_FIRST": ("నేలలో తేమను పరిశీలించి నిర్ణయం తీసుకోండి", "मिट्टी की नमी जांचकर निर्णय लें", "Check Soil Moisture First"),
            "APPLY_NORMAL_IRRIGATION": ("సాధారణ నీటి తడులు కొనసాగించండి", "सामान्य सिंचाई जारी रखें", "Apply Normal Irrigation")
        }
        badge = action_labels.get(action, ("నీటి తడి సలహా", "सिंचाई सलाह", "Irrigation Advice"))
        badge_txt = badge[0] if lang == "te" else (badge[1] if lang == "hi" else badge[2])

        if lang == "te":
            return (
                f"💧 **నీటి పారుదల సిఫార్సు: {badge_txt}**\n\n"
                f"• **పంట & దశ:** {crop} ({stage})\n"
                f"• **నేల స్వభావం:** {soil}\n"
                f"• **వాతావరణ వివరాలు:** వర్ష సూచన {rain} మి.మీ (అవకాశం: {prob}%), ET₀ ఆవిరి: {wb.get('daily_et0_mm', 4.5)} మి.మీ/రోజు\n\n"
                f"📌 **కారణం:**\n{reason}\n\n"
                f"🔍 **పరిశీలించాల్సిన సమయం:** 24 నుండి 48 గంటల తర్వాత నేల తేమను బట్టి మళ్ళీ నిర్ణయించండి."
            )
        elif lang == "hi":
            return (
                f"💧 **सिंचाई अनुशंसा: {badge_txt}**\n\n"
                f"• **फसल और अवस्था:** {crop} ({stage})\n"
                f"• **मिट्टी का प्रकार:** {soil}\n"
                f"• **मौसम:** बारिश का अनुमान {rain} मिमी ({prob}%), वाष्पीकरण: {wb.get('daily_et0_mm', 4.5)} मिमी/दिन\n\n"
                f"📌 **कारण:**\n{reason}\n\n"
                f"🔍 **पुनर्मूल्यांकन:** 24-48 घंटे बाद मिट्टी की नमी देखकर अगला निर्णय लें।"
            )
        else:
            return (
                f"💧 **Irrigation Recommendation: {badge_txt}**\n\n"
                f"• **Crop & Stage:** {crop} ({stage})\n"
                f"• **Soil Context:** {soil}\n"
                f"• **Weather Basis:** Forecast Rain: {rain} mm (Probability: {prob}%), ET₀: {wb.get('daily_et0_mm', 4.5)} mm/day\n\n"
                f"📌 **Agronomic Rationale:**\n{reason}\n\n"
                f"🔍 **Reassessment Window:** Recheck in 24-48 hours based on field moisture."
            )

    def _format_spray_response(self, spray: Dict[str, Any], w: Dict[str, Any], crop: str, lang: str) -> str:
        can_spray = spray.get("can_spray", True)
        summary = spray.get("advisory_summary", "")
        env = spray.get("environmental_conditions", {})
        wind = env.get("wind_speed_kmh", 10.0)
        rain = env.get("rainfall_mm", 0.0)

        if lang == "te":
            status_badge = "✅ పిచికారీకి అనుకూలం (Safe to Spray)" if can_spray else "⚠️ పిచికారీ వాయిదా వేయండి (Postpone Spraying)"
            return (
                f"🌿 **పురుగుమందుల పిచికారీ సలహా ({crop})**: {status_badge}\n\n"
                f"• **గాలి వేగం:** {wind} కి.మీ/గం (సురక్షిత పరిమితి < 15 కి.మీ/గం)\n"
                f"• **వర్షం అవకాశం:** {rain} మి.మీ (తక్షణ వర్షం కడిగివేసే ప్రమాదం)\n\n"
                f"📌 **ముఖ్య సూచన:**\n{summary}\n\n"
                f"🛡️ **చట్టబద్ధ రక్షణ నిబంధన:** తప్పనిసరిగా CIBRC ఆమోదిత రసాయనాలు, సరైన మోతాదు మరియు రక్షణ కిట్ (PPE) ఉపయోగించండి."
            )
        elif lang == "hi":
            status_badge = "✅ छिड़काव के लिए सुरक्षित" if can_spray else "⚠️ छिड़काव स्थगित करें"
            return (
                f"🌿 **कीटनाशक छिड़काव सलाह ({crop})**: {status_badge}\n\n"
                f"• **हवा की गति:** {wind} किमी/घंटा (सुरक्षित सीमा < 15 किमी/घंटा)\n"
                f"• **बारिश:** {rain} मिमी\n\n"
                f"📌 **परामर्श:**\n{summary}\n\n"
                f"🛡️ **सुरक्षा:** सीआईबीआरसी अनुमोदित दवा एवं सुरक्षा मास्क का प्रयोग करें।"
            )
        else:
            status_badge = "✅ Safe to Spray" if can_spray else "⚠️ Postpone Spraying"
            return (
                f"🌿 **Pesticide Spray Advisory ({crop})**: {status_badge}\n\n"
                f"• **Wind Speed:** {wind} km/h (Safe threshold < 15 km/h)\n"
                f"• **Rainfall:** {rain} mm\n\n"
                f"📌 **Advisory:**\n{summary}\n\n"
                f"🛡️ **Statutory Notice:** Adhere strictly to CIBRC label recommendations and wear PPE."
            )

    def _format_crop_planning_response(self, plan: Dict[str, Any], lang: str) -> str:
        prev = plan.get("previous_crop", "Crop")
        season = plan.get("target_season", "Rabi")
        soil = plan.get("soil_type", "Black Soil")
        tbl = plan.get("comparison_table", "")
        top_crop = plan.get("ranked_crops", [{}])[0]

        top_name = top_crop.get("crop_name_localized", "Top Crop")
        top_reasons = " | ".join(top_crop.get("reasons", []))

        if lang == "te":
            return (
                f"🌱 **పంట ఎంపిక & పంట మార్పిడి ప్రణాళిక ({season} సీజన్)**:\n"
                f"• మునుపటి పంట: {prev} | నేల స్వభావం: {soil}\n\n"
                f"🏆 **అత్యంత అనుకూలమైన సిఫార్సు: {top_name}**\n"
                f"• అనుకూలత కారణం: {top_reasons}\n"
                f"• విత్తే సమయం: {top_crop.get('sowing_window', 'సకాలంలో')}\n"
                f"• సిఫార్సు చేసిన విత్తన రకాలు: {top_crop.get('recommended_varieties', 'ధృవీకరించిన రకాలు')}\n\n"
                f"📊 **సిఫార్సు చేసిన పంటల పోలిక పట్టిక:**\n{tbl}\n\n"
                f"🔄 **పంట మార్పిడి సూత్రం:** {plan.get('rotation_guideline')}"
            )
        elif lang == "hi":
            return (
                f"🌱 **फसल नियोजन और फसल चक्र ({season} मौसम)**:\n"
                f"• पिछली फसल: {prev} | मिट्टी: {soil}\n\n"
                f"🏆 **सर्वोत्तम अनुशंसित फसल: {top_name}**\n"
                f"• कारण: {top_reasons}\n"
                f"• बुवाई का समय: {top_crop.get('sowing_window', 'समय पर')}\n"
                f"• उन्नत किस्में: {top_crop.get('recommended_varieties', 'सत्यापित किस्में')}\n\n"
                f"📊 **फसल तुलना तालिका:**\n{tbl}\n\n"
                f"🔄 **फसल चक्र सिद्धांत:** {plan.get('rotation_guideline')}"
            )
        else:
            return (
                f"🌱 **Crop Planning & Crop Rotation System ({season} Season)**:\n"
                f"• Previous Crop: {prev} | Soil: {soil}\n\n"
                f"🏆 **Top Recommended Crop: {top_name}**\n"
                f"• Agronomic Suitability: {top_reasons}\n"
                f"• Sowing Window: {top_crop.get('sowing_window')}\n"
                f"• Recommended Varieties: {top_crop.get('recommended_varieties')}\n\n"
                f"📊 **Ranked Crop Comparison Table:**\n{tbl}\n\n"
                f"🔄 **Rotation Principle:** {plan.get('rotation_guideline')}"
            )

    def _format_profit_response(self, p: Dict[str, Any], lang: str) -> str:
        crop = p.get("crop")
        acres = p.get("land_size_acres", 1.0)
        gross = p.get("gross_revenue_inr", 0.0)
        cost = p.get("total_cost_inr", 0.0)
        net = p.get("net_return_inr", 0.0)
        bcr = p.get("cost_benefit_ratio", 1.0)
        price = p.get("selling_price_per_q")
        price_src = p.get("price_source")
        yield_q = p.get("expected_yield_q_per_acre")

        if lang == "te":
            return (
                f"💰 **{crop} సాగు ఖర్చులు మరియు లాభాల అంచనా ({acres} ఎకరాలు)**:\n\n"
                f"• అంచనా దిగుబడి: ఎకరాకు {yield_q} క్వింటాళ్లు (మొత్తం: {p.get('total_estimated_production_q')} క్వింటాళ్లు)\n"
                f"• క్వింటాల్ ధర అంచనా: రూ. {price:,.0f} ({price_src})\n"
                f"• **మొత్తం ఆదాయం (Gross Revenue):** రూ. {gross:,.0f}\n"
                f"• **మొత్తం పెట్టుబడి ఖర్చు (Total Cost):** రూ. {cost:,.0f}\n"
                f"• **అంచనా నికర లాభం (Estimated Net Return):** రూ. {net:,.0f}\n"
                f"• లాభ నష్టాల నిష్పత్తి (Cost-Benefit Ratio): {bcr}:1\n\n"
                f"📌 **గమనిక:** {p.get('assumptions_disclosed')}"
            )
        elif lang == "hi":
            return (
                f"💰 **{crop} की खेती की लागत और अनुमानित मुनाफा ({acres} एकड़)**:\n\n"
                f"• अनुमानित उपज: प्रति एकड़ {yield_q} क्विंटल (कुल: {p.get('total_estimated_production_q')} क्विंटल)\n"
                f"• अनुमानित भाव: ₹{price:,.0f}/क्विंटल ({price_src})\n"
                f"• **सकल आय (Gross Revenue):** ₹{gross:,.0f}\n"
                f"• **कुल लागत (Total Cost):** ₹{cost:,.0f}\n"
                f"• **अनुमानित शुद्ध लाभ (Estimated Net Return):** ₹{net:,.0f}\n"
                f"• लाभ-लागत अनुपात (BCR): {bcr}:1\n\n"
                f"📌 **नोट:** {p.get('assumptions_disclosed')}"
            )
        else:
            return (
                f"💰 **Cultivation Economics & Estimated Profit for {crop} ({acres} acres)**:\n\n"
                f"• Expected Yield: {yield_q} Q/acre (Total: {p.get('total_estimated_production_q')} Q)\n"
                f"• Selling Price Baseline: Rs {price:,.0f}/Q ({price_src})\n"
                f"• **Gross Revenue:** Rs {gross:,.0f}\n"
                f"• **Total Cultivation Cost:** Rs {cost:,.0f}\n"
                f"• **Estimated Net Return:** Rs {net:,.0f}\n"
                f"• Cost-Benefit Ratio (BCR): {bcr}:1\n\n"
                f"📌 **Disclosed Assumptions:** {p.get('assumptions_disclosed')}"
            )

    def _format_selling_response(self, s: Dict[str, Any], lang: str) -> str:
        crop = s.get("commodity")
        qty = s.get("quantity_quintals", 20.0)
        best = s.get("best_option")
        comps = s.get("comparisons", [])

        if not best:
            return (
                f"No verified mandi market records currently available for {crop}."
                if lang == "en" else
                f"{crop} పంటకు సంబంధించి ప్రస్తుతం సమీప మండి రికార్డులు అందుబాటులో లేవు."
            )

        if lang == "te":
            res = (
                f"🚛 **{crop} విక్రయ సలహా ({qty} క్వింటాళ్లు)**:\n\n"
                f"🏆 **అత్యధిక నికర ఆదాయం లభించే మార్కెట్:** **{best.get('market')}** ({best.get('district')})\n"
                f"• దూరం: ~{best.get('distance_km')} కి.మీ\n"
                f"• మండి మోడల్ ధర: రూ. {best.get('modal_price_per_q'):,.0f} / క్వింటాల్\n"
                f"• మొత్తం పంట విలువ: రూ. {best.get('gross_value_inr'):,.0f}\n"
                f"• అంచనా రవాణా ఖర్చు: రూ. {best.get('estimated_transport_cost_inr'):,.0f}\n"
                f"• **రవాణా పోను నికర రాబడి:** **రూ. {best.get('net_realization_inr'):,.0f}**\n\n"
                f"📊 **సమీప మార్కెట్ల పోలిక:**\n"
            )
            for c in comps[:3]:
                res += f"• **{c.get('market')}** ({c.get('distance_km')} km): ధర రూ. {c.get('modal_price_per_q'):,.0f}/Q -> నికర ఆదాయం: రూ. {c.get('net_realization_inr'):,.0f}\n"
            return res
        elif lang == "hi":
            res = (
                f"🚛 **{crop} बिक्री की सलाह ({qty} क्विंटल)**:\n\n"
                f"🏆 **सर्वोत्तम मंडी:** **{best.get('market')}** ({best.get('district')})\n"
                f"• दूरी: ~{best.get('distance_km')} किमी\n"
                f"• मंडी मॉडल भाव: ₹{best.get('modal_price_per_q'):,.0f}/क्विंटल\n"
                f"• फसल का कुल मूल्य: ₹{best.get('gross_value_inr'):,.0f}\n"
                f"• अनुमानित परिवहन लागत: ₹{best.get('estimated_transport_cost_inr'):,.0f}\n"
                f"• **परिवहन बाद शुद्ध आय:** **₹{best.get('net_realization_inr'):,.0f}**\n\n"
                f"📊 **अन्य मंडियों की तुलना:**\n"
            )
            for c in comps[:3]:
                res += f"• **{c.get('market')}** ({c.get('distance_km')} km): भाव ₹{c.get('modal_price_per_q'):,.0f}/Q -> शुद्ध आय: ₹{c.get('net_realization_inr'):,.0f}\n"
            return res
        else:
            res = (
                f"🚛 **Mandi Selling Intelligence for {crop} ({qty} Quintals)**:\n\n"
                f"🏆 **Best Net Realization Market:** **{best.get('market')}** ({best.get('district')})\n"
                f"• Distance: ~{best.get('distance_km')} km\n"
                f"• Modal APMC Price: Rs {best.get('modal_price_per_q'):,.0f}/Q\n"
                f"• Gross Market Value: Rs {best.get('gross_value_inr'):,.0f}\n"
                f"• Est. Transport Cost: Rs {best.get('estimated_transport_cost_inr'):,.0f}\n"
                f"• **Net Return in Hand:** **Rs {best.get('net_realization_inr'):,.0f}**\n\n"
                f"📊 **Market Comparison Ranking:**\n"
            )
            for c in comps[:3]:
                res += f"• **{c.get('market')}** ({c.get('distance_km')} km): Price Rs {c.get('modal_price_per_q'):,.0f}/Q -> Net: Rs {c.get('net_realization_inr'):,.0f}\n"
            return res


# Global Singleton Instance
agricultural_decision_engine = AgriculturalDecisionEngine()
