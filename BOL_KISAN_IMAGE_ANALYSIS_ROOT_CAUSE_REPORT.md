# BOL KISAN — Image Analysis Root Cause Report

**Date:** 2026-12-01  
**Repository:** `D:\hackathon\innovasia` (Branch: `fix/image-analysis-complete`)  
**Audit Method:** Gravitas + 5 Parallel Specialist Subagents (Android, FastAPI/Backend, Gemini Vision, RAG/KB, QA/Security)

---

## 1. Executive Summary & Exact Failure Points

The image-analysis pipeline was failing due to **multiple compounding root causes** across configuration, backend logic, RAG filtering, and Android image handling:

### A. Gemini API Key & `/health` Misreporting (CRITICAL BLOCKER)
- **Root Cause:** `D:\hackathon\innovasia\backend\.env` still contains the 24-character placeholder `GEMINI_API_KEY="your_gemini_api_key_here"` (and OS environment variable `GEMINI_API_KEY` is unset).
- **Misleading `/health` Bug (`backend/app/main.py:85-107`):** `/health` and `/api/v1/health` previously checked `not gemini_key.startswith("your-")` (hyphen) instead of `your_` (underscore), and `len > 8`. Because the 24-char placeholder passed that check, `/api/v1/health` falsely reported `"is_configured": true, "status": "configured_and_ready"` even while `"gemini_vision_available": false`.
- **Fix:** Updated `/health` to reject `your_`, `your-`, `replace`, `dummy`, `placeholder`, and keys `<= 20` chars, now accurately reporting `"is_configured": false, "status": "unconfigured_api_key_missing"`.

### B. Remaining Fabricated Pixel-Color Diagnosis Fallback (`backend/app/ai/crop_vision_engine.py:1691-1720`)
- **Root Cause:** Path B (executed when Gemini Vision is unavailable) still contained a pixel-average heuristic (`red_ratio < 0.82 and color_std < 28.0 and quality.foliage_ratio > 0.40 and not farmer_notes`) that fabricated a `healthy_crop` diagnosis (`confidence=0.85`) even when Gemini Vision never analyzed the image.
- **Fix:** Removed the pixel-color heuristic completely. When Gemini Vision is unavailable, `CropVisionEngine.analyze_image()` now always returns `status="vision_unavailable"`, `confidence=0.0`, `is_escalated=True`, and propagates `error_type`.

### C. `is_clean_leaf_illustration` Overriding Real Diseases (`backend/app/ai/crop_vision_engine.py:1160-1208`)
- **Root Cause:** `is_clean_leaf_illustration` did not check whether Gemini actually diagnosed the leaf as healthy (`is_healthy=True`). Any disease whose `visual_observations` lacked a hardcoded word like `"spot"` or `"lesion"` (e.g. `"Concentric dark rings on lower leaves"`) was silently overridden to `healthy_crop`!
- **Fix:** Constrained `is_clean_leaf_illustration` to only apply when `is_healthy=True` or `primary_diagnosis` indicates healthy/non-plant.

### D. Gemini Vision Service Gaps (`backend/app/ai/gemini_service.py`)
- **Hardcoded `mime_type="image/jpeg"`:** `crop_vision_engine.py` hardcoded `mime_type="image/jpeg"` even for PNG/WebP uploads. Now `disease.py` detects magic bytes (`image/jpeg`, `image/png`, `image/webp`) and forwards the real `mime_type`.
- **Error Differentiation & 429 Backoff:** `analyze_crop_image()` previously lumped `401/403` (invalid key), `429` (rate limit), `404` (model unavailable), and `15s` timeouts into a generic error. Now differentiates `missing_api_key`, `invalid_api_key`, `rate_limited` (with 1.5s retry on transient 429), `model_unavailable`, and `timeout` (fixed `"10s"` log typo to `"15s"`).
- **Nutrient Deficiency & Empty JSON List:** Added visual diagnostic criteria for N/K/Mg/Fe/Zn deficiencies to the Gemini Vision prompt, and guarded against empty JSON list `[]` responses.

### E. FastAPI Preprocessing & WebP Support (`backend/app/api/v1/endpoints/disease.py`)
- **WebP Rejected (`400`):** `sanitize_image_bytes()` only accepted JPEG/PNG magic bytes. Added WebP magic-byte validation (`RIFF...WEBP`) and Pillow re-encoding.
- **Corrupt Bytes Fallback:** Previously returned raw unstripped bytes if Pillow failed; now raises `HTTP 400 Bad Request`.
- **Quality Gate Chlorosis False Rejections (`crop_vision_engine.py:137-143`):** Expanded HSV foliage mask to include chlorotic/necrotic yellow-amber leaf tissue (`H: 10-24, S>=30, V>=30`) so severely diseased leaves are not rejected as `NON_PLANT_IMAGE` before Gemini runs.

### F. Agricultural RAG & SafetyGate Findings (`rag_service.py`, `pesticide_validator.py`)
- **Blank Crop Filter Bug (`rag_service.py:1007-1013`):** Documents with empty/None `crop` in collections outside `KB01-05/07/08/20` matched every crop query. Fixed so blank `crop` documents are rejected when a crop filter is active.
- **Dropped `target` & `language` (`rag_service.py:409-419`):** `rag_chunks.json` loader hardcoded `"target": None` and omitted `"language"`; now preserved.
- **Multi-Word `concept_seeds` Never Matched (`rag_service.py:257-268`):** Checked single tokens only, so `"pink bollworm"` and `"fall armyworm"` never fired; fixed to also match against joined token text.
- **SafetyGate Escalation Swallowed in Vision (`crop_vision_engine.py:1577-1660`):** Banned/off-label chemical queries in `farmer_notes` set `chemical_safety_warning` without setting `is_escalated=True` or surfacing the warning in `treatment`. Fixed.
- **PesticideValidator Blank `rec_crop` & Per-Liter Rate (`pesticide_validator.py:695, 1030`):** Guarded `bool(rec_crop)` and fixed `per_liter_rate` when `dilution_water_liters` lists `L/ha` before `L/acre`.

### G. Android Image Pipeline & Connectivity (`apps/farmer-android`)
- **Missing Runtime `CAMERA` Permission in `HomeScreen.kt`:** `TakePicture()` launched without checking/requesting `Manifest.permission.CAMERA`. Added `cameraPermissionLauncher`.
- **Main-Thread Bitmap Decoding & OOM Risk:** `HomeScreen.kt` and `DiseaseCameraScreen.kt` decoded/rotated bitmaps synchronously on the main thread, and `DiseaseCameraScreen.kt`'s CameraX path skipped EXIF rotation and 1920px downscaling entirely. Moved both to `Dispatchers.IO` using `inJustDecodeBounds` + `inSampleSize` + EXIF normalization + JPEG 92 compression.
- **Deceptive Error UI & Stale Status Badges:** `DiseaseCameraScreen.kt` rendered error notices in a green `CheckCircle` card; changed to a red error banner with a **Retry** button. `HomeScreen.kt` now runs `repository.checkBackendConnection()` on `isOnline` changes and distinguishes `ONLINE` vs `SERVER OFFLINE`.
- **Hardcoded `"image/jpeg"` in `BolKisanRepository.kt`:** Now detects JPEG/PNG/WebP magic bytes before multipart upload.
- **Host LAN IP Verified:** `ipconfig` / `Get-NetIPAddress` confirmed host Wi-Fi IPv4 is `192.168.0.150` (matching `build.gradle.kts` and `network_security_config.xml`).
