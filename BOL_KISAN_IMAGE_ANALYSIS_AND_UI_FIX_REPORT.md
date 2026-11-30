# Bol Kisan — Image Analysis & UI Fix Report

**Date:** 2026-11-30  
**Repository:** `D:\hackathon\innovasia`  
**APK Output:** `C:\Users\Sampath Sriramoju\OneDrive\Desktop\Hacakthon\innovasia\app-debug.apk` (`D:\hackathon\innovasia\app-debug.apk`)

---

## 1. Root Cause Analysis

### A. Image Analysis Failure ("Online AI Vision server unreachable" & Fabricated Fallback)
1. **Unconfigured `GEMINI_API_KEY` in `backend/.env`**:  
   `D:\hackathon\innovasia\backend\.env` is an exact copy of `.env.example` (`743 bytes`) containing the placeholder `GEMINI_API_KEY="your_gemini_api_key_here"`. As a result, `/health` and `/api/v1/health` report `"ai_vision": "unavailable"`, `"gemini_text": "unavailable"`, and `"gemini_vision_available": false`.
2. **Android Error Masking & Missing Retry UI**:  
   - `BolKisanRepository.askQuestionWithAttachment(...)` previously discarded the underlying exception message from `diagnoseDisease(...)` and replaced it with a generic English string, while `diagnoseDisease(...)` did not differentiate HTTP `401` (expired/missing JWT), HTTP `503` (vision service unavailable), and network connectivity errors.
   - `BolKisanRepository.formatDiagnosisResponseStatic(...)` still contained a legacy `"offline_vision_unavailable"` string claiming offline models were excluded and a ticket was queued for automatic Gemini sync.
   - `HomeScreen.kt` only displayed a transient `Toast` on failure without an inline localized error banner or **Retry** button.
3. **Prior Regressions in Commit `edab9f3` (Reverted/Fixed Here)**:  
   - `backend/app/api/v1/endpoints/disease.py` had replaced `Depends(get_current_user_payload)` with `Depends(get_optional_current_user_payload)`, disabling mandatory JWT authentication on `/api/v1/disease/diagnose`.
   - `backend/app/ai/crop_vision_engine.py` had added a pixel-color heuristic (Path B) that fabricated `0.82`-confidence diagnoses (defaulting to Cotton Bacterial Blight) when Gemini Vision was unavailable.

### B. Port 8000 Conflict (`[WinError 10048]`)
- `netstat -ano | findstr :8000` confirmed **PID `3844`** is actively bound to `0.0.0.0:8000` (`LISTENING`) with active LAN connections from `192.168.0.104` (Android device) to `192.168.0.150:8000`.
- Attempting to start a second Uvicorn instance on port `8000` triggers `[WinError 10048]` because PID `3844` already owns the socket.
- Windows Firewall inbound rules (`BolKisan FastAPI`, `python.exe`) are enabled and allowing traffic on port `8000`.

### C. Voice Advisory Removal
- The Voice Advisory audio player card (heading, waveform visualizer, play/pause, progress scrubber, 1x speed control, copy button, and auto-speak triggers) was removed from `HomeScreen.kt` with zero backend modifications and without touching microphone input or speech-to-text.

---

## 2. Exact Files Modified

| File | Change Summary |
| :--- | :--- |
| `backend/app/api/v1/endpoints/disease.py` | Restored `Depends(get_current_user_payload)` on `/api/v1/disease/diagnose` and `/analyze-image` so unauthenticated/expired tokens return HTTP `401`. |
| `backend/app/ai/crop_vision_engine.py` | Removed fabricated pixel-color heuristic (Path B); restores safe `vision_unavailable` response when Gemini Vision is unavailable. |
| `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/data/repository/BolKisanRepository.kt` | Propagated actual localized (`te`/`hi`/`en`) errors for HTTP `401`, `503`, `vision_unavailable`, and network errors; removed misleading offline-sync-ticket text. |
| `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/presentation/home/HomeScreen.kt` | Verified Voice Advisory card removal; added inline localized error banner with **Retry** and dismiss controls while preserving `attachedPhotoFile`, `attachedPhotoBitmap`, and `typedQuery`. |
| `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/presentation/disease/DiseaseCameraScreen.kt` | Surfaced localized error message in `escalationNotice` on `diagnoseDisease` failure while preserving captured photo for retry. |

---

## 3. Verification Matrix

| Check / Scenario | Status | Details / Evidence |
| :--- | :--- | :--- |
| **Voice Advisory Card Removed from UI** | **PASS** | `git grep` confirms zero `VOICE ADVISORY` / `వాయిస్ వినండి` / player card elements remain in `HomeScreen.kt`. Mic & STT preserved. |
| **Port 8000 & LAN Health Check** | **PASS** | `http://192.168.0.150:8000/health` returned `HTTP 200` (`backend_api: connected`, `database: connected`). PID `3844` owns `0.0.0.0:8000`. |
| **Backend Auth & Connectivity Tests (`test_vision_connectivity.py`)** | **PASS** | **7/7 passed**: health discrete status, simulated vision unavailable, explicit ticket, `503` header, unauthenticated `401`, expired token `401`, timeout handling. |
| **Backend Regression Suite (`test_pending_image_regression_suite.py`)** | **PASS (7/9) / BLOCKED (2/9)** | **7 passed** (offline pending, vision unavailable, expired token `401`, timeout, sync, non-plant rejection, text-only query). Scenarios 1 & 3 (live Gemini Vision Cotton/Tomato) **BLOCKED** because `backend/.env` has placeholder `GEMINI_API_KEY`. |
| **Live Gemini Vision API Call** | **BLOCKED** | `backend/.env` has placeholder `GEMINI_API_KEY="your_gemini_api_key_here"`; `/health` reports `gemini_vision_available: false`. Needs a valid Google AI Studio key in `backend/.env`. |
| **Android Unit Tests (`testDebugUnitTest`)** | **PASS** | `./gradlew.bat testDebugUnitTest assembleDebug` exited with code `0` (`BUILD SUCCESSFUL`). |
| **Fresh APK Build (`assembleDebug`)** | **PASS** | Built and copied to `C:\Users\Sampath Sriramoju\OneDrive\Desktop\Hacakthon\innovasia\app-debug.apk` (`223,645,745` bytes). |
| **Physical Device Install & E2E Tests (Scenarios 1–10)** | **NOT TESTED** | `adb devices -l` returned `List of devices attached` (no physical device connected via USB/ADB in this session). |

---

## 4. Remaining Actions Required by User

1. **Configure Live Gemini API Key**: Replace `GEMINI_API_KEY="your_gemini_api_key_here"` in `D:\hackathon\innovasia\backend\.env` with a valid Gemini API key, then restart the Uvicorn server (PID `3844`) so `/health` reports `"gemini_vision_available": true`.
2. **Install & Test on Physical Device**: Install [`app-debug.apk`](file:///C:/Users/Sampath%20Sriramoju/OneDrive/Desktop/Hacakthon/innovasia/app-debug.apk) on the Android phone (connected to the same Wi-Fi LAN as `192.168.0.150:8000`), sign in, and verify gallery/camera image analysis and the Retry banner.
