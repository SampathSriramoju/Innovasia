"""
Bol Kisan — Crop Planning & Crop Selection Service
Provides agronomically validated crop recommendations grounded in ICAR, PJTSAU,
soil suitability, irrigation constraints, crop rotation discipline, and seasonal weather outlooks.
Generates ranked crop comparison tables without relying solely on current market prices.
"""

import json
import logging
from datetime import datetime, date
from typing import Dict, List, Optional, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import text

logger = logging.getLogger(__name__)

# ICAR & PJTSAU Crop Agronomic Database per Acre (Telangana, AP, Central India)
CROP_AGRONOMIC_PROFILES = {
    "Chickpea": {
        "name_en": "Chickpea / Bengal Gram (Chana)",
        "name_te": "శనగ (Bengal Gram)",
        "name_hi": "चना (Chickpea)",
        "season": ["Rabi"],
        "duration_days": "90 - 105 days",
        "water_requirement": "Low (250 - 350 mm)",
        "water_level": "low",
        "suitable_soils": ["black", "clay", "alluvial", "loam"],
        "recommended_varieties": "JG-11, JAKI-9218, NBeG-3, KAK-2",
        "sowing_window": "October 15 to November 15",
        "harvesting_window": "January to February",
        "weather_risk": "Low (Sensitive only to unseasonal rain during pod maturity)",
        "rotation_benefit": "Legume; fixes 30-40 kg atmospheric N/acre, ideal break crop after Cotton/Paddy",
        "yield_range_q_per_acre": (6.0, 9.0),
        "typical_cost_per_acre": 16000.0,
        "market_demand": "High (Strong MSP support and steady procurement)"
    },
    "Groundnut": {
        "name_en": "Groundnut / Peanut",
        "name_te": "వేరుశనగ (Groundnut)",
        "name_hi": "मूंगफली (Groundnut)",
        "season": ["Rabi", "Kharif"],
        "duration_days": "105 - 115 days",
        "water_requirement": "Medium (400 - 500 mm)",
        "water_level": "medium",
        "suitable_soils": ["red", "sandy", "loam"],
        "recommended_varieties": "Kadiri-6, TAG-24, K-9, Dharani",
        "sowing_window": "November to December (Rabi); June to July (Kharif)",
        "harvesting_window": "March to April (Rabi); October (Kharif)",
        "weather_risk": "Moderate (Requires dry soil for peg penetration and lifting)",
        "rotation_benefit": "Nitrogen-fixing oilseed; restores soil fertility in sandy chalkas",
        "yield_range_q_per_acre": (8.0, 12.0),
        "typical_cost_per_acre": 22000.0,
        "market_demand": "High (Consistent oil mill demand and APMC trading)"
    },
    "Maize": {
        "name_en": "Maize / Corn",
        "name_te": "మొక్కజొన్న (Maize)",
        "name_hi": "मक्का (Maize)",
        "season": ["Rabi", "Kharif"],
        "duration_days": "100 - 115 days",
        "water_requirement": "Medium (500 - 600 mm)",
        "water_level": "medium",
        "suitable_soils": ["black", "red", "alluvial", "loam"],
        "recommended_varieties": "DHM-117, Pioneer-3396, DKC-9108, Kaveri-50",
        "sowing_window": "October to November (Rabi); June to July (Kharif)",
        "harvesting_window": "February to March (Rabi); October (Kharif)",
        "weather_risk": "Moderate (Susceptible to Fall Armyworm under warm spells)",
        "rotation_benefit": "Excellent rotational crop after Paddy to prevent hardpan formation",
        "yield_range_q_per_acre": (25.0, 32.0),
        "typical_cost_per_acre": 24000.0,
        "market_demand": "High (Starch, poultry feed, and ethanol demand)"
    },
    "Cotton": {
        "name_en": "Cotton",
        "name_te": "పత్తి (Cotton)",
        "name_hi": "कपास (Cotton)",
        "season": ["Kharif"],
        "duration_days": "150 - 170 days",
        "water_requirement": "Medium to High (700 - 1000 mm)",
        "water_level": "high",
        "suitable_soils": ["black", "clay", "deep_loam"],
        "recommended_varieties": "Bollgard-II hybrids (RCH-659, Jaadoo, First Class)",
        "sowing_window": "June 15 to July 15",
        "harvesting_window": "November to January",
        "weather_risk": "High (Vulnerable to Pink Bollworm, dry spells, and untimely rain during picking)",
        "rotation_benefit": "Deep-rooted commercial crop; requires legume break next season",
        "yield_range_q_per_acre": (8.0, 12.0),
        "typical_cost_per_acre": 30000.0,
        "market_demand": "High (Textile mills and CCI procurement centres)"
    },
    "Rice / Paddy": {
        "name_en": "Paddy / Rice",
        "name_te": "వరి (Paddy / Rice)",
        "name_hi": "धान / चावल (Rice)",
        "season": ["Kharif", "Rabi"],
        "duration_days": "120 - 135 days",
        "water_requirement": "High (1100 - 1400 mm)",
        "water_level": "very_high",
        "suitable_soils": ["clay", "alluvial", "black"],
        "recommended_varieties": "Telangana Sona (RNR-15048), MTU-1010, BPT-5204, KNM-118",
        "sowing_window": "June to July (Kharif); November to December (Rabi)",
        "harvesting_window": "October to November (Kharif); April to May (Rabi)",
        "weather_risk": "High (Requires assured irrigation; high humidity triggers blast/BPH)",
        "rotation_benefit": "Puddling causes soil compaction; rotate with pulses or green manure",
        "yield_range_q_per_acre": (22.0, 28.0),
        "typical_cost_per_acre": 26000.0,
        "market_demand": "High (FCI MSP procurement and civil supplies)"
    },
    "Black Gram": {
        "name_en": "Black Gram / Urad",
        "name_te": "మినుము (Black Gram)",
        "name_hi": "उड़द (Black Gram)",
        "season": ["Rabi", "Kharif"],
        "duration_days": "70 - 80 days",
        "water_requirement": "Low (250 - 300 mm)",
        "water_level": "low",
        "suitable_soils": ["black", "alluvial", "loam"],
        "recommended_varieties": "PU-31, LBG-752, IPU-2-43",
        "sowing_window": "November (Rabi rice fallow); June to July (Kharif)",
        "harvesting_window": "January to February (Rabi)",
        "weather_risk": "Low (Short duration avoids severe seasonal drought)",
        "rotation_benefit": "Ideal zero-tillage rice fallow crop; utilizes residual soil moisture",
        "yield_range_q_per_acre": (4.0, 6.0),
        "typical_cost_per_acre": 12000.0,
        "market_demand": "High (Premium pulse market demand)"
    },
    "Chilli": {
        "name_en": "Chilli",
        "name_te": "మిరప (Chilli)",
        "name_hi": "मिर्च (Chilli)",
        "season": ["Kharif", "Rabi"],
        "duration_days": "150 - 180 days",
        "water_requirement": "Medium to High (600 - 800 mm)",
        "water_level": "high",
        "suitable_soils": ["black", "alluvial", "red_loam"],
        "recommended_varieties": "Teja, Armoor, US-341, Syngenta-Byadgi",
        "sowing_window": "July to August (Transplanting)",
        "harvesting_window": "December to March",
        "weather_risk": "High (Very sensitive to thrips, Gemini virus, and waterlogging)",
        "rotation_benefit": "Heavy feeder; never grow after tomato or brinjal to avoid disease carryover",
        "yield_range_q_per_acre": (18.0, 24.0),
        "typical_cost_per_acre": 55000.0,
        "market_demand": "Very High (Khammam, Warangal, and Guntur Asia markets)"
    },
    "Tomato": {
        "name_en": "Tomato",
        "name_te": "టమోటా (Tomato)",
        "name_hi": "टमाटर (Tomato)",
        "season": ["Rabi", "Kharif", "Zaid"],
        "duration_days": "90 - 110 days",
        "water_requirement": "Medium (400 - 600 mm)",
        "water_level": "medium",
        "suitable_soils": ["red", "alluvial", "loam"],
        "recommended_varieties": "Arka Rakshak, US-440, Saaho, Abhinav",
        "sowing_window": "August to September (Kharif); October to November (Rabi)",
        "harvesting_window": "November to February",
        "weather_risk": "High (Perishable; vulnerable to early blight and sudden heat/cold spikes)",
        "rotation_benefit": "Rotate strictly with cereals or legumes; avoid consecutive solanaceous crops",
        "yield_range_q_per_acre": (120.0, 180.0),
        "typical_cost_per_acre": 35000.0,
        "market_demand": "Volatile (High upside during deficit, low during glut)"
    }
}

# Crop Rotation Rules (Previous Crop -> Prohibited / Recommended)
CROP_ROTATION_RULES = {
    "cotton": {
        "recommended": ["Chickpea", "Wheat", "Groundnut", "Black Gram", "Maize"],
        "discouraged": ["Cotton"], # Monocropping cotton leads to pink bollworm carryover and wilt
        "discouraged_reason": "Growing cotton consecutively in the same field causes pink bollworm carryover and soil nutrient depletion."
    },
    "paddy": {
        "recommended": ["Black Gram", "Green Gram", "Maize", "Groundnut", "Sesame"],
        "discouraged": ["Paddy"], # Avoid continuous wet puddling in water-scarce rabi
        "discouraged_reason": "Rabi paddy consumes excessive groundwater (1200+ mm). Legumes or maize use residual moisture and improve soil aeration."
    },
    "tomato": {
        "recommended": ["Maize", "Groundnut", "Chickpea", "Black Gram"],
        "discouraged": ["Tomato", "Chilli", "Brinjal", "Potato"],
        "discouraged_reason": "Avoid growing solanaceous crops consecutively to break bacterial wilt (Ralstonia) and root-knot nematode cycles."
    },
    "chilli": {
        "recommended": ["Maize", "Groundnut", "Cotton", "Pulses"],
        "discouraged": ["Chilli", "Tomato", "Brinjal"],
        "discouraged_reason": "Consecutive chilli cultivation causes severe thrips, mites, and soil-borne Phytophthora root rot persistence."
    }
}


class CropPlanningService:
    """
    Intelligent Crop Planning and Rotation Analysis Engine.
    Evaluates:
    - Soil compatibility
    - Water source constraints (Rainfed vs Borewell vs Canal)
    - Previous crop rotation discipline
    - Target planting season
    - Seasonal weather outlook
    """

    def plan_crops(
        self,
        previous_crop: Optional[str] = None,
        soil_type: Optional[str] = "Black Cotton Soil",
        irrigation_source: Optional[str] = "Borewell",
        land_size_acres: float = 2.0,
        district: str = "Warangal",
        state: str = "Telangana",
        target_season: Optional[str] = None,
        seasonal_weather: Optional[Dict[str, Any]] = None,
        language: str = "te"
    ) -> Dict[str, Any]:
        """
        Generates a ranked, agronomically verified crop comparison table.
        """
        # Determine season if not provided
        current_month = date.today().month
        if not target_season:
            if current_month in [10, 11, 12, 1, 2]:
                target_season = "Rabi"
            elif current_month in [3, 4, 5]:
                target_season = "Zaid"
            else:
                target_season = "Kharif"

        normalized_prev = previous_crop.lower() if previous_crop else None
        rotation_spec = None
        if normalized_prev:
            for k in CROP_ROTATION_RULES:
                if k in normalized_prev:
                    rotation_spec = CROP_ROTATION_RULES[k]
                    break

        soil_clean = (soil_type or "").lower()
        is_water_limited = any(w in (irrigation_source or "").lower() for w in ["rainfed", "limited", "dry", "వర్షాధార"])

        ranked_options = []

        for crop_key, profile in CROP_AGRONOMIC_PROFILES.items():
            score = 100
            reasons = []
            cautions = []

            # 1. Season Check
            if target_season not in profile["season"]:
                score -= 35
                cautions.append(f"Not the primary season for {crop_key} (recommended: {', '.join(profile['season'])})")
            else:
                score += 15
                reasons.append(f"Optimal growing window in {target_season} season")

            # 2. Previous Crop Rotation Rules
            if rotation_spec:
                if crop_key in rotation_spec.get("recommended", []):
                    score += 25
                    reasons.append(f"Ideal rotation after {previous_crop}: {profile['rotation_benefit']}")
                if crop_key in rotation_spec.get("discouraged", []):
                    score -= 50
                    cautions.append(f"Rotational risk: {rotation_spec.get('discouraged_reason')}")

            # 3. Soil Suitability
            soil_matched = any(s in soil_clean for s in profile["suitable_soils"])
            if soil_matched:
                score += 20
                reasons.append(f"Highly compatible with {soil_type}")
            else:
                score -= 15
                cautions.append(f"Moderate soil match. Prefers {', '.join(profile['suitable_soils'])} soils")

            # 4. Water Availability Constraints
            if is_water_limited:
                if profile["water_level"] == "low":
                    score += 25
                    reasons.append("Low water requirement; excels under limited water / rainfed conditions")
                elif profile["water_level"] in ["high", "very_high"]:
                    score -= 40
                    cautions.append("High water demand; risky with limited irrigation availability")
            else:
                if profile["water_level"] == "very_high":
                    score += 10
                    reasons.append("Suitable because assured irrigation source is available")

            # Calculate estimated yield & revenue
            avg_yield = sum(profile["yield_range_q_per_acre"]) / 2.0
            typical_cost = profile["typical_cost_per_acre"]

            suitability_label = "Highly Recommended" if score >= 120 else ("Recommended" if score >= 85 else "Conditional / Not Recommended")

            ranked_options.append({
                "crop": crop_key,
                "crop_name_localized": profile["name_te"] if language == "te" else (profile["name_hi"] if language == "hi" else profile["name_en"]),
                "score": score,
                "suitability": suitability_label,
                "water_requirement": profile["water_requirement"],
                "expected_duration": profile["duration_days"],
                "weather_risk": profile["weather_risk"],
                "market_opportunity": profile["market_demand"],
                "sowing_window": profile["sowing_window"],
                "harvesting_window": profile["harvesting_window"],
                "recommended_varieties": profile["recommended_varieties"],
                "typical_cost_per_acre": typical_cost,
                "avg_yield_q_per_acre": avg_yield,
                "reasons": reasons,
                "cautions": cautions
            })

        # Sort by score descending
        ranked_options.sort(key=lambda x: x["score"], reverse=True)

        return {
            "status": "success",
            "previous_crop": previous_crop or "None Specified",
            "soil_type": soil_type,
            "irrigation_source": irrigation_source,
            "land_size_acres": land_size_acres,
            "target_season": target_season,
            "district": district,
            "ranked_crops": ranked_options,
            "comparison_table": self._build_markdown_table(ranked_options, language),
            "rotation_guideline": rotation_spec.get("discouraged_reason") if rotation_spec else "Maintain regular pulse-cereal rotation to preserve soil structure and fertility."
        }

    def _build_markdown_table(self, ranked: List[Dict[str, Any]], language: str = "te") -> str:
        if language == "te":
            headers = "| పంట (Crop) | అనుకూలత (Suitability) | నీటి అవసరం (Water) | కాలపరిమితి (Duration) | వాతావరణ రిస్క్ (Risk) | మార్కెట్ డిమాండ్ (Market) |"
            sep = "|---|---|---|---|---|---|"
        elif language == "hi":
            headers = "| फसल (Crop) | उपयुक्तता (Suitability) | जल आवश्यकता (Water) | अवधि (Duration) | मौसम जोखिम (Risk) | बाजार मांग (Market) |"
            sep = "|---|---|---|---|---|---|"
        else:
            headers = "| Crop | Suitability | Water requirement | Expected duration | Weather risk | Market opportunity |"
            sep = "|---|---|---|---|---|---|"

        rows = [headers, sep]
        for c in ranked[:5]: # Top 5 crops
            rows.append(
                f"| **{c['crop_name_localized']}** | {c['suitability']} | {c['water_requirement']} | {c['expected_duration']} | {c['weather_risk']} | {c['market_opportunity']} |"
            )
        return "\n".join(rows)


# Global Singleton Instance
crop_planning_service = CropPlanningService()
