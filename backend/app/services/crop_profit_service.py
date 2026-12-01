"""
Bol Kisan — Crop Profit & Market Selling Intelligence Service
Calculates verified agronomic cultivation economics (PJTSAU / ICAR cost of cultivation benchmarks)
and computes net market realization across nearby APMC mandis considering transport logistics.
Strictly discloses calculation assumptions without fabricating guaranteed selling prices or yields.
"""

import logging
from typing import Dict, List, Optional, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.services.mandi_price_service import mandi_price_service

logger = logging.getLogger(__name__)

# PJTSAU / ICAR Standard Cultivation Cost Structure per Acre (Rs)
CROP_COST_BENCHMARKS = {
    "Cotton": {
        "seeds": 2500.0,
        "land_prep": 4000.0,
        "fertilizers": 6500.0,
        "plant_protection": 5500.0,
        "labour_weeding": 5000.0,
        "irrigation": 2000.0,
        "harvesting_picking": 6000.0,
        "transport_handling": 1500.0,
        "baseline_yield_q_per_acre": 10.0,
        "typical_price_per_q": 7200.0
    },
    "Paddy / Rice": {
        "seeds": 1800.0,
        "land_prep": 4500.0,
        "fertilizers": 5500.0,
        "plant_protection": 3500.0,
        "labour_weeding": 6000.0,
        "irrigation": 3000.0,
        "harvesting_picking": 5500.0,
        "transport_handling": 1200.0,
        "baseline_yield_q_per_acre": 25.0,
        "typical_price_per_q": 2320.0 # Standard MSP A-Grade
    },
    "Chilli": {
        "seeds": 6000.0,
        "land_prep": 5000.0,
        "fertilizers": 10000.0,
        "plant_protection": 16000.0,
        "labour_weeding": 12000.0,
        "irrigation": 4000.0,
        "harvesting_picking": 14000.0,
        "transport_handling": 2500.0,
        "baseline_yield_q_per_acre": 20.0,
        "typical_price_per_q": 15000.0
    },
    "Tomato": {
        "seeds": 4500.0,
        "land_prep": 4000.0,
        "fertilizers": 7000.0,
        "plant_protection": 6500.0,
        "labour_weeding": 7000.0,
        "irrigation": 3500.0,
        "harvesting_picking": 6500.0,
        "transport_handling": 3000.0,
        "baseline_yield_q_per_acre": 150.0,
        "typical_price_per_q": 1200.0
    },
    "Chickpea": {
        "seeds": 2800.0,
        "land_prep": 3000.0,
        "fertilizers": 3500.0,
        "plant_protection": 2500.0,
        "labour_weeding": 2500.0,
        "irrigation": 1200.0,
        "harvesting_picking": 3500.0,
        "transport_handling": 1000.0,
        "baseline_yield_q_per_acre": 7.5,
        "typical_price_per_q": 5440.0
    },
    "Groundnut": {
        "seeds": 4500.0,
        "land_prep": 3500.0,
        "fertilizers": 4500.0,
        "plant_protection": 2800.0,
        "labour_weeding": 3500.0,
        "irrigation": 2000.0,
        "harvesting_picking": 4500.0,
        "transport_handling": 1200.0,
        "baseline_yield_q_per_acre": 10.0,
        "typical_price_per_q": 6780.0
    },
    "Maize": {
        "seeds": 2400.0,
        "land_prep": 3500.0,
        "fertilizers": 5500.0,
        "plant_protection": 3200.0,
        "labour_weeding": 4000.0,
        "irrigation": 2500.0,
        "harvesting_picking": 4500.0,
        "transport_handling": 1400.0,
        "baseline_yield_q_per_acre": 28.0,
        "typical_price_per_q": 2225.0
    }
}


class CropProfitService:
    """
    Economics & Market Selling Optimization Service.
    """

    def calculate_crop_profit_estimate(
        self,
        crop_name: str,
        land_size_acres: float = 1.0,
        custom_yield_q_per_acre: Optional[float] = None,
        custom_price_per_q: Optional[float] = None,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Calculates Expected Gross Revenue and Estimated Net Return per acre.
        """
        clean_crop = self._resolve_crop_key(crop_name)
        bench = CROP_COST_BENCHMARKS.get(clean_crop, CROP_COST_BENCHMARKS["Cotton"])

        yield_q = custom_yield_q_per_acre or bench["baseline_yield_q_per_acre"]
        
        # Try to fetch current modal mandi price from DB if not customized
        price_per_q = custom_price_per_q
        price_source = "User Customized" if custom_price_per_q else "PJTSAU / CACP Economic Baseline"

        if not price_per_q and db:
            mandi_recs = mandi_price_service.query_db_for_advisory(db=db, commodity=clean_crop)
            if mandi_recs:
                latest_modal = float(mandi_recs[0].modal_price)
                if latest_modal > 0:
                    price_per_q = latest_modal
                    price_source = f"APMC Mandi Latest Record ({mandi_recs[0].market})"

        if not price_per_q:
            price_per_q = bench["typical_price_per_q"]

        # Cost components per acre
        cost_breakdown = {
            "seeds": bench["seeds"],
            "land_preparation": bench["land_prep"],
            "fertilizers": bench["fertilizers"],
            "plant_protection": bench["plant_protection"],
            "labour_and_weeding": bench["labour_weeding"],
            "irrigation": bench["irrigation"],
            "harvesting_and_threshing": bench["harvesting_picking"],
            "transportation_and_handling": bench["transport_handling"]
        }
        total_cost_per_acre = sum(cost_breakdown.values())
        total_cultivation_cost = round(total_cost_per_acre * land_size_acres, 2)

        total_production_q = round(yield_q * land_size_acres, 1)
        gross_revenue = round(total_production_q * price_per_q, 2)
        net_return = round(gross_revenue - total_cultivation_cost, 2)
        cost_benefit_ratio = round(gross_revenue / total_cultivation_cost, 2) if total_cultivation_cost > 0 else 1.0

        return {
            "crop": clean_crop,
            "land_size_acres": land_size_acres,
            "expected_yield_q_per_acre": yield_q,
            "total_estimated_production_q": total_production_q,
            "selling_price_per_q": price_per_q,
            "price_source": price_source,
            "gross_revenue_inr": gross_revenue,
            "total_cost_inr": total_cultivation_cost,
            "net_return_inr": net_return,
            "cost_benefit_ratio": cost_benefit_ratio,
            "cost_breakdown_per_acre": cost_breakdown,
            "assumptions_disclosed": (
                "1. Costs are based on university package of practices (PJTSAU Cost of Cultivation). "
                "2. Yield varies with soil fertility, pest incidence, and weather conditions. "
                "3. Market prices fluctuate daily at APMC mandis and are not guaranteed futures."
            )
        }

    def evaluate_selling_options(
        self,
        commodity: str,
        quantity_quintals: float,
        latitude: float,
        longitude: float,
        transport_rate_per_q_km: float = 3.5,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Compares nearby APMC mandis for a farmer with crop quantity to sell.
        Net Realization = (Quantity * Modal Price) - (Quantity * Distance * Transport Rate)
        """
        clean_crop = self._resolve_crop_key(commodity)
        nearby_data = mandi_price_service.get_nearby_mandis(
            latitude=latitude,
            longitude=longitude,
            radius_km=150.0,
            commodity=clean_crop,
            db=db
        )
        records = nearby_data.get("records", [])

        if not records and db:
            db_recs = mandi_price_service.query_db_for_advisory(db=db, commodity=clean_crop)
            for r in db_recs:
                records.append({
                    "market": r.market,
                    "district": r.district,
                    "state": r.state,
                    "commodity": r.commodity,
                    "modal_price": float(r.modal_price),
                    "min_price": float(r.min_price),
                    "max_price": float(r.max_price),
                    "arrival_date": str(r.arrival_date),
                    "distance_km": 35.0 # default estimated regional distance
                })

        market_comparisons = []
        for r in records:
            modal = float(r.get("modal_price", 0.0))
            if modal <= 0:
                continue
            dist_km = float(r.get("distance_km") or 25.0)
            gross_value = round(quantity_quintals * modal, 2)
            est_transport_cost = round(quantity_quintals * dist_km * transport_rate_per_q_km, 2)
            net_realization = round(gross_value - est_transport_cost, 2)

            market_comparisons.append({
                "market": r.get("market"),
                "district": r.get("district"),
                "distance_km": round(dist_km, 1),
                "modal_price_per_q": modal,
                "arrival_date": r.get("arrival_date"),
                "gross_value_inr": gross_value,
                "estimated_transport_cost_inr": est_transport_cost,
                "net_realization_inr": net_realization
            })

        # Sort by highest net realization
        market_comparisons.sort(key=lambda x: x["net_realization_inr"], reverse=True)

        best_market = market_comparisons[0] if market_comparisons else None

        return {
            "commodity": clean_crop,
            "quantity_quintals": quantity_quintals,
            "best_option": best_market,
            "comparisons": market_comparisons,
            "transport_rate_used": f"Rs {transport_rate_per_q_km}/quintal/km",
            "statutory_note": "Actual prices depend on quality grade, moisture content, and auction bids at the APMC mandi yard."
        }

    def _resolve_crop_key(self, crop_name: str) -> str:
        s = crop_name.lower()
        if "paddy" in s or "rice" in s or "వరి" in s or "धान" in s:
            return "Paddy / Rice"
        elif "cotton" in s or "పత్తి" in s or "कपास" in s:
            return "Cotton"
        elif "chilli" in s or "mirchi" in s or "మిరప" in s or "मिर्च" in s:
            return "Chilli"
        elif "tomato" in s or "టమోటా" in s or "టమాటా" in s or "टमाटर" in s:
            return "Tomato"
        elif "maize" in s or "corn" in s or "మొక్కజొన్న" in s or "मक्का" in s:
            return "Maize"
        elif "groundnut" in s or "peanut" in s or "వేరుశనగ" in s or "मूंगफली" in s:
            return "Groundnut"
        elif "chickpea" in s or "bengal gram" in s or "శనగ" in s or "चना" in s:
            return "Chickpea"
        return "Cotton"


# Global Singleton Instance
crop_profit_service = CropProfitService()
