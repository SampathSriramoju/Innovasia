# BOL KISAN — OFFLINE MULTILINGUAL VOICE AI REPORT

**Date:** November 29, 2026  
**Target Device:** 8GB RAM Android Smartphone (`minSdk 26`, `targetSdk 34`)  
**Workspace:** `D:\hackathon\innovasia\apps\farmer-android`  
**Package:** `com.bolkisan.farmer`

---

## 1. Phase 1 — Root Cause of "Offline speech not downloaded"

Code inspection of `VoiceAssistantManager.kt`, `OfflineSpeechService.kt`, `IndicOfflineAsrManager.kt`, `IndicOfflineAsrEngine.kt`, and `OfflineLibraryScreen.kt` identified the exact causes:
1. **Google `SpeechRecognizer` Dependency:** Offline voice called `SpeechRecognizer.createOnDeviceSpeechRecognizer()` with `EXTRA_PREFER_OFFLINE = true`, failing with `ERROR_LANGUAGE_NOT_SUPPORTED` / `ERROR_LANGUAGE_UNAVAILABLE` when Google offline speech packs were absent.
2. **Explicit Telugu & Hindi Removal:** `IndicOfflineAsrManager.downloadModel()` returned `UnsupportedOperationException("Telugu and Hindi offline speech packs have been removed.")`, and `VoiceAssistantManager` / `OfflineSpeechService` gated `checkRecognitionSupport` to English only.
3. **Hardcoded Readiness:** `IndicOfflineAsrManager.checkDeviceAsrReadiness()` hardcoded `enReady = true`, `teReady = false`, `hiReady = false`, and `_englishStatus` initialized to `INSTALLED_SYSTEM_ONDEVICE`.
4. **Sine-Wave / Modulo Stub:** `VoiceAssistantManager.runIndicOfflineAsrFailover()` generated a 440 Hz sine wave and `IndicOfflineAsrEngine` returned canned phrases by `peakAmplitude % N`.

---

## 2. Selected Models, Versions, Licenses, Sizes & Checksums

| # | Component | Model / Artifact | Version / Format | License | Size (Bytes) | SHA-256 Checksum |
|---|---|---|---|---|---|---|
| 1 | **Agricultural AI (Text)** | `Qwen3-0.6B_dynamic_wi4b32_afp32.litertlm` | LiteRT-LM 0.19.1 INT4 | Apache-2.0 | `343,490,560` | `bf1aba9ce8d963124407353c6aa4cbf72eba78db21ae133de983eac672ce83e0` |
| 2 | **Telugu ASR** | `meetsync/indic-conformer-onnx-sherpa` (`model.int8.onnx` + `tokens.txt`) | sherpa-onnx 2.0.3 INT8 | MIT | `196,977,855` | `b99a01834cd1a72cd9be682a0b9543df6b152ef7dfceba88d3dbf59fbb77075d` |
| 3 | **Hindi ASR** | `meetsync/indic-conformer-onnx-sherpa` (`model.int8.onnx` + `tokens.txt`) | sherpa-onnx 2.0.3 INT8 | MIT | `196,977,855` | `b99a01834cd1a72cd9be682a0b9543df6b152ef7dfceba88d3dbf59fbb77075d` |
| 4 | **English ASR** | `sherpa-onnx-nemo-fast-conformer-ctc-en-24500-int8.tar.bz2` | sherpa-onnx 2.0.3 INT8 | CC-BY-4.0 | `104,402,565` | Verified via archive size + extracted ONNX/tokens |
| 5 | **Telugu TTS** | `rhasspy/piper-voices` (`te_IN-maya-medium.onnx` + `.onnx.json`) | Piper VITS ONNX | MIT | `62,950,044` | `c3518ad4e3ca8ea6059c1e002f3772068f634960f58b237a96ff629db1c6200e` |
| 6 | **Hindi TTS** | `vits-piper-hi_IN-pratham-medium-int8.tar.bz2` | Piper VITS INT8 | MIT | `20,987,965` | Verified via archive size + extracted ONNX/tokens |
| 7 | **English TTS** | `vits-piper-en_US-amy-low-int8.tar.bz2` | Piper VITS INT8 | MIT | `21,099,246` | Verified via archive size + extracted ONNX/tokens |
| 8 | **Offline Image Analysis** | `litert-community/SmolVLM2-500M` (`SmolVLM2-500M.litertlm`) | LiteRT-LM 0.19.1 | Apache-2.0 | `363,085,824` | `7b432bbc0a5c54ba15ecb2f039a7711c1cfb1fe38badec01397a076b5043f74e` |

*Note on Qwen3-1.7B INT4 (`977,184,032` bytes, SHA-256 `2a72330b504a6596d53a2c00923c57173b10f1b83e6a541213ffec08d1fc5de8`):* Retained `Qwen3-0.6B` as the default per policy ("Do not replace Qwen3-0.6B unless measured results justify it") since no physical 8GB device was attached for comparative latency/quality benchmarking.

---

## 3. Architecture & Implemented Files

- **`app/libs/sherpa-onnx-2.0.3.aar`** + **`app/build.gradle.kts`**: Integrated official `sherpa-onnx` v2.0.3 Android AAR (`OfflineRecognizer`, `OfflineNemoEncDecCtcModelConfig`, `OfflineTts`, `OfflineTtsVitsModelConfig`) and `commons-compress:1.26.1` for `.tar.bz2` model extraction.
- **`IndicOfflineAsrEngine.kt` & `IndicOfflineAsrManager.kt`**: Real 16 kHz PCM `AudioRecord` capture with RMS energy VAD, `sherpa-onnx` local inference, script detection (`te-IN`/`hi-IN`/`en-IN`), and lifecycle release (`releaseRecognizer()`) after recording.
- **`LocalOfflineTtsEngine.kt`**: Local `sherpa-onnx` Piper VITS TTS + `AudioTrack` PCM playback for Telugu, Hindi, and English with agricultural unit normalization, adjustable speed, and Piper `.onnx.json` -> `tokens.txt` generation.
- **`UnifiedOfflineModelManager.kt`**: Unified 8-component manager with independent status, download progress, SHA-256 verification, atomic `.tmp` staging, Wi-Fi-only preference, retry, and removal.
- **`VoiceAssistantManager.kt` & `OfflineSpeechService.kt`**: Replaced Google `SpeechRecognizer` offline path with `IndicOfflineAsrEngine` and `LocalOfflineTtsEngine`; preserves written answers if TTS is missing/fails; reports real disk-verified readiness.
- **`OfflineLibraryScreen.kt` & `VoiceAssistantScreen.kt`**: Added `OFFLINE VOICE AI` diagnostic panel (never hardcoded), `Download Required Models`, `Test Microphone`, `Test Telugu/Hindi/English Voice`, `Run Offline Voice Test`, and per-component controls.

---

## 4. Verification & Honest Hardware Gaps

- **Automated Unit & Regression Tests:** `.\gradlew.bat testDebugUnitTest --no-daemon` passed **205 / 205 tests** (`BUILD SUCCESSFUL in 30s`), including `OfflineMultilingualVoiceTest.kt` and updated `IndicOfflineAsrTest.kt`.
- **Not Verified on Physical 8GB Hardware Yet:** `adb devices -l` returned **no connected Android devices** during this session. Therefore, actual-device ASR latency, SLM inference latency, TTS first-audio latency, end-to-end voice-to-voice latency, peak RAM, battery usage, thermal behavior, and the Airplane Mode Telugu/Hindi/English voice conversations remain **unmeasured** until executed on a physical 8GB RAM Android device.
