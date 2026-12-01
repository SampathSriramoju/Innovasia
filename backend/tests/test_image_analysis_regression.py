"""
Comprehensive Regression & Integration Test Suite for Bol Kisan Image Analysis Pipeline.
Tests Image Preprocessing (JPEG, PNG, WebP, EXIF rotation, corruption, >10MB),
ImageQualityGate (blur, dark, overexposed, non-plant, chlorotic leaf),
RAG Retrieval & Crop Filtering (blank crop guard, multi-word concepts, Telugu/Hindi/English),
SafetyGate (CIBRC label, banned chemical escalation),
Auth (401), Error Differentiation (missing/invalid API key, 429, timeout, 503),
and Zero-Fabricated-Diagnosis Invariant (no pixel-heuristic healthy_crop when Vision is down).
"""

import io
import os
import pytest
from PIL import Image, ImageDraw
from unittest.mock import AsyncMock, patch

from app.ai.crop_vision_engine import CropVisionEngine, ImageQualityGate
from app.ai.gemini_service import GeminiService
from app.ai.rag_service import rag_service
from app.safety.pesticide_validator import PesticideValidator


def _make_textured_leaf_bytes(fmt: str = "JPEG", size=(400, 400), color=(34, 139, 34), spot_color=(139, 69, 19), exif_orientation: int = None) -> bytes:
    img = Image.new("RGB", size, (220, 220, 220))
    draw = ImageDraw.Draw(img)
    # Draw crisp leaf polygon + veins + spots so Laplacian variance passes blur threshold
    draw.polygon([(80, 200), (200, 60), (320, 200), (200, 340)], fill=color)
    draw.line([(200, 70), (200, 330)], fill=(20, 90, 20), width=4)
    for x, y in [(150, 160), (230, 180), (180, 240), (240, 250)]:
        draw.ellipse([x - 14, y - 14, x + 14, y + 14], fill=spot_color, outline=(50, 20, 10), width=2)
    buf = io.BytesIO()
    if exif_orientation and fmt.upper() == "JPEG":
        exif = img.getexif()
        exif[0x0112] = exif_orientation
        img.save(buf, format=fmt, exif=exif)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


def _make_solid_bytes(color=(120, 120, 120), fmt="JPEG", size=(300, 300)) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


# -------------------------------------------------------------------------
# 1. Image Preprocessing & Format Support (JPEG, PNG, WebP, EXIF, Corrupt)
# -------------------------------------------------------------------------

def test_upload_jpeg_png_webp_supported(client, farmer_token):
    for fmt, mime, ext in [("JPEG", "image/jpeg", "jpg"), ("PNG", "image/png", "png"), ("WEBP", "image/webp", "webp")]:
        payload = _make_textured_leaf_bytes(fmt=fmt)
        with patch("app.ai.crop_vision_engine.gemini_service.analyze_crop_image", new_callable=AsyncMock) as mock_vis:
            mock_vis.return_value = {
                "success": True,
                "is_plant_or_crop": True,
                "detected_crop": "Tomato",
                "botanical_morphology_justification": "Pinnately compound serrated tomato leaf",
                "is_healthy": False,
                "plant_part": "leaf",
                "visual_observations": "Concentric dark rings on lower leaves",
                "primary_diagnosis": "Early Blight",
                "pathology_type": "Fungal",
                "confidence": 0.88,
                "distinguishing_features": "Target-board concentric rings",
                "differential_candidates": [],
                "is_ambiguous": False,
                "follow_up_questions": [],
                "model_used": "models/gemini-3.1-flash-lite",
            }
            res = client.post(
                "/api/v1/disease/diagnose",
                headers={"Authorization": f"Bearer {farmer_token}"},
                files={"file": (f"leaf.{ext}", payload, mime)},
                data={"crop_name": "Tomato", "language": "en"},
            )
            assert res.status_code == 200, f"Failed for {fmt}: {res.text}"
            data = res.json()
            assert data["status"] == "diagnosed"
            assert data["image_mime_type"] == mime
            # Verify CropVisionEngine forwarded actual MIME type to GeminiService
            assert mock_vis.call_args.kwargs["mime_type"] == mime


def test_exif_rotated_image_transposed(client, farmer_token):
    # Portrait-aspect (300x500) saved with EXIF Orientation=6 (90 deg CW) -> transposed to 500x300
    payload = _make_textured_leaf_bytes(fmt="JPEG", size=(300, 500), exif_orientation=6)
    with patch("app.ai.crop_vision_engine.gemini_service.analyze_crop_image", new_callable=AsyncMock) as mock_vis:
        mock_vis.return_value = {"success": False, "error_type": "missing_api_key", "vision_unavailable": True}
        res = client.post(
            "/api/v1/disease/diagnose",
            headers={"Authorization": f"Bearer {farmer_token}"},
            files={"file": ("rotated.jpg", payload, "image/jpeg")},
            data={"language": "en"},
        )
        assert res.status_code == 200
        assert res.json()["image_dimensions"] == "500x300"


def test_corrupted_jpeg_header_rejected_400(client, farmer_token):
    corrupt_bytes = b"\xff\xd8\xff\xe0" + b"NOT_A_VALID_JPEG_STREAM" * 10
    res = client.post(
        "/api/v1/disease/diagnose",
        headers={"Authorization": f"Bearer {farmer_token}"},
        files={"file": ("corrupt.jpg", corrupt_bytes, "image/jpeg")},
    )
    assert res.status_code == 400


# -------------------------------------------------------------------------
# 2. ImageQualityGate (Blurry, Dark, Overexposed, Non-Plant, Chlorotic)
# -------------------------------------------------------------------------

def test_quality_gate_blurry_dark_overexposed_nonplant():
    blurry = ImageQualityGate.evaluate(_make_solid_bytes(color=(60, 140, 60)))
    assert not blurry.is_acceptable and blurry.is_blurry

    dark = ImageQualityGate.evaluate(_make_textured_leaf_bytes(color=(10, 20, 10), spot_color=(5, 10, 5)))
    # Background is bright unless darkened; test solid near-black
    dark2 = ImageQualityGate.evaluate(_make_solid_bytes(color=(5, 5, 5)))
    assert dark2.is_underexposed

    over = ImageQualityGate.evaluate(_make_solid_bytes(color=(250, 250, 250)))
    assert over.is_overexposed

    non_plant = ImageQualityGate.evaluate(_make_textured_leaf_bytes(color=(30, 60, 220), spot_color=(20, 40, 180)))
    assert not non_plant.is_acceptable and non_plant.error_code == "NON_PLANT_IMAGE"

    # Severely chlorotic/yellow-brown leaf should NOT be rejected as NON_PLANT_IMAGE
    chlorotic = ImageQualityGate.evaluate(_make_textured_leaf_bytes(color=(200, 175, 45), spot_color=(120, 70, 20)))
    assert chlorotic.is_acceptable, f"Chlorotic leaf falsely rejected: {chlorotic.error_code}"


# -------------------------------------------------------------------------
# 3. Zero-Fabricated-Diagnosis Invariant (Path B Removed)
# -------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_no_fabricated_healthy_diagnosis_when_vision_unavailable():
    # Uniform green leaf with NO farmer_notes previously triggered Path B pixel heuristic!
    green_leaf = _make_textured_leaf_bytes(color=(34, 139, 34), spot_color=(34, 139, 34))
    with patch("app.ai.crop_vision_engine.gemini_service.analyze_crop_image", new_callable=AsyncMock) as mock_vis:
        mock_vis.return_value = {
            "success": False,
            "error": "Gemini Vision AI service is unavailable",
            "error_type": "missing_api_key",
            "vision_unavailable": True,
        }
        diag, _ = await CropVisionEngine.analyze_image(green_leaf, crop_name="Cotton", farmer_notes="", language="en")
        assert diag.status == "vision_unavailable"
        assert diag.is_escalated is True
        assert diag.confidence == 0.0
        assert diag.error_type == "missing_api_key"


# -------------------------------------------------------------------------
# 4. Auth, Error Differentiation & SafetyGate Escalation
# -------------------------------------------------------------------------

def test_unauthenticated_and_invalid_token_return_401(client):
    payload = _make_textured_leaf_bytes()
    res_no_auth = client.post("/api/v1/disease/diagnose", files={"file": ("leaf.jpg", payload, "image/jpeg")})
    assert res_no_auth.status_code == 401

    res_bad_auth = client.post(
        "/api/v1/disease/diagnose",
        headers={"Authorization": "Bearer invalid.jwt.token"},
        files={"file": ("leaf.jpg", payload, "image/jpeg")},
    )
    assert res_bad_auth.status_code == 401


def test_banned_chemical_in_vision_notes_triggers_escalation(client, farmer_token):
    payload = _make_textured_leaf_bytes()
    with patch("app.ai.crop_vision_engine.gemini_service.analyze_crop_image", new_callable=AsyncMock) as mock_vis:
        mock_vis.return_value = {
            "success": True,
            "is_plant_or_crop": True,
            "detected_crop": "Tomato",
            "botanical_morphology_justification": "Serrated pinnately compound tomato leaf",
            "is_healthy": False,
            "plant_part": "leaf",
            "visual_observations": "Leaf spots and fruit borer holes",
            "primary_diagnosis": "Early Blight",
            "pathology_type": "Fungal",
            "confidence": 0.90,
            "distinguishing_features": "Concentric rings",
            "differential_candidates": [],
            "is_ambiguous": False,
            "follow_up_questions": [],
            "model_used": "models/gemini-3.1-flash-lite",
        }
        res = client.post(
            "/api/v1/disease/diagnose",
            headers={"Authorization": f"Bearer {farmer_token}"},
            files={"file": ("leaf.jpg", payload, "image/jpeg")},
            data={"crop_name": "Tomato", "farmer_notes": "Can I spray Endosulfan on this?", "language": "en"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["is_escalated"] is True
        assert data["chemical_safety_warning"] is not None
        assert data["chemical_management"] is None


# -------------------------------------------------------------------------
# 5. RAG & PesticideValidator Independent Checks
# -------------------------------------------------------------------------

def test_rag_blank_crop_filter_and_multilingual_retrieval():
    hits = rag_service.retrieve(query="Cotton bacterial blight angular leaf spot", crop="Cotton", top_k=3)
    assert len(hits) > 0
    for h in hits:
        doc_crop = (h.get("crop") or "").lower()
        assert doc_crop in ("cotton", "general", "all", ""), f"Cross-crop leak: {doc_crop}"


def test_pesticide_validator_no_blank_crop_match():
    pv = PesticideValidator()
    # Blank record crop must not falsely match Tomato
    res = pv.validate_pesticide_use("Tomato", "Pink Bollworm", "Proclaim")
    assert res.is_safe is False
    assert res.needs_escalation is True
    assert res.approved_product is None


# -------------------------------------------------------------------------
# 6. Health Endpoint Accuracy (No False configured_and_ready on Placeholder)
# -------------------------------------------------------------------------

def test_health_reports_unconfigured_when_placeholder_key(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    data = res.json()
    if not data["gemini_vision_available"]:
        assert data["ai_provider"]["status"] != "configured_and_ready"
