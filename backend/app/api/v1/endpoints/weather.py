"""
FastAPI Router for IMD Agromet Weather Advisories, Open-Meteo Forecasts,
Historical Reanalysis, Seasonal Climate Outlooks, and Agricultural Risk Alerts.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Query, HTTPException, status
from app.integrations.weather import (
    weather_service,
    DistrictWeatherResponse,
    WeatherAdvisoryResponse
)
from app.services.weather_intelligence_service import weather_intelligence_service
from app.services.weather_data_router import weather_data_router

router = APIRouter()


# -------------------------------------------------------------------------
# 1. New Production Weather Intelligence Endpoints (GPS & Date-Based)
# -------------------------------------------------------------------------

@router.get("/current", summary="Get Current Weather by GPS Coordinates")
async def get_current_weather(
    latitude: float = Query(17.9689, description="Latitude"),
    longitude: float = Query(79.5941, description="Longitude")
):
    """
    Returns live weather observations including temperature, relative humidity,
    wind speed, precipitation, surface pressure, and soil conditions.
    """
    try:
        data = await weather_intelligence_service.get_forecast(latitude, longitude, forecast_days=1)
        cur = data.get("current", {})
        daily = data.get("daily", {})
        return {
            "status": "success",
            "provider": data.get("provider"),
            "latitude": latitude,
            "longitude": longitude,
            "retrieved_at": data.get("retrieved_at"),
            "current_conditions": cur,
            "today_metrics": {
                "temp_max_c": daily.get("temperature_2m_max", [None])[0],
                "temp_min_c": daily.get("temperature_2m_min", [None])[0],
                "rainfall_mm": daily.get("precipitation_sum", [0.0])[0],
                "rain_probability_pct": daily.get("precipitation_probability_max", [0])[0],
                "et0_mm": daily.get("et0_fao_evapotranspiration", [None])[0]
            }
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to retrieve current weather: {str(e)}"
        )


@router.get("/forecast", summary="Get 1 to 16-Day Weather Forecast")
async def get_weather_forecast(
    latitude: float = Query(17.9689, description="Latitude"),
    longitude: float = Query(79.5941, description="Longitude"),
    days: int = Query(16, ge=1, le=16, description="Forecast horizon in days (1 to 16)")
):
    """
    Retrieves up to 16 days of detailed numerical weather forecasts, including
    daily temperature limits, precipitation sums and probabilities, wind gusts,
    and reference evapotranspiration (ET₀).
    """
    try:
        return await weather_intelligence_service.get_forecast(latitude, longitude, forecast_days=days)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to retrieve forecast: {str(e)}"
        )


@router.get("/historical", summary="Get Historical Reanalysis Weather (Past Dates)")
async def get_historical_weather(
    latitude: float = Query(17.9689, description="Latitude"),
    longitude: float = Query(79.5941, description="Longitude"),
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)")
):
    """
    Retrieves historical meteorological reanalysis (ERA5) for past dates.
    Clearly marks data as reconstructed reanalysis rather than single-station observation.
    """
    try:
        return await weather_intelligence_service.get_historical_weather(
            latitude=latitude,
            longitude=longitude,
            start_date=start_date,
            end_date=end_date
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to retrieve historical weather: {str(e)}"
        )


@router.get("/seasonal", summary="Get 17-Day to 7-Month Seasonal Climate Outlook")
async def get_seasonal_weather(
    latitude: float = Query(17.9689, description="Latitude"),
    longitude: float = Query(79.5941, description="Longitude"),
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)")
):
    """
    Retrieves broad probabilistic seasonal outlooks (up to 7 months) for agricultural planning.
    Explains whether conditions are expected to be wetter/drier/warmer than average.
    """
    try:
        return await weather_intelligence_service.get_seasonal_forecast(
            latitude=latitude,
            longitude=longitude,
            start_date=start_date,
            end_date=end_date
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to retrieve seasonal climate outlook: {str(e)}"
        )


@router.get("/alerts", summary="Get Active IMD Meteorological Risk Alerts & Warnings")
async def get_weather_alerts(
    district: str = Query("Warangal", description="District name"),
    state: Optional[str] = Query("Telangana", description="State name"),
    crop: Optional[str] = Query(None, description="Crop name")
):
    """
    Retrieves official IMD agromet alerts covering fungal disease microclimates,
    chemical spray delay windows, high wind drift hazards, and heat/cold stress.
    """
    try:
        return await weather_intelligence_service.get_imd_advisories_and_warnings(
            district=district,
            state=state,
            crop=crop
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to retrieve weather alerts: {str(e)}"
        )


@router.get("/routed", summary="Date-Aware Weather Router Query")
async def get_routed_weather(
    query: str = Query("today's weather", description="Natural language date expression or question"),
    latitude: float = Query(17.9689, description="Latitude"),
    longitude: float = Query(79.5941, description="Longitude"),
    district: Optional[str] = Query("Warangal", description="District"),
    state: Optional[str] = Query("Telangana", description="State")
):
    """
    Automatically classifies date expressions across Telugu, Hindi, and English
    into the correct temporal tier and returns normalized weather intelligence.
    """
    try:
        return await weather_data_router.route_and_fetch_weather(
            query_text=query,
            latitude=latitude,
            longitude=longitude,
            district=district,
            state=state
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to route weather query: {str(e)}"
        )


# -------------------------------------------------------------------------
# 2. Existing IMD District & Crop Advisory Endpoints (Preserved for compatibility)
# -------------------------------------------------------------------------

@router.get(
    "/district/{district_name}",
    response_model=DistrictWeatherResponse,
    summary="Get 5-Day Agromet Forecast & Dynamic Risk Alerts by District"
)
async def get_district_weather(
    district_name: str,
    state: Optional[str] = Query(None, description="Optional State name (e.g. Telangana, Andhra Pradesh)")
):
    """
    Returns authentic IMD Agromet 5-day weather forecast, including:
    - Daily rainfall (mm), min/max temperature (°C), morning & evening relative humidity (%)
    - Dynamic Agricultural Risk Alerts (Fungal disease risk, spray delays, drift hazard, heat stress)
    - District crop stage advisories
    - Resilient offline fallback if IMD network is unavailable
    """
    try:
        return await weather_service.get_district_weather(district_name=district_name, state=state)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to retrieve district weather data: {str(e)}"
        )


@router.get(
    "/advisory",
    response_model=WeatherAdvisoryResponse,
    summary="Get Targeted Agromet Advisory by Crop and District"
)
async def get_weather_advisory(
    district: Optional[str] = Query("Warangal", description="District name"),
    state: Optional[str] = Query(None, description="State name"),
    crop: Optional[str] = Query(None, description="Target crop name (e.g. Cotton, Paddy, Chilli, Tomato, Wheat)")
):
    """
    Retrieves practical agricultural weather advisories tailored to a specific crop:
    - Weather summary and active meteorological risk alerts
    - Recommended spraying, fertilizer, and irrigation schedules
    - Authentic AMFU / KVK plant protection measures
    """
    try:
        return await weather_service.get_agromet_advisory(district=district, state=state, crop=crop)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to retrieve agromet advisory: {str(e)}"
        )


@router.get(
    "/districts",
    summary="List all supported agricultural districts with authentic Agromet bulletins"
)
async def list_supported_districts():
    """
    Returns the catalog of all districts covered by the IMD Agromet integration.
    """
    return {
        "count": len(weather_service.list_supported_districts()),
        "districts": weather_service.list_supported_districts()
    }
