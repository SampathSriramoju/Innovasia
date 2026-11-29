import io
import pytest
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

from app.api.v1.endpoints.disease import DISEASE_CATALOG, resolve_disease_catalog
from app.ai.crop_vision_engine import crop_vision_engine, DiagnosisResult
from app.ai.gemini_service import gemini_service

def create_synthetic_cotton_leaf() -> bytes:
    img = Image.new("RGB", (300, 300), color=(40, 130, 50))
    draw = ImageDraw.Draw(img)
    # Palmate veins
    draw.line([150, 290, 150, 40], fill=(20, 90, 30), width=4)
    draw.line([150, 220, 60, 100], fill=(20, 90, 30), width=3)
    draw.line([150, 220, 240, 100], fill=(20, 90, 30), width=3)
    # Angular spots bounded by veins
    draw.polygon([(100, 130), (120, 125), (130, 145), (105, 150)], fill=(70, 40, 20))
    draw.polygon([(170, 140), (195, 135), (200, 160), (180, 165)], fill=(70, 40, 20))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()

def create_synthetic_rice_leaf() -> bytes:
    img = Image.new("RGB", (300, 300), color=(45, 140, 55))
    draw = ImageDraw.Draw(img)
    # Long parallel veins
    for x in range(30, 280, 25):
        draw.line([x, 10, x, 290], fill=(25, 100, 35), width=2)
    # Spindle lesions
    draw.ellipse([120, 80, 160, 160], fill=(80, 45, 20), outline=(50, 20, 10))
    draw.ellipse([130, 100, 150, 140], fill=(210, 210, 210))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()

def test_disease_catalog_blight_never_blindly_defaults_to_tomato():
    """Verify DISEASE_CATALOG does not blindly default to Tomato when crop is Cotton or Rice."""
    # Direct access default_crop is Cotton (Telangana priority) rather than Tomato
    assert DISEASE_CATALOG["blight"]["default_crop"] != "Tomato"
    
    # Crop-aware resolution
    cotton_entry = resolve_disease_catalog("blight", "Cotton")
    assert cotton_entry["default_crop"] == "Cotton"
    assert "Bacterial Blight" in cotton_entry["disease_name"]
    assert "Xanthomonas" in cotton_entry["pathogen_type"]
    
    rice_entry = resolve_disease_catalog("blight", "Rice / Paddy")
    assert rice_entry["default_crop"] == "Rice / Paddy"
    assert "Bacterial Leaf Blight" in rice_entry["disease_name"] or "Sheath Blight" in rice_entry["disease_name"]
    
    tomato_entry = resolve_disease_catalog("blight", "Tomato")
    assert tomato_entry["default_crop"] == "Tomato"
    assert tomato_entry["disease_name"] == "Early Blight"
    assert "Alternaria" in tomato_entry["pathogen_type"]

@pytest.mark.asyncio
async def test_two_stage_pipeline_cotton_blight_corrects_tomato_bias(monkeypatch):
    """
    Test Stage 1 & Stage 2 enforcement:
    Even if Gemini Vision has a dataset bias returning 'Tomato Early Blight' on a Cotton leaf,
    the Two-Stage pipeline enforces Botanical Classification (Cotton) and constrains pathology
    to Cotton Bacterial Blight, NEVER Tomato Early Blight!
    """
    async def mock_biased_vision(*args, **kwargs):
        return {
            "success": True,
            "detected_crop": "Cotton",
            "botanical_morphology_justification": "Broad palmate 3-lobed leaf with prominent radial primary veins",
            "is_plant_or_crop": True,
            "is_healthy": False,
            "primary_diagnosis": "Early Blight",  # Biased diagnosis from dataset
            "pathology_type": "Fungal",
            "confidence": 0.88,
            "visual_observations": "Small water-soaked angular leaf spots strictly bounded by leaf veinlets on palmate cotton leaf",
            "distinguishing_features": "Angular spots bounded by veinlets",
            "differential_candidates": [
                {"disease_name": "Tomato Early Blight", "probability": 0.3, "pathology_type": "Fungal", "distinguishing_features": "Target rings"},
                {"disease_name": "Cotton Grey Mildew", "probability": 0.2, "pathology_type": "Fungal", "distinguishing_features": "White powdery growth"}
            ],
            "follow_up_questions": []
        }

    monkeypatch.setattr(gemini_service, "analyze_crop_image", mock_biased_vision)

    cotton_img = create_synthetic_cotton_leaf()
    diag_res, quality = await crop_vision_engine.analyze_image(
        image_bytes=cotton_img,
        crop_name="Cotton",
        farmer_notes="Blight spots appearing on my crop leaves",
        language="en"
    )

    assert diag_res.status == "diagnosed"
    assert diag_res.crop_name == "Cotton"
    # MUST NOT be Tomato Early Blight!
    assert "tomato" not in diag_res.primary_diagnosis.lower()
    assert "early blight" not in diag_res.primary_diagnosis.lower()
    assert "Bacterial Blight" in diag_res.primary_diagnosis or "Angular Leaf Spot" in diag_res.primary_diagnosis
    assert diag_res.pathology_type == "Bacterial"
    
    # Differential candidates must NOT leak Tomato
    for cand in diag_res.differential_candidates:
        assert cand.crop == "Cotton"
        assert "tomato" not in cand.disease_name.lower()

@pytest.mark.asyncio
async def test_two_stage_pipeline_rice_blight_never_classified_as_tomato(monkeypatch):
    """
    Test that Rice leaf with blight is classified as Rice Bacterial Leaf Blight or Sheath Blight,
    NEVER Tomato Early Blight!
    """
    async def mock_biased_rice_vision(*args, **kwargs):
        return {
            "success": True,
            "detected_crop": "Rice / Paddy",
            "botanical_morphology_justification": "Narrow linear blade with parallel venation",
            "is_plant_or_crop": True,
            "is_healthy": False,
            "primary_diagnosis": "Early Blight",  # Biased output
            "pathology_type": "Fungal",
            "confidence": 0.85,
            "visual_observations": "Long wavy water-soaked lesions along leaf margin on linear rice blade",
            "distinguishing_features": "Wavy margins from leaf tip downward",
            "differential_candidates": [],
            "follow_up_questions": []
        }

    monkeypatch.setattr(gemini_service, "analyze_crop_image", mock_biased_rice_vision)

    rice_img = create_synthetic_rice_leaf()
    diag_res, quality = await crop_vision_engine.analyze_image(
        image_bytes=rice_img,
        crop_name="Rice / Paddy",
        farmer_notes="Leaf margin blight expanding fast",
        language="en"
    )

    assert diag_res.status == "diagnosed"
    assert diag_res.crop_name == "Rice / Paddy"
    assert "tomato" not in diag_res.primary_diagnosis.lower()
    assert "early blight" not in diag_res.primary_diagnosis.lower()
    assert ("bacterial leaf blight" in diag_res.primary_diagnosis.lower() or 
            "sheath blight" in diag_res.primary_diagnosis.lower() or 
            "blast" in diag_res.primary_diagnosis.lower())

def test_api_endpoint_cotton_blight_elimination(client: TestClient, farmer_token: str, monkeypatch):
    """
    Test FastAPI /api/v1/disease/diagnose endpoint with Cotton photo asking about 'blight'.
    Verifies that the API output returns Cotton Bacterial Blight, and zero Tomato references.
    """
    async def mock_vision(*args, **kwargs):
        return {
            "success": True,
            "detected_crop": "Cotton",
            "botanical_morphology_justification": "Broad palmate 3-lobed leaf with radial veins",
            "is_plant_or_crop": True,
            "is_healthy": False,
            "primary_diagnosis": "Blight",
            "pathology_type": "Bacterial",
            "confidence": 0.90,
            "visual_observations": "Angular lesions bounded by veins on cotton leaf",
            "distinguishing_features": "Angular veinlet boundaries",
            "differential_candidates": [],
            "follow_up_questions": []
        }

    monkeypatch.setattr(gemini_service, "analyze_crop_image", mock_vision)

    cotton_img = create_synthetic_cotton_leaf()
    res = client.post(
        "/api/v1/disease/diagnose",
        headers={"Authorization": f"Bearer {farmer_token}"},
        files={"file": ("cotton_blight.jpg", io.BytesIO(cotton_img), "image/jpeg")},
        data={"crop_name": "Cotton", "farmer_notes": "Is this blight on my leaves?"}
    )

    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "diagnosed"
    assert data["crop_name"] == "Cotton"
    assert "tomato" not in data["disease_name"].lower()
    assert "early blight" not in data["disease_name"].lower()
    assert "bacterial blight" in data["disease_name"].lower() or "angular" in data["disease_name"].lower()
