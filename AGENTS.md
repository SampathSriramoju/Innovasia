# AGENTS.md — AI Coding Assistant Guide for Bol Kisan

This repository (**Bol Kisan**) is an offline-capable, multilingual (Telugu `te-IN`, Hindi `hi-IN`, English `en-IN`) agricultural AI platform for Indian farmers and agricultural extension officers.

Read this file before making any edits so you understand the architecture, build quirks, key entry points, and non-negotiable safety invariants.

---

## 1. Repository Map

```text
innovasia/
├── apps/
│   ├── farmer-android/          # Native Android app (Kotlin, Jetpack Compose, Room, LiteRT-LM, sherpa-onnx)
│   └── officer-dashboard/       # Extension Officer web portal (React 18, TypeScript, Vite, Tailwind CSS)
├── backend/                     # FastAPI async backend (Python, SQLAlchemy, Gemini, AGMARKNET, CIBRC safety)
├── knowledge-base/              # 23 verified agricultural collections (KB01–KB23, ICAR/CIBRC)
├── docs/                        # Architecture, security, offline vision & offline voice reports
└── README.md                    # Project overview & quickstart
```

---

## 2. Build, Test & Run Commands

### Android (`apps/farmer-android`)
- **Run all unit tests (205 tests):**
  ```powershell
  cd apps/farmer-android
  .\gradlew.bat testDebugUnitTest --no-daemon
  ```
- **Build Debug APK:**
  ```powershell
  cd apps/farmer-android
  .\gradlew.bat assembleDebug --no-daemon
  ```
- **Important Build Quirk (`buildDirectory`):**
  - Line 13 of `apps/farmer-android/app/build.gradle.kts` sets:
    `layout.buildDirectory.set(file("D:/temp/bolkisan-build/app"))`
    to avoid Windows OneDrive file-locking issues.
  - If your friend clones this repo on macOS/Linux or a machine without a `D:` drive, update or remove that line (or map `D:/temp`) before running Gradle.
  - The Gradle task `prepareOfflineModelAsset` automatically downloads/verifies `Qwen3-0.6B_dynamic_wi4b32_afp32.litertlm` (`343,490,560` bytes) into `~/.bolkisan/models/` and packages it into APK assets. You can override the local path with `-Pbolkisan.model.path=...` or `BOLKISAN_MODEL_PATH`.

### Backend (`backend`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
pytest
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Officer Dashboard (`apps/officer-dashboard`)
```powershell
cd apps/officer-dashboard
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

---

## 3. Android Architecture & Key Files (`apps/farmer-android/app/src/main/java/com/bolkisan/farmer/`)

### Startup, Data & Sync
- `BolKisanApp.kt` — Lightweight `Application.onCreate()`. Initializes `BolKisanRepository` and runs history loading, DB seeding, capability refresh, and WorkManager scheduling in a `SupervisorJob` + `CoroutineExceptionHandler` on `Dispatchers.IO`. **Never perform blocking I/O or model loading on the main thread here.**
- `MainActivity.kt` — Single-activity Jetpack Compose host (`NavHost`), starts on `Screen.Home`.
- `data/local/AppDatabase.kt` — Room database (`version = 8`, `bolkisan_farmer.db`). Migrations `4->5`, `5->6`, `6->7`, `7->8` use `addColumnIfNotExists(...)` for idempotency.
- `data/local/KnowledgePrepopulator.kt` & `MandiPrepopulator.kt` — Seeds ICAR/CIBRC agricultural packages and mandi coordinates into Room.
- `data/repository/BolKisanRepository.kt` — Central repository for auth, profile, online/offline chat, online/offline disease diagnosis, GPS location, mandi prices, and outbox sync.
- `util/NetworkObserver.kt` — `ConnectivityManager` observer; debounces `SyncWorker.enqueue` strictly on `offline -> online` transitions.

### On-Device AI & Model Lifecycle (Sequential RAM Management)
All large models are loaded **lazily** and **never simultaneously** in RAM:
- **Unified 8-Component Registry:** `domain/UnifiedOfflineModelManager.kt` tracks independent install status, progress, byte size, SHA-256 checksum, verification, and removal for:
  1. Text AI (`Qwen3-0.6B INT4`, `domain/OfflineModelManager.kt`, `domain/OfflineInferenceEngine.kt`)
  2. Telugu ASR (`IndicConformer INT8`, `domain/asr/IndicOfflineAsrManager.kt`, `IndicOfflineAsrEngine.kt`)
  3. Hindi ASR (`IndicConformer INT8`)
  4. English ASR (`FastConformer CTC INT8`)
  5. Telugu TTS (`Piper VITS Maya`, `domain/voice/LocalOfflineTtsEngine.kt`)
  6. Hindi TTS (`Piper VITS Pratham INT8`)
  7. English TTS (`Piper VITS Amy INT8`)
  8. Offline Image Analysis (`SmolVLM2-500M`, `domain/vision/OfflineVisionModelManager.kt`, `SmolVlmVisionAnalyzer.kt`, `OnDeviceCropVisionEngine.kt`)
- **Memory Handoff Rule:**
  - Before loading `SmolVLM2-500M`, call `OfflineInferenceEngine.releaseEngineForMemoryPressure()`. Close `SmolVLM2-500M` immediately after visual extraction before calling `Qwen3-0.6B` for RAG explanation.
  - Release `IndicOfflineAsrEngine.releaseRecognizer()` when recording stops.
  - Never depend on Google `SpeechRecognizer` or Google offline voice packs for offline conversations; `sherpa-onnx-2.0.3.aar` (`app/libs/`) handles local ASR and TTS.

### Safety Gate & UI Screens
- `domain/OfflineSafetyGate.kt` — Enforces banned agrochemical blocks, tank-mix blocks, dosage grounding against verified ICAR/CIBRC records, and uncertainty escalation. Applied to **both** online and offline diagnoses.
- `presentation/home/HomeScreen.kt` — Main chat + voice + quick-action hub.
- `presentation/disease/DiseaseCameraScreen.kt` — CameraX + gallery diagnosis with explicit mode badges (`ONLINE VISION`, `OFFLINE VISION`, `OFFLINE IMAGE ANALYSIS UNAVAILABLE`, `IMAGE ANALYSIS PENDING`).
- `presentation/offline/OfflineLibraryScreen.kt` — `OFFLINE VOICE AI` diagnostics, 8-component downloader/verifier, mic & TTS voice tests, and local ICAR knowledge browser.
- `presentation/voice/VoiceAssistantScreen.kt` — Dedicated voice UI.
- `presentation/farm/MyFarmScreen.kt`, `presentation/mandi/MandiDashboardScreen.kt`, `presentation/auth/LoginScreen.kt`, `RegisterScreen.kt`.

---

## 4. Non-Negotiable Engineering Rules

1. **Agricultural Safety First:** Never invent pesticide names, dosages, or confidence scores. Unknown/unclear cases must recommend agricultural officer inspection.
2. **No Fake Offline Fallbacks:** If an offline model (ASR, TTS, Vision, or SLM) is missing or fails, surface its exact status and preserve written/queued outputs instead of fabricating answers.
3. **Verify Changes:** Always run `.\gradlew.bat testDebugUnitTest --no-daemon` (Android) and/or `pytest` (backend) after edits.
