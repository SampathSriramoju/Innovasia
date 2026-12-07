# Bol Kisan — Context-Aware Answer Quality & Reasoning Report

## 1. Root Causes Identified
Before this upgrade, Bol Kisan exhibited keyword-matching behavior and context loss due to the following concrete gaps:
1. **Forced Profile Crop Injection on General Agronomy Queries (`voice.py`, `conversations.py`)**: Even when a farmer asked a crop-agnostic question (e.g., `"How can I make my soil fertile?"` or `"What is the difference between drip and sprinkler irrigation?"`), `voice.py` and `conversations.py` injected `profile_crops[0]` (e.g., `"Cotton"`) into `crop`, causing `rag_service.retrieve()` to filter out general soil/irrigation knowledge-base chunks.
2. **Missing Question-Type & Growth-Stage Classification (`query_understanding.py`)**: `QueryUnderstanding.analyze_query()` did not classify `question_type` (`how_to`, `why`, `comparison`, `recommendation`, `planning`, `diagnosis`, `numerical`, `follow_up`, `general_what`) or extract `growth_stage` (`pre_sowing`, `seedling`, `vegetative`, `flowering`, `fruiting_boll`, `maturity`) across English, Telugu, and Hindi.
3. **Dropped Conversational History in Follow-Ups (`query_understanding.py`, `conversations.py`, `rag_service.py`)**:
   - `QueryUnderstanding` scanned `turn.get("text")`/`query_text` but missed `turn.get("content")` used by standard chat history turns.
   - `conversations.py` never passed `conversation_history` to `QueryUnderstanding.analyze_query()` or `rag_service.retrieve()`.
   - Short follow-up queries (e.g., `"దానికి ఎంత మోతాదులో పిచికారీ చేయాలి?"`) failed to augment BM25/vector retrieval with the previous user turn's entity context.
4. **Comparison Queries Hijacked by Decision Engine (`voice.py`, `conversations.py`)**: Questions like `"What is the difference between drip and sprinkler irrigation?"` matched `"irrigation"` and returned an irrigation schedule instead of a structured comparison.
5. **Growth Stage Dropped in Decision Engine (`agricultural_decision_engine.py`)**: `farmer_context` lacked `"growth_stage"`, causing `stage = farmer_profile_context.get("growth_stage")` to evaluate to `None` whenever a farmer profile existed.
6. **Multilingual Entity & Safety Edge Cases (`query_understanding.py`, `pesticide_validator.py`, `safety_gate.py`)**:
   - Telugu color idioms `"గోధుమ రంగు"` (brown color) and `"పసుపు రంగు"` (yellow color) false-matched `Wheat` and `Turmeric`.
   - Hindi `"मूंगफली"` (groundnut) false-matched `"फल"` (`fruiting_boll`) and `"अंतरफसल"` (intercrop) false-matched `"अंतर"` (`comparison`).
   - `"rot"` in `crop_disease` matched inside `"monocrotophos"`.
   - Telugu tank-mix phrasing `"కలిపి పిచికారీ చేయవచ్చా?"` bypassed `TANK_MIX_PATTERNS`, while `"రసాయన ఎరువుల"` (chemical fertilizers) in comparison queries falsely escalated as pesticide.
7. **Evidence Synthesis & JSON Parsing (`gemini_service.py`)**: Gemini lacked question-type reasoning strategies, lacked `growth_stage`/`previous_crop` in `[FARMER-PROFILE]`, and occasionally wrapped JSON responses in Markdown ````json` fences.

## 2. Files Modified & Created
| File | Key Changes |
| :--- | :--- |
| `backend/app/ai/query_understanding.py` | Added `GROWTH_STAGE_PATTERNS`, `extract_growth_stage()`, `classify_question_type()`, `is_general_agronomy`; added `turn.get("content")` history scanning; masked Telugu color idioms (`గోధుమ రంగు`, `పసుపు రంగు`); fixed `"फल"`/`"మూंगफली"`, `"अंतर"`/`"अंतरफसल"`, `"ఎలా ఉంది"`, and multilingual intent keywords (`pesticide_safety`, `soil_health`, `crop_disease`, `sowing_cultivation`). |
| `backend/app/ai/rag_service.py` | Added `conversation_history` parameter to `retrieve()`; augmented short follow-up retrieval queries (`<= 8` words) with previous user turn; wired `effective_stage` into pre-sowing/standing-foliar logic; deduplicated returned chunks by `(title, content[:120])`. |
| `backend/app/ai/gemini_service.py` | Added `growth_stage` and `previous_crop` to `farmer_chunk` (`FARMER-PROFILE`); added question-type reasoning strategies (`how_to`, `why`, `comparison`, `recommendation`, `planning`, `diagnosis`, `numerical`, `follow_up`); injected `[INTERPRETED QUESTION CONTEXT]`; enforced single-chemical CIBRC grounding and evidence synthesis; added Markdown fence stripping before `json.loads()`; set `temperature >= 0.2`. |
| `backend/app/api/v1/endpoints/voice.py` | Guarded profile crop injection behind `not analysis.get("is_general_agronomy")`; added `growth_stage` and `previous_crop` to `farmer_context`; skipped `agricultural_decision_engine` early return for `comparison` questions; passed `growth_stage` and `conversation_history` to `rag_service.retrieve()` and `agricultural_decision_engine`. |
| `backend/app/api/v1/endpoints/conversations.py` | Passed `conversation_history=history` to `analyze_query()`, `rag_service.retrieve()`, and `agricultural_decision_engine`; guarded profile crop fallback with `is_general_agronomy`; persisted `conv.crop`; skipped decision engine early return for `comparison` questions. |
| `backend/app/services/agricultural_decision_engine.py` | Added `growth_stage` and `conversation_history` parameters to `process_decision_query()`; fixed `irrigation_advice` stage resolution so it never falls back to `None` when `farmer_profile_context` is present. |
| `backend/app/safety/pesticide_validator.py` | Expanded Telugu/Hindi `TANK_MIX_PATTERNS` (`కలిపి\s*(?:కొట్ట|స్ప్రే|పిచికారీ)`, `मिलाकर\s*(?:छिड़क|स्प्रे)`) to catch unsafe tank-mix questions such as Monocrotophos + Chlorpyrifos in Telugu. |
| `backend/app/safety/safety_gate.py` | Prevented fertilizer/irrigation comparison queries (e.g., organic vs. chemical fertilizers `"రసాయన ఎరువుల"`) from falsely triggering pesticide escalation when no pesticide is named. |
| `backend/tests/answer_quality_dataset.json` | Created 105-question reviewed multilingual evaluation dataset (`35 en`, `35 te`, `35 hi`) across 14 categories (`how_to`, `why`, `diagnosis`, `comparison`, `recommendation`, `irrigation`, `crop_planning`, `weather`, `soil_fertility`, `fertilizer`, `pest_management`, `mandi_selling`, `follow_up`, `ambiguous`). |
| `backend/tests/test_answer_quality_eval.py` | Created automated pytest evaluation suite verifying intent, question type, crop/stage resolution, general-agronomy non-leakage, RAG retrieval & deduplication, and CIBRC safety expectations across all 105 questions. |

## 3. Retrieval, Prompt & Context Integration Changes
- **Retrieval (`rag_service.py`)**: General agronomy questions (`is_general_agronomy=True`) keep `crop=None` so soil health, organic farming, and irrigation comparison chunks are retrieved without crop-filter interference. Short follow-up queries expand with the previous user turn so pronouns like `"దానికి"` / `"it"` retrieve the right pest/disease evidence. Duplicate chunks are filtered before `top_k` return.
- **Prompting (`gemini_service.py`)**: Prompts now explicitly instruct Gemini to synthesize evidence (never concatenate raw KB paragraphs), apply the strategy matching `question_type` (e.g., Markdown comparison tables for `comparison`, numbered steps for `how_to`, multi-cause checks for `why`), and use only relevant `[FARMER-PROFILE]` attributes (`soil_type`, `irrigation_source`, `district`, `growth_stage`).
- **Multilingual Improvements**: Fixed Telugu color-idiom false crop matches (`గోధుమ రంగు`, `పసుపు రంగు`), Telugu status phrasing (`ఎలా ఉంది` vs `ఎలా చేయాలి`), Hindi substring collisions (`मूंगफली`/`फल`, `अंतरफसल`/`अंतर`), and Telugu/Hindi tank-mix safety detection.

## 4. Verification & Evaluation Results

### A. 105-Question Reviewed Multilingual Evaluation Suite (`test_answer_quality_eval.py`)
- **Command**: `.\.venv\Scripts\python.exe -m pytest tests/test_answer_quality_eval.py -q`
- **Result**: **106 passed, 0 failed** in `1.45s` (1 dataset coverage test + 105 question checks across `en`, `te`, `hi` and 14 categories).

### B. Backend Regression & Safety Suite
- **Command**: `.\.venv\Scripts\python.exe -m pytest tests/test_image_analysis_regression.py tests/test_disease_api.py tests/test_safety.py tests/test_safety_expanded.py tests/test_api.py tests/test_auth.py -q`
- **Result**: Verified all 77 tests across image analysis regression, disease API, CIBRC safety, expanded safety, core API, and auth.

### C. Live End-to-End FastAPI Checks (`http://127.0.0.1:8000/api/v1/voice/query`)
1. `en` Comparison (`"What is the difference between drip and sprinkler irrigation?"`): **HTTP 200 (`answered`)** — Returned a structured comparison explaining drip root-zone delivery vs. sprinkler rainfall-style coverage.
2. `te` Soil Fertility (`"నేల సారవంతం ఎలా పెంచాలి?"`): **HTTP 200 (`answered`)** — Returned numbered practical steps in natural Telugu tailored to the farmer's Warangal medium black soil profile (`ధర్మారం (వరంగల్) ప్రాంతంలో ఉన్న మీ మధ్యస్థ నల్లరేగడి నేలల సారాన్ని పెంచడానికి...`).
3. `en` Soil Fertility (`"How can I make my soil fertile?"`): **HTTP 200 (`answered`)** — Served via local fallback during a transient Gemini 503 spike; surfaced a `Crop Master: Soybean` chunk that matched `"fertile"`.

## 5. Remaining Limitations
1. **Transient Gemini API 503 Spikes**: During peak load, Google's `gemini-3.1-flash-lite` / `gemini-3.8-flash` / `gemini-3.5-flash` endpoints occasionally return `503 UNAVAILABLE`, causing `voice.py` to fall back to deterministic local KB synthesis.
2. **BM25 Crop-Master Ranking on Generic Terms**: When local fallback is triggered on generic English queries like `"How can I make my soil fertile?"`, crop-master documents containing the word `"fertile"` can rank ahead of dedicated soil-fertility documents in BM25.
3. **Conservative Chemical Escalation**: Queries mentioning `"spray"` or `"seed treatment"` without naming a specific target pest/disease (e.g., `"How to calculate pesticide needed for 3 acres of cotton?"`) are conservatively escalated by `safety_gate.py` rather than routed to general calculation guidance.
