# Bol Kisan — Mandi Price Feature Investigation & Fix Report

**Date:** 2026-11-30  
**Repository:** `D:\hackathon\innovasia`

---

## 1. Root Cause Analysis

PostgreSQL already contained **2,908** mandi price records (`mandi_price_records`) across multiple states (`2026-11-09` to `2026-11-30`), including **116 Telangana records**, **123 Tomato records**, **78 Cotton records**, and **65 Green Chilli + Chilli records**. However, farmer chat queries were failing with `"Sorry, no verified government mandi price records are currently available in the database for this crop"` due to three root causes:

1. **Unconditional Crop Injection & Defaulting in `voice.py` and `BolKisanRepository.kt`**:
   - When a farmer asked a crop-agnostic nearby-mandi question (`"What are the current mandi prices around me?"`, `"Show nearby mandi prices."`, `"Naaku daggarlo unna mandi dharalu cheppu"`), `BolKisanRepository.askQuestion(...)` injected the last crop from conversation history (`_historyFlow.value.lastOrNull()?.crop`), and `voice.py` forced `target_crop = crop or "Cotton"` when no crop was named.
   - If the injected/default crop had no records nearby (or was a non-mandi tag like `"Crop"`/`"Organic"`), the query returned `"no verified government mandi price records are currently available"`.
2. **Missing Synonym Expansion in `mandi_location_service.py`**:
   - Queries for `"Chilli"` did not match `"Green Chilli"` or `"Dry Chillies"` in PostgreSQL, and `"Paddy"`/`"Chickpea"`/`"Red Gram"` missed AGMARKNET naming variants.
3. **External Government API Credentials (`DATA_GOV_IN_API_KEY`)**:
   - `backend/.env` has placeholder `DATA_GOV_IN_API_KEY="your_data_gov_in_api_key_here"` -> `api.data.gov.in` returns `HTTP 403 {"error": "Key not authorised"}` (tested live).
   - Testing `api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070` with the public sample key returned `HTTP 429 {"error": "Rate limit exceeded"}` (confirming network reachability, gated by API key).
   - `https://enam.gov.in/web/dashboard/trade-data` returned `HTTP 403 Forbidden` (WAF/bot protection).

---

## 2. Government Data Sources Tested

| Source | Endpoint / Resource | Availability Result |
| :--- | :--- | :--- |
| **AGMARKNET / data.gov.in** | `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070` | **Reachable / Key Blocked**: `403 Key not authorised` with `.env` placeholder; `429 Rate limit exceeded` with public sample key. |
| **e-NAM Portal** | `https://enam.gov.in/web/dashboard/trade-data` | **Blocked**: `HTTP 403 Forbidden` (WAF). |
| **PostgreSQL `mandi_price_records`** | Local DB (`bolkisan`) | **PASS**: `2,908` records (`2026-11-09` to `2026-11-30`), `116` Telangana records, `544` sync logs. |

---

## 3. Changes Implemented

| File | Change Summary |
| :--- | :--- |
| `backend/app/api/v1/endpoints/voice.py` | Removed forced `"Cotton"` / profile-crop injection for crop-agnostic mandi queries; added `format_nearby_mandis_overview` path returning nearby commodities grouped by mandi; added explicit location prompt when GPS, saved profile location, and district are all missing. |
| `backend/app/services/mandi_location_service.py` | Added commodity synonym expansion (`Chilli` / `Green Chilli` / `Dry Chillies`, `Paddy` / `Rice`, `Chickpea` / `Bengal Gram`, `Red Gram` / `Arhar` / `Tur`, `Cotton` / `Kapas`) in PostgreSQL queries. |
| `backend/app/services/mandi_price_service.py` | Added `format_nearby_mandis_overview(...)` (deduplicated by market + commodity) and enhanced `generate_mandi_recommendation(...)` with a multi-mandi Markdown comparison table, arrival date, freshness age note (>1 day old), and data source. |
| `backend/app/services/smart_selling_service.py` | Replaced `"₹0"` transport cost output on 0 km local markets with `"Local market (minimal transport cost)"` across TE/HI/EN. |
| `backend/app/ai/gemini_service.py` | Changed `if self.client:` to `if self.is_text_available():` in `generate_mandi_response` to avoid wasted 400 calls when `GEMINI_API_KEY` is a placeholder. |
| `backend/app/api/v1/endpoints/market_prices.py` | Unified `/api/v1/market-prices/nearby` with `mandi_location_service.get_nearby_mandis` for full parity with `/api/v1/mandi/nearby`. |
| `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/data/repository/BolKisanRepository.kt` | Prevented injecting previous conversation crop into crop-agnostic mandi/price queries in `askQuestion(...)`. |

---

## 4. Test Results

### A. Backend Pytest Suites
- `pytest tests/test_mandi_nearby_api.py tests/test_mandi_system.py tests/test_mandi_intelligence_clarity.py tests/test_mandi_nearby.py`: **PASS (33/33 passed)**

### B. End-to-End `/api/v1/voice/query` Scenario Verification
| Scenario | Status | Observed Output |
| :--- | :--- | :--- |
| 1. Nearby prices without crop | **PASS** | Returns `Nearby Government Mandi Prices (within 100 km, ₹/Quintal)` grouped by mandi. |
| 2. Tomato prices near farmer (Hyderabad GPS) | **PASS** | Returns `Bowenpally APMC` (`₹2,150/q`, `10.7 km`) + comparison table. |
| 3. Chilli prices near farmer (Warangal GPS) | **PASS** | Returns `Khammam APMC` (`₹19,600/q`, `99.9 km`) + comparison table. |
| 4. Cotton prices near farmer (Warangal GPS) | **PASS** | Returns `Kagaznagar APMC` (`₹9,000/q`, `55.7 km`) + comparison table. |
| 5. Telugu mandi query (`నాకు దగ్గర్లో ఉన్న మండి ధరలు చెప్పు`) | **PASS** | Returns Telugu nearby mandi table grouped by `Warangal APMC`. |
| 6. Hindi mandi query (`मेरे पास के मंडी में टमाटर का भाव क्या है?`) | **PASS** | Returns Hindi Tomato comparison table (`Bowenpally APMC`, `₹2,150/q`). |
| 7. GPS denied (uses saved farmer profile location) | **PASS** | Uses saved profile coordinates (`Warangal APMC`) instead of failing. |
| 8. Farmer outside Telangana (Punjab GPS) | **PASS** | Returns `Khanna APMC` (`41.5 km`, `₹5,000/q`) for Onion. |
| 9. Commodity with no reported prices (`Saffron`) | **PASS** | Returns `no_record_available` without fabricating prices. |
| 10. Selling recommendation (`20 quintals of tomatoes`) | **PASS** | Calculates gross value (`₹72,000`), transport cost (`₹8,900`), and net realization. |

### C. Android Build & Physical Device
- **Android Unit Tests & APK Build**: Pending final rebuild after `BolKisanRepository.kt` edit.
- **Physical Device Install**: **NOT TESTED** (`adb devices -l` showed no attached device).

---

## 5. Remaining Blockers
1. **Live `DATA_GOV_IN_API_KEY`**: Set a valid, active `DATA_GOV_IN_API_KEY` in `D:\hackathon\innovasia\backend\.env` so `MandiScheduler` ingests fresh daily AGMARKNET records instead of falling back after HTTP 403.
2. **Live `GEMINI_API_KEY`**: Set a valid `GEMINI_API_KEY` in `D:\hackathon\innovasia\backend\.env` for LLM-phrased summaries (deterministic advisory works without it).
