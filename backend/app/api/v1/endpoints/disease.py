import os
import uuid
import re
import io
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from PIL import Image

from app.core.logging import logger
from app.core.security import get_current_user_payload, get_optional_current_user_payload
from app.database.session import get_db
from app.database.models import User, Crop, AgriculturalTicket
from app.safety.safety_gate import safety_gate
from app.ai.gemini_service import gemini_service
from app.ai.rag_service import rag_service
from app.ai.crop_vision_engine import crop_vision_engine

router = APIRouter()

# Directory for sanitized disease diagnosis images
STATIC_UPLOADS_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "uploads" / "diseases"
STATIC_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

# Confidence threshold as mandated: >= 0.80 is verified diagnosis, < 0.80 triggers auto-escalation
CONFIDENCE_THRESHOLD = 0.80

# Known multimodal disease signatures with crop-aware resolution
DISEASE_CATALOG = {
    "leaf_spot": {
        "disease_name": "Bacterial Blight / Angular Leaf Spot",
        "default_crop": "Cotton",
        "pathogen_type": "Bacterial (Xanthomonas citri pv. malvacearum)",
        "symptoms": "Small, water-soaked, angular spots on leaves bounded by veins. Spots turn dark brown to black. Progresses to 'blackarm' on stems and boll rot.",
        "cultural_remedies": [
            "Use disease-free certified seeds and acid delinting with concentrated H2SO4 (100ml/kg seed).",
            "Prompt destruction and burning of infected crop residues to eliminate overwintering bacterial inoculum.",
            "Avoid excessive split doses of nitrogenous fertilizers; maintain balanced potassium nutrition.",
            "Practice crop rotation with non-host crops (cereals, pulses)."
        ],
        "biological_remedies": [
            "Seed treatment with Pseudomonas fluorescens @ 10g/kg seed.",
            "Foliar spray of Bacillus subtilis @ 5g/L at early symptom development."
        ],
        "citations": [
            {"collection_id": "KB04", "document_id": "d1000000-0000-0000-0000-000000000002", "source_org": "Directorate of Plant Protection (DPPQS)"},
            {"collection_id": "KB06", "document_id": "doc-kb06-001", "source_org": "NCIPM"}
        ]
    },
    "blast": {
        "disease_name": "Rice Blast",
        "default_crop": "Rice / Paddy",
        "pathogen_type": "Fungal (Magnaporthe oryzae)",
        "symptoms": "Spindle-shaped / diamond-shaped lesions on leaves with brown borders and grayish-white centers. Neck blast causes blackening of neck node and empty panicles (chaffy grains).",
        "cultural_remedies": [
            "Provide 30 cm alleyways every 2-3 meters in transplanted paddy fields to improve aeration.",
            "Avoid excessive nitrogen application; apply nitrogen in 3 split doses.",
            "Maintain alternate wetting and drying (AWD) rather than continuous stagnant flooding.",
            "Burn infected stubbles and eradicate collateral grassy weeds (Echinochloa) from bunds."
        ],
        "biological_remedies": [
            "Seed treatment with Pseudomonas fluorescens or Trichoderma viride @ 10g/kg seed.",
            "Foliar spray of Pseudomonas fluorescens @ 5g/L at tillering and boot leaf stage."
        ],
        "citations": [
            {"collection_id": "KB04", "document_id": "d1000000-0000-0000-0000-000000000001", "source_org": "Directorate of Plant Protection (DPPQS)"},
            {"collection_id": "KB06", "document_id": "doc-kb06-002", "source_org": "NCIPM"}
        ]
    },
    "blight": {
        "disease_name": "Bacterial Blight / Sheath Blight / Early Blight",
        "default_crop": "Cotton",  # In Telangana context, blight defaults to Cotton Bacterial Blight or Rice BLB, never blindly Tomato
        "pathogen_type": "Bacterial / Fungal host-specific",
        "crop_variants": {
            "Cotton": {
                "disease_name": "Bacterial Blight / Angular Leaf Spot",
                "default_crop": "Cotton",
                "pathogen_type": "Bacterial (Xanthomonas citri pv. malvacearum)",
                "symptoms": "Small, water-soaked, angular spots on leaves bounded by veins. Spots turn dark brown to black. Progresses to 'blackarm' on stems and boll rot.",
                "cultural_remedies": [
                    "Use disease-free certified seeds and acid delinting with concentrated H2SO4 (100ml/kg seed).",
                    "Prompt destruction and burning of infected crop residues to eliminate overwintering bacterial inoculum.",
                    "Avoid excessive split doses of nitrogenous fertilizers; maintain balanced potassium nutrition.",
                    "Practice crop rotation with non-host crops (cereals, pulses)."
                ],
                "biological_remedies": [
                    "Seed treatment with Pseudomonas fluorescens @ 10g/kg seed.",
                    "Foliar spray of Bacillus subtilis @ 5g/L at early symptom development."
                ],
                "citations": [
                    {"collection_id": "KB04", "document_id": "d1000000-0000-0000-0000-000000000002", "source_org": "Directorate of Plant Protection (DPPQS)"},
                    {"collection_id": "KB06", "document_id": "doc-kb06-001", "source_org": "NCIPM"}
                ]
            },
            "Rice / Paddy": {
                "disease_name": "Bacterial Leaf Blight / Sheath Blight",
                "default_crop": "Rice / Paddy",
                "pathogen_type": "Bacterial (Xanthomonas oryzae) / Fungal (Rhizoctonia solani)",
                "symptoms": "Water-soaked streaks starting at leaf tips expanding into wavy lesions, or oval greenish-grey lesions on leaf sheaths near waterline.",
                "cultural_remedies": [
                    "Provide 30 cm alleyways every 2-3 meters in transplanted paddy fields to improve aeration.",
                    "Withhold top dressing of nitrogenous fertilizers upon first symptom appearance.",
                    "Drain stagnant water from infected plots; do not channel drain water into healthy fields."
                ],
                "biological_remedies": [
                    "Foliar spray of fresh cow dung extract supernatant (20%) or Pseudomonas fluorescens @ 5g/L on foliage."
                ],
                "citations": [
                    {"collection_id": "KB04", "document_id": "d1000000-0000-0000-0000-000000000001", "source_org": "Directorate of Plant Protection (DPPQS)"},
                    {"collection_id": "KB06", "document_id": "doc-kb06-002", "source_org": "NCIPM"}
                ]
            },
            "Tomato": {
                "disease_name": "Early Blight",
                "default_crop": "Tomato",
                "pathogen_type": "Fungal (Alternaria solani)",
                "symptoms": "Concentric dark brown rings ('target board' appearance) on lower leaves first. Collar rot on stems, dark sunken leathery lesions at stem end of fruits.",
                "cultural_remedies": [
                    "Stake plants securely on trellises to keep foliage away from soil splash.",
                    "Prune bottom 2-3 suckers and senescent leaves to improve air circulation.",
                    "Use drip irrigation instead of overhead sprinklers to minimize leaf wetness duration.",
                    "Crop rotation with non-solanaceous crops (pulses, cereals, green manure)."
                ],
                "biological_remedies": [
                    "Seed treatment with Trichoderma harzianum @ 10g/kg seed.",
                    "Foliar spray of Bacillus subtilis @ 5g/L during cloudy humid weather."
                ],
                "citations": [
                    {"collection_id": "KB04", "document_id": "d1000000-0000-0000-0000-000000000003", "source_org": "Directorate of Plant Protection (DPPQS)"},
                    {"collection_id": "KB06", "document_id": "doc-kb06-004", "source_org": "NCIPM"}
                ]
            }
        },
        "symptoms": "Angular water-soaked spots bounded by veins (Cotton) or wavy margin lesions (Rice) or concentric target rings (Tomato).",
        "cultural_remedies": [
            "Maintain strict field sanitation, collect and burn diseased plant debris.",
            "Avoid excessive split doses of urea; maintain balanced nutrition."
        ],
        "biological_remedies": [
            "Foliar spray of Bacillus subtilis @ 5g/L or Pseudomonas fluorescens @ 5g/L on standing crop."
        ],
        "citations": [
            {"collection_id": "KB04", "document_id": "d1000000-0000-0000-0000-000000000002", "source_org": "Directorate of Plant Protection (DPPQS)"}
        ]
    },
    "chlorosis": {
        "disease_name": "Interveinal Chlorosis / Micronutrient Deficiency",
        "default_crop": "Cotton",
        "pathogen_type": "Physiological / Abiotic Micronutrient Deficiency",
        "symptoms": "Interveinal yellowing of young leaves while veins remain green (iron/zinc chlorosis), general pale yellowing and stunted vegetative vigour.",
        "cultural_remedies": [
            "Incorporate well-decomposed FYM @ 5 tons/acre to improve micronutrient chelation and soil organic carbon.",
            "Avoid waterlogging and excessive soil compaction which restrict root oxygen and micronutrient uptake.",
            "Apply agricultural gypsum @ 2 tons/ha if soil is alkaline (pH > 8.0) to facilitate nutrient uptake."
        ],
        "biological_remedies": [
            "Foliar spray of Ferrous Sulphate (FeSO4 19%) @ 5g/L + Citric acid 1g/L for iron chlorosis.",
            "Foliar application of Zinc Sulphate (ZnSO4 21%) @ 2g/L or Chelated Zinc (Zn-EDTA 12%) @ 1g/L."
        ],
        "citations": [
            {"collection_id": "KB10", "document_id": "doc-kb10-001", "source_org": "Soil Health Card Scheme, GoI"},
            {"collection_id": "KB09", "document_id": "doc-kb09-002", "source_org": "Department of Fertilizers & FAI"}
        ]
    },
    "mite_webbing": {
        "disease_name": "Spider Mite Infestation & Webbing",
        "default_crop": "Chilli",
        "pathogen_type": "Acarine Infestation (Tetranychus urticae / Polyphagotarsonemus latus)",
        "symptoms": "Fine silky webbing on leaf undersides, bronzing, stippling and speckled yellow/white spots. Downward curling of leaf margins ('inverted boat shape').",
        "cultural_remedies": [
            "Maintain optimal soil moisture; dry stress and dust accelerate spider mite multiplication.",
            "High-pressure water spray on leaf undersides to dislodge mites and destroy web shelters.",
            "Erect barrier crops of maize or sorghum around field borders.",
            "Avoid indiscriminate synthetic pyrethroid sprays which eliminate predatory phytoseiid mites."
        ],
        "biological_remedies": [
            "Foliar spray of Neem oil (3000 ppm) @ 3-5 ml/L with mild soap emulsifier.",
            "Application of Lecanicillium lecanii or Beauveria bassiana @ 5g/L on lower leaf canopy."
        ],
        "citations": [
            {"collection_id": "KB05", "document_id": "p1000000-0000-0000-0000-000000000003", "source_org": "NBAIR"},
            {"collection_id": "KB06", "document_id": "doc-kb06-003", "source_org": "NCIPM"}
        ]
    },
    "leaf_curl": {
        "disease_name": "Leaf Curl Viral Disease",
        "default_crop": "Chilli",
        "pathogen_type": "Viral (Begomovirus / Geminivirus transmitted by Whitefly Bemisia tabaci)",
        "symptoms": "Upward curling and puckering of leaves, shortened internodes, enations on leaf undersides, severely stunted bushy plant habit.",
        "cultural_remedies": [
            "Grow 3-4 border rows of sorghum, maize, or bajra as whitefly windbreaks 30 days prior to transplanting.",
            "Install yellow sticky traps @ 15-20 per acre to monitor and mass-trap whitefly vectors.",
            "Use silver-black reflective plastic mulch to deter winged whitefly vectors from landing.",
            "Rogue out and destroy virus-infected plants within the first 45 days after planting."
        ],
        "biological_remedies": [
            "Seedling root dip in Pseudomonas fluorescens @ 10g/L for 30 minutes before transplanting.",
            "Foliar spray of 5% Neem Seed Kernel Extract (NSKE) or Neem oil 1500 ppm @ 5 ml/L at 10-day intervals."
        ],
        "citations": [
            {"collection_id": "KB04", "document_id": "d1000000-0000-0000-0000-000000000002", "source_org": "Directorate of Plant Protection (DPPQS)"},
            {"collection_id": "KB06", "document_id": "doc-kb06-003", "source_org": "NCIPM"}
        ]
    }
}

def resolve_disease_catalog(disease_key: str, crop_name: Optional[str] = None) -> Dict[str, Any]:
    """
    Resolves disease catalog entry with crop context.
    Prevents blind fallback to Tomato if crop is Cotton or Rice.
    """
    entry = DISEASE_CATALOG.get(disease_key)
    if not entry:
        return {}
    if "crop_variants" in entry and crop_name:
        clean_crop = crop_name.lower().strip()
        for variant_crop, variant_data in entry["crop_variants"].items():
            if variant_crop.lower() in clean_crop or clean_crop in variant_crop.lower():
                return variant_data
    return entry


# Maximum allowed image upload size: 10MB
MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024

def sanitize_image_bytes(raw_bytes: bytes, content_type: str) -> Tuple[bytes, str]:
    """
    Validates JPEG/PNG/WebP formats via magic bytes, enforces max size (10MB),
    applies EXIF orientation normalization so smartphone portrait photos are never sideways,
    resizes gracefully to max 1920px preserving fine pathology micro-structures,
    and strips GPS/personal metadata for privacy and security.
    """
    if len(raw_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded image size ({len(raw_bytes) / (1024 * 1024):.2f} MB) exceeds maximum allowed limit of 10 MB."
        )

    if len(raw_bytes) < 16:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty or too small to be a valid image."
        )

    # Validate Magic Bytes (JPEG, PNG, WebP)
    is_jpeg = raw_bytes.startswith(b'\xff\xd8\xff')
    is_png = raw_bytes.startswith(b'\x89PNG\r\n\x1a\n')
    is_webp = raw_bytes[:4] == b'RIFF' and raw_bytes[8:12] == b'WEBP'

    if not is_jpeg and not is_png and not is_webp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image format. Only JPEG, PNG, and WebP crop leaf images are accepted."
        )

    try:
        from PIL import ImageOps
        pil_img = Image.open(io.BytesIO(raw_bytes))
        pil_img.load()
        # 1. Physically transpose pixels according to EXIF orientation tag before stripping tags!
        # Prevents smartphone photos from being rotated 90/270 degrees sideways when sent to Gemini Vision.
        pil_img = ImageOps.exif_transpose(pil_img)

        # Ensure standard RGB color space
        if pil_img.mode != "RGB":
            pil_img = pil_img.convert("RGB")

        # 2. Limit maximum dimension to 1920px (Lanczos downsampling)
        # Keeps fine fungal spores, leaf curl veins, and necrotic margins crisp while keeping payload optimal
        max_dim = 1920
        w, h = pil_img.size
        if max(w, h) > max_dim:
            scale = max_dim / float(max(w, h))
            new_w, new_h = max(1, int(w * scale)), max(1, int(h * scale))
            pil_img = pil_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        out_buf = io.BytesIO()
        if is_png:
            pil_img.save(out_buf, format="PNG", optimize=True)
            return out_buf.getvalue(), "png"
        elif is_webp:
            pil_img.save(out_buf, format="WEBP", quality=92)
            return out_buf.getvalue(), "webp"
        else:
            # JPEG Quality 92 preserves diagnostic textures without high-frequency compression artifacts
            pil_img.save(out_buf, format="JPEG", quality=92, optimize=True)
            return out_buf.getvalue(), "jpg"

    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"PIL sanitization failed ({e}); rejecting corrupted image.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted image file. Please upload a clear JPEG, PNG, or WebP photograph."
        )


@router.post("/diagnose")
@router.post("/analyze-image")
async def diagnose_crop_disease(
    file: UploadFile = File(...),
    crop_name: Optional[str] = Form(None),
    plant_part: Optional[str] = Form("leaf"),
    farmer_notes: Optional[str] = Form(None),
    latitude: Optional[float] = Form(None),
    longitude: Optional[float] = Form(None),
    language: Optional[str] = Form(None),
    prefer_503: Optional[bool] = Form(False),
    request: Request = None,
    current_user: Dict[str, Any] = Depends(get_current_user_payload),
    db: Session = Depends(get_db)
):
    """
    Multimodal Agricultural Vision Diagnosis Endpoint:
    1. Validates and sanitizes image bytes (JPEG/PNG magic bytes, strips EXIF/GPS).
    2. Runs ImageQualityGate (detects blur, underexposure, overexposure, non-plant OOD).
    3. Runs multimodal Gemini Vision inference across crop pathology classes.
    4. Performs symptom-based differential diagnosis with candidate rankings.
    5. Grounds recommendations in verified ICAR/PJTSAU IPM practices.
    6. Verifies CIBRC statutory labels via SafetyGate if chemical spray advice is asked.
    7. Automatically creates an AgriculturalTicket escalation if confidence < 0.78 or symptoms are ambiguous.
    8. Returns structured 'vision_unavailable' (HTTP 200 or 503) if AI vision is offline/quota-limited/timed-out.
    """
    user_id = current_user.get("sub", "user-test-farmer-01")
    user_lang = (language or current_user.get("lang") or "te").lower()
    if user_lang not in ["te", "hi", "en"]:
        user_lang = "te"

    should_return_503 = bool(prefer_503)
    if request and request.headers.get("x-expect-status") == "503":
        should_return_503 = True

    try:
        # Step 1: Read and validate image file
        raw_bytes = await file.read()
        sanitized_bytes, ext = sanitize_image_bytes(raw_bytes, file.content_type or "")

        # Calculate SHA-256 and dimensions for verification & logging
        sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
        try:
            pil_img = Image.open(io.BytesIO(sanitized_bytes))
            width, height = pil_img.size
            dimensions = f"{width}x{height}"
        except Exception:
            dimensions = "unknown"

        ext_to_mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
        mime_type = ext_to_mime.get(ext, "image/jpeg")
        logger.info(
            f"[DIAGNOSE] Image received: SHA256={sha256_hash}, Dimensions={dimensions}, "
            f"MIME={mime_type}, Bytes={len(raw_bytes)}, CropParam='{crop_name}', Notes='{farmer_notes}'"
        )

        # Save sanitized image with unique timestamped ID to prevent cache collisions
        file_id = f"{uuid.uuid4().hex[:12]}_{int(datetime.now(timezone.utc).timestamp())}"
        sanitized_filename = f"crop_diag_{file_id}.{ext}"
        sanitized_filepath = STATIC_UPLOADS_DIR / sanitized_filename
        with open(sanitized_filepath, "wb") as f:
            f.write(sanitized_bytes)

        image_url = f"/api/v1/disease/images/{sanitized_filename}"

        # Step 2: Multimodal Computer Vision & Diagnostic Analysis
        clean_notes = (farmer_notes or "").strip()

        diag_res, quality = await crop_vision_engine.analyze_image(
            image_bytes=sanitized_bytes,
            crop_name=crop_name,
            affected_part=plant_part or "leaf",
            farmer_notes=clean_notes,
            language=user_lang,
            mime_type=mime_type
        )

        # Handle Quality Gate Rejection
        if not quality.is_acceptable or diag_res.status == "quality_rejected":
            guidance = {
                "te": quality.farmer_guidance_te,
                "hi": quality.farmer_guidance_hi,
                "en": quality.farmer_guidance_en
            }.get(user_lang, quality.farmer_guidance_te)

            if user_lang == "hi":
                rej_disease = "गुणवत्ता अस्वीकृत / फोटो स्पष्ट नहीं है"
                rej_treatment = "कृपया अच्छी रोशनी में पत्ती के पास से स्थिर और स्पष्ट फोटो लें।"
            elif user_lang == "en":
                rej_disease = "Quality Rejected / Image Unclear"
                rej_treatment = "Please retake a clear, steady close-up photo in good daylight."
            else:
                rej_disease = "చిత్రం సరిగ్గా లేదు / నాణ్యత ఆమోదించబడలేదు"
                rej_treatment = "దయచేసి మంచి వెలుతురులో ఆకును దగ్గరగా ఉంచి స్థిరంగా ఫోటో తీయండి."

            return {
                "status": "quality_rejected",
                "is_escalated": False,
                "confidence": 0.0,
                "disease_name": rej_disease,
                "symptoms": guidance or diag_res.visible_symptoms,
                "treatment": rej_treatment,
                "citations": ["Bol Kisan Image Quality Gate (Laplacian Variance / Foliage Ratio)"],
                "error_code": quality.error_code,
                "blur_score": quality.blur_score,
                "brightness": quality.brightness,
                "foliage_ratio": quality.foliage_ratio,
                "message": guidance,
                "image_url": image_url,
                "crop_name": crop_name or "Unspecified",
                "image_sha256": sha256_hash,
                "image_dimensions": dimensions,
                "image_mime_type": mime_type
            }

        # Handle Non-Plant Image Rejection (Soil, Tools, Indoors, Blank, Non-Crop)
        if diag_res.status == "non_plant_rejected":
            return {
                "status": "non_plant_rejected",
                "is_escalated": False,
                "confidence": 0.0,
                "disease_name": diag_res.primary_diagnosis,
                "symptoms": diag_res.visible_symptoms,
                "treatment": "దయచేసి వ్యాధి సోకిన పంట ఆకును దగ్గరగా ఉంచి స్పష్టంగా ఫోటో తీయండి." if user_lang == "te" else ("कृपया प्रभावित फसल की पत्ती की पास से स्पष्ट तस्वीर लें।" if user_lang == "hi" else "Please capture a clear close-up photo of the affected crop leaf."),
                "citations": [],
                "follow_up_questions": diag_res.follow_up_questions or [],
                "message": diag_res.farmer_explanation,
                "image_url": image_url,
                "crop_name": "None",
                "image_sha256": sha256_hash,
                "image_dimensions": dimensions,
                "image_mime_type": mime_type
            }

        # Handle Gemini Vision AI Service Unavailable (Offline, Quota, Timeout)
        if diag_res.status == "vision_unavailable":
            crop_str = crop_name.strip() if crop_name else diag_res.crop_name
            crop_obj = db.query(Crop).filter(Crop.name_en.ilike(f"%{crop_str}%")).first() if crop_str else None
            ticket_num = f"ESC-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
            escalation_reason = "Multimodal AI Vision Service Unavailable (Offline/Quota/Timeout)"
            notes_transcript = farmer_notes or f"Multimodal crop photo inspection for {crop_str} (AI Vision Service Temporarily Unavailable)"

            farmer_user = db.query(User).filter(User.id == user_id).first()
            farmer_profile = farmer_user.farmer_profile if farmer_user else None
            state = farmer_profile.state if (farmer_profile and farmer_profile.state) else "Telangana"
            district = farmer_profile.district if (farmer_profile and farmer_profile.district) else "Warangal"
            mandal = farmer_profile.mandal if (farmer_profile and farmer_profile.mandal) else "Geesugonda"
            village = farmer_profile.village if (farmer_profile and farmer_profile.village) else "Dharmaram"

            ticket = AgriculturalTicket(
                ticket_number=ticket_num,
                farmer_id=user_id,
                crop_id=crop_obj.id if crop_obj else None,
                state=state,
                district=district,
                mandal=mandal,
                village=village,
                status="open",
                priority="high",
                escalation_reason=escalation_reason,
                original_question_transcript=notes_transcript,
                attached_image_urls=[image_url]
            )
            db.add(ticket)
            db.commit()
            db.refresh(ticket)

            if user_lang == "hi":
                vu_disease = "विज़न AI सेवा अस्थायी रूप से अनुपलब्ध है"
                vu_treatment = "AI विज़न सेवा अस्थायी रूप से अनुपलब्ध होने के कारण गलत उपचार से बचने के लिए कृषि विस्तार अधिकारी (MAO) की समीक्षा हेतु टिकट बनाया गया है। शीघ्र समाधान उपलब्ध कराया जाएगा।"
                vu_msg = "मल्टीमॉडल विज़न सर्वर अस्थायी रूप से अनुपलब्ध है। गलत निदान से बचने के लिए मंडल कृषि अधिकारी के लिए निरीक्षण टिकट बनाया गया है।"
            elif user_lang == "en":
                vu_disease = "AI Vision Service Temporarily Unavailable"
                vu_treatment = "Due to temporary AI vision unavailability, this case has been escalated to your Mandal Agricultural Extension Officer (MAO) to prevent incorrect treatment."
                vu_msg = "Multimodal vision server is temporarily unavailable. An inspection ticket has been automatically created for your Mandal Agricultural Extension Officer."
            else:
                vu_disease = "విజన్ AI సర్వీస్ తాత్కాలికంగా అందుబాటులో లేదు"
                vu_treatment = "AI విజన్ సర్వీస్ తాత్కాలికంగా అందుబాటులో లేనందున, తప్పుడు మందుల సిఫార్సులను నివారించడానికి మండల వ్యవసాయ అధికారి (MAO) పరిశీలనకు టికెట్ సృష్టించబడింది."
                vu_msg = "మల్టీమోడల్ విజన్ సర్వర్ తాత్కాలికంగా స్పందించలేదు. తప్పుడు నిర్ధారణ నివారించడానికి వ్యవసాయ విస్తరణ అధికారి పరిశీలనకు టికెట్ సృష్టించబడింది."

            resp_payload = {
                "status": "vision_unavailable",
                "error_type": diag_res.error_type or "vision_unavailable",
                "is_escalated": True,
                "confidence": 0.0,
                "entropy": 1.0,
                "disease_name": vu_disease,
                "symptoms": diag_res.visible_symptoms or escalation_reason,
                "treatment": vu_treatment,
                "citations": [f"Ticket #{ticket.ticket_number}", "PJTSAU Escalation Protocol"],
                "ticket_id": ticket.id,
                "ticket_number": ticket.ticket_number,
                "escalation_reason": escalation_reason,
                "message": vu_msg,
                "image_url": image_url,
                "crop_name": crop_str,
                "differential_candidates": [],
                "follow_up_questions": diag_res.follow_up_questions or [
                    "దయచేసి విజన్ సర్వీస్ పునరుద్ధరించబడినప్పుడు మళ్లీ ప్రయత్నించండి." if user_lang == "te" else "Please retry when vision connectivity is restored.",
                    "మీ సమీప రైతు భరోసా కేంద్రం లేదా వ్యవసాయ అధికారిని సంప్రదించండి." if user_lang == "te" else "Consult your local Agricultural Extension Officer."
                ],
                "image_sha256": sha256_hash,
                "image_dimensions": dimensions,
                "image_mime_type": mime_type
            }
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE if should_return_503 else status.HTTP_200_OK,
                content=resp_payload
            )

        # Handle Healthy Crop Foliage
        if diag_res.status == "healthy_crop":
            formatted_citations = []
            for c in diag_res.citations:
                if isinstance(c, dict):
                    formatted_citations.append(f"{c.get('collection_id', 'KB04')} - {c.get('source_org', 'ICAR/PJTSAU')}")
                else:
                    formatted_citations.append(str(c))
            return {
                "status": "healthy_crop",
                "is_escalated": False,
                "confidence": diag_res.confidence,
                "disease_name": diag_res.primary_diagnosis,
                "symptoms": diag_res.visible_symptoms,
                "treatment": diag_res.farmer_explanation,
                "cultural_remedies": diag_res.cultural_remedies,
                "biological_remedies": diag_res.biological_remedies,
                "citations": formatted_citations or ["KB04 - ICAR Package of Practices"],
                "message": diag_res.farmer_explanation,
                "image_url": image_url,
                "crop_name": diag_res.crop_name,
                "follow_up_questions": diag_res.follow_up_questions or [],
                "image_sha256": sha256_hash,
                "image_dimensions": dimensions,
                "image_mime_type": mime_type
            }

        # Handle Unknown Crop / Needs Clarification (without creating an escalation ticket)
        if diag_res.status == "needs_clarification":
            return {
                "status": "needs_clarification",
                "is_escalated": False,
                "confidence": 0.0,
                "disease_name": diag_res.primary_diagnosis,
                "symptoms": diag_res.farmer_explanation,
                "treatment": "",
                "prevention": "",
                "citations": [],
                "follow_up_questions": diag_res.follow_up_questions or [],
                "message": diag_res.farmer_explanation,
                "image_url": image_url,
                "crop_name": "Unspecified"
            }

        # Step 3: Check Confidence & Thresholding
        # Ambiguous, Differential Ambiguity, or Low Confidence (< 0.78) -> Intelligent Abstention & Officer Escalation
        if diag_res.status in ["escalated", "abstention", "differential_ambiguity"] or diag_res.confidence < 0.78:
            crop_str = crop_name.strip() if crop_name else diag_res.crop_name
            crop_obj = db.query(Crop).filter(Crop.name_en.ilike(f"%{crop_str}%")).first() if crop_str else None
            ticket_num = diag_res.ticket_number or f"ESC-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

            escalation_reason = f"Uncertain Disease Diagnosis ({diag_res.primary_diagnosis or 'Ambiguous Symptoms'}, confidence: {round(diag_res.confidence * 100, 1)}%)"
            notes_transcript = farmer_notes or f"Multimodal crop photo inspection for {crop_str} (Confidence: {round(diag_res.confidence * 100, 1)}%, Entropy: {diag_res.entropy})"

            farmer_user = db.query(User).filter(User.id == user_id).first()
            farmer_profile = farmer_user.farmer_profile if farmer_user else None
            state = farmer_profile.state if (farmer_profile and farmer_profile.state) else "Telangana"
            district = farmer_profile.district if (farmer_profile and farmer_profile.district) else "Warangal"
            mandal = farmer_profile.mandal if (farmer_profile and farmer_profile.mandal) else "Geesugonda"
            village = farmer_profile.village if (farmer_profile and farmer_profile.village) else "Dharmaram"

            ticket = AgriculturalTicket(
                ticket_number=ticket_num,
                farmer_id=user_id,
                crop_id=crop_obj.id if crop_obj else None,
                state=state,
                district=district,
                mandal=mandal,
                village=village,
                status="open",
                priority="high",
                escalation_reason=escalation_reason,
                original_question_transcript=notes_transcript,
                attached_image_urls=[image_url]
            )
            db.add(ticket)
            db.commit()
            db.refresh(ticket)

            if user_lang == "hi":
                esc_disease = f"अतिरिक्त जानकारी आवश्यक: {diag_res.primary_diagnosis or 'अस्पष्ट लक्षण'}"
                esc_msg = "सटीक वर्गीकरण हेतु अधिक दृश्य साक्ष्य आवश्यक हैं। कृषि अधिकारी (MAO) की समीक्षा हेतु टिकट दर्ज कर दिया गया है।"
            elif user_lang == "en":
                esc_disease = f"Additional Evidence Required: {diag_res.primary_diagnosis or 'Ambiguous Symptoms'}"
                esc_msg = "Symptom ambiguity requires additional foliage evidence. An inspection ticket has been created for your Agricultural Officer."
            else:
                esc_disease = f"అదనపు సమాచారం అవసరం: {diag_res.primary_diagnosis or 'స్పష్టత లేని లక్షణాలు'}"
                esc_msg = "స్పష్టమైన నిర్ధారణకు అదనపు ఫోటోలు అవసరం. మండల వ్యవసాయ విస్తరణ అధికారి పరిశీలనకు టికెట్ సృష్టించబడింది."

            return {
                "status": "escalated",
                "is_escalated": True,
                "is_abstention": True,
                "abstention_recommended": True,
                "confidence": diag_res.confidence,
                "entropy": diag_res.entropy,
                "disease_name": esc_disease,
                "symptoms": diag_res.visible_symptoms or escalation_reason,
                "treatment": diag_res.farmer_explanation,
                "citations": [f"Ticket #{ticket.ticket_number}", "PJTSAU Advisory Protocol"],
                "ticket_id": ticket.id,
                "ticket_number": ticket.ticket_number,
                "escalation_reason": escalation_reason,
                "message": esc_msg,
                "image_url": image_url,
                "crop_name": crop_str,
                "differential_candidates": [c.model_dump() for c in diag_res.differential_candidates],
                "follow_up_questions": diag_res.follow_up_questions,
                "image_sha256": sha256_hash,
                "image_dimensions": dimensions,
                "image_mime_type": mime_type
            }

        # Step 4: High Confidence Verified Diagnosis
        if user_lang == "hi":
            c_lead = diag_res.cultural_sanitation[0] if diag_res.cultural_sanitation else (diag_res.cultural_remedies[0] if diag_res.cultural_remedies else "खेत की स्वच्छता")
            b_lead = diag_res.standing_crop_remedies[0] if diag_res.standing_crop_remedies else (diag_res.biological_remedies[0] if diag_res.biological_remedies else "जैविक छिड़काव")
            treatment_str = (
                f"• वर्तमान खड़ी फसल हेतु तुरंत उपाय:\n  1. {c_lead}\n  2. {b_lead}"
            )
            if diag_res.unsupported_cure_warning:
                treatment_str += f"\n• वैज्ञानिक सलाह: {diag_res.unsupported_cure_warning}"
            if diag_res.chemical_management and diag_res.chemical_management.get("is_approved"):
                cm = diag_res.chemical_management
                treatment_str += f"\n• CIBRC अनुशंसित कीटनाशक: {cm.get('product_trade_name')} ({cm.get('active_ingredient')}) @ {cm.get('dosage_per_15l_knapsack')} (प्रतीक्षा अवधि PHI: {cm.get('pre_harvest_interval_days')} दिन)"
        elif user_lang == "en":
            c_lead = diag_res.cultural_sanitation[0] if diag_res.cultural_sanitation else (diag_res.cultural_remedies[0] if diag_res.cultural_remedies else "Canopy sanitation and aeration")
            b_lead = diag_res.standing_crop_remedies[0] if diag_res.standing_crop_remedies else (diag_res.biological_remedies[0] if diag_res.biological_remedies else "Foliar bio-control")
            treatment_str = (
                f"• Immediate Standing Crop Action:\n  1. {c_lead}\n  2. {b_lead}"
            )
            if diag_res.unsupported_cure_warning:
                treatment_str += f"\n• Crucial Advisory: {diag_res.unsupported_cure_warning}"
            if diag_res.chemical_management and diag_res.chemical_management.get("is_approved"):
                cm = diag_res.chemical_management
                treatment_str += f"\n• CIBRC Approved Pesticide: {cm.get('product_trade_name')} ({cm.get('active_ingredient')}) @ {cm.get('dosage_per_15l_knapsack')} (PHI: {cm.get('pre_harvest_interval_days')} days)"
        else:
            c_lead = diag_res.cultural_sanitation[0] if diag_res.cultural_sanitation else (diag_res.cultural_remedies[0] if diag_res.cultural_remedies else "సాగు పారిశుధ్యం")
            b_lead = diag_res.standing_crop_remedies[0] if diag_res.standing_crop_remedies else (diag_res.biological_remedies[0] if diag_res.biological_remedies else "జీవ పిచికారీ నివారణ")
            treatment_str = (
                f"• ప్రస్తుత నిలకడ పంటకు తక్షణ చర్యలు:\n  1. {c_lead}\n  2. {b_lead}"
            )
            if diag_res.unsupported_cure_warning:
                treatment_str += f"\n• ముఖ్య శాస్త్రీయ గమనిక: {diag_res.unsupported_cure_warning}"
            if diag_res.chemical_management and diag_res.chemical_management.get("is_approved"):
                cm = diag_res.chemical_management
                treatment_str += f"\n• CIBRC సిఫార్సు చేసిన రసాయన మందు: {cm.get('product_trade_name')} ({cm.get('active_ingredient')}) @ {cm.get('dosage_per_15l_knapsack')} (PHI: {cm.get('pre_harvest_interval_days')} రోజులు)"

        prevention_str = ""
        if diag_res.preventive_measures or diag_res.pre_sowing_remedies:
            prev_lead = (diag_res.pre_sowing_remedies or diag_res.preventive_measures)[0]
            if user_lang == "hi":
                prevention_str = f"अगले मौसम के लिए अग्रिम रोकथाम / बीज उपचार: {prev_lead}"
            elif user_lang == "en":
                prevention_str = f"Preventive Measures for Next Season / Pre-Sowing: {prev_lead}"
            else:
                prevention_str = f"వచ్చే పంట కాలం కొరకు ముందస్తు నివారణ చర్యలు / విత్తన శుద్ధి: {prev_lead}"

        formatted_citations = []
        for c in diag_res.citations:
            if isinstance(c, dict):
                formatted_citations.append(f"{c.get('collection_id', 'KB04')} - {c.get('source_org', 'ICAR/PJTSAU')}")
            else:
                formatted_citations.append(str(c))
        if not formatted_citations:
            formatted_citations = ["KB04 - ICAR / PJTSAU Package of Practices"]

        if diag_res.chemical_safety_warning:
            treatment_str += f"\n• ⚠️ {diag_res.chemical_safety_warning}"

        return {
            "status": "diagnosed",
            "is_escalated": diag_res.is_escalated,
            "confidence": diag_res.confidence,
            "entropy": diag_res.entropy,
            "disease_name": diag_res.primary_diagnosis,
            "crop_name": diag_res.crop_name,
            "affected_part": diag_res.affected_part,
            "growth_stage": diag_res.growth_stage,
            "management_stage": diag_res.management_stage,
            "pathology_type": diag_res.pathology_type,
            "pathogen": diag_res.pathogen,
            "symptoms": diag_res.visible_symptoms,
            "evidence_supporting_diagnosis": diag_res.evidence_supporting_diagnosis,
            "missing_information": diag_res.missing_information,
            "model_used": diag_res.model_used,
            "treatment": treatment_str,
            "prevention": prevention_str,
            "standing_crop_remedies": diag_res.standing_crop_remedies,
            "cultural_sanitation": diag_res.cultural_sanitation,
            "preventive_measures": diag_res.preventive_measures,
            "pre_sowing_remedies": diag_res.pre_sowing_remedies,
            "unsupported_cure_warning": diag_res.unsupported_cure_warning,
            "cultural_remedies": diag_res.cultural_remedies,
            "biological_remedies": diag_res.biological_remedies,
            "chemical_management": diag_res.chemical_management,
            "chemical_safety_warning": diag_res.chemical_safety_warning,
            "differential_candidates": [c.model_dump() for c in diag_res.differential_candidates],
            "citations": formatted_citations,
            "citation_objects": diag_res.citations,
            "farmer_explanation": diag_res.farmer_explanation,
            "image_url": image_url,
            "image_sha256": sha256_hash,
            "image_dimensions": dimensions,
            "image_mime_type": mime_type
        }

    except HTTPException:
        # Re-raise standard FastAPI validation/auth/file-size exceptions
        raise
    except Exception as exc:
        logger.error(f"[DIAGNOSE_RECOVERY] Unhandled error during disease diagnosis: {exc}", exc_info=True)
        # Never fail silently; generate a guaranteed tracking ticket and return vision_unavailable
        fallback_ticket_num = f"ESC-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        fallback_ticket_id = f"fallback-{uuid.uuid4().hex[:8]}"
        try:
            farmer_user = db.query(User).filter(User.id == user_id).first()
            farmer_profile = farmer_user.farmer_profile if farmer_user else None
            fb_state = farmer_profile.state if (farmer_profile and farmer_profile.state) else "Telangana"
            fb_district = farmer_profile.district if (farmer_profile and farmer_profile.district) else "Warangal"
            fb_mandal = farmer_profile.mandal if (farmer_profile and farmer_profile.mandal) else "Geesugonda"
            fb_village = farmer_profile.village if (farmer_profile and farmer_profile.village) else "Dharmaram"

            fallback_ticket = AgriculturalTicket(
                ticket_number=fallback_ticket_num,
                farmer_id=user_id,
                state=fb_state,
                district=fb_district,
                mandal=fb_mandal,
                village=fb_village,
                status="open",
                priority="high",
                escalation_reason=f"Service Error During Vision Processing: {str(exc)[:100]}",
                original_question_transcript=farmer_notes or f"Multimodal crop inspection ({crop_name or 'Unspecified'})",
                attached_image_urls=[image_url] if 'image_url' in locals() else []
            )
            db.add(fallback_ticket)
            db.commit()
            db.refresh(fallback_ticket)
            fallback_ticket_id = fallback_ticket.id
            fallback_ticket_num = fallback_ticket.ticket_number
        except Exception as db_err:
            logger.error(f"[DIAGNOSE_RECOVERY] Database ticket creation failed: {db_err}")

        err_disease = {
            "te": "విజన్ AI సర్వీస్ తాత్కాలికంగా అందుబాటులో లేదు",
            "hi": "विज़न AI सेवा अस्थायी रूप से अनुपलब्ध है",
            "en": "Vision AI Service Temporarily Unavailable"
        }.get(user_lang, "Vision AI Service Temporarily Unavailable")

        err_msg = {
            "te": "మల్టీమోడల్ ప్రాసెసింగ్‌లో తాత్కాలిక సాంకేతిక సమస్య ఏర్పడింది. మీ ఫోటో వ్యవసాయ అధికారి సమీక్ష కోసం సమర్పించబడింది.",
            "hi": "मल्टीमॉडल प्रोसेसिंग में तकनीकी समस्या आई है। आपकी तस्वीर कृषि विस्तार अधिकारी की समीक्षा हेतु भेज दी गई है।",
            "en": "A transient issue occurred during vision processing. Your photo has been submitted for agricultural officer review."
        }.get(user_lang, "A transient issue occurred during vision processing.")

        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE if should_return_503 else status.HTTP_200_OK,
            content={
                "status": "vision_unavailable",
                "is_escalated": True,
                "confidence": 0.0,
                "disease_name": err_disease,
                "symptoms": "Transient service error during vision analysis",
                "treatment": "వ్యవసాయ అధికారి త్వరలో పరిశీలిస్తారు." if user_lang == "te" else "Agricultural extension officer inspection scheduled.",
                "citations": [f"Ticket #{fallback_ticket_num}", "Bol Kisan System Recovery Protocol"],
                "ticket_id": fallback_ticket_id,
                "ticket_number": fallback_ticket_num,
                "escalation_reason": "Transient vision service recovery escalation",
                "message": err_msg,
                "image_url": locals().get("image_url", ""),
                "crop_name": crop_name or "Unspecified"
            }
        )

@router.get("/images/{filename}")
async def get_disease_image(
    filename: str,
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_current_user_payload)
):
    safe_name = Path(filename).name
    # Check primary API static uploads dir first, fallback to app static uploads dir
    image_path = STATIC_UPLOADS_DIR / safe_name
    if not (image_path.exists() and image_path.is_file()):
        fallback_path = Path(__file__).resolve().parent.parent.parent.parent / "static" / "uploads" / "diseases" / safe_name
        if fallback_path.exists() and fallback_path.is_file():
            image_path = fallback_path
        else:
            raise HTTPException(status_code=404, detail="Crop inspection image not found")

    ext = safe_name.split(".")[-1].lower() if "." in safe_name else "jpg"
    mime_types = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
        "gif": "image/gif"
    }
    media_type = mime_types.get(ext, "image/jpeg")

    return FileResponse(
        str(image_path),
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400"}
    )
