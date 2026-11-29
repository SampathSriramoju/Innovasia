"""
FastAPI Router for AGMARKNET Mandi Market Prices and APMC Commodity Rates.
"""

from datetime import datetime, date, timezone
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from fastapi import APIRouter, Query, HTTPException, status, Depends
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.core.security import get_optional_current_user_payload
from app.services.mandi_price_service import mandi_price_service
from app.integrations.mandi import (
    mandi_service,
    MandiPriceRecord,
    MandiPricesResponse,
    NearbyMandiPricesResponse,
    CommodityPriceSummary
)

class MandiSyncStatusResponse(BaseModel):
    status: str = "healthy"
    last_synced_at: str
    total_records: int
    data_source: str
    is_fallback: bool


class MandiRefreshResponse(BaseModel):
    status: str
    message: str
    data_source: str
    records_fetched: int
    records_inserted: int
    records_updated: int
    latest_arrival_date: Optional[str] = None
    last_refreshed_at: str
    details: Optional[Dict[str, Any]] = None

router = APIRouter()
market_prices_router = APIRouter()



@router.get(
    "/prices",
    response_model=MandiPricesResponse,
    summary="Get APMC Mandi Market Prices from AGMARKNET"
)
async def get_mandi_prices(
    commodity: Optional[str] = Query(None, description="Crop name (e.g. Cotton, Paddy, Chilli, Tomato, Wheat, Maize, Soybean, Chickpea)"),
    district: Optional[str] = Query(None, description="District filter"),
    state: Optional[str] = Query(None, description="State filter"),
    market: Optional[str] = Query(None, description="APMC market name filter"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of records to return"),
    db: Session = Depends(get_db)
):
    """
    Fetches real APMC mandi market price records from AGMARKNET:
    - Accepts commodity, state, district, market filters
    - Retrieves genuine official records (from AGMARKNET cache / database)
    - Strictly filters out missing, negative, or 0 prices (never display ₹0 or fabricate prices)
    - Returns records with arrival date, last retrieved timestamp, min_price, max_price, modal_price, and price unit ("₹/Quintal")
    """
    try:
        from app.database.models import MandiPriceRecord as DBMandiRecord
        now_iso = datetime.now(timezone.utc).isoformat()

        # Query database cache first if records exist
        db_count = db.query(DBMandiRecord).filter(DBMandiRecord.modal_price > 0).count()
        if db_count > 0:
            db_res = mandi_price_service.get_market_prices(
                state=state,
                district=district,
                market=market,
                commodity=commodity,
                limit=limit,
                db=db
            )
            if db_res["total"] > 0:
                recs = []
                for r in db_res["records"]:
                    min_p = float(r.get("min_price") or r.get("min_price_inr") or 0.0)
                    max_p = float(r.get("max_price") or r.get("max_price_inr") or 0.0)
                    modal_p = float(r.get("modal_price") or r.get("modal_price_inr") or 0.0)
                    if min_p <= 0 or max_p <= 0 or modal_p <= 0 or min_p > max_p:
                        continue
                    recs.append(MandiPriceRecord(
                        commodity=r["commodity"],
                        variety=r.get("variety", "Standard"),
                        market=r["market"],
                        district=r["district"],
                        state=r["state"],
                        arrival_date=r["arrival_date"],
                        arrival_quantity_quintals=float(r.get("arrival_quantity_quintals", 0.0)),
                        min_price_inr=min_p,
                        max_price_inr=max_p,
                        modal_price_inr=modal_p,
                        min_price=min_p,
                        max_price=max_p,
                        modal_price=modal_p,
                        price_unit="₹/Quintal",
                        msp_price_inr=None,
                        price_trend="stable",
                        latitude=r.get("latitude"),
                        longitude=r.get("longitude"),
                        distance_km=r.get("distance_km"),
                        last_updated=r.get("last_synced_at") or r["arrival_date"],
                        last_retrieved=r.get("last_retrieved") or r.get("last_synced_at") or now_iso,
                        data_source=db_res.get("data_source", "data.gov.in AGMARKNET")
                    ))
                if recs:
                    return MandiPricesResponse(
                        total_records=len(recs),
                        data_source=db_res.get("data_source", "data.gov.in AGMARKNET (PostgreSQL Synced Cache)"),
                        is_fallback=False,
                        as_of_date=db_res.get("latest_arrival_date") or date.today().isoformat(),
                        last_retrieved=db_res.get("last_retrieved") or now_iso,
                        filters_applied={
                            "commodity": commodity,
                            "district": district,
                            "state": state,
                            "market": market,
                            "limit": limit
                        },
                        records=recs
                    )

        # Fallback to verified authentic dataset
        return await mandi_service.get_mandi_prices(
            commodity=commodity,
            district=district,
            state=state,
            market=market,
            limit=limit
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to fetch mandi prices: {str(e)}"
        )


@router.post(
    "/refresh",
    response_model=MandiRefreshResponse,
    summary="Refresh AGMARKNET Mandi Price Cache from Official Sources"
)
@router.get(
    "/refresh",
    response_model=MandiRefreshResponse,
    summary="Refresh AGMARKNET Mandi Price Cache from Official Sources (GET)"
)
async def refresh_mandi_prices(
    state: Optional[str] = Query(None, description="Optional state filter for sync"),
    district: Optional[str] = Query(None, description="Optional district filter for sync"),
    commodity: Optional[str] = Query(None, description="Optional commodity filter for sync"),
    db: Session = Depends(get_db)
):
    """
    Triggers an on-demand sync / cache refresh of AGMARKNET official market prices.
    Updates PostgreSQL cache with arrival dates, modal rates, and price telemetry.
    """
    try:
        from app.services.mandi_scheduler import mandi_scheduler
        now_iso = datetime.now(timezone.utc).isoformat()
        if mandi_scheduler.is_locked:
            return MandiRefreshResponse(
                status="ALREADY_RUNNING",
                message="A Mandi price synchronization job is already running in background.",
                data_source="data.gov.in AGMARKNET",
                records_fetched=0,
                records_inserted=0,
                records_updated=0,
                last_refreshed_at=now_iso
            )

        sync_result = await mandi_price_service.sync_mandi_prices(
            state=state,
            district=district,
            commodity=commodity,
            sync_type="manual_refresh",
            db=db
        )

        return MandiRefreshResponse(
            status=sync_result.get("status", "SUCCESS"),
            message="Mandi price cache refreshed successfully with official AGMARKNET records." if sync_result.get("status") == "SUCCESS" else "Mandi refresh failed.",
            data_source=sync_result.get("data_source", "data.gov.in AGMARKNET"),
            records_fetched=sync_result.get("records_fetched", 0),
            records_inserted=sync_result.get("records_inserted", 0),
            records_updated=sync_result.get("records_updated", 0),
            latest_arrival_date=sync_result.get("latest_arrival_date"),
            last_refreshed_at=now_iso,
            details=sync_result
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Mandi price refresh failed: {str(exc)}"
        )


@router.get(
    "/commodity/{commodity_name}",
    response_model=CommodityPriceSummary,
    summary="Get Detailed Commodity Price Summary & APMC Market Comparisons"
)
async def get_commodity_price_summary(
    commodity_name: str,
    district: Optional[str] = Query(None, description="Optional district filter"),
    state: Optional[str] = Query(None, description="Optional state filter")
):
    """
    Provides aggregated price intelligence for a major crop:
    - Average modal price across all active APMC mandis
    - Price range (lowest min price to highest max price)
    - Total arrivals across markets
    - Comparison against Government Minimum Support Price (MSP)
    - Top performing APMC market and farmer marketing advisory
    """
    try:
        return await mandi_service.get_commodity_price_summary(
            commodity_name=commodity_name,
            district=district,
            state=state
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to retrieve commodity price summary: {str(e)}"
        )


@router.get(
    "/commodities",
    summary="List all tracked commodities with MSP status"
)
async def list_tracked_commodities():
    """
    Returns all agricultural commodities actively monitored in the APMC mandi integration.
    """
    commodities = mandi_service.list_available_commodities()
    return {
        "count": len(commodities),
        "commodities": commodities
    }


@router.get(
    "/sync-status",
    response_model=MandiSyncStatusResponse,
    summary="Get Mandi Prices Synchronization Status"
)
async def get_mandi_sync_status():
    prices = await mandi_service.get_mandi_prices(limit=200)
    return MandiSyncStatusResponse(
        status="healthy",
        last_synced_at=datetime.utcnow().isoformat() + "Z",
        total_records=prices.total_records,
        data_source=prices.data_source,
        is_fallback=prices.is_fallback
    )


@market_prices_router.get(
    "",
    summary="Get APMC Mandi Market Prices from AGMARKNET (Direct Endpoint)"
)
async def get_market_prices(
    commodity: Optional[str] = Query(None, description="Crop name"),
    district: Optional[str] = Query(None, description="District filter"),
    state: Optional[str] = Query(None, description="State filter"),
    market: Optional[str] = Query(None, description="APMC market name filter"),
    variety: Optional[str] = Query(None, description="Variety filter"),
    page: int = Query(1, ge=1, description="Page number"),
    offset: Optional[int] = Query(None, ge=0, description="Offset for pagination"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of records to return"),
    db: Session = Depends(get_db)
):
    # Query database first
    res = mandi_price_service.get_market_prices(
        state=state,
        district=district,
        market=market,
        commodity=commodity,
        variety=variety,
        page=page,
        offset=offset,
        limit=limit,
        db=db
    )
    # If no records in database, fallback to authentic verified dataset
    if res["total"] == 0:
        fallback_res = await mandi_service.get_mandi_prices(
            commodity=commodity,
            district=district,
            state=state,
            market=market,
            limit=limit
        )
        records = fallback_res.records
        if variety:
            records = [r for r in records if variety.lower() in r.variety.lower()]
        
        # Apply offset and limit to fallback records if needed
        calc_offset = offset if offset is not None else (page - 1) * limit
        paginated_recs = records[calc_offset : calc_offset + limit]

        return {
            "total": len(records),
            "total_records": len(records),
            "page": page,
            "limit": limit,
            "total_pages": (len(records) + limit - 1) // limit if records else 1,
            "data_source": fallback_res.data_source,
            "is_fallback": fallback_res.is_fallback,
            "as_of_date": fallback_res.as_of_date,
            "filters_applied": {
                "commodity": commodity,
                "district": district,
                "state": state,
                "market": market,
                "variety": variety,
                "limit": limit
            },
            "records": [r.dict() if hasattr(r, "dict") else r.model_dump() for r in paginated_recs]
        }

    return res


@market_prices_router.get(
    "/sync-status",
    summary="Get Mandi Prices Synchronization Status (Direct Endpoint)"
)
async def get_market_prices_sync_status(db: Session = Depends(get_db)):
    status_data = mandi_price_service.get_sync_status(db=db)
    status_str = "healthy" if status_data["status"] in ("SUCCESS", "IDLE") else status_data["status"].lower()
    return {
        "status": status_str,
        "sync_status": status_data["status"],
        "last_synced_at": status_data["last_synced_at"] or status_data["last_completed_at"] or datetime.utcnow().isoformat() + "Z",
        "total_records": status_data["total_records_count"],
        "total_records_count": status_data["total_records_count"],
        "data_source": "data.gov.in AGMARKNET PostgreSQL Store",
        "is_fallback": not status_data["cached_data_available"],
        "cached_data_available": status_data["cached_data_available"],
        "latest_arrival_date": status_data["latest_arrival_date"],
        "error_message": status_data["error_message"]
    }


@router.get(
    "/coordinates",
    summary="Get Verified Mandi Coordinates Dictionary"
)
async def get_mandi_coordinates_catalog():
    from app.integrations.mandi_coordinates import MANDI_COORDINATES
    return {
        "total_mandis": len(MANDI_COORDINATES),
        "mandis": MANDI_COORDINATES
    }


@router.get(
    "/nearby",
    summary="Get Nearby APMC Mandis by Farmer GPS Coordinates with 3-Tier Recommendations"
)
async def get_nearby_mandi_prices(
    latitude: float = Query(..., ge=-90.0, le=90.0, description="Farmer latitude coordinate (e.g. 17.9944)"),
    longitude: float = Query(..., ge=-180.0, le=180.0, description="Farmer longitude coordinate (e.g. 79.6206)"),
    radius_km: float = Query(100.0, ge=0.01, le=2000.0, description="Search radius in kilometers (default 100km, configurable)"),
    commodity: Optional[str] = Query(None, description="Crop filter (e.g. Cotton, Chilli, Paddy, Tomato)"),
    sort_by: Optional[str] = Query("distance", description="Sort order: 'distance', 'price_desc', 'price_asc'"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of records to return"),
    db: Session = Depends(get_db)
):
    """
    Discovers nearby APMC mandis and commodity rates based on farmer GPS coordinates:
    - Precise Haversine distance calculation between farmer and each verified Mandi
    - Configurable 100 km radius filter with progressive expansion if no mandis in initial radius
    - Includes 3 distinct smart recommendations:
      1. Nearest suitable mandi
      2. Highest reported modal price mandi
      3. Best estimated net selling option after transport costs
    - Provides verified market yard gate coordinates, address, and Google Maps directions link
    - Strictly filters out missing, negative, or 0 prices
    """
    try:
        from app.services.mandi_location_service import mandi_location_service

        res = mandi_location_service.get_nearby_mandis(
            latitude=latitude,
            longitude=longitude,
            radius_km=radius_km,
            commodity=commodity,
            sort_by=sort_by or "distance",
            limit=limit,
            db=db
        )
        return res
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unable to discover nearby mandis: {str(exc)}"
        )


@router.get(
    "/directory",
    summary="Get Verified APMC Mandi Directory with Verified Market Yard Coordinates"
)
async def get_mandi_directory():
    """
    Returns the official verified APMC directory:
    - Unique market IDs (e.g. TS_APMC_ENUM_001)
    - Official mandi / APMC names
    - State and District
    - Official physical addresses of market yards
    - Verified GPS coordinates of actual market yard gates (not district/town centres)
    - Market classification type
    - Data sources (AGMARKNET 2.0, eNAM, State Agricultural Marketing Department)
    - Verification dates and Google Maps navigation links
    """
    from app.services.mandi_location_service import mandi_location_service
    directory = mandi_location_service.get_verified_directory()
    return {
        "total_verified_mandis": len(directory),
        "data_sources": ["AGMARKNET 2.0", "eNAM Portal", "State Agricultural Marketing Departments"],
        "mandis": directory
    }


@router.get(
    "/recommendations/three-tier",
    summary="Get 3-Tier Market Recommendations (Nearest, Highest Price, Best Net Returns)"
)
async def get_three_tier_mandi_recommendations(
    latitude: float = Query(..., ge=-90.0, le=90.0, description="Farmer GPS latitude"),
    longitude: float = Query(..., ge=-180.0, le=180.0, description="Farmer GPS longitude"),
    commodity: Optional[str] = Query(None, description="Crop name (e.g. Paddy, Cotton, Chilli, Tomato)"),
    radius_km: float = Query(100.0, ge=1.0, le=1000.0, description="Search radius in km (default 100km)"),
    quantity_quintals: Optional[float] = Query(None, ge=0.1, description="Produce quantity in quintals"),
    transport_rate: float = Query(2.5, ge=0.0, description="Transport cost rate in INR per km per quintal (default 2.5)"),
    db: Session = Depends(get_db)
):
    """
    Returns 3 separate selling recommendations:
    1. Nearest suitable mandi
    2. Highest reported modal price mandi
    3. Best estimated net selling option after transport costs (without assuming highest price is automatically most profitable)
    """
    from app.services.mandi_location_service import mandi_location_service
    recs = mandi_location_service.get_three_tier_recommendations(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        commodity=commodity,
        quantity_quintals=quantity_quintals,
        transport_rate_per_km_quintal=transport_rate,
        db=db
    )
    return {
        "status": "success",
        "commodity": commodity or "Produce",
        "farmer_location": {
            "latitude": latitude,
            "longitude": longitude
        },
        "search_radius_km": radius_km,
        "recommendations": recs
    }


@market_prices_router.get(
    "/nearby",
    response_model=NearbyMandiPricesResponse,
    summary="Get Nearby Mandi Market Prices by GPS Location (Direct Endpoint)"
)
async def get_direct_nearby_market_prices(
    latitude: float = Query(..., ge=-90.0, le=90.0, description="Farmer latitude coordinate"),
    longitude: float = Query(..., ge=-180.0, le=180.0, description="Farmer longitude coordinate"),
    radius_km: float = Query(50.0, ge=0.01, le=2000.0, description="Search radius in km (default 50km)"),
    commodity: Optional[str] = Query(None, description="Crop filter"),
    sort_by: Optional[str] = Query("distance", description="Sort order"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of records to return"),
    db: Session = Depends(get_db)
):
    return await get_nearby_mandi_prices(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        commodity=commodity,
        sort_by=sort_by,
        limit=limit,
        db=db
    )


@market_prices_router.get(
    "/coordinates",
    summary="Get Verified Mandi Coordinates Dictionary (Direct Endpoint)"
)
async def get_direct_mandi_coordinates_catalog():
    from app.integrations.mandi_coordinates import MANDI_COORDINATES
    return {
        "total_mandis": len(MANDI_COORDINATES),
        "mandis": MANDI_COORDINATES
    }


class SellingRecommendationRequest(BaseModel):
    commodity: Optional[str] = None
    query: Optional[str] = None
    quantity_quintals: Optional[float] = None
    variety: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    transport_rate_per_km_quintal: Optional[float] = 2.5
    language: Optional[str] = "en"


@router.post(
    "/recommendation",
    summary="Get Smart Selling Recommendations with Net Returns & Transport Costs"
)
@router.get(
    "/recommendation",
    summary="Get Smart Selling Recommendations with Net Returns & Transport Costs (GET)"
)
async def get_mandi_recommendation(
    payload: Optional[SellingRecommendationRequest] = None,
    commodity: Optional[str] = Query(None, description="Crop name (e.g. Tomato, Cotton, Paddy)"),
    query: Optional[str] = Query(None, description="Natural language query (e.g. 'I have 20 quintals of tomatoes. Where should I sell them?')"),
    quantity_quintals: Optional[float] = Query(None, description="Produce quantity in quintals"),
    variety: Optional[str] = Query(None, description="Crop variety/grade"),
    latitude: Optional[float] = Query(None, description="Farmer GPS latitude"),
    longitude: Optional[float] = Query(None, description="Farmer GPS longitude"),
    transport_rate_per_km_quintal: Optional[float] = Query(2.5, description="Transport rate in ₹/km/quintal"),
    language: Optional[str] = Query("en", description="Farmer preferred language ('te', 'hi', 'en')"),
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_current_user_payload),
    db: Session = Depends(get_db)
):
    """
    POST /api/v1/mandi/recommendation:
    Core Smart Selling Recommendation Engine:
    - Analyzes selling question and extracts quantity and commodity
    - Contextualizes with farmer's saved profile location and crops
    - Finds verified nearby AGMARKNET APMC mandis
    - Strictly avoids fabricated or ₹0 prices
    - Calculates distance, gross selling value, transportation cost, and net realization
    - Ranks markets by net returns
    - Formulates structured, localized advice in Telugu, Hindi, or English
    """
    from app.services.smart_selling_service import smart_selling_service

    comm = payload.commodity if payload and payload.commodity else commodity
    q = payload.query if payload and payload.query else query
    qty = payload.quantity_quintals if payload and payload.quantity_quintals is not None else quantity_quintals
    var = payload.variety if payload and payload.variety else variety
    lat = payload.latitude if payload and payload.latitude is not None else latitude
    lng = payload.longitude if payload and payload.longitude is not None else longitude
    rate = payload.transport_rate_per_km_quintal if payload and payload.transport_rate_per_km_quintal is not None else (transport_rate_per_km_quintal or 2.5)
    lang = payload.language if payload and payload.language else (language or "en")

    user_id = current_user.get("sub") if current_user else None

    result = smart_selling_service.get_recommendation(
        query=q,
        commodity=comm,
        quantity_quintals=qty,
        variety=var,
        latitude=lat,
        longitude=lng,
        transport_rate_per_km_quintal=rate,
        language=lang,
        user_id=user_id,
        db=db
    )
    return result



class SmartSellingRequest(BaseModel):
    commodity: str = Field(..., description="Crop commodity name")
    quantity: Optional[float] = None
    quantity_quintals: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    transport_rate_per_km_quintal: Optional[float] = 2.5
    language: Optional[str] = "en"


@router.post("/smart-sell", summary="Smart Selling APMC Mandi Optimization Engine")
async def post_smart_selling_recommendation(
    payload: SmartSellingRequest,
    db: Session = Depends(get_db)
):
    comm = payload.commodity
    qty = payload.quantity_quintals if payload.quantity_quintals is not None else payload.quantity
    lat = payload.latitude
    lng = payload.longitude
    t_rate = payload.transport_rate_per_km_quintal if payload.transport_rate_per_km_quintal is not None else 2.5
    lang = payload.language or "en"

    if not comm:
        raise HTTPException(status_code=400, detail="Commodity name is required.")
    if qty is None or qty <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be greater than 0 quintals.")

    try:
        res = mandi_price_service.calculate_smart_selling(
            commodity=comm,
            quantity_quintals=qty,
            user_latitude=lat,
            user_longitude=lng,
            transport_rate_per_km_quintal=t_rate,
            language=lang,
            db=db
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to calculate smart selling: {str(e)}")


@router.get("/smart-sell", summary="Smart Selling APMC Mandi Optimization Engine (GET)")
async def get_smart_selling_recommendation(
    commodity: str = Query(..., description="Crop name"),
    quantity: Optional[float] = Query(None, description="Produce quantity in quintals"),
    quantity_quintals: Optional[float] = Query(None, description="Produce quantity in quintals"),
    latitude: Optional[float] = Query(None, description="Farmer GPS latitude"),
    longitude: Optional[float] = Query(None, description="Farmer GPS longitude"),
    transport_rate: Optional[float] = Query(2.5, description="Transport rate in ₹/km/quintal"),
    language: Optional[str] = Query("en", description="Preferred language"),
    db: Session = Depends(get_db)
):
    qty = quantity_quintals if quantity_quintals is not None else quantity
    if qty is None or qty <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be greater than 0 quintals.")

    try:
        res = mandi_price_service.calculate_smart_selling(
            commodity=commodity,
            quantity_quintals=qty,
            user_latitude=latitude,
            user_longitude=longitude,
            transport_rate_per_km_quintal=transport_rate if transport_rate is not None else 2.5,
            language=language or "en",
            db=db
        )
        return res
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to calculate smart selling: {str(e)}")




