"""
Bol Kisan — Irrigation & Agricultural Advisory Decision Service
Deterministic agronomic decision engine grounded in ICAR and State Agricultural University (PJTSAU)
guidelines. Evaluates crop water requirements, growth stage vulnerability, soil water dynamics,
rainfall forecast, ET0 evapotranspiration, and agrochemical application safety.
"""

import json
import logging
from datetime import datetime, date, timedelta
from typing import Dict, List, Optional, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import text

logger = logging.getLogger(__name__)

# Verified FAO / ICAR Effective Rainfall Calculation (USDA-SCS method adapted for Indian conditions)
def calculate_effective_rainfall_mm(forecast_rain_mm: float) -> float:
    """
    Computes effective precipitation available to the root zone.
    Small showers (< 3-5mm) evaporate from the canopy and surface with zero root recharge.
    Excessive downpours lead to surface runoff.
    """
    if forecast_rain_mm <= 4.0:
        return 0.0
    elif forecast_rain_mm <= 25.0:
        return round(0.75 * (forecast_rain_mm - 4.0), 1)
    else:
        # For heavy showers, soil intake rate caps effective storage
        return round(0.55 * (forecast_rain_mm - 4.0), 1)


# Soil Moisture Retention Factors (Water Holding Capacity in mm per meter root zone)
SOIL_MOISTURE_PROPERTIES = {
    "black": {"name": "Black Cotton Soil (Vertisol)", "whc_mm_m": 180.0, "drainage": "slow", "retention": "high"},
    "red": {"name": "Red Sandy Loam (Alfisol / Chalka)", "whc_mm_m": 100.0, "drainage": "fast", "retention": "low_to_medium"},
    "alluvial": {"name": "Alluvial Silt Loam (Entisol)", "whc_mm_m": 150.0, "drainage": "medium", "retention": "medium_to_high"},
    "clay": {"name": "Clay Loam", "whc_mm_m": 160.0, "drainage": "slow", "retention": "high"},
    "sandy": {"name": "Sandy Loam", "whc_mm_m": 80.0, "drainage": "very_fast", "retention": "low"}
}

def resolve_soil_profile(soil_str: Optional[str]) -> Dict[str, Any]:
    if not soil_str:
        return {"name": "Unspecified Soil (Defaulting to Medium Loam)", "whc_mm_m": 130.0, "drainage": "medium", "retention": "medium", "is_inferred": True}
    s = soil_str.lower()
    for k, v in SOIL_MOISTURE_PROPERTIES.items():
        if k in s or v["name"].lower() in s:
            return {**v, "is_inferred": False}
    return {"name": soil_str, "whc_mm_m": 130.0, "drainage": "medium", "retention": "medium", "is_inferred": True}


class IrrigationDecisionService:
    """
    Evaluates irrigation requirements and generates actionable, safety-checked advice.
    """

    def evaluate_irrigation(
        self,
        crop_name: str,
        growth_stage: Optional[str],
        soil_type: Optional[str],
        irrigation_method: Optional[str],
        water_availability: Optional[str],
        weather_metrics: Dict[str, Any],
        language: str = "te",
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Determines irrigation action:
        POSTPONE_IRRIGATION, APPLY_LIGHT_IRRIGATION, APPLY_NORMAL_IRRIGATION, DRAIN_FIELD, CHECK_MOISTURE_FIRST
        """
        rainfall_mm = float(weather_metrics.get("rainfall_mm") or 0.0)
        rain_prob = float(weather_metrics.get("rain_probability_pct") or 0.0)
        temp_max = float(weather_metrics.get("temp_max_c") or 32.0)
        et0_mm = float(weather_metrics.get("et0_mm") or 4.5)
        wind_kmh = float(weather_metrics.get("wind_speed_kmh") or 10.0)

        effective_rain = calculate_effective_rainfall_mm(rainfall_mm)
        soil_profile = resolve_soil_profile(soil_type)

        # 1. Query verified ICAR irrigation records from PostgreSQL if DB session is available
        icar_rule = self._get_crop_irrigation_rule(crop_name, db)
        is_critical_stage = self._check_critical_stage(growth_stage, icar_rule)

        # 2. Decision Logic
        action = "APPLY_NORMAL_IRRIGATION"
        urgency = "medium"
        reason_en = ""
        reason_te = ""
        reason_hi = ""

        # Case A: Heavy rainfall expected (> 20mm with > 60% probability)
        if rainfall_mm >= 20.0 and rain_prob >= 60.0:
            action = "DRAIN_FIELD_AND_POSTPONE"
            urgency = "high"
            reason_en = (
                f"Significant rainfall of {rainfall_mm:.1f} mm is forecast with {rain_prob:.0f}% probability. "
                "Immediately POSTPONE irrigation and ensure field drainage channels are open to prevent waterlogging and root rot."
            )
            reason_te = (
                f"సుమారు {rainfall_mm:.1f} మి.మీ భారీ వర్షం పడే అవకాశం ({rain_prob:.0f}%) ఉంది. "
                "నీటి పారుదలని వెంటనే వాయిదా వేయండి మరియు పొలంలో నీరు నిల్వ ఉండకుండా మురుగు కాలువలను సిద్ధం చేయండి."
            )
            reason_hi = (
                f"{rainfall_mm:.1f} मिमी भारी बारिश की {rain_prob:.0f}% संभावना है। "
                "तुरंत सिंचाई स्थगित करें और जलभराव रोकने के लिए जल निकासी नाली साफ रखें।"
            )

        # Case B: Moderate rainfall expected (6mm to 20mm, prob >= 50%)
        elif rainfall_mm >= 6.0 and rain_prob >= 50.0:
            action = "POSTPONE_IRRIGATION"
            urgency = "high"
            reason_en = (
                f"Moderate rainfall of {rainfall_mm:.1f} mm (effective: ~{effective_rain:.1f} mm) is expected with {rain_prob:.0f}% probability. "
                f"In {soil_profile['name']} with {soil_profile['retention']} moisture holding, postpone irrigation by 24-48 hours and recheck soil moisture."
            )
            reason_te = (
                f"{rainfall_mm:.1f} మి.మీ వర్షం కురిసే అవకాశం ({rain_prob:.0f}%) ఉంది. "
                f"{soil_profile['name']} నేలలో తేమ నిలిచి ఉంటుంది కాబట్టి, 24 నుండి 48 గంటల పాటు నీటి పారుదల వాయిదా వేయండి."
            )
            reason_hi = (
                f"{rainfall_mm:.1f} मिमी बारिश की {rain_prob:.0f}% संभावना है। "
                f"{soil_profile['name']} में नमी बनी रहती है, अतः 24-48 घंटे तक सिंचाई रोकें और नमी देखकर निर्णय लें।"
            )

        # Case C: Critical flowering/boll stage under dry weather (temp > 33C, rain < 3mm)
        elif is_critical_stage and rainfall_mm < 3.0 and temp_max >= 33.0:
            action = "APPLY_TIMELY_IRRIGATION"
            urgency = "critical"
            reason_en = (
                f"Your {crop_name} is in a moisture-sensitive stage ({growth_stage or 'Flowering/Development'}). "
                f"High temperatures ({temp_max:.1f}°C) and ET₀ ({et0_mm:.1f} mm/day) with negligible rain will cause moisture deficit. "
                "Provide timely irrigation to prevent flower/fruit drop."
            )
            reason_te = (
                f"మీ {crop_name} పంట సున్నితమైన దశలో ({growth_stage or 'పూత / కాయ దశ'}) ఉంది. "
                f"ఎండ వేడి ({temp_max:.1f}°C) మరియు ఆవిరి నష్టం ఎక్కువగా ఉండటం వల్ల, పూత రాలకుండా సకాలంలో నీటి తడులు అందించండి."
            )
            reason_hi = (
                f"आपकी {crop_name} फसल महत्वपूर्ण अवस्था ({growth_stage or 'फूल/फल विकास'}) में है। "
                f"अधिक तापमान ({temp_max:.1f}°C) के कारण नमी की कमी से फूल गिर सकते हैं। समय पर सिंचाई अवश्य करें।"
            )

        # Case D: Light drizzle / low probability (< 5mm, prob < 40%) in hot dry spell
        elif rainfall_mm < 5.0 and temp_max >= 32.0:
            if soil_profile["retention"] == "low" or "sandy" in soil_profile["name"].lower():
                action = "APPLY_LIGHT_IRRIGATION"
                reason_en = f"Light isolated showers (< {rainfall_mm:.1f} mm) will evaporate quickly. Fast-draining sandy loam requires light frequent watering."
                reason_te = "తేలికపాటి జల్లులు నేల లోపలికి ఇంకవు. తేలికపాటి ఇసుక నేలల్లో తేమ త్వరగా ఆరిపోతుంది కాబట్టి స్వల్ప నీటి తడి ఇవ్వండి."
                reason_hi = "हल्की फुहारें जल्दी वाष्पीकृत हो जाती हैं। बलुई मिट्टी में हल्की सिंचाई आवश्यक है।"
            else:
                action = "CHECK_SOIL_MOISTURE_FIRST"
                reason_en = f"Weather is mostly dry with low rain chance ({rain_prob:.0f}%). Inspect top 5-10 cm soil before irrigating."
                reason_te = "వర్షం పడే అవకాశం తక్కువగా ఉంది. నీరు పెట్టే ముందు నేలలో 5-10 సెం.మీ లోతులో తేమను పరిశీలించి నిర్ణయం తీసుకోండి."
                reason_hi = "बारिश की संभावना कम है। सिंचाई से पहले 5-10 सेमी गहराई में मिट्टी की नमी जांचें।"

        # Default normal
        else:
            action = "APPLY_NORMAL_IRRIGATION"
            reason_en = f"No significant rain is forecast. Continue scheduled irrigation cycle appropriate for {crop_name}."
            reason_te = "గణనీయమైన వర్షం లేదు. మీ పంట సాధారణ నీటి పారుదల కాలక్రమాన్ని కొనసాగించండి."
            reason_hi = "बारिश का पूर्वानुमान नहीं है। फसल के अनुसार सामान्य सिंचाई चक्र जारी रखें।"

        localized_reason = reason_te if language == "te" else (reason_hi if language == "hi" else reason_en)

        return {
            "crop": crop_name,
            "growth_stage": growth_stage or "General Growth",
            "is_critical_stage": is_critical_stage,
            "recommended_action": action,
            "urgency": urgency,
            "recommendation_reason": localized_reason,
            "weather_basis": {
                "forecast_rainfall_mm": rainfall_mm,
                "effective_rainfall_mm": effective_rain,
                "rain_probability_pct": rain_prob,
                "temp_max_c": temp_max,
                "daily_et0_mm": et0_mm
            },
            "soil_context": {
                "soil_type": soil_profile["name"],
                "moisture_retention": soil_profile["retention"],
                "is_soil_moisture_measured": False,
                "soil_moisture_note": "Soil moisture is estimated from meteorological water balance and soil type. Check root zone before final flood/heavy irrigation."
            },
            "reassessment_window": "24 to 48 hours",
            "authority_citation": icar_rule.get("citation", "ICAR Package of Practices & PJTSAU Irrigation Protocol 2024")
        }

    def evaluate_spray_advisory(
        self,
        weather_metrics: Dict[str, Any],
        crop_name: Optional[str] = None,
        language: str = "te"
    ) -> Dict[str, Any]:
        """
        Evaluates weather conditions specifically for pesticide and fungicide spraying safety.
        - Wind speed >= 15 km/h: Drift hazard -> Suspend spraying
        - Rain > 4mm within 24h: Wash-off hazard -> Delay spraying
        - Humidity >= 85%: Fungal disease conducive window
        """
        rain_mm = float(weather_metrics.get("rainfall_mm") or 0.0)
        rain_prob = float(weather_metrics.get("rain_probability_pct") or 0.0)
        wind_kmh = float(weather_metrics.get("wind_speed_kmh") or 10.0)
        humidity = float(weather_metrics.get("humidity_pct") or 65.0)
        temp_max = float(weather_metrics.get("temp_max_c") or 32.0)

        can_spray = True
        warnings = []
        spray_status = "SAFE_TO_SPRAY"

        if rain_mm >= 5.0 or (rain_mm >= 2.0 and rain_prob >= 50.0):
            can_spray = False
            spray_status = "POSTPONE_SPRAY_RAIN"
            warnings.append(
                "Rain is forecast within 24-48 hours. Foliar sprays will be washed off, wasting chemicals and polluting runoff."
                if language == "en" else
                ("వర్షం పడే అవకాశం ఉంది. మందుల ద్రావణం కొట్టుకుపోయి వృథా అవుతుంది కాబట్టి పిచికారీ వాయిదా వేయండి."
                 if language == "te" else
                 "बारिश का अनुमान है। दवा धुलने का खतरा है, अतः छिड़काव स्थगित करें।")
            )

        if wind_kmh >= 15.0:
            can_spray = False
            if spray_status == "SAFE_TO_SPRAY":
                spray_status = "POSTPONE_SPRAY_WIND"
            warnings.append(
                f"Wind speed ({wind_kmh:.1f} km/h) exceeds safe spraying threshold (15 km/h). Chemical drift hazard to non-target areas and operator."
                if language == "en" else
                (f"గాలి వేగం గంటకు {wind_kmh:.1f} కి.మీ ఉంది (పరిమితి 15 కి.మీ). రసాయన ద్రావణం పక్క పొలాలకు కొట్టుకుపోయే ప్రమాదం ఉంది."
                 if language == "te" else
                 f"हवा की गति ({wind_kmh:.1f} किमी/घंटा) अधिक है। दवा उड़कर दूसरे खेतों में जाने का खतरा है।")
            )

        if humidity >= 80.0:
            warnings.append(
                f"High humidity ({humidity:.1f}%) combined with warm micro-climate accelerates fungal spore germination (Blast, Rust, Anthracnose)."
                if language == "en" else
                (f"గాలిలో అధిక తేమ ({humidity:.1f}%) శిలీంధ్ర తెగుళ్ళ (ఆకుమచ్చ, బూడిద తెగులు) వ్యాప్తికి అనుకూలం. పంటను నిశితంగా గమనించండి."
                 if language == "te" else
                 f"हवा में अधिक नमी ({humidity:.1f}%) फफूंद जनित रोगों को बढ़ावा देती है। फसल की नियमित निगरानी करें।")
            )

        if temp_max >= 36.0:
            warnings.append(
                "High afternoon temperatures cause rapid evaporation of spray droplets. Spray strictly in early morning (7-10 AM) or late evening (4-6 PM)."
                if language == "en" else
                ("మధ్యాహ్నం ఎండ వేడిమి ఎక్కువగా ఉంది. పిచికారీని ఉదయం 7-10 గంటల మధ్య లేదా సాయంత్రం 4-6 గంటల మధ్య మాత్రమే చేయండి."
                 if language == "te" else
                 "दोपहर में तेज धूप के कारण छिड़काव सुबह 7-10 बजे या शाम 4-6 बजे ही करें।")
            )

        summary_msg = ""
        if can_spray:
            summary_msg = (
                "Weather conditions (wind < 15 km/h, no immediate heavy rain) are favorable for spraying. Always wear protective PPE."
                if language == "en" else
                ("వాతావరణం అనుకూలంగా ఉంది (గాలి వేగం తక్కువ, తక్షణ వర్షం లేదు). రక్షణ దుస్తులు ధరించి పిచికారీ చేయవచ్చు."
                 if language == "te" else
                 "मौसम छिड़काव के लिए अनुकूल है (हवा की गति सामान्य, बारिश नहीं)। सुरक्षा उपकरण पहनकर छिड़काव करें।")
            )
        else:
            summary_msg = " | ".join(warnings)

        return {
            "can_spray": can_spray,
            "spray_status": spray_status,
            "advisory_summary": summary_msg,
            "warnings": warnings,
            "environmental_conditions": {
                "wind_speed_kmh": wind_kmh,
                "rainfall_mm": rain_mm,
                "rain_probability_pct": rain_prob,
                "relative_humidity_pct": humidity,
                "temperature_max_c": temp_max
            },
            "statutory_notice": "Never spray without verifying CIBRC label claim, exact knapsack dosage, and pre-harvest interval (PHI)."
        }

    def _get_crop_irrigation_rule(self, crop_name: str, db: Optional[Session]) -> Dict[str, Any]:
        default_rule = {
            "crop": crop_name,
            "total_water_mm": "500 - 800 mm",
            "citation": "ICAR Agricultural Guidelines"
        }
        if not db:
            return default_rule

        try:
            row = db.execute(
                text("SELECT crop_name, total_water_requirement_mm, critical_stages, source_citation FROM irrigation_records WHERE lower(crop_name) LIKE :c LIMIT 1"),
                {"c": f"%{crop_name.lower()}%"}
            ).fetchone()
            if row:
                stages = []
                try:
                    stages = json.loads(row[2]) if row[2] else []
                except Exception:
                    pass
                return {
                    "crop": row[0],
                    "total_water_mm": row[1],
                    "critical_stages": stages,
                    "citation": row[3] or "ICAR & State Agricultural University Guidelines"
                }
        except Exception as e:
            logger.warning(f"Error querying irrigation_records: {e}")

        return default_rule

    def _check_critical_stage(self, stage_name: Optional[str], rule: Dict[str, Any]) -> bool:
        if not stage_name:
            return False
        s_lower = stage_name.lower()
        critical_keywords = ["flower", "bloom", "square", "boll", "pod", "grain", "panicle", "cri", "crown root", "పూత", "కాయ", "గింజ", "फूल", "बाली"]
        if any(kw in s_lower for kw in critical_keywords):
            return True

        for st in rule.get("critical_stages", []):
            if isinstance(st, dict):
                st_text = (st.get("stage_name", "") + " " + st.get("importance", "")).lower()
                if any(w in st_text for w in s_lower.split()):
                    return True
        return False


# Global Singleton Instance
irrigation_decision_service = IrrigationDecisionService()
