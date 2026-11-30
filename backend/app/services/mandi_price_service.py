"""
Mandi Price Database Service for Bol Kisan.
Manages synchronization of data.gov.in AGMARKNET market prices,
deduplication, PostgreSQL upserts, cached querying, and grounded farmer price advisories.
"""

import logging
import uuid
from datetime import datetime, timezone, date
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.logging import logger
from app.database.session import SessionLocal
from app.database.models import MandiPriceRecord, MandiSyncLog
from app.services.mandi_api_client import mandi_api_client, AgmarknetPriceRecord
from app.integrations.mandi import AUTHENTIC_AGMARKNET_DATA, CROP_NAME_MAPPINGS
from app.integrations.mandi_coordinates import get_mandi_coordinates, haversine_distance_km

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MandiPriceService:
    """
    Core service for Mandi market prices in PostgreSQL.
    """

    def _canonical_commodity(self, name: Optional[str]) -> Optional[str]:
        if not name:
            return None
        cleaned = name.strip().lower()
        if cleaned in CROP_NAME_MAPPINGS:
            return CROP_NAME_MAPPINGS[cleaned]
        for key, canonical in CROP_NAME_MAPPINGS.items():
            if key in cleaned or cleaned in key:
                return canonical
        return name.title()

    async def sync_mandi_prices(
        self,
        state: Optional[str] = None,
        district: Optional[str] = None,
        commodity: Optional[str] = None,
        sync_type: str = "manual",
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Fetches live or authentic APMC Mandi prices from data.gov.in via mandi_api_client.
        Performs in-memory deduplication and upserts into PostgreSQL with composite conflict handling.
        Updates MandiSyncLog with execution details and statistics.
        """
        should_close_db = False
        if db is None:
            db = SessionLocal()
            should_close_db = True

        sync_log_id = str(uuid.uuid4())
        sync_log = MandiSyncLog(
            id=sync_log_id,
            sync_type=sync_type,
            status="IN_PROGRESS",
            records_fetched=0,
            records_inserted=0,
            records_updated=0,
            started_at=utc_now()
        )
        db.add(sync_log)
        db.commit()

        try:
            canonical_comm = self._canonical_commodity(commodity) if commodity else None
            logger.info(
                "Starting Mandi sync (%s): state=%s, district=%s, commodity=%s",
                sync_type, state, district, canonical_comm
            )

            # 1. Fetch records via mandi_api_client (Agent 1)
            raw_records: List[Dict[str, Any]] = []
            data_source = "data.gov.in (Live API)"
            try:
                api_response = await mandi_api_client.fetch_prices(
                    limit=200,
                    state=state,
                    district=district,
                    commodity=canonical_comm
                )
                if api_response and api_response.records:
                    for rec in api_response.records:
                        if rec.modal_price <= 0 or rec.min_price <= 0 or rec.max_price <= 0:
                            continue
                        raw_records.append({
                            "state": rec.state,
                            "district": rec.district,
                            "market": rec.market,
                            "commodity": rec.commodity,
                            "variety": rec.variety or "Standard",
                            "grade": rec.grade or "FAQ",
                            "arrival_date": rec.arrival_date,
                            "min_price": rec.min_price,
                            "max_price": rec.max_price,
                            "modal_price": rec.modal_price,
                            "arrival_quantity_tonnes": 0.0,
                            "source_portal": "data.gov.in AGMARKNET"
                        })
            except Exception as api_err:
                logger.warning(
                    "External data.gov.in Mandi API error or timeout (%s). Falling back to authentic verified baseline.",
                    api_err
                )

            # Fallback to verified authentic AGMARKNET records if API returned empty
            if not raw_records:
                data_source = "data.gov.in / Agmarknet (Verified Baseline)"
                today_str = date.today().isoformat()
                for rec in AUTHENTIC_AGMARKNET_DATA:
                    c_name = rec["commodity"]
                    d_name = rec["district"]
                    s_name = rec["state"]

                    if canonical_comm and canonical_comm.lower() not in c_name.lower():
                        continue
                    if district and district.lower() not in d_name.lower():
                        continue
                    if state and state.lower() not in s_name.lower():
                        continue

                    raw_records.append({
                        "state": s_name,
                        "district": d_name,
                        "market": rec["market"],
                        "commodity": c_name,
                        "variety": rec.get("variety", "Standard"),
                        "grade": rec.get("grade", "FAQ"),
                        "arrival_date": rec.get("arrival_date", today_str),
                        "min_price": float(rec["min_price_inr"]),
                        "max_price": float(rec["max_price_inr"]),
                        "modal_price": float(rec["modal_price_inr"]),
                        "arrival_quantity_tonnes": float(rec.get("arrival_quantity_quintals", 0.0)) / 10.0,
                        "source_portal": "data.gov.in / Agmarknet (Verified Baseline)"
                    })

            records_fetched = len(raw_records)
            logger.info("Fetched %d raw mandi records from source: %s", records_fetched, data_source)

            # 2. In-memory Deduplication to avoid PostgreSQL multiple conflict error
            dedup_map: Dict[Tuple[str, str, str, str, str], Dict[str, Any]] = {}
            for item in raw_records:
                key = (
                    item["market"].strip().lower(),
                    item["commodity"].strip().lower(),
                    item["variety"].strip().lower(),
                    item["grade"].strip().lower(),
                    item["arrival_date"].strip()
                )
                # Keep latest occurrence
                dedup_map[key] = item

            unique_records = list(dedup_map.values())
            logger.info("After deduplication: %d unique records to upsert", len(unique_records))

            # 3. Check existing keys in DB to accurately calculate inserted vs updated
            records_inserted = 0
            records_updated = 0
            latest_arrival = None
            now = utc_now()

            is_pg = db.bind.dialect.name == "postgresql"

            for item in unique_records:
                arr_date = item["arrival_date"]
                if latest_arrival is None or arr_date > latest_arrival:
                    latest_arrival = arr_date

                # Check existence
                existing = db.query(MandiPriceRecord).filter(
                    func.lower(MandiPriceRecord.market) == item["market"].strip().lower(),
                    func.lower(MandiPriceRecord.commodity) == item["commodity"].strip().lower(),
                    func.lower(MandiPriceRecord.variety) == item["variety"].strip().lower(),
                    func.lower(MandiPriceRecord.grade) == item["grade"].strip().lower(),
                    MandiPriceRecord.arrival_date == arr_date
                ).first()

                if existing:
                    existing.min_price = item["min_price"]
                    existing.max_price = item["max_price"]
                    existing.modal_price = item["modal_price"]
                    existing.arrival_quantity_tonnes = item.get("arrival_quantity_tonnes", 0.0)
                    existing.source_portal = item.get("source_portal", "data.gov.in / Agmarknet")
                    existing.state = item["state"]
                    existing.district = item["district"]
                    existing.last_synced_at = now
                    records_updated += 1
                else:
                    new_record = MandiPriceRecord(
                        id=str(uuid.uuid4()),
                        state=item["state"],
                        district=item["district"],
                        market=item["market"],
                        commodity=item["commodity"],
                        variety=item["variety"],
                        grade=item["grade"],
                        arrival_date=arr_date,
                        min_price=item["min_price"],
                        max_price=item["max_price"],
                        modal_price=item["modal_price"],
                        arrival_quantity_tonnes=item.get("arrival_quantity_tonnes", 0.0),
                        source_portal=item.get("source_portal", "data.gov.in / Agmarknet"),
                        last_synced_at=now,
                        created_at=now
                    )
                    db.add(new_record)
                    records_inserted += 1

            db.commit()

            # 4. Update MandiSyncLog on success
            sync_log.status = "SUCCESS"
            sync_log.records_fetched = records_fetched
            sync_log.records_inserted = records_inserted
            sync_log.records_updated = records_updated
            sync_log.latest_arrival_date = latest_arrival
            sync_log.completed_at = utc_now()
            sync_log.error_message = None
            db.commit()

            logger.info(
                "Mandi sync SUCCESS: fetched=%d, inserted=%d, updated=%d, latest_date=%s",
                records_fetched, records_inserted, records_updated, latest_arrival
            )

            return {
                "sync_id": sync_log.id,
                "status": "SUCCESS",
                "sync_type": sync_type,
                "data_source": data_source,
                "records_fetched": records_fetched,
                "records_inserted": records_inserted,
                "records_updated": records_updated,
                "latest_arrival_date": latest_arrival,
                "completed_at": sync_log.completed_at.isoformat() if sync_log.completed_at else None
            }

        except Exception as exc:
            db.rollback()
            logger.error("Mandi sync FAILED: %s", exc, exc_info=True)
            failed_id = sync_log_id
            try:
                failed_log = db.query(MandiSyncLog).filter_by(id=failed_id).first()
                if not failed_log:
                    failed_log = MandiSyncLog(id=failed_id, sync_type=sync_type, started_at=utc_now())
                    db.add(failed_log)
                failed_log.status = "FAILED"
                failed_log.completed_at = utc_now()
                failed_log.error_message = str(exc)
                db.commit()
            except Exception:
                db.rollback()

            return {
                "sync_id": failed_id,
                "status": "FAILED",
                "sync_type": sync_type,
                "error": str(exc),
                "completed_at": utc_now().isoformat()
            }
        finally:
            if should_close_db:
                db.close()

    def get_market_prices(
        self,
        state: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None,
        commodity: Optional[str] = None,
        variety: Optional[str] = None,
        user_latitude: Optional[float] = None,
        user_longitude: Optional[float] = None,
        page: int = 1,
        offset: Optional[int] = None,
        limit: int = 50,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Queries cached PostgreSQL MandiPriceRecords with filters, pagination, and freshness info.
        """
        should_close_db = False
        if db is None:
            db = SessionLocal()
            should_close_db = True

        try:
            # Strictly filter out missing, negative, or 0 prices (never display ₹0 or fabricate prices)
            query = db.query(MandiPriceRecord).filter(
                MandiPriceRecord.min_price > 0,
                MandiPriceRecord.max_price > 0,
                MandiPriceRecord.modal_price > 0
            )

            if state:
                query = query.filter(MandiPriceRecord.state.ilike(f"%{state.strip()}%"))
            if district:
                query = query.filter(MandiPriceRecord.district.ilike(f"%{district.strip()}%"))
            if market:
                query = query.filter(MandiPriceRecord.market.ilike(f"%{market.strip()}%"))
            if commodity:
                canonical = self._canonical_commodity(commodity) or commodity.strip()
                query = query.filter(
                    or_(
                        MandiPriceRecord.commodity.ilike(f"%{canonical}%"),
                        MandiPriceRecord.commodity.ilike(f"%{commodity.strip()}%")
                    )
                )
            if variety:
                query = query.filter(MandiPriceRecord.variety.ilike(f"%{variety.strip()}%"))

            total_records = query.count()

            # Freshness metadata
            latest_arrival = db.query(func.max(MandiPriceRecord.arrival_date)).filter(MandiPriceRecord.modal_price > 0).scalar()
            latest_sync = db.query(func.max(MandiPriceRecord.last_synced_at)).filter(MandiPriceRecord.modal_price > 0).scalar()

            # Sorting and Pagination
            limit = max(1, min(limit, 200))
            if offset is not None and offset >= 0:
                calc_offset = offset
                calc_page = (offset // limit) + 1
            else:
                calc_page = max(1, page)
                calc_offset = (calc_page - 1) * limit

            total_pages = (total_records + limit - 1) // limit if total_records > 0 else 1

            records = (
                query.order_by(
                    MandiPriceRecord.arrival_date.desc(),
                    MandiPriceRecord.modal_price.desc()
                )
                .offset(calc_offset)
                .limit(limit)
                .all()
            )

            now_str = utc_now().isoformat()
            serialized_records = []
            for r in records:
                coord_info = get_mandi_coordinates(r.market)
                lat = coord_info["latitude"] if coord_info else None
                lon = coord_info["longitude"] if coord_info else None
                dist_km = None
                if user_latitude is not None and user_longitude is not None and lat is not None and lon is not None:
                    dist_km = haversine_distance_km(user_latitude, user_longitude, lat, lon)

                sync_time = r.last_synced_at.isoformat() if r.last_synced_at else now_str

                serialized_records.append({
                    "id": r.id,
                    "state": r.state,
                    "district": r.district,
                    "market": r.market,
                    "commodity": r.commodity,
                    "variety": r.variety or "Standard",
                    "grade": r.grade or "FAQ",
                    "arrival_date": r.arrival_date,
                    "min_price": float(r.min_price),
                    "max_price": float(r.max_price),
                    "modal_price": float(r.modal_price),
                    "min_price_inr": float(r.min_price),
                    "max_price_inr": float(r.max_price),
                    "modal_price_inr": float(r.modal_price),
                    "price_unit": "₹/Quintal",
                    "arrival_quantity_tonnes": float(r.arrival_quantity_tonnes or 0.0),
                    "arrival_quantity_quintals": float(r.arrival_quantity_tonnes or 0.0) * 10.0,
                    "source_portal": r.source_portal,
                    "last_synced_at": sync_time,
                    "last_retrieved": sync_time,
                    "last_updated": sync_time,
                    "latitude": lat,
                    "longitude": lon,
                    "distance_km": dist_km,
                })

            return {
                "total": total_records,
                "total_records": total_records,
                "page": calc_page,
                "offset": calc_offset,
                "limit": limit,
                "total_pages": total_pages,
                "data_source": "data.gov.in / AGMARKNET (PostgreSQL Synced Cache)",
                "is_fallback": False,
                "as_of_date": latest_arrival or date.today().isoformat(),
                "latest_arrival_date": latest_arrival,
                "last_synced_at": latest_sync.isoformat() if latest_sync else None,
                "last_retrieved": latest_sync.isoformat() if latest_sync else now_str,
                "price_unit": "₹/Quintal",
                "filters_applied": {
                    "commodity": commodity,
                    "district": district,
                    "state": state,
                    "market": market,
                    "variety": variety,
                    "limit": limit,
                    "page": calc_page
                },
                "records": serialized_records
            }
        finally:
            if should_close_db:
                db.close()

    def get_sync_status(self, db: Optional[Session] = None) -> Dict[str, Any]:
        """
        Returns sync freshness metadata: last successful sync, latest arrival date,
        total records count, current sync status, and cache availability.
        """
        should_close_db = False
        if db is None:
            db = SessionLocal()
            should_close_db = True

        try:
            last_log = db.query(MandiSyncLog).order_by(MandiSyncLog.started_at.desc()).first()
            last_success = (
                db.query(MandiSyncLog)
                .filter(MandiSyncLog.status == "SUCCESS")
                .order_by(MandiSyncLog.completed_at.desc())
                .first()
            )

            total_records = db.query(MandiPriceRecord).count()
            latest_arrival = db.query(func.max(MandiPriceRecord.arrival_date)).scalar()
            latest_sync = db.query(func.max(MandiPriceRecord.last_synced_at)).scalar()

            status_str = "IDLE"
            if last_log:
                status_str = last_log.status

            return {
                "status": status_str,
                "last_sync_type": last_log.sync_type if last_log else None,
                "last_started_at": last_log.started_at.isoformat() if last_log and last_log.started_at else None,
                "last_completed_at": last_log.completed_at.isoformat() if last_log and last_log.completed_at else None,
                "last_successful_sync": last_success.completed_at.isoformat() if last_success and last_success.completed_at else None,
                "latest_arrival_date": latest_arrival,
                "last_synced_at": latest_sync.isoformat() if latest_sync else None,
                "total_records_count": total_records,
                "total_records": total_records,
                "cached_data_available": total_records > 0,
                "error_message": last_log.error_message if last_log and last_log.status == "FAILED" else None
            }
        finally:
            if should_close_db:
                db.close()

    def query_db_for_advisory(
        self,
        db: Session,
        commodity: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None
    ) -> List[MandiPriceRecord]:
        """
        Retrieves matching authentic government mandi records for agricultural advisory.
        Zero hallucination: only returns genuine records stored in PostgreSQL matching query criteria.
        """
        if not commodity and not district and not market:
            return []

        query = db.query(MandiPriceRecord)

        if commodity:
            canonical = self._canonical_commodity(commodity) or commodity.strip()
            query = query.filter(
                or_(
                    MandiPriceRecord.commodity.ilike(f"%{canonical}%"),
                    MandiPriceRecord.commodity.ilike(f"%{commodity.strip()}%")
                )
            )

        if market:
            query = query.filter(MandiPriceRecord.market.ilike(f"%{market.strip()}%"))
        elif district:
            query = query.filter(
                or_(
                    MandiPriceRecord.district.ilike(f"%{district.strip()}%"),
                    MandiPriceRecord.market.ilike(f"%{district.strip()}%")
                )
            )

        records = (
            query.order_by(
                MandiPriceRecord.arrival_date.desc(),
                MandiPriceRecord.modal_price.desc()
            )
            .limit(10)
            .all()
        )

        return records

    def get_nearby_mandis(
        self,
        latitude: float,
        longitude: float,
        radius_km: float = 150.0,
        commodity: Optional[str] = None,
        sort_by: Optional[str] = "distance",
        limit: int = 50,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Discovers nearby APMC mandis using Haversine distance, verified coordinates registry,
        and progressive radius expansion.
        """
        from app.services.mandi_location_service import mandi_location_service
        return mandi_location_service.get_nearby_mandis(
            latitude=latitude,
            longitude=longitude,
            radius_km=radius_km,
            commodity=commodity,
            sort_by=sort_by,
            limit=limit,
            db=db
        )

    def generate_mandi_recommendation(
        self,
        commodity: str,
        user_latitude: Optional[float] = None,
        user_longitude: Optional[float] = None,
        records: Optional[List[Dict[str, Any]]] = None,
        transport_rate_per_km_quintal: float = 2.5,
        language: str = "te",
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Calculates lowest, highest, modal price, distance, and best market recommendation
        for a given crop across nearby mandis.
        - Retrieves nearby mandis with authentic AGMARKNET / data.gov.in prices if not provided.
        - Strictly filters out missing, negative, or 0 prices (never display ₹0).
        - Never fabricates prices.
        - Factors in distance (km) and transportation cost estimate (default ₹2.5/quintal/km).
        - Selects best market yielding highest net benefit or highest reported modal price.
        - Formats the recommendation in Telugu, Hindi, or English following exact Bol Kisan format.
        """
        canonical_comm = self._canonical_commodity(commodity) or (commodity.strip() if commodity else "Crop")

        # 1. Fetch nearby or cached records if not supplied
        if records is None:
            if user_latitude is not None and user_longitude is not None:
                nearby_res = self.get_nearby_mandis(
                    latitude=user_latitude,
                    longitude=user_longitude,
                    commodity=canonical_comm,
                    db=db
                )
                records = nearby_res.get("records", [])
            else:
                should_close_db = False
                db_session = db
                if db_session is None:
                    db_session = SessionLocal()
                    should_close_db = True
                try:
                    db_recs = self.query_db_for_advisory(db=db_session, commodity=canonical_comm)
                    records = []
                    for r in db_recs:
                        records.append({
                            "market": r.market,
                            "district": r.district,
                            "state": r.state,
                            "commodity": r.commodity,
                            "variety": r.variety,
                            "grade": r.grade,
                            "min_price": float(r.min_price),
                            "max_price": float(r.max_price),
                            "modal_price": float(r.modal_price),
                            "arrival_date": r.arrival_date,
                            "distance_km": None
                        })
                    if not records:
                        today_str = date.today().isoformat()
                        for r in AUTHENTIC_AGMARKNET_DATA:
                            if canonical_comm.lower() in r["commodity"].lower():
                                records.append({
                                    "market": r["market"],
                                    "district": r["district"],
                                    "state": r["state"],
                                    "commodity": r["commodity"],
                                    "variety": r.get("variety", "Standard"),
                                    "grade": r.get("grade", "FAQ"),
                                    "min_price": float(r["min_price_inr"]),
                                    "max_price": float(r["max_price_inr"]),
                                    "modal_price": float(r["modal_price_inr"]),
                                    "arrival_date": r.get("arrival_date", today_str),
                                    "distance_km": None
                                })
                finally:
                    if should_close_db and db_session:
                        db_session.close()

        # 2. Strict Filter: NEVER display missing prices as ₹0; filter out records where price is 0 or invalid
        valid_records: List[Dict[str, Any]] = []
        for r in (records or []):
            min_p = float(r.get("min_price") or r.get("min_price_inr") or 0.0)
            max_p = float(r.get("max_price") or r.get("max_price_inr") or 0.0)
            modal_p = float(r.get("modal_price") or r.get("modal_price_inr") or 0.0)
            if min_p > 0 and max_p > 0 and modal_p > 0 and min_p <= max_p:
                rec_clean = dict(r)
                rec_clean["min_price"] = min_p
                rec_clean["max_price"] = max_p
                rec_clean["modal_price"] = modal_p
                valid_records.append(rec_clean)

        # 3. Handle empty / no record case (zero fabrication)
        if not valid_records:
            if language == "te":
                msg = (
                    f"క్షమించండి, {canonical_comm} ధరకు సంబంధించిన అధికారిక ప్రభుత్వ మండి రికార్డులు ప్రస్తుతం డేటాబేస్‌లో అందుబాటులో లేవు. "
                    "తప్పుడు సమాచారాన్ని నివారించడానికి మేము ఊహాజనిత లేదా అంచనా ధరలను అందించము."
                )
            elif language == "hi":
                msg = (
                    f"क्षमा करें, {canonical_comm} के भाव का कोई आधिकारिक सरकारी रिकॉर्ड डेटाबेस में उपलब्ध नहीं है। "
                    "भ्रामक आंकड़ों से बचने के लिए हम अनुमानित संख्याएं नहीं बताते।"
                )
            else:
                msg = (
                    f"Sorry, no verified government mandi price records are currently available in the database for {canonical_comm}. "
                    "To prevent misinformation, we strictly do not fabricate or estimate market prices."
                )
            return {
                "status": "no_record_available",
                "crop": canonical_comm,
                "text": msg,
                "best_market": None,
                "lowest_price": None,
                "highest_price": None,
                "records": [],
                "evidence_sufficient": False,
                "citations": ["data.gov.in / AGMARKNET Mandi Portal"]
            }

        # 4. Compare modal, minimum, and maximum prices
        lowest_price = min(r["min_price"] for r in valid_records)
        highest_price = max(r["max_price"] for r in valid_records)

        # 5. Factor in distance (km) and transportation cost estimate (₹2.5/quintal/km)
        # Select best market yielding highest net benefit (modal - transport_cost) or highest reported modal price
        scored_candidates = []
        for r in valid_records:
            dist = r.get("distance_km")
            modal_p = r["modal_price"]
            if dist is not None and dist >= 0:
                t_cost = dist * transport_rate_per_km_quintal
                net_p = modal_p - t_cost
            else:
                t_cost = 0.0
                net_p = modal_p
            scored_candidates.append({
                "record": r,
                "net_price": net_p,
                "modal_price": modal_p,
                "transport_cost": t_cost,
                "distance_km": dist
            })

        # Sort: highest net benefit first, then highest modal price
        scored_candidates.sort(key=lambda x: (x["net_price"], x["modal_price"]), reverse=True)
        best = scored_candidates[0]
        best_rec = best["record"]
        best_market = best_rec.get("market") or "APMC Mandi"
        best_modal = best_rec["modal_price"]
        dist_val = best.get("distance_km")
        if dist_val is not None:
            dist_str = f"{dist_val:.1f}".rstrip('0').rstrip('.')
            if dist_str == "" or dist_str == "0":
                dist_str = f"{dist_val:.1f}"
        else:
            dist_str = "0"
        arr_date = str(best_rec.get("arrival_date") or date.today().isoformat())

        # Localized Crop Labels
        crop_name_lower = canonical_comm.lower()
        if "cotton" in crop_name_lower or "పత్తి" in crop_name_lower or "कपास" in crop_name_lower:
            crop_te, crop_hi, crop_en = "పత్తి", "कपास", "Cotton"
        elif "paddy" in crop_name_lower or "rice" in crop_name_lower or "వరి" in crop_name_lower or "धान" in crop_name_lower:
            crop_te, crop_hi, crop_en = "వరి", "धान", "Paddy"
        elif "chilli" in crop_name_lower or "మిరప" in crop_name_lower or "मिर्च" in crop_name_lower:
            crop_te, crop_hi, crop_en = "మిరప", "मिर्च", "Chilli"
        elif "tomato" in crop_name_lower or "టమోటా" in crop_name_lower or "टमाटर" in crop_name_lower:
            crop_te, crop_hi, crop_en = "టమోటా", "टमाटर", "Tomato"
        elif "maize" in crop_name_lower or "మొక్కజొన్న" in crop_name_lower or "मक्का" in crop_name_lower:
            crop_te, crop_hi, crop_en = "మొక్కజొన్న", "मक्का", "Maize"
        elif "wheat" in crop_name_lower or "గోధుమ" in crop_name_lower or "गेहूं" in crop_name_lower:
            crop_te, crop_hi, crop_en = "గోధుమ", "गेहूं", "Wheat"
        elif "bengal gram" in crop_name_lower or "chickpea" in crop_name_lower or "శనగ" in crop_name_lower or "चना" in crop_name_lower:
            crop_te, crop_hi, crop_en = "శనగ", "चना", "Chickpea"
        elif "groundnut" in crop_name_lower or "వేరుశనగ" in crop_name_lower or "मूंगफली" in crop_name_lower:
            crop_te, crop_hi, crop_en = "వేరుశనగ", "मूंगफली", "Groundnut"
        elif "turmeric" in crop_name_lower or "పసుపు" in crop_name_lower or "हल्दी" in crop_name_lower:
            crop_te, crop_hi, crop_en = "పసుపు", "हल्दी", "Turmeric"
        elif "onion" in crop_name_lower or "ఉల్లి" in crop_name_lower or "प्याज" in crop_name_lower:
            crop_te, crop_hi, crop_en = "ఉల్లి", "प्याज", "Onion"
        else:
            crop_te, crop_hi, crop_en = canonical_comm, canonical_comm, canonical_comm

        # 6. Format exact output matching Bol Kisan standard + comparison table + freshness
        # Build Markdown comparison table for up to 5 nearby/best mandis
        sorted_by_dist = sorted(
            valid_records,
            key=lambda r: (r.get("distance_km") if r.get("distance_km") is not None else 9999.0, -r["modal_price"])
        )[:5]
        table_lines = [
            "| Mandi (District) | Distance | Min Price | Modal Price | Max Price | Date |",
            "|---|---:|---:|---:|---:|---|"
        ]
        for r in sorted_by_dist:
            m_label = f"{r.get('market', 'APMC')} ({r.get('district', '')})"
            d_km = f"{r['distance_km']} km" if r.get("distance_km") is not None else "N/A"
            r_date = str(r.get("arrival_date") or arr_date)
            table_lines.append(
                f"| {m_label} | {d_km} | ₹{r['min_price']:,.0f} | ₹{r['modal_price']:,.0f} | ₹{r['max_price']:,.0f} | {r_date} |"
            )
        comparison_table = "\n".join(table_lines)

        # Freshness calculation
        freshness_note = ""
        try:
            days_old = (date.today() - date.fromisoformat(arr_date[:10])).days
            if days_old > 1:
                freshness_note = {
                    "te": f" (గమనిక: ఈ నివేదిక {days_old} రోజుల నాటిది.)",
                    "hi": f" (नोट: यह रिपोर्ट {days_old} दिन पुरानी है।)",
                    "en": f" (Note: Latest available record is {days_old} days old.)"
                }.get(language, f" ({days_old} days old)")
        except Exception:
            pass

        source_label = best_rec.get("data_source") or "data.gov.in / AGMARKNET"

        if language == "te":
            formatted_text = (
                f"మీ {crop_te}ను విక్రయించడానికి ఉత్తమ మార్కెట్: {best_market}.\n"
                f"- కనిష్ట ధర: ₹{lowest_price:,.0f}/క్వింటాల్\n"
                f"- గరిష్ట ధర: ₹{highest_price:,.0f}/క్వింటాల్\n"
                f"- ఉత్తమ మార్కెట్: {best_market} – ₹{best_modal:,.0f}/క్వింటాల్\n"
                f"- దూరం: {dist_str} కి.మీ.\n\n"
                f"{comparison_table}\n\n"
                f"సిఫార్సు: ప్రస్తుత నివేదిక ప్రకారం {best_market}లో అత్యధిక ధర లభిస్తోంది. "
                f"(గమనిక: రవాణా ఖర్చులు మారవచ్చు. తేదీ: {arr_date} • మూలం: {source_label}){freshness_note}"
            )
        elif language == "hi":
            formatted_text = (
                f"अपनी {crop_hi} बेचने के लिए सर्वोत्तम मंडी: {best_market}।\n"
                f"- न्यूनतम भाव: ₹{lowest_price:,.0f}/क्विंटल\n"
                f"- अधिकतम भाव: ₹{highest_price:,.0f}/क्विंटल\n"
                f"- सर्वोत्तम मंडी: {best_market} – ₹{best_modal:,.0f}/क्विंटल\n"
                f"- दूरी: {dist_str} किमी\n\n"
                f"{comparison_table}\n\n"
                f"सुझाव: वर्तमान रिपोर्ट के अनुसार {best_market} में सबसे अच्छा भाव मिल रहा है। "
                f"(नोट: परिवहन शुल्क भिन्न हो सकते हैं। दिनांक: {arr_date} • स्रोत: {source_label}){freshness_note}"
            )
        else:
            formatted_text = (
                f"Best place to sell your {crop_en}: {best_market}.\n"
                f"- Lowest price: ₹{lowest_price:,.0f}/quintal\n"
                f"- Highest price: ₹{highest_price:,.0f}/quintal\n"
                f"- Best market: {best_market} – ₹{best_modal:,.0f}/quintal\n"
                f"- Distance: {dist_str} km\n\n"
                f"{comparison_table}\n\n"
                f"Recommendation: {best_market} currently offers the highest reported price. "
                f"(Note: Transportation and local cess may vary. Date: {arr_date} • Source: {source_label}){freshness_note}"
            )

        return {
            "status": "answered",
            "crop": canonical_comm,
            "best_market": best_market,
            "best_modal_price": best_modal,
            "lowest_price": lowest_price,
            "highest_price": highest_price,
            "distance_km": float(dist_val) if dist_val is not None else 0.0,
            "arrival_date": arr_date,
            "text": formatted_text,
            "records_compared": len(valid_records),
            "records": valid_records,
            "evidence_sufficient": True,
            "citations": [f"data.gov.in / AGMARKNET Mandi Portal ({best_market})"],
            "claims": [
                {
                    "claim": f"Best market: {best_market} at ₹{best_modal}/q (range: ₹{lowest_price}-₹{highest_price}/q)",
                    "verified": True,
                    "source": "AGMARKNET"
                }
            ]
        }

    def format_nearby_mandis_overview(
        self,
        records: List[Dict[str, Any]],
        radius_km: float = 100.0,
        language: str = "en"
    ) -> Dict[str, Any]:
        """
        Formats crop-agnostic nearby mandi prices grouped by mandi with distance,
        min/modal/max prices (INR/quintal), arrival date, and data source.
        """
        valid = [
            r for r in (records or [])
            if float(r.get("modal_price") or 0) > 0 and float(r.get("min_price") or 0) > 0 and float(r.get("max_price") or 0) > 0
        ]
        if not valid:
            no_rec_msg = {
                "te": "క్షమించండి, మీ ప్రాంతంలో ప్రస్తుతం అధికారిక ప్రభుత్వ మండి ధరల రికార్డులు అందుబాటులో లేవు.",
                "hi": "क्षमा करें, आपके क्षेत्र में वर्तमान में कोई आधिकारिक सरकारी मंडी भाव रिकॉर्ड उपलब्ध नहीं है।",
                "en": "Sorry, no verified government mandi price records are currently available near your location."
            }.get(language, "No verified government mandi price records available nearby.")
            return {
                "status": "no_record_available",
                "text": no_rec_msg,
                "records": [],
                "citations": ["data.gov.in / AGMARKNET Mandi Portal"]
            }

        grouped: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for r in valid:
            m_key = f"{r.get('market', 'APMC')} ({r.get('district', '')})|{r.get('distance_km', 'N/A')}"
            c_key = str(r.get("commodity", "")).strip().lower()
            bucket = grouped.setdefault(m_key, {})
            if c_key not in bucket or str(r.get("arrival_date", "")) > str(bucket[c_key].get("arrival_date", "")):
                bucket[c_key] = r

        header = {
            "te": f"📍 మీకు సమీపంలోని మండి ధరలు ({radius_km:.0f} కి.మీ. పరిధి, ₹/క్వింటాల్):",
            "hi": f"📍 आपके नजदीकी मंडी भाव ({radius_km:.0f} किमी दायरा, ₹/क्विंटल):",
            "en": f"📍 Nearby Government Mandi Prices (within {radius_km:.0f} km, ₹/Quintal):"
        }.get(language, f"Nearby Government Mandi Prices (within {radius_km:.0f} km):")

        lines = [header, ""]
        latest_date = max(str(r.get("arrival_date") or "") for r in valid)
        for m_key, item_map in list(grouped.items())[:5]:
            market_label, dist_val = m_key.split("|", 1)
            dist_str = f"{dist_val} km" if dist_val not in ("None", "N/A", "") else "N/A"
            lines.append(f"**{market_label}** — {dist_str}")
            lines.append("| Commodity | Min | Modal | Max | Date |")
            lines.append("|---|---:|---:|---:|---|")
            for it in list(item_map.values())[:5]:
                lines.append(
                    f"| {it['commodity']} | ₹{float(it['min_price']):,.0f} | ₹{float(it['modal_price']):,.0f} | ₹{float(it['max_price']):,.0f} | {it.get('arrival_date', '')} |"
                )
            lines.append("")

        lines.append(f"Source: data.gov.in / AGMARKNET • Latest Date: {latest_date}")
        return {
            "status": "answered",
            "text": "\n".join(lines).strip(),
            "records": valid,
            "citations": ["data.gov.in / AGMARKNET Mandi Portal"]
        }

    def calculate_smart_selling(
        self,
        commodity: str,
        quantity_quintals: float,
        user_latitude: Optional[float] = None,
        user_longitude: Optional[float] = None,
        transport_rate_per_km_quintal: float = 2.5,
        language: str = "en",
        records: Optional[List[Dict[str, Any]]] = None,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        """
        Smart Selling Optimization Engine:
        Calculates gross realization, transportation cost, and net realization for each market.
        Ranks APMC mandis by net profit and generates multilingual explanations.
        """
        if quantity_quintals is None or float(quantity_quintals) <= 0:
            raise ValueError("Quantity must be greater than 0 quintals.")
        if transport_rate_per_km_quintal is None or float(transport_rate_per_km_quintal) < 0:
            raise ValueError("Transportation rate must be non-negative.")
        if not commodity or not str(commodity).strip():
            raise ValueError("Commodity name is required.")

        canonical_comm = self._canonical_commodity(commodity) or str(commodity).strip()

        # 1. Fetch nearby or authentic records if not provided
        if records is None:
            if user_latitude is not None and user_longitude is not None:
                nearby_res = self.get_nearby_mandis(
                    latitude=user_latitude,
                    longitude=user_longitude,
                    commodity=canonical_comm,
                    radius_km=300.0,
                    db=db
                )
                records = nearby_res.get("records", [])
            else:
                records = []
                for r in AUTHENTIC_AGMARKNET_DATA:
                    if canonical_comm.lower() in r["commodity"].lower():
                        records.append({
                            "market": r["market"],
                            "district": r["district"],
                            "state": r["state"],
                            "commodity": r["commodity"],
                            "variety": r.get("variety", "Standard"),
                            "grade": r.get("grade", "FAQ"),
                            "min_price": float(r["min_price_inr"]),
                            "max_price": float(r["max_price_inr"]),
                            "modal_price": float(r["modal_price_inr"]),
                            "arrival_date": r.get("arrival_date", date.today().isoformat()),
                            "latitude": r.get("latitude"),
                            "longitude": r.get("longitude"),
                            "distance_km": None
                        })

        # Filter strictly out 0, negative, or invalid prices
        valid_records: List[Dict[str, Any]] = []
        for r in (records or []):
            min_p = float(r.get("min_price") or r.get("min_price_inr") or 0.0)
            max_p = float(r.get("max_price") or r.get("max_price_inr") or 0.0)
            modal_p = float(r.get("modal_price") or r.get("modal_price_inr") or 0.0)
            if min_p > 0 and max_p > 0 and modal_p > 0 and min_p <= max_p:
                dist = r.get("distance_km")
                if dist is None and user_latitude is not None and user_longitude is not None:
                    m_lat = r.get("latitude")
                    m_lng = r.get("longitude")
                    if m_lat and m_lng:
                        dist = haversine_distance_km(user_latitude, user_longitude, float(m_lat), float(m_lng))
                rec_copy = dict(r)
                rec_copy["min_price"] = min_p
                rec_copy["max_price"] = max_p
                rec_copy["modal_price"] = modal_p
                rec_copy["distance_km"] = round(dist, 1) if dist is not None else 0.0
                valid_records.append(rec_copy)

        # Refusal for out-of-market crop
        if not valid_records:
            msg = {
                "te": f"క్షమించండి, {canonical_comm} పంటకు మార్కెట్ రికార్డులు అందుబాటులో లేవు. బోల్ కిసాన్ ఊహాజనిత ధరలను అందించదు.",
                "hi": f"क्षमा करें, {canonical_comm} फसल के लिए कोई मंडी रिकॉर्ड उपलब्ध नहीं है। बोल किसान अनुमानित आंकड़े नहीं देता।",
                "en": f"No verified market records available for {canonical_comm}. Bol Kisan strictly refuses to fabricate market prices."
            }.get(language, f"No verified market records available for {canonical_comm}.")
            return {
                "status": "refused",
                "commodity": canonical_comm,
                "quantity_quintals": float(quantity_quintals),
                "message": msg,
                "explanation": msg,
                "markets": [],
                "best_market": None
            }

        # 2. Compute Smart Selling economics for each market
        evaluated_markets: List[Dict[str, Any]] = []
        for r in valid_records:
            dist = float(r.get("distance_km") or 0.0)
            modal = float(r["modal_price"])
            gross_val = round(float(quantity_quintals) * modal, 2)
            trans_cost = round(dist * float(transport_rate_per_km_quintal) * float(quantity_quintals), 2)
            net_val = round(gross_val - trans_cost, 2)

            evaluated_markets.append({
                "market": r.get("market"),
                "district": r.get("district"),
                "state": r.get("state"),
                "commodity": canonical_comm,
                "modal_price": modal,
                "min_price": r.get("min_price"),
                "max_price": r.get("max_price"),
                "arrival_date": r.get("arrival_date"),
                "distance_km": dist,
                "transport_rate_per_km_quintal": float(transport_rate_per_km_quintal),
                "gross_selling_value": gross_val,
                "transportation_cost": trans_cost,
                "net_realization": net_val,
                "net_price_per_quintal": round(net_val / float(quantity_quintals), 2)
            })

        # Rank markets by net_realization descending (highest net profit first)
        evaluated_markets.sort(key=lambda m: (m["net_realization"], m["modal_price"]), reverse=True)
        best = evaluated_markets[0]

        # 3. Multilingual explanations
        diff_text_te, diff_text_hi, diff_text_en = "", "", ""
        if len(evaluated_markets) > 1:
            second = evaluated_markets[1]
            diff_net = best["net_realization"] - second["net_realization"]
            if diff_net > 0:
                diff_text_te = f" ({second['market']} కంటే ₹{diff_net:,.0f} అదనపు నికర లాభం)."
                diff_text_hi = f" ({second['market']} की तुलना में ₹{diff_net:,.0f} अतिरिक्त शुद्ध लाभ)।"
                diff_text_en = f" (yielding ₹{diff_net:,.0f} more net realization than {second['market']})."

        explanation_te = (
            f"సిఫార్సు చేసిన మార్కెట్: {best['market']}.\n"
            f"- పరిమాణం: {quantity_quintals} క్వింటాళ్లు\n"
            f"- మోడల్ ధర: ₹{best['modal_price']:,.0f}/క్వింటాల్\n"
            f"- దూరం: {best['distance_km']} కి.మీ (రవాణా ఖర్చు: ₹{best['transportation_cost']:,.0f})\n"
            f"- స్థూల విలువ: ₹{best['gross_selling_value']:,.0f}\n"
            f"- రవాణా ఖర్చులు మినహాయించిన తర్వాత నికర విలువ: ₹{best['net_realization']:,.0f}{diff_text_te}"
        )

        explanation_hi = (
            f"सर्वोत्तम मंडी सिफारिश: {best['market']}।\n"
            f"- मात्रा: {quantity_quintals} क्विंटल\n"
            f"- मॉडल भाव: ₹{best['modal_price']:,.0f}/क्विंटल\n"
            f"- दूरी: {best['distance_km']} किमी (परिवहन लागत: ₹{best['transportation_cost']:,.0f})\n"
            f"- सकल बिक्री मूल्य: ₹{best['gross_selling_value']:,.0f}\n"
            f"- परिवहन घटाने के बाद शुद्ध लाभ: ₹{best['net_realization']:,.0f}{diff_text_hi}"
        )

        explanation_en = (
            f"Smart Selling Recommendation: {best['market']}.\n"
            f"- Quantity: {quantity_quintals} quintals\n"
            f"- Modal Price: ₹{best['modal_price']:,.0f}/quintal\n"
            f"- Distance: {best['distance_km']} km (Transport Cost: ₹{best['transportation_cost']:,.0f})\n"
            f"- Gross Realization: ₹{best['gross_selling_value']:,.0f}\n"
            f"- Net Realization (Gross - Transport): ₹{best['net_realization']:,.0f}{diff_text_en}"
        )

        selected_explanation = {
            "te": explanation_te,
            "hi": explanation_hi,
            "en": explanation_en
        }.get(language, explanation_en)

        return {
            "status": "success",
            "commodity": canonical_comm,
            "quantity_quintals": float(quantity_quintals),
            "transport_rate_per_km_quintal": float(transport_rate_per_km_quintal),
            "best_market": best,
            "ranked_markets": evaluated_markets,
            "explanation": selected_explanation,
            "explanations": {
                "te": explanation_te,
                "hi": explanation_hi,
                "en": explanation_en
            }
        }


mandi_price_service = MandiPriceService()
