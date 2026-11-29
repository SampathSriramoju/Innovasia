from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.api.deps import get_current_user_payload
from app.database.session import get_db
from app.database.models import User, FarmerProfile

router = APIRouter()

def utc_now() -> datetime:
    return datetime.now(timezone.utc)

def calculate_profile_completion(user: User, profile: FarmerProfile) -> int:
    """
    Dynamically calculates completion percentage:
      - Base personal info (name, phone, village, district, state) = 40%
      - Land size & soil type = 20%
      - Irrigation source = 20%
      - At least one active crop = 20%
      - Total max = 100%
    """
    percentage = 0

    # 1. Base personal info (name, phone, village, district, state) = 40%
    has_name = bool(user.full_name and user.full_name.strip())
    has_phone = bool(user.phone_number and user.phone_number.strip())
    has_village = bool(profile.village and profile.village.strip())
    has_district = bool(profile.district and profile.district.strip())
    has_state = bool(profile.state and profile.state.strip())
    personal_checks = [has_name, has_phone, has_village, has_district, has_state]
    if all(personal_checks):
        percentage += 40
    else:
        percentage += sum(8 for c in personal_checks if c)

    # 2. Land size & soil type = 20%
    has_land = profile.land_size_acres is not None and float(profile.land_size_acres) > 0
    has_soil = bool(profile.soil_type and profile.soil_type.strip())
    if has_land and has_soil:
        percentage += 20
    elif has_land or has_soil:
        percentage += 10

    # 3. Irrigation source = 20%
    has_irrigation = bool(profile.irrigation_source and profile.irrigation_source.strip())
    if has_irrigation:
        percentage += 20

    # 4. At least one active crop = 20%
    crops = profile.crops_data or []
    if isinstance(crops, list) and len(crops) > 0:
        percentage += 20

    return min(percentage, 100)

def build_profile_response(user: User, prof: FarmerProfile) -> Dict[str, Any]:
    crops = prof.crops_data if isinstance(prof.crops_data, list) else []
    return {
        "id": user.id,
        "user_id": user.id,
        "farmer_id": user.id,
        "full_name": user.full_name,
        "phone_number": user.phone_number,
        "state": prof.state,
        "district": prof.district,
        "mandal": prof.mandal,
        "village": prof.village,
        "pincode": prof.pincode,
        "latitude": prof.last_latitude,
        "longitude": prof.last_longitude,
        "accuracy": prof.location_accuracy,
        "last_latitude": prof.last_latitude,
        "last_longitude": prof.last_longitude,
        "location_accuracy": prof.location_accuracy,
        "last_location_updated_at": prof.last_location_updated_at.isoformat() if prof.last_location_updated_at else None,
        "last_updated_at": prof.last_location_updated_at.isoformat() if prof.last_location_updated_at else None,
        "land_size_acres": float(prof.land_size_acres) if prof.land_size_acres is not None else 0.0,
        "soil_type": prof.soil_type,
        "irrigation_source": prof.irrigation_source,
        "current_season": prof.current_season,
        "crops": crops,
        "crops_data": crops,
        "completion_percentage": prof.completion_percentage if prof.completion_percentage is not None else 30,
        "preferred_lang": user.preferred_lang
    }

class FarmerLocationUpdate(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Farmer latitude coordinate")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Farmer longitude coordinate")
    accuracy: Optional[float] = Field(None, ge=0.0, description="GPS fix accuracy in meters")
    accuracy_meters: Optional[float] = Field(None, ge=0.0, description="GPS fix horizontal accuracy in meters (Section B alias)")
    timestamp: Optional[Union[int, str]] = Field(None, description="Timestamp of GPS acquisition in ms or ISO string")
    location_timestamp: Optional[Union[int, str]] = Field(None, description="ISO timestamp or epoch ms of GPS acquisition (Section B alias)")
    village: Optional[str] = Field(None, description="Reverse-geocoded village or town")
    district: Optional[str] = Field(None, description="Reverse-geocoded administrative district")
    state: Optional[str] = Field(None, description="Reverse-geocoded state")
    mandal: Optional[str] = Field(None, description="Reverse-geocoded mandal or block")
    pincode: Optional[str] = Field(None, description="Postal pincode")

class FarmerProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    mandal: Optional[str] = None
    village: Optional[str] = None
    pincode: Optional[str] = None
    land_size_acres: Optional[float] = None
    soil_type: Optional[str] = None
    irrigation_source: Optional[str] = None
    current_season: Optional[str] = None
    crops: Optional[List[Union[Dict[str, Any], str]]] = None
    crops_data: Optional[List[Union[Dict[str, Any], str]]] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    accuracy: Optional[float] = None
    preferred_lang: Optional[str] = None

@router.post("/location")
async def update_farmer_location(
    payload: FarmerLocationUpdate,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    """
    Automated Farmer Location Telemetry Endpoint.
    Stores and updates the farmer's foreground GPS fix and reverse-geocoded location snapshot.
    """
    user_id = current_user.get("sub") if current_user else "anonymous_farmer"
    loc_dict = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()

    profile = None
    if current_user and user_id:
        user = db.query(User).filter(User.id == user_id).first()
        if user:
            profile = user.farmer_profile
            if not profile:
                profile = FarmerProfile(
                    user_id=user.id,
                    state=payload.state or "Telangana",
                    district=payload.district or "Warangal",
                    mandal=payload.mandal or "Geesugonda",
                    village=payload.village or "Dharmaram",
                    pincode=payload.pincode
                )
                db.add(profile)
                db.flush()

            effective_accuracy = payload.accuracy_meters if payload.accuracy_meters is not None else payload.accuracy
            profile.last_latitude = payload.latitude
            profile.last_longitude = payload.longitude
            profile.location_accuracy = effective_accuracy
            profile.last_location_updated_at = utc_now()
            if payload.state:
                profile.state = payload.state
            if payload.district:
                profile.district = payload.district
            if payload.mandal:
                profile.mandal = payload.mandal
            if payload.village:
                profile.village = payload.village
            if payload.pincode:
                profile.pincode = payload.pincode

            profile.completion_percentage = calculate_profile_completion(user, profile)
            db.commit()
            db.refresh(profile)

    return {
        "status": "success",
        "success": True,
        "message": "Farmer GPS location snapshot synchronized successfully",
        "user_id": user_id,
        "farmer_id": user_id,
        "latitude": profile.last_latitude if profile else payload.latitude,
        "longitude": profile.last_longitude if profile else payload.longitude,
        "accuracy": profile.location_accuracy if profile else payload.accuracy,
        "last_location_updated_at": profile.last_location_updated_at.isoformat() if (profile and profile.last_location_updated_at) else None,
        "village": profile.village if profile else payload.village,
        "mandal": profile.mandal if profile else payload.mandal,
        "district": profile.district if profile else payload.district,
        "state": profile.state if profile else payload.state,
        "location": loc_dict
    }

@router.get("/profile")
@router.get("/location")
async def get_farmer_profile_endpoint(
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    """Retrieves full farmer profile and location details for authenticated farmer."""
    user_id = current_user.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Farmer not found")

    prof = user.farmer_profile
    if not prof:
        prof = FarmerProfile(
            user_id=user.id,
            state="Telangana",
            district="Warangal",
            mandal="Geesugonda",
            village="Dharmaram",
            land_size_acres=0.0,
            completion_percentage=30
        )
        db.add(prof)
        db.commit()
        db.refresh(prof)

    # Ensure completion percentage is accurate
    prof.completion_percentage = calculate_profile_completion(user, prof)
    db.commit()
    db.refresh(prof)

    return build_profile_response(user, prof)

@router.put("/profile")
async def update_farmer_profile(
    payload: FarmerProfileUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    """
    Updates the authenticated farmer's profile:
    Allows editing: full_name, state, district, mandal, village, pincode, land_size_acres,
    soil_type, irrigation_source, current_season, crops / crops_data, and location coords.
    Recalculates completion_percentage dynamically.
    """
    user_id = current_user.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Farmer not found")

    prof = user.farmer_profile
    if not prof:
        prof = FarmerProfile(
            user_id=user.id,
            state=payload.state or "Telangana",
            district=payload.district or "Warangal",
            mandal=payload.mandal or "Geesugonda",
            village=payload.village or "Dharmaram",
            land_size_acres=0.0,
            crops_data=[],
            completion_percentage=30
        )
        db.add(prof)
        db.flush()

    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.preferred_lang is not None:
        user.preferred_lang = payload.preferred_lang

    if payload.state is not None:
        prof.state = payload.state
    if payload.district is not None:
        prof.district = payload.district
    if payload.mandal is not None:
        prof.mandal = payload.mandal
    if payload.village is not None:
        prof.village = payload.village
    if payload.pincode is not None:
        prof.pincode = payload.pincode
    if payload.land_size_acres is not None:
        prof.land_size_acres = payload.land_size_acres
    if payload.soil_type is not None:
        prof.soil_type = payload.soil_type
    if payload.irrigation_source is not None:
        prof.irrigation_source = payload.irrigation_source
    if payload.current_season is not None:
        prof.current_season = payload.current_season

    # Support crops or crops_data
    raw_crops = payload.crops_data if payload.crops_data is not None else payload.crops
    if raw_crops is not None:
        normalized_crops = []
        for c in raw_crops:
            if isinstance(c, dict):
                normalized_crops.append(c)
            elif isinstance(c, str):
                normalized_crops.append({"name": c})
        prof.crops_data = normalized_crops

    if payload.latitude is not None:
        prof.last_latitude = payload.latitude
    if payload.longitude is not None:
        prof.last_longitude = payload.longitude
    if payload.accuracy is not None:
        prof.location_accuracy = payload.accuracy
    if payload.latitude is not None or payload.longitude is not None:
        prof.last_location_updated_at = utc_now()

    # Dynamically recalculate completion percentage
    prof.completion_percentage = calculate_profile_completion(user, prof)

    db.commit()
    db.refresh(user)
    db.refresh(prof)

    return build_profile_response(user, prof)
