"""
FastAPI Router for Agricultural Decision Support System.
Exposes endpoints for Irrigation Advice, Crop Planning, Profit Estimation, and Unified Decision Coordination.
"""

from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.security import get_current_user_payload, get_optional_current_user_payload
from app.services.agricultural_decision_engine import agricultural_decision_engine
from app.services.irrigation_decision_service import irrigation_decision_service
from app.services.crop_planning_service import crop_planning_service
from app.services.crop_profit_service import crop_profit_service
from app.services.weather_data_router import weather_data_router
from app.database.models import User

router = APIRouter()


class IrrigationRequest(BaseModel):
    crop_name: str = Field(..., description="Crop name (e.g. Cotton, Paddy, Chilli, Tomato)")
    growth_stage: Optional[str] = Field("Flowering", description="Growth stage")
    soil_type: Optional[str] = Field("Black Cotton Soil", description="Soil type")
    irrigation_method: Optional[str] = Field("Borewell", description="Irrigation method/source")
    latitude: Optional[float] = Field(17.9689, description="Field latitude")
    longitude: Optional[float] = Field(79.5941, description="Field longitude")
    district: Optional[str] = Field("Warangal", description="District name")
    state: Optional[str] = Field("Telangana", description="State name")
    target_date: Optional[str] = Field(None, description="Date for decision (YYYY-MM-DD)")
    language: Optional[str] = Field("te", description="Response language ('te', 'hi', 'en')")


class CropPlanningRequest(BaseModel):
    previous_crop: Optional[str] = Field(None, description="Previously harvested crop (e.g. Cotton, Paddy)")
    soil_type: Optional[str] = Field("Black Cotton Soil", description="Soil classification")
    irrigation_source: Optional[str] = Field("Borewell", description="Irrigation availability")
    land_size_acres: Optional[float] = Field(2.0, description="Farm land size in acres")
    target_season: Optional[str] = Field(None, description="Upcoming season (Kharif, Rabi, Zaid)")
    district: Optional[str] = Field("Warangal", description="District")
    state: Optional[str] = Field("Telangana", description="State")
    language: Optional[str] = Field("te", description="Language code")


class ProfitEstimateRequest(BaseModel):
    crop_name: str = Field(..., description="Crop name")
    land_size_acres: Optional[float] = Field(1.0, description="Acres of cultivation")
    custom_yield_q_per_acre: Optional[float] = Field(None, description="Expected yield in quintals/acre")
    custom_price_per_q: Optional[float] = Field(None, description="Expected price per quintal in INR")


class DecisionQueryRequest(BaseModel):
    query_text: str = Field(..., description="Natural language farming question")
    crop_name: Optional[str] = Field(None, description="Optional target crop")
    latitude: Optional[float] = Field(None, description="GPS latitude")
    longitude: Optional[float] = Field(None, description="GPS longitude")
    district: Optional[str] = Field("Warangal", description="District")
    state: Optional[str] = Field("Telangana", description="State")
    language: Optional[str] = Field("te", description="Language ('te', 'hi', 'en')")


@router.post("/irrigation/advice", summary="Get Grounded Irrigation Recommendation")
async def get_irrigation_advice(
    payload: IrrigationRequest,
    db: Session = Depends(get_db)
):
    """
    Computes an agronomic irrigation decision based on real-time weather forecast,
    crop water demand, soil retention, and growth stage vulnerability.
    """
    weather_res = await weather_data_router.route_and_fetch_weather(
        query_text=f"weather on {payload.target_date}" if payload.target_date else "weather today",
        latitude=payload.latitude or 17.9689,
        longitude=payload.longitude or 79.5941,
        district=payload.district,
        state=payload.state,
        explicit_date=payload.target_date
    )
    metrics = weather_res.get("metrics", {})

    irrigation_eval = irrigation_decision_service.evaluate_irrigation(
        crop_name=payload.crop_name,
        growth_stage=payload.growth_stage,
        soil_type=payload.soil_type,
        irrigation_method=payload.irrigation_method,
        water_availability="Moderate",
        weather_metrics=metrics,
        language=payload.language or "te",
        db=db
    )

    formatted_text = agricultural_decision_engine._format_irrigation_response(
        irrigation_eval, weather_res, payload.language or "te"
    )

    return {
        "status": "success",
        "recommended_action": irrigation_eval.get("recommended_action"),
        "response_text": formatted_text,
        "irrigation_data": irrigation_eval,
        "weather_data": weather_res
    }


@router.post("/crop-planning", summary="Get Crop Planning & Crop Rotation Matrix")
async def plan_crop_selection(
    payload: CropPlanningRequest,
    db: Session = Depends(get_db)
):
    """
    Provides ranked crop recommendations with rotation benefits and Markdown comparison table.
    """
    res = crop_planning_service.plan_crops(
        previous_crop=payload.previous_crop,
        soil_type=payload.soil_type,
        irrigation_source=payload.irrigation_source,
        land_size_acres=payload.land_size_acres or 2.0,
        district=payload.district or "Warangal",
        state=payload.state or "Telangana",
        target_season=payload.target_season,
        language=payload.language or "te"
    )
    formatted = agricultural_decision_engine._format_crop_planning_response(res, payload.language or "te")

    return {
        "status": "success",
        "response_text": formatted,
        "planning_data": res
    }


@router.post("/profit-estimate", summary="Calculate Expected Cultivation Economics")
async def estimate_crop_profit(
    payload: ProfitEstimateRequest,
    db: Session = Depends(get_db)
):
    """
    Calculates Expected Gross Revenue, Cost of Cultivation breakdown, and Net Return.
    """
    res = crop_profit_service.calculate_crop_profit_estimate(
        crop_name=payload.crop_name,
        land_size_acres=payload.land_size_acres or 1.0,
        custom_yield_q_per_acre=payload.custom_yield_q_per_acre,
        custom_price_per_q=payload.custom_price_per_q,
        db=db
    )
    return {
        "status": "success",
        "economics": res
    }


@router.post("/decision", summary="Unified Agricultural Decision Pipeline")
async def unified_agricultural_decision(
    payload: DecisionQueryRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_current_user_payload),
    db: Session = Depends(get_db)
):
    """
    Natural language entry point for multi-tier weather, irrigation, crop planning,
    spraying, and profit questions.
    """
    farmer_ctx = None
    if current_user and current_user.get("sub"):
        u = db.query(User).filter(User.id == current_user["sub"]).first()
        if u and u.farmer_profile:
            fp = u.farmer_profile
            farmer_ctx = {
                "soil_type": fp.soil_type,
                "irrigation_source": fp.irrigation_source,
                "land_size_acres": float(fp.land_size_acres or 2.0),
                "district": fp.district,
                "state": fp.state,
                "latitude": fp.last_latitude,
                "longitude": fp.last_longitude,
                "crop": fp.crops[0] if (fp.crops and isinstance(fp.crops, list)) else None
            }

    return await agricultural_decision_engine.process_decision_query(
        query_text=payload.query_text,
        language=payload.language or "te",
        crop_name=payload.crop_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        district=payload.district,
        state=payload.state,
        farmer_profile_context=farmer_ctx,
        db=db
    )
