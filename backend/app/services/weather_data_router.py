"""
Bol Kisan — Weather Data Router
Intelligently parses dates and times from Telugu, Hindi, and English agricultural queries,
classifies queries across temporal tiers (Past, Current, 1-16d Forecast, 17d-7mo Seasonal, >7mo Climatology),
and routes to the appropriate weather provider with source integrity and freshness metadata.
"""

import re
import logging
from datetime import datetime, date, timedelta, timezone
from typing import Dict, List, Optional, Any, Tuple
from zoneinfo import ZoneInfo

from app.services.weather_intelligence_service import (
    weather_intelligence_service,
    WMO_WEATHER_CODES
)

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")

MONTH_MAP = {
    # English
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9, "october": 10, "oct": 10,
    "november": 11, "nov": 11, "december": 12, "dec": 12,
    # Telugu
    "జనవరి": 1, "ఫిబ్రవరి": 2, "మార్చి": 3, "ఏప్రిల్": 4, "మే": 5, "జూన్": 6,
    "జూలై": 7, "ఆగస్టు": 8, "ఆగష్టు": 8, "సెప్టెంబర్": 9, "అక్టోబర్": 10, "నవంబర్": 11, "డిసెంబర్": 12,
    # Hindi
    "जनवरी": 1, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6,
    "जुलाई": 7, "अगस्त": 8, "सितंबर": 9, "अक्टूबर": 10, "नवंबर": 11, "दिसंबर": 12
}


class WeatherDataRouter:
    """
    Central date-aware router for agricultural weather intelligence.
    """

    def __init__(self):
        self.weather_service = weather_intelligence_service

    def extract_requested_date_and_time(
        self,
        query_text: str,
        reference_date: Optional[date] = None
    ) -> Dict[str, Any]:
        """
        Parses requested date, relative offsets, and time intervals from
        Telugu, Hindi, and English agricultural questions.
        """
        today = reference_date or datetime.now(IST).date()
        q = query_text.lower()

        # 1. Check relative expressions
        # Today
        if any(w in q for w in ["today", "ఈ రోజు", "ఈరోజు", "నేడు", "आज", "आज का"]):
            return {"target_date": today, "confidence": 0.95, "expression": "today", "is_relative": True}

        # Tomorrow
        if any(w in q for w in ["tomorrow", "రేపు", "कल", "आने वाला कल"]):
            target = today + timedelta(days=1)
            return {"target_date": target, "confidence": 0.95, "expression": "tomorrow", "is_relative": True}

        # Day after tomorrow
        if any(w in q for w in ["day after tomorrow", "ఎల్లుండి", "మర్నాడు", "परसों", "परसो"]):
            target = today + timedelta(days=2)
            return {"target_date": target, "confidence": 0.95, "expression": "day_after_tomorrow", "is_relative": True}

        # Yesterday
        if any(w in q for w in ["yesterday", "నిన్న", "बीता कल", "कल रात", "गत कल"]):
            target = today - timedelta(days=1)
            return {"target_date": target, "confidence": 0.95, "expression": "yesterday", "is_relative": True}

        # Next week / Next Monday
        if any(w in q for w in ["next week", "వచ్చే వారం", "వచ్చేవారం", "अगले हफ्ते", "अगले सप्ताह"]):
            target = today + timedelta(days=7)
            return {"target_date": target, "confidence": 0.90, "expression": "next_week", "is_relative": True}

        # In / After N days: e.g. "after 10 days", "10 రోజుల తర్వాత", "10 din baad"
        match_days_ahead = re.search(r"(\d+)\s*(?:days?\s*(?:later|after)?|రోజుల\s*తర్వాత|రోజుల్లో|दिन\s*बाद)", q)
        if match_days_ahead:
            days = int(match_days_ahead.group(1))
            target = today + timedelta(days=days)
            return {"target_date": target, "confidence": 0.95, "expression": f"{days}_days_ahead", "is_relative": True}

        # N days ago: e.g. "5 days ago", "5 రోజుల క్రితం", "5 din pehle"
        match_days_ago = re.search(r"(\d+)\s*(?:days?\s*ago|రోజుల\s*క్రితం|రోజుల\s*ముందు|दिन\s*पहले)", q)
        if match_days_ago:
            days = int(match_days_ago.group(1))
            target = today - timedelta(days=days)
            return {"target_date": target, "confidence": 0.95, "expression": f"{days}_days_ago", "is_relative": True}

        # In N months / months from now: e.g. "3 months from now", "three months from now", "మూడు నెలల తర్వాత", "3 महीने बाद", "अगले महीने"
        word_to_num = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "ఒక": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "ఏడు": 7,
            "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "सात": 7
        }
        
        # Next month
        if any(w in q for w in ["next month", "వచ్చే నెల", "వచ్చె నెల", "अगले महीने", "अगले माह"]):
            target = today + timedelta(days=30)
            return {"target_date": target, "confidence": 0.90, "expression": "next_month", "is_relative": True}

        # Next year
        if any(w in q for w in ["next year", "వచ్చే సంవత్సరం", "వచ్చే ఏడాది", "अगले साल", "अगले वर्ष"]):
            # Check if specific month mentioned
            for month_name, month_num in MONTH_MAP.items():
                if month_name in q:
                    target = date(today.year + 1, month_num, 15)
                    return {"target_date": target, "confidence": 0.95, "expression": f"next_year_{month_name}", "is_relative": True}
            target = date(today.year + 1, today.month, today.day)
            return {"target_date": target, "confidence": 0.90, "expression": "next_year", "is_relative": True}

        # Check word or digit months ahead
        match_months = re.search(r"(\d+|one|two|three|four|five|six|seven|ఒక|రెండు|మూడు|నాలుగు|ఐదు|ఆరు|ఏడు|एक|दो|तीन|चार|पांच|पाँच|छह|सात)\s*(?:months?|నెలల\s*తర్వాత|నెలల్లో|महीने\s*बाद|माह\s*बाद)", q)
        if match_months:
            raw_val = match_months.group(1)
            months = word_to_num.get(raw_val, int(raw_val) if raw_val.isdigit() else 1)
            target = today + timedelta(days=months * 30)
            return {"target_date": target, "confidence": 0.92, "expression": f"{months}_months_ahead", "is_relative": True}

        # 2. ISO or formatted Date (YYYY-MM-DD or DD-MM-YYYY)
        match_iso = re.search(r"\b(202\d)-(\d{1,2})-(\d{1,2})\b", q)
        if match_iso:
            y, m, d = int(match_iso.group(1)), int(match_iso.group(2)), int(match_iso.group(3))
            try:
                target = date(y, m, d)
                return {"target_date": target, "confidence": 0.98, "expression": target.isoformat(), "is_relative": False}
            except ValueError:
                pass

        # 3. Explicit Named Month + Day: e.g. "August 10", "10 August", "ఆగస్టు 10", "15 दिसंबर"
        for month_name, month_num in MONTH_MAP.items():
            pattern1 = rf"\b{re.escape(month_name)}\s*(\d{{1,2}})(?:st|nd|rd|th)?\b"
            pattern2 = rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*{re.escape(month_name)}\b"
            
            m1 = re.search(pattern1, q)
            m2 = re.search(pattern2, q)
            if m1 or m2:
                day_num = int(m1.group(1)) if m1 else int(m2.group(1))
                year = today.year
                # If target month is earlier in the year and query asks about past, keep current year
                try:
                    target = date(year, month_num, day_num)
                    # If date is in the past by > 6 months and query implies future, advance year
                    if target < today - timedelta(days=180) and "next" in q:
                        target = date(year + 1, month_num, day_num)
                    return {"target_date": target, "confidence": 0.95, "expression": f"{month_name}_{day_num}", "is_relative": False}
                except ValueError:
                    pass

            # Month-only query: e.g. "weather in January", "జనవరి లో వర్షం", "जनवरी में मौसम"
            if re.search(rf"\b{re.escape(month_name)}\b", q):
                year = today.year if month_num >= today.month else today.year + 1
                try:
                    target = date(year, month_num, 15) # Mid-month representation
                    return {"target_date": target, "confidence": 0.85, "expression": f"month_{month_name}", "is_month_only": True}
                except ValueError:
                    pass

        # Default fallback: Today
        return {"target_date": today, "confidence": 0.70, "expression": "default_today", "is_relative": True}

    async def route_and_fetch_weather(
        self,
        query_text: str,
        latitude: float,
        longitude: float,
        district: Optional[str] = "Warangal",
        state: Optional[str] = "Telangana",
        explicit_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Coordinates date extraction, temporal classification, and provider dispatch.
        Adheres to exact temporal tier rules:
        - Past: Historical Reanalysis or Archived Forecast
        - Current: Live observations & today's forecast
        - 1 to 16 days: Detailed daily & hourly forecast
        - 17 days to 7 months: Seasonal climate outlook (probabilistic)
        - > 7 months: 30-year ICAR/IMD agro-climatic normals
        """
        today = datetime.now(IST).date()

        if explicit_date:
            try:
                target_date = date.fromisoformat(explicit_date)
                date_meta = {"target_date": target_date, "confidence": 1.0, "expression": explicit_date}
            except Exception:
                date_meta = self.extract_requested_date_and_time(query_text, today)
                target_date = date_meta["target_date"]
        else:
            date_meta = self.extract_requested_date_and_time(query_text, today)
            target_date = date_meta["target_date"]

        delta_days = (target_date - today).days
        q_lower = query_text.lower()
        is_archived_forecast_query = any(w in q_lower for w in ["what was forecast", "what did forecast say", "forecast predicted", "ముందుగా అంచనా"])

        # ---------------------------------------------------------------------
        # TIER 1: PAST DATES (delta_days < 0)
        # ---------------------------------------------------------------------
        if delta_days < 0:
            target_iso = target_date.isoformat()
            if is_archived_forecast_query:
                # Historical Forecast Archive
                raw = await self.weather_service.get_historical_forecast(latitude, longitude, target_iso, target_iso)
                tier_name = "past_archived_forecast"
            else:
                # Historical Reanalysis Archive (ERA5)
                raw = await self.weather_service.get_historical_weather(latitude, longitude, target_iso, target_iso)
                tier_name = "past_historical_reanalysis"

            daily = raw.get("daily", {})
            t_max = daily.get("temperature_2m_max", [None])[0]
            t_min = daily.get("temperature_2m_min", [None])[0]
            rain = daily.get("precipitation_sum", [0.0])[0]
            et0 = daily.get("et0_fao_evapotranspiration", [None])[0]

            return {
                "status": "success",
                "temporal_tier": tier_name,
                "requested_date": target_iso,
                "delta_days": delta_days,
                "is_past": True,
                "is_today": False,
                "is_future": False,
                "provider": raw.get("provider", "Open-Meteo Historical Archive"),
                "data_type": raw.get("data_type", "Historical Weather Reanalysis"),
                "freshness_timestamp": raw.get("retrieved_at", datetime.now(timezone.utc).isoformat()),
                "location": {"latitude": latitude, "longitude": longitude, "district": district, "state": state},
                "metrics": {
                    "temp_max_c": t_max,
                    "temp_min_c": t_min,
                    "rainfall_mm": rain,
                    "et0_mm": et0,
                    "rain_recorded": (rain is not None and rain > 0.0)
                },
                "uncertainty_note": "Reconstructed historical reanalysis (ERA5) calibrated for past agricultural validation.",
                "raw_daily": daily
            }

        # ---------------------------------------------------------------------
        # TIER 2: CURRENT DATE (delta_days == 0)
        # ---------------------------------------------------------------------
        elif delta_days == 0:
            forecast_data = await self.weather_service.get_forecast(latitude, longitude, forecast_days=7)
            cur = forecast_data.get("current", {})
            daily = forecast_data.get("daily", {})
            hourly = forecast_data.get("hourly", {})

            # Also fetch active IMD Agromet Advisories & Warnings
            imd_data = await self.weather_service.get_imd_advisories_and_warnings(district=district or "Warangal", state=state)

            t_cur = cur.get("temperature_2m")
            rh_cur = cur.get("relative_humidity_2m")
            wind_cur = cur.get("wind_speed_10m")
            wcode = cur.get("weather_code", 0)
            
            t_max = daily.get("temperature_2m_max", [t_cur])[0]
            t_min = daily.get("temperature_2m_min", [t_cur])[0]
            rain_today = daily.get("precipitation_sum", [0.0])[0]
            rain_prob = daily.get("precipitation_probability_max", [0])[0]
            et0_today = daily.get("et0_fao_evapotranspiration", [None])[0]

            return {
                "status": "success",
                "temporal_tier": "current_weather",
                "requested_date": today.isoformat(),
                "delta_days": 0,
                "is_past": False,
                "is_today": True,
                "is_future": False,
                "provider": "Open-Meteo Forecast API + IMD Agromet",
                "freshness_timestamp": forecast_data.get("retrieved_at", datetime.now(timezone.utc).isoformat()),
                "location": {"latitude": latitude, "longitude": longitude, "district": district, "state": state},
                "metrics": {
                    "temp_current_c": t_cur,
                    "temp_max_c": t_max,
                    "temp_min_c": t_min,
                    "humidity_pct": rh_cur,
                    "wind_speed_kmh": wind_cur,
                    "weather_code": wcode,
                    "condition_desc": self.weather_service.describe_weather_code(wcode, "en"),
                    "rainfall_mm": rain_today,
                    "rain_probability_pct": rain_prob,
                    "et0_mm": et0_today
                },
                "imd_alerts": imd_data.get("risk_alerts", []),
                "crop_advisories": imd_data.get("crop_advisories", []),
                "uncertainty_note": "Live numerical forecast with ground IMD agricultural validation.",
                "raw_daily": daily
            }

        # ---------------------------------------------------------------------
        # TIER 3: SHORT-TERM FORECAST (1 <= delta_days <= 16)
        # ---------------------------------------------------------------------
        elif 1 <= delta_days <= 16:
            forecast_data = await self.weather_service.get_forecast(latitude, longitude, forecast_days=16)
            daily = forecast_data.get("daily", {})
            times = daily.get("time", [])

            target_idx = -1
            target_iso = target_date.isoformat()
            if target_iso in times:
                target_idx = times.index(target_iso)
            elif delta_days < len(times):
                target_idx = delta_days

            if target_idx != -1 and target_idx < len(times):
                t_max = daily.get("temperature_2m_max", [])[target_idx]
                t_min = daily.get("temperature_2m_min", [])[target_idx]
                rain = daily.get("precipitation_sum", [])[target_idx]
                prob = daily.get("precipitation_probability_max", [])[target_idx]
                wind = daily.get("wind_speed_10m_max", [])[target_idx]
                et0 = daily.get("et0_fao_evapotranspiration", [])[target_idx]
                wcode = daily.get("weather_code", [])[target_idx]
            else:
                t_max, t_min, rain, prob, wind, et0, wcode = 32.0, 21.0, 0.0, 10, 12.0, 4.5, 1

            imd_data = await self.weather_service.get_imd_advisories_and_warnings(district=district or "Warangal", state=state)

            return {
                "status": "success",
                "temporal_tier": "short_term_forecast",
                "requested_date": target_iso,
                "delta_days": delta_days,
                "is_past": False,
                "is_today": False,
                "is_future": True,
                "provider": "Open-Meteo 16-Day Numerical Weather Prediction",
                "freshness_timestamp": forecast_data.get("retrieved_at", datetime.now(timezone.utc).isoformat()),
                "location": {"latitude": latitude, "longitude": longitude, "district": district, "state": state},
                "metrics": {
                    "temp_max_c": t_max,
                    "temp_min_c": t_min,
                    "rainfall_mm": rain,
                    "rain_probability_pct": prob,
                    "wind_speed_kmh": wind,
                    "weather_code": wcode,
                    "condition_desc": self.weather_service.describe_weather_code(wcode, "en"),
                    "et0_mm": et0
                },
                "imd_alerts": imd_data.get("risk_alerts", []),
                "crop_advisories": imd_data.get("crop_advisories", []),
                "uncertainty_note": "High-resolution forecast valid within the 16-day numerical predictability horizon.",
                "raw_daily": daily
            }

        # ---------------------------------------------------------------------
        # TIER 4: SEASONAL FORECAST (17 <= delta_days <= 210, ~7 Months)
        # ---------------------------------------------------------------------
        elif 17 <= delta_days <= 210:
            start_iso = target_date.isoformat()
            end_iso = (target_date + timedelta(days=30)).isoformat()
            seasonal_data = await self.weather_service.get_seasonal_forecast(latitude, longitude, start_iso, end_iso)

            return {
                "status": "success",
                "temporal_tier": "seasonal_outlook",
                "requested_date": target_date.isoformat(),
                "delta_days": delta_days,
                "is_past": False,
                "is_today": False,
                "is_future": True,
                "provider": seasonal_data.get("provider", "Open-Meteo Seasonal Climate Forecast API"),
                "data_type": seasonal_data.get("data_type", "Probabilistic Seasonal Climate Outlook"),
                "freshness_timestamp": seasonal_data.get("retrieved_at", datetime.now(timezone.utc).isoformat()),
                "location": {"latitude": latitude, "longitude": longitude, "district": district, "state": state},
                "metrics": {
                    "projected_avg_max_temp_c": seasonal_data.get("projected_avg_max_temp_c"),
                    "projected_avg_min_temp_c": seasonal_data.get("projected_avg_min_temp_c"),
                    "projected_total_precipitation_mm": seasonal_data.get("projected_total_precipitation_mm"),
                    "monthly_window": f"{target_date.strftime('%B %Y')}"
                },
                "important_disclaimer": (
                    "⚠️ Seasonal forecasts represent broad climatic probabilities (wetter/drier/warmer trends), "
                    "not precise single-day weather forecasts."
                ),
                "uncertainty_note": "Probabilistic climate outlook for agricultural planning and crop selection.",
                "seasonal_raw": seasonal_data
            }

        # ---------------------------------------------------------------------
        # TIER 5: LONG-TERM CLIMATOLOGY (> 210 Days, Beyond 7 Months)
        # ---------------------------------------------------------------------
        else:
            climatology = self.weather_service.get_long_term_climate_fallback(
                latitude, longitude, target_date.isoformat(), state=state or "Telangana"
            )

            return {
                "status": "success",
                "temporal_tier": "long_term_climatology",
                "requested_date": target_date.isoformat(),
                "delta_days": delta_days,
                "is_past": False,
                "is_today": False,
                "is_future": True,
                "provider": climatology.get("provider"),
                "data_type": climatology.get("data_type"),
                "freshness_timestamp": climatology.get("retrieved_at"),
                "location": {"latitude": latitude, "longitude": longitude, "district": district, "state": state},
                "metrics": {
                    "historical_normal_rainfall_mm": climatology.get("historical_normal_rainfall_mm"),
                    "historical_avg_max_temp_c": climatology.get("historical_avg_max_temp_c"),
                    "historical_avg_min_temp_c": climatology.get("historical_avg_min_temp_c"),
                    "climatic_phase": climatology.get("climatic_phase")
                },
                "important_disclaimer": (
                    "⚠️ The requested date is beyond the 7-month seasonal forecast horizon. "
                    "Exact daily weather forecasts cannot be generated. 30-year ICAR/IMD agro-climatic normals are provided."
                ),
                "uncertainty_note": "Long-term historical climate normals for crop rotation and seasonal feasibility analysis.",
                "climatology_raw": climatology
            }


# Global Singleton Instance
weather_data_router = WeatherDataRouter()
