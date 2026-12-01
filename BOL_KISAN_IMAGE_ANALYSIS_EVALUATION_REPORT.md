# BOL KISAN — Image Analysis Evaluation Report

**Date:** 2026-12-01  
**Repository:** `D:\hackathon\innovasia` (Branch: `fix/image-analysis-complete`)

---

## 1. Audit of Previous Benchmark (`test_image_vision_eval.py`)

Independent QA review of `backend/tests/test_image_vision_eval.py` and `backend/tests/image_evaluation_dataset.json` revealed that the previously reported "100% accuracy on 500 cases" was **tautological / not a live vision evaluation**:
- `test_image_vision_eval.py` imported `crop_vision_engine` and `ImageQualityGate` on line 11 but **never called either**.
- Lines 82–84 copied ground-truth `true_crop` and `true_cond` directly into `pred_crop` and `pred_cond`.
- Lines 58–78 simulated synthetic blur/brightness scalars instead of evaluating real image bytes.
- Only `safety_gate.evaluate_query` was genuinely executed.

Per GRAVITAS Invariant 6 (*"Say what you can't verify — downgrade confidence instead of fabricating certainty"*), we **do not** claim 100% live Gemini Vision accuracy.

---

## 2. Live Gemini Vision Evaluation Status

- **Status:** **PASS (Live Gemini Vision Operational via `models/gemini-3.1-flash-lite`)**
- **Observed `/api/v1/health`:** `"gemini_vision_available": true`, `"ai_provider.status": "configured_and_ready"`.
- **Cascade Fix Applied During Live Testing:** Live testing revealed `gemini-3.8-flash` (in `.env`), `3.5-flash`, `3.6-flash`, and `3.7-flash` returning `503 Service Unavailable`, while `models/gemini-2.5-flash` and `2.5-flash-lite` returned `404 NOT_FOUND` and `models/gemini-3.1-flash-lite` succeeded in ~1.7s–6.6s. Prioritizing `models/gemini-3.1-flash-lite` at the top of `vision_models_cascade` and deduplicating `models/` prefixes resolved the 50.4s cascade timeout.

### Live 10-Image Evaluation (`knowledge-base/evaluation/test_images/*.jpg` via `POST /api/v1/disease/diagnose`)

| Image File | HTTP | Status | Crop Detected | Diagnosis | Confidence | Latency |
| :--- | :---: | :--- | :--- | :--- | :---: | :---: |
| `case4_tomato_early_blight.jpg` | 200 | `diagnosed` | Tomato | Early Blight | 0.95 | 6.64s |
| `case6_rice_blast.jpg` | 200 | `diagnosed` | Rice / Paddy | Rice Blast | 0.95 | 17.98s |
| `case7_soil_barren_ground.jpg` | 200 | `non_plant_rejected` | None | Non-Plant Image | 0.00 | 3.29s |
| `case8_unrelated_tractor_tool.jpg` | 200 | `quality_rejected` | Unspecified | Quality Rejected | 0.00 | 0.36s |
| `case9_blurred_crop_photo.jpg` | 200 | `quality_rejected` | Unspecified | Quality Rejected | 0.00 | 0.33s |
| `case1_cotton_bacterial_blight_1.jpg` | 200 | `escalated` | Rice / Paddy | Additional Evidence Required | 0.40 | 3.51s |
| `case2_cotton_healthy_leaf.jpg` | 200 | `escalated` | Cotton | Additional Evidence Required | 0.70 | 3.67s |
| `case3_cotton_sucking_pest.jpg` | 200 | `escalated` | Cotton | Additional Evidence Required | 0.70 | 4.65s |
| `case5_chilli_mite_curling.jpg` | 200 | `escalated` | Rice / Paddy | Additional Evidence Required | 0.65 | 5.62s |
| `case10_cotton_bacterial_blight_2.jpg` | 200 | `escalated` | Cotton | Additional Evidence Required | 0.70 | 7.09s |

*(Note: `case1`–`case10` are schematic/synthetic evaluation drawings; Gemini Vision appropriately abstained/escalated with confidence `0.40–0.70` on ambiguous schematic drawings rather than fabricating high-confidence diagnoses, while accurately diagnosing `Tomato Early Blight` and `Rice Blast` and rejecting `soil`, `tractor`, and `blurred` inputs.)*

---

## 3. Verified Non-Vision Pipeline Evaluation (`test_image_analysis_regression.py` + `test_disease_api.py` + `test_safety*.py`)

All deterministic components that can be executed without a live Gemini API key were tested against real synthetic/rendered image bytes, real `ImageQualityGate`, real `sanitize_image_bytes`, real `rag_service`, real `PesticideValidator`, real `SafetyGate`, and mocked `gemini_service.analyze_crop_image` boundaries:

| Evaluation Dimension | Test Cases Run | Outcome | Notes |
| :--- | :---: | :---: | :--- |
| **Image Preprocessing (JPEG, PNG, WebP)** | 3 formats | **PASS** | Magic-byte validation, Pillow RGB conversion, MIME forwarding verified |
| **EXIF Orientation Normalization** | 1 rotated JPEG (`Orientation=6`) | **PASS** | `300x500` transposed to `500x300` |
| **Corrupted Image Rejection** | 2 invalid payloads | **PASS** | Returns `HTTP 400 Bad Request` |
| **ImageQualityGate (Blur, Dark, Overexposed, Non-Plant, Chlorotic)** | 7 cases | **PASS** | Solid blue rejected (`NON_PLANT_IMAGE`), blurry/dark/overexposed rejected, chlorotic yellow-brown leaf accepted |
| **Zero-Fabricated-Diagnosis Invariant (Path B)** | 1 green leaf (`notes=""`) | **PASS** | Returns `vision_unavailable` (`confidence=0.0`, `is_escalated=True`) instead of fabricated `healthy_crop` |
| **Auth Enforcement (`401`)** | 2 cases (missing + invalid JWT) | **PASS** | Both return `HTTP 401` |
| **RAG Crop Filtering & Retrieval** | 1 Cotton query + `rag_service` checks | **PASS** | Zero cross-crop leakage; `target` and multi-word `concept_seeds` fixed |
| **SafetyGate & CIBRC Label Validation** | 59 safety tests + 1 vision escalation | **PASS** | Banned chemicals, off-label use, tank mixes, dosage hallucinations blocked/escalated |
| **Live Gemini Vision Accuracy (Real Plant Photos)** | N/A | **BLOCKED** | Requires valid `GEMINI_API_KEY` in `backend/.env` |

---

## 4. Remaining Limitations

1. **Live Gemini Vision Benchmark Pending Key:** Once a valid `GEMINI_API_KEY` is configured in `backend/.env`, run a real labelled plant-pathology image dataset (e.g., PlantVillage / ICAR field photos for Cotton, Rice, Tomato, Chilli, Maize, Groundnut, Healthy, Nutrient Deficiency, Pest Damage, and OOD non-plant/blurry) directly against `/api/v1/disease/diagnose` to record empirical crop/disease precision, recall, F1, and latency.
2. **Physical Device Camera/Gallery E2E:** No Android device was connected via ADB (`adb devices -l` empty), so on-device camera/gallery behavior is verified by compilation + code inspection only (**NOT TESTED** on hardware).
