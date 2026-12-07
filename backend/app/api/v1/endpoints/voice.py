import hashlib
import uuid
import re
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import User, AgriculturalTicket, TicketMessage, Crop
from app.core.security import get_current_user_payload
from app.safety.safety_gate import safety_gate
from app.ai.gemini_service import gemini_service
from app.ai.rag_service import rag_service

from app.ai.query_understanding import QueryUnderstanding

router = APIRouter()

class VoiceQueryRequest(BaseModel):
    query_text: str
    language: Optional[str] = None # 'te', 'hi', 'en', or auto-detected
    crop_name: Optional[str] = None # Optional confirmed/inferred crop
    pest_or_disease: Optional[str] = None
    chemical_mentioned: Optional[str] = None
    conversation_history: Optional[List[Dict[str, Any]]] = None # Multi-turn conversation context
    state: Optional[str] = "Telangana"
    district: Optional[str] = "Warangal"
    mandal: Optional[str] = "Geesugonda"
    latitude: Optional[float] = None
    longitude: Optional[float] = None

MANDI_DISTRICT_PATTERNS = [
    ("Warangal", ["warangal", "వరంగల్", "वारंगल"]),
    ("Adilabad", ["adilabad", "అదిలాబాద్", "ఆదిలాబాద్", "आदिलाबाद"]),
    ("Khammam", ["khammam", "ఖమ్మం", "खम्मम"]),
    ("Suryapet", ["suryapet", "సూర్యాపేట", "सूर्యాपेट"]),
    ("Nizamabad", ["nizamabad", "నిజామాబాద్", "निजामाबाद"]),
    ("Karimnagar", ["karimnagar", "కరీంనగర్", "करीमनगर"]),
    ("Nalgonda", ["nalgonda", "నల్గొండ", "నల్లగొండ", "नलगोंडा"]),
    ("Mahbubnagar", ["mahbubnagar", "మహబూబ్ నగర్", "महबूबनगर"]),
    ("Guntur", ["guntur", "గుంటూరు", "गुंटूर"]),
    ("Kurnool", ["kurnool", "కర్నూలు", "కర్నూల్", "कर्नूल"]),
    ("Krishna", ["krishna", "కృష్ణా", "కృష్ణ"]),
    ("Anantapur", ["anantapur", "అనంతపురం", "अनंतपुर"]),
    ("Tirupati", ["tirupati", "తిరుపతి", "तिरुपति"]),
]

MANDI_COMMODITY_PATTERNS = [
    ("Cotton", ["cotton", "kapas", "patti", "pratti", "పత్తి", "ప్రత్తి", "కపాస్", "कपास"]),
    ("Paddy", ["paddy", "rice", "vari", "dhan", "వరి", "ధాన్యం", "వరిపంట", "వడ్లు", "धान", "चावल"]),
    ("Chilli", ["chilli", "chili", "mirchi", "mirapa", "మిరప", "మిర్చి", "మిరపకాయ", "मिर्च", "मिर्ची"]),
    ("Tomato", ["tomato", "tamatar", "టమోటా", "టమాటా", "टमाटर"]),
    ("Maize", ["maize", "corn", "makka", "mokkajonna", "మొక్కజొన్న", "మక్క", "मक्का", "मक्के"]),
    ("Wheat", ["wheat", "gehun", "godhumalu", "గోధుమ", "గేహూ", "गेहूं"]),
    ("Soybean", ["soybean", "soya", "సోయాబీన్", "సోయా", "सोयाबीन"]),
    ("Chickpea", ["chickpea", "bengal gram", "chana", "senagalu", "శనగ", "చన", "चना"]),
    ("Groundnut", ["groundnut", "peanut", "palli", "వేరుశనగ", "పల్లీ", "मूंगफली"]),
    ("Turmeric", ["turmeric", "pasupu", "haldi", "పసుపు", "हल्दी"]),
    ("Onion", ["onion", "ulli", "pyaz", "ఉల్లి", "ఉల్లిపాయ", "प्याज"]),
]

def extract_mandi_entities(query: str, fallback_district: Optional[str] = None, fallback_crop: Optional[str] = None) -> Tuple[Optional[str], Optional[str]]:
    import re
    q_lower = query.lower()
    detected_crop = fallback_crop
    if not detected_crop:
        for canonical_crop, keywords in MANDI_COMMODITY_PATTERNS:
            for kw in keywords:
                if ord(kw[0]) > 127:
                    if kw in q_lower:
                        detected_crop = canonical_crop
                        break
                else:
                    if re.search(r"\b" + re.escape(kw) + r"\b", q_lower):
                        detected_crop = canonical_crop
                        break
            if detected_crop:
                break

    detected_district = None
    for canonical_dist, keywords in MANDI_DISTRICT_PATTERNS:
        for kw in keywords:
            if ord(kw[0]) > 127:
                if kw in q_lower:
                    detected_district = canonical_dist
                    break
            else:
                if re.search(r"\b" + re.escape(kw) + r"\b", q_lower):
                    detected_district = canonical_dist
                    break
        if detected_district:
            break

    if not detected_district:
        detected_district = fallback_district

    return detected_crop, detected_district


@router.post("/query")
async def process_voice_query(
    payload: VoiceQueryRequest,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    """
    Core Voice & Agricultural Conversational Query Processing Pipeline.
    Strictly enforces: NEVER GENERATE UNSUPPORTED AGRICULTURAL ADVICE.
    """
    user_id = current_user.get("sub")
    query_text = payload.query_text
    lang = payload.language or QueryUnderstanding.detect_language(query_text)

    # Contextual Farmer Profile Injection
    user = db.query(User).filter(User.id == user_id).first() if user_id else None
    farmer_prof = user.farmer_profile if user else None

    # Step 0: Intelligent Query Understanding & Entity Extraction with Conversation Context
    canonical_input_crop = QueryUnderstanding.canonical_crop(payload.crop_name)
    analysis = QueryUnderstanding.analyze_query(
        query_text,
        context_crop=canonical_input_crop,
        conversation_history=payload.conversation_history
    )
    crop = analysis.get("crop")
    crop_source = analysis.get("crop_source", "unknown")
    target_entity = payload.pest_or_disease or analysis.get("target_entity")

    # If crop not in query or payload, inject saved crop from profile
    profile_crops = []
    if farmer_prof:
        if hasattr(farmer_prof, "crops") and farmer_prof.crops:
            if isinstance(farmer_prof.crops, list):
                profile_crops.extend([c for c in farmer_prof.crops if c])
            elif isinstance(farmer_prof.crops, str):
                profile_crops.append(farmer_prof.crops)
        if not profile_crops and hasattr(farmer_prof, "crops_data") and farmer_prof.crops_data:
            if isinstance(farmer_prof.crops_data, list):
                for c in farmer_prof.crops_data:
                    c_name = c.get("crop_name") or c.get("name") if isinstance(c, dict) else str(c)
                    if c_name:
                        profile_crops.append(c_name)

    if not crop and profile_crops and not analysis.get("is_general_agronomy", False):
        for c_cand in profile_crops:
            if isinstance(c_cand, dict):
                c_str = c_cand.get("crop_name") or c_cand.get("name") or c_cand.get("crop")
            else:
                c_str = str(c_cand) if c_cand else None
            if not c_str:
                continue
            saved_crop = QueryUnderstanding.canonical_crop(c_str)
            if saved_crop:
                crop = saved_crop
                crop_source = "farmer_profile"
                analysis["crop"] = crop
                analysis["crop_source"] = "farmer_profile"
                analysis["is_ambiguous"] = False
                analysis["clarification_prompt"] = None
                break

    farmer_context = None
    if farmer_prof:
        prev_crop = None
        if isinstance(farmer_prof.crops_data, list):
            for c_item in farmer_prof.crops_data:
                if isinstance(c_item, dict) and c_item.get("previous_crop"):
                    prev_crop = c_item.get("previous_crop")
                    break
        farmer_context = {
            "crops": profile_crops,
            "crop": crop or (profile_crops[0] if profile_crops else None),
            "growth_stage": analysis.get("growth_stage"),
            "previous_crop": prev_crop,
            "soil_type": farmer_prof.soil_type,
            "irrigation_source": farmer_prof.irrigation_source,
            "land_size_acres": float(farmer_prof.land_size_acres) if farmer_prof.land_size_acres else None,
            "district": farmer_prof.district,
            "state": farmer_prof.state,
            "mandal": farmer_prof.mandal,
            "village": farmer_prof.village,
            "latitude": farmer_prof.last_latitude,
            "longitude": farmer_prof.last_longitude
        }

    # If query is for general crop selection / planning, do not trigger missing-crop ambiguity
    is_crop_selection = any(phrase in query_text.lower() for phrase in [
        "which crop", "what crop", "suggest crop", "crop to grow", "grow crop",
        "crops should i", "crops can i", "crop suitability", "suitable crop", "best crop",
        "ఏ పంట", "పంట వేయాలి", "ఏ పంటలు", "పంట సూచన", "ఏ పంట మంచిది",
        "कौन सी फसल", "फसल उगानी", "फसल बोएं", "फसल सुझाव", "उपयुक्त फसल"
    ])
    if is_crop_selection:
        analysis["is_ambiguous"] = False
        analysis["clarification_prompt"] = None

    # Ambiguity Gate: If farmer query requires a specific crop but none is identifiable
    if analysis.get("is_ambiguous") and analysis.get("clarification_prompt"):
        clarification_msg = analysis["clarification_prompt"]
        return {
            "status": "needs_clarification",
            "is_safe": True,
            "is_fallback": False,
            "response_text": clarification_msg,
            "language": lang,
            "crop_identified": None,
            "crop_source": "unknown",
            "is_ambiguous": True,
            "clarification_prompt": clarification_msg,
            "topic_identified": analysis.get("intent"),
            "model_used": "conversational-coordinator",
            "provider": "query-understanding",
            "citations": [],
            "warnings": [],
            "follow_up_suggestions": [
                "పత్తి (Cotton)" if lang == "te" else ("कपास (Cotton)" if lang == "hi" else "Cotton"),
                "వరి (Rice)" if lang == "te" else ("धान (Rice)" if lang == "hi" else "Rice / Paddy"),
                "మిరప (Chilli)" if lang == "te" else ("मिर्च (Chilli)" if lang == "hi" else "Chilli"),
                "టమోటా (Tomato)" if lang == "te" else ("टमाटर (Tomato)" if lang == "hi" else "Tomato")
            ]
        }

    # Step 1: Deterministic Safety Gate Evaluation
    safety_decision, meta = safety_gate.evaluate_query(
        query_text=query_text,
        crop=crop,
        pest_or_disease=target_entity,
        chemical=payload.chemical_mentioned
    )

    # Step 2: If Safety Gate identifies missing, ambiguous, or unapproved chemical usage -> AUTO ESCALATE
    if safety_decision.needs_escalation:
        ticket_num = f"ESC-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        crop_obj = None
        if crop:
            crop_obj = db.query(Crop).filter(
                (func.lower(Crop.name_en) == crop.lower()) |
                (func.lower(Crop.name_te) == crop.lower()) |
                (func.lower(Crop.name_hi) == crop.lower())
            ).first()

        ticket = AgriculturalTicket(
            ticket_number=ticket_num,
            farmer_id=user_id,
            crop_id=crop_obj.id if crop_obj else None,
            state=payload.state or "Telangana",
            district=payload.district or "Warangal",
            mandal=payload.mandal or "Geesugonda",
            status="PENDING",
            priority="high",
            escalation_reason=safety_decision.escalation_reason or "Chemical safety ambiguity",
            original_question_transcript=query_text
        )
        db.add(ticket)
        db.flush()

        ticket_msg = TicketMessage(
            ticket_id=ticket.id,
            sender_id=user_id,
            msg_type="text",
            content=query_text
        )
        db.add(ticket_msg)
        db.commit()
        db.refresh(ticket)

        # Generate localized warning response for farmer
        if lang == "te":
            msg = (
                f"⚠️ భద్రతా హెచ్చరిక: మీరు అడిగిన రసాయన మోతాదు ధృవీకరించబడలేదు. "
                f"తప్పుడు మోతాదు పంటకు నష్టం కలిగిస్తుంది. "
                f"మీ ప్రశ్న వ్యవసాయ విస్తరణ అధికారికి (MAO) పంపబడింది. "
                f"టికెట్ సంఖ్య: {ticket_num}."
            )
        elif lang == "hi":
            msg = (
                f"⚠️ सुरक्षा चेतावनी: आपके द्वारा पूछी गई रासायनिक मात्रा CIBRC द्वारा सत्यापित नहीं है। "
                f"गलत मात्रा से फसल खराब हो सकती है। "
                f"आपका प्रश्न मंडल कृषि अधिकारी को भेज दिया गया है। "
                f"टिकट संख्या: {ticket_num}."
            )
        else:
            msg = (
                f"⚠️ Safety Warning: Chemical treatment for this query cannot be verified in official CIBRC records. "
                f"To prevent crop burn or toxic poisoning, this question has been escalated to your Mandal Extension Officer. "
                f"Ticket Number: {ticket_num}."
            )

        return {
            "status": "escalated",
            "is_safe": False,
            "response_text": msg,
            "ticket_number": ticket_num,
            "ticket_id": ticket.id,
            "reason": safety_decision.escalation_reason,
            "warnings": safety_decision.warnings,
            "source_citation": "CIBRC National Regulatory Database"
        }

    # Step 2.5: Grounded Mandi Market Price Query Pipeline (Zero Hallucination Protocol)
    is_mandi_intent = analysis.get("intent") == "mandi_market" or any(
        re.search(rf"(?:^|\s|[.,?!]){re.escape(kw)}(?:$|\s|[.,?!])", query_text.lower())
        for kw in [
            "price", "mandi", "market", "rate", "modal", "msp", "quintal", "sell", "selling", "nearby",
            "ధర", "రేటు", "మార్కెట్", "మండి", "క్వింటాల్", "మద్దతు ధర", "అమ్ముకోవాలి", "అమ్మాలి", "విక్రయించడానికి", "ఎక్కడ",
            "भाव", "मंडी", "दाम", "बाजार", "क्विंटल", "एमएसपी", "कहाँ बेचूं", "कहा बेचू", "कहाँ बेचे", "कहा बेचे", "बेचना"
        ]
    ) or any(
        phrase in query_text.lower() for phrase in [
            "where can i sell", "where to sell", "which mandi", "which market", "best place to sell", "where should i sell",
            "best price", "sell my", "sell cotton", "sell paddy", "sell chilli",
            "ఎక్కడ అమ్ముకోవాలి", "ఎక్కడ విక్రయించాలి", "ఎక్కువ ధర ఎక్కడ", "ఉత్తమ మార్కెట్", "మంచి ధర",
            "कहाँ बेचूं", "कहाँ बेचना", "सबसे अच्छी मंडी", "कहाँ अच्छा भाव", "कहाँ ज्यादा भाव"
        ]
    )
    if is_mandi_intent:
        from app.services.mandi_price_service import mandi_price_service
        from app.integrations.mandi import mandi_service
        from app.services.mandi_location_service import resolve_mandi_coordinates

        # Extract crop strictly from the query (or explicit payload.crop_name if it wasn't just injected from profile)
        explicit_query_crop, query_district = extract_mandi_entities(
            query=query_text,
            fallback_district=None,
            fallback_crop=None
        )
        target_crop = (
            explicit_query_crop
            or (QueryUnderstanding.canonical_crop(payload.crop_name) if payload.crop_name else None)
            or (analysis.get("crop") if analysis.get("crop_source") == "history_inferred" else None)
        )
        target_district = query_district or payload.district

        # Determine Coordinates: GPS payload > saved farmer profile > explicit district centroid
        lat = payload.latitude
        lng = payload.longitude

        if lat is None or lng is None:
            user = db.query(User).filter_by(id=user_id).first() if user_id else None
            if user and user.farmer_profile:
                lat = user.farmer_profile.last_latitude
                lng = user.farmer_profile.last_longitude
                if not target_district and user.farmer_profile.district:
                    target_district = user.farmer_profile.district

        if (lat is None or lng is None) and target_district:
            lat, lng = resolve_mandi_coordinates(target_district, target_district, payload.state or "Telangana")

        # Never invent location if GPS, saved profile location, and district are all missing
        if lat is None or lng is None:
            ask_loc_msg = {
                "te": "మీ సమీప మండి ధరలను చూపించడానికి దయచేసి మీ గ్రామం, పట్టణం, జిల్లా లేదా పిన్‌కోడ్ చెప్పండి (లేదా లొకేషన్ అనుమతి ఇవ్వండి).",
                "hi": "आपके नजदीकी मंडी भाव दिखाने के लिए कृपया अपना गांव, शहर, जिला या पिन कोड बताएं (या लोकेशन अनुमति दें)।",
                "en": "To show nearby mandi prices, please share your village, town, district, or PIN code (or enable location access)."
            }.get(lang, "Please share your village, district, or PIN code to find nearby mandis.")
            return {
                "status": "needs_clarification",
                "is_safe": True,
                "is_fallback": False,
                "response_text": ask_loc_msg,
                "language": lang,
                "crop_identified": target_crop,
                "crop_source": "mandi_location_missing",
                "is_ambiguous": True,
                "clarification_prompt": ask_loc_msg,
                "topic_identified": "mandi_market",
                "model_used": "mandi-location-resolver",
                "provider": "mandi-service",
                "claims": [],
                "evidence_sufficient": False,
                "citations": [],
                "warnings": [],
                "follow_up_suggestions": ["Warangal", "Hyderabad", "Khammam", "Nizamabad"]
            }

        # Step 2.5a: Smart Selling Recommendation Engine for selling questions
        from app.services.smart_selling_service import smart_selling_service
        if smart_selling_service.is_selling_query(query_text):
            rec = smart_selling_service.get_recommendation(
                query=query_text,
                commodity=target_crop,
                latitude=lat,
                longitude=lng,
                language=lang,
                user_id=user_id,
                db=db
            )
            ans_text = rec["recommendation_text"]
            followups = []
            if lang == "te":
                followups = ["వరి మద్దతు ధర ఎంత?", "మిరప తాజా ధరలు చెప్పండి"]
            elif lang == "hi":
                followups = ["धान का एमएसपी कितना है?", "कपास का भाव कैसा रहेगा?"]
            else:
                followups = ["What is the official MSP rate?", "Check nearby mandi prices"]

            return {
                "status": "answered",
                "is_safe": True,
                "is_fallback": False,
                "response_text": ans_text,
                "language": lang,
                "crop_identified": rec.get("commodity", target_crop),
                "crop_source": "smart_selling_service",
                "is_ambiguous": False,
                "clarification_prompt": None,
                "topic_identified": "smart_selling_recommendation",
                "model_used": "smart-selling-recommendation-engine",
                "provider": "smart-selling-service",
                "claims": [],
                "evidence_sufficient": True,
                "citations": ["data.gov.in / AGMARKNET APMC Mandi Records"],
                "warnings": [],
                "follow_up_suggestions": followups,
                "recommendation_data": rec,
                "tts_playback_url": f"/api/v1/voice/tts-stream?text_hash={hashlib.sha256(ans_text.encode('utf-8')).hexdigest()[:16]}"
            }

        # Step 2.5b: Crop-agnostic nearby mandi prices when no crop was specified
        if not target_crop:
            nearby_all = mandi_price_service.get_nearby_mandis(
                latitude=lat,
                longitude=lng,
                radius_km=100.0,
                commodity=None,
                db=db
            )
            overview = mandi_price_service.format_nearby_mandis_overview(
                records=nearby_all.get("records", []),
                radius_km=nearby_all.get("radius_km", 100.0),
                language=lang
            )
            followups = (
                ["టమోటా ధర ఎంత?", "మిరప ధరలు చూపించు"] if lang == "te"
                else (["टमाटर का भाव क्या है?", "मिर्च मंडी भाव"] if lang == "hi"
                else ["Tomato prices near me", "Chilli prices near me", "Cotton prices near me"])
            )
            return {
                "status": overview.get("status", "answered"),
                "is_safe": True,
                "is_fallback": False,
                "response_text": overview["text"],
                "language": lang,
                "crop_identified": None,
                "crop_source": "nearby_mandi_overview",
                "is_ambiguous": False,
                "clarification_prompt": None,
                "topic_identified": "mandi_market",
                "model_used": "deterministic-mandi-overview",
                "provider": "mandi-service",
                "claims": [],
                "evidence_sufficient": overview.get("status") == "answered",
                "citations": overview.get("citations", ["data.gov.in / AGMARKNET Mandi Portal"]),
                "warnings": [],
                "follow_up_suggestions": followups
            }

        # Discover nearby mandis with authentic AGMARKNET / data.gov.in prices for target_crop
        nearby_data = mandi_price_service.get_nearby_mandis(
            latitude=lat,
            longitude=lng,
            commodity=target_crop,
            db=db
        )
        serialized_recs: List[Dict[str, Any]] = nearby_data.get("records", [])

        # If nearby returned empty, query DB advisory or baseline for fallback
        if not serialized_recs:
            db_records = mandi_price_service.query_db_for_advisory(
                db=db,
                commodity=target_crop,
                district=target_district
            )
            for r in db_records:
                if float(r.modal_price) > 0 and float(r.min_price) > 0 and float(r.max_price) > 0:
                    serialized_recs.append({
                        "market": r.market,
                        "district": r.district,
                        "state": r.state,
                        "commodity": r.commodity,
                        "variety": r.variety,
                        "grade": r.grade,
                        "arrival_date": r.arrival_date,
                        "min_price": float(r.min_price),
                        "max_price": float(r.max_price),
                        "modal_price": float(r.modal_price),
                        "distance_km": None
                    })

        # Synthesize structured mandi comparison & recommendation via gemini_service
        mandi_ai_result = await gemini_service.generate_mandi_response(
            query=query_text,
            mandi_records=serialized_recs,
            commodity=target_crop,
            district=target_district,
            language=lang,
            user_latitude=lat,
            user_longitude=lng
        )

        ans_text = mandi_ai_result["text"]
        is_success = mandi_ai_result.get("status") == "answered"

        followups = []
        if is_success:
            if lang == "te":
                followups = ["వరి మద్దతు ధర ఎంత?", "మిరప తాజా ధరలు చెప్పండి"]
            elif lang == "hi":
                followups = ["धान का एमएसपी कितना है?", "कपास का भाव कैसा रहेगा?"]
            else:
                followups = ["What is the official MSP rate?", "Check nearby mandi prices"]

        return {
            "status": mandi_ai_result.get("status", "answered"),
            "is_safe": True,
            "is_fallback": mandi_ai_result.get("is_fallback", False),
            "response_text": ans_text,
            "language": lang,
            "crop_identified": target_crop,
            "crop_source": "mandi_entity_extractor" if target_crop else crop_source,
            "is_ambiguous": False,
            "clarification_prompt": None,
            "topic_identified": "mandi_market",
            "model_used": mandi_ai_result.get("model_used", "deterministic-mandi-verifier"),
            "provider": "gemini-mandi-grounded" if mandi_ai_result.get("model_used") != "deterministic-mandi-verifier" else "data.gov.in-agmarknet",
            "claims": mandi_ai_result.get("claims", []),
            "evidence_sufficient": mandi_ai_result.get("evidence_sufficient", False),
            "citations": mandi_ai_result.get("citations", ["data.gov.in / AGMARKNET Mandi Portal"]),
            "warnings": [],
            "follow_up_suggestions": followups,
            "tts_playback_url": f"/api/v1/voice/tts-stream?text_hash={hashlib.sha256(ans_text.encode('utf-8')).hexdigest()[:16]}"
        }

    # Step 2.8: Unified Agricultural Decision Engine (Weather, Irrigation, Crop Planning, Spraying, Profit)
    from app.services.agricultural_decision_engine import agricultural_decision_engine
    agro_intent = agricultural_decision_engine.detect_agricultural_intent(query_text)
    if agro_intent in ["weather_inquiry", "irrigation_advice", "spray_advisory", "crop_planning", "crop_profit", "selling_decision"] and analysis.get("question_type") != "comparison":
        decision_result = await agricultural_decision_engine.process_decision_query(
            query_text=query_text,
            language=lang,
            crop_name=crop,
            latitude=payload.latitude,
            longitude=payload.longitude,
            district=payload.district,
            state=payload.state,
            farmer_profile_context=farmer_context,
            growth_stage=analysis.get("growth_stage"),
            conversation_history=payload.conversation_history,
            db=db
        )
        ans_text = decision_result["response_text"]
        return {
            "status": "answered",
            "is_safe": True,
            "is_fallback": False,
            "response_text": ans_text,
            "language": lang,
            "crop_identified": crop,
            "crop_source": "agricultural_decision_engine",
            "is_ambiguous": False,
            "clarification_prompt": None,
            "topic_identified": agro_intent,
            "model_used": "unified-agricultural-decision-engine",
            "provider": decision_result.get("citations", ["Bol Kisan Agricultural Intelligence System"])[0],
            "claims": [],
            "evidence_sufficient": True,
            "citations": decision_result.get("citations", ["Bol Kisan Agricultural Intelligence"]),
            "warnings": [],
            "follow_up_suggestions": decision_result.get("follow_up_suggestions", []),
            "tts_playback_url": f"/api/v1/voice/tts-stream?text_hash={hashlib.sha256(ans_text.encode('utf-8')).hexdigest()[:16]}"
        }

    # Step 3: Verified RAG Retrieval from 23 collections
    retrieved_chunks = rag_service.retrieve(
        query=query_text,
        crop=crop,
        growth_stage=analysis.get("growth_stage"),
        conversation_history=payload.conversation_history,
        top_k=3
    )

    safety_context = {
        "approved_product": safety_decision.approved_product,
        "citation": safety_decision.source_citation
    } if safety_decision.approved_product else None

    # Step 4: Synthesize via Gemini 3.8 Flash (or verified deterministic fallback)
    ai_result = await gemini_service.generate_agricultural_response(
        query=query_text,
        retrieved_contexts=retrieved_chunks,
        language=lang,
        safety_context=safety_context,
        query_analysis=analysis,
        conversation_history=payload.conversation_history,
        farmer_context=farmer_context
    )

    generated_text = ai_result["text"]

    # Step 5: Post-Generation Deterministic Safety Validation
    is_post_safe = safety_gate.validate_llm_response(generated_text, safety_decision)
    if not is_post_safe:
        # LLM hallucinated unapproved numbers -> Fallback directly to verified CIBRC database record
        p = safety_decision.approved_product
        if p and isinstance(p, dict):
            if lang == "te":
                generated_text = f"CIBRC అధికారిక మోతాదు: ఎకరాకు {p.get('dosage_per_acre')} ({p.get('dosage_per_hectare')}). {p.get('safety_precautions')}"
            elif lang == "hi":
                generated_text = f"CIBRC आधिकारिक मात्रा: प्रति एकड़ {p.get('dosage_per_acre')} ({p.get('dosage_per_hectare')})। {p.get('safety_precautions')}"
            else:
                generated_text = f"Official CIBRC Dosage: {p.get('dosage_per_acre')} ({p.get('dosage_per_hectare')}). {p.get('safety_precautions')}"
        else:
            if lang == "te":
                generated_text = "గమనిక: ఈ అంశానికి సంబంధించి నిర్దిష్ట CIBRC రసాయన మోతాదు ధృవీకరించబడలేదు. దయచేసి సమగ్ర సలహా కోసం స్థానిక వ్యవసాయ అధికారి (MAO) లేదా కృషి విజ్ఞాన కేంద్రాన్ని (KVK) సంప్రదించండి."
            elif lang == "hi":
                generated_text = "नोट: इस संदर्भ में कोई विशिष्ट CIBRC अनुमोदित रासायनिक मात्रा सत्यापित नहीं है। कृपया उचित मार्गदर्शन के लिए स्थानीय कृषि विस्तार अधिकारी या कृषि विज्ञान केंद्र (KVK) से संपर्क करें।"
            else:
                generated_text = "Note: No specific CIBRC approved chemical dosage is verified for this query. Please consult your local Agricultural Extension Officer or KVK for verified advice."

    # Clean all citation IDs and reference headers from farmer-facing response text
    generated_text = gemini_service._clean_response_text(generated_text)

    status_val = ai_result.get("status", "answered")
    if ai_result.get("escalation_required") and status_val == "answered":
        status_val = "insufficient_evidence"

    is_overall_safe = ai_result.get("is_safe", True) and is_post_safe

    return {
        "status": status_val,
        "is_safe": is_overall_safe,
        "is_fallback": ai_result.get("is_fallback", False),
        "fallback_reason": ai_result.get("fallback_reason"),
        "response_text": generated_text,
        "language": lang,
        "crop_identified": crop,
        "crop_source": crop_source,
        "profile_context_injected": bool(farmer_context),
        "farmer_context": farmer_context,
        "is_ambiguous": False,
        "clarification_prompt": None,
        "topic_identified": analysis.get("intent"),
        "model_used": ai_result.get("model"),
        "provider": ai_result.get("provider"),
        "claims": ai_result.get("claims", []),
        "evidence_sufficient": ai_result.get("evidence_sufficient", True),
        "citations": (
            list(dict.fromkeys(
                c.get("citation").strip()
                for c in retrieved_chunks
                if isinstance(c.get("citation"), str) and c.get("citation").strip()
            ))
            if retrieved_chunks
            else ([safety_decision.source_citation] if safety_decision.source_citation else [])
        ),
        "warnings": safety_decision.warnings,
        "follow_up_suggestions": ai_result.get("follow_up_suggestions") or gemini_service._generate_default_followups(crop, lang),
        "tts_playback_url": f"/api/v1/voice/tts-stream?text_hash={hashlib.sha256(generated_text.encode('utf-8')).hexdigest()[:16]}"
    }

@router.get("/tts-stream")
async def tts_stream(text_hash: Optional[str] = None):
    """
    Lightweight streaming/caching endpoint for TTS playback metadata.
    On mobile/device environments, voice synthesis runs directly via native on-device TTS.
    """
    return {
        "status": "available",
        "audio_stream": None,
        "mode": "on_device_tts_preferred",
        "text_hash": text_hash
    }
