# CLAUDE.md

See [`AGENTS.md`](./AGENTS.md) for the complete architecture, build/test commands, file map, and engineering rules for **Bol Kisan**.

Quick reminders:
- **Android (`apps/farmer-android`):** `.\gradlew.bat testDebugUnitTest --no-daemon` / `.\gradlew.bat assembleDebug --no-daemon` (note `layout.buildDirectory` in `app/build.gradle.kts` points to `D:/temp/bolkisan-build/app` on Windows).
- **Backend (`backend`):** `pytest` / `uvicorn app.main:app --host 127.0.0.1 --port 8000`.
- **Dashboard (`apps/officer-dashboard`):** `npm run dev` / `npm run build`.
- **Safety & Offline AI:** Never bypass `OfflineSafetyGate.kt` / `pesticide_validator.py`, never load Qwen3-0.6B + SmolVLM2-500M + IndicConformer simultaneously in RAM, and never depend on Google `SpeechRecognizer` for offline voice.
