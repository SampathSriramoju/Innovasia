# BOL KISAN — GENUINE OFFLINE AGRICULTURAL IMAGE ANALYSIS REPORT

**Date:** November 29, 2026  
**Workspace:** `D:\hackathon\innovasia\apps\farmer-android`  
**Package:** `com.bolkisan.farmer`

---

## 1. Phase 1 — Model Selection Summary

- **Selected Vision-Language Model:** **`SmolVLM2-500M`** (`litert-community/SmolVLM2-500M`, `SmolVLM2-500M.litertlm`)
  - **File Size:** `363,085,824` bytes (346.27 MiB)
  - **SHA-256:** `7b432bbc0a5c54ba15ecb2f039a7711c1cfb1fe38badec01397a076b5043f74e`
  - **License:** Apache-2.0
  - **Runtime:** Google `litertlm-android:0.19.1` (`EngineConfig` with `visionBackend = Backend.GPU()` and CPU fallback; image input via `Content.ImageBytes`).
- **Why Not Alternatives:**
  - `InternVL3.5-1B`: ~800 MB–1.3 GB quantized, 1.5–2.0 GB RAM, no official `.litertlm` build.
  - `FastVLM-0.5B`: 1.08 GiB (`1,156,342,768` bytes) generic `.litertlm`, ~3× larger download than SmolVLM2-500M.
  - `Gemma-3n-E2B`: ~1.5–2.0 GB INT4, ~2 GB active RAM.
  - Existing `bolkisan_crop_vision_v1.tflite` (MobileNet-V2 PlantVillage): Only 38 lab-background classes; lacks Cotton, Rice, Chilli, and Groundnut.

---

## 2. Implemented Architecture & Deliverables

1. **Model Provisioning & Storage Manager (`OfflineVisionModelManager.kt`)**:
   - Verifies exact byte size (`363,085,824` B), SHA-256 checksum, hardware RAM (`>= 3.4 GB` total, `>= 750 MB` free), and storage (`>= 500 MB` free).
   - Atomic download (`downloadVisionModel`) and USB/file import (`importVisionModelFromStream`) via `.tmp` staging + `renameTo`.
   - Persistent `SharedPreferences` verification ledger (`bolkisan_vision_verification_ledger`) for O(1) startup checks without main-thread hashing.
   - Model removal (`deleteVisionModel`) and reinstallation support.
2. **Sequential Memory Lifecycle (`OfflineInferenceEngine.kt` + `SmolVlmVisionAnalyzer.kt`)**:
   - `OfflineInferenceEngine.releaseEngineForMemoryPressure()` safely unloads `Qwen3-0.6B` under `mutex.withLock` before `SmolVLM2-500M` is initialized.
   - `SmolVlmVisionAnalyzer.analyzeImageWithSmolVlm()` passes actual decoded JPEG bytes via `Content.ImageBytes`, extracts structured visual observations, and closes the VLM `Engine` in `finally` before `Qwen3-0.6B` runs for RAG explanation.
3. **Agricultural RAG & Safety Pipeline (`OnDeviceCropVisionEngine.kt` + `BolKisanRepository.kt` + `OfflineSafetyGate.kt`)**:
   - Pipeline: `Photograph -> Quality Gate -> SmolVLM2-500M -> Visual Symptom Extraction -> Crop Mismatch / Healthy / Unrelated / Uncertainty Gates -> Strict Room ICAR Retrieval (no arbitrary fallback) -> Qwen3-0.6B Explanation -> OfflineSafetyGate`.
   - `OfflineSafetyGate` is now applied to **both** online (`Gemini Vision`) and offline (`SmolVLM2-500M`) diagnoses.
   - When offline and `SmolVLM2-500M` is not installed, `BolKisanRepository.diagnoseDisease` queues the photograph into `pending_sync_tickets` (`IMAGE_ANALYSIS_PENDING`) without inventing a diagnosis.
4. **Updated Android UI (`DiseaseCameraScreen.kt`, `NetworkStatusBar.kt`, `OfflineLibraryScreen.kt`)**:
   - Explicit mode indicators: `ONLINE VISION`, `OFFLINE VISION`, `OFFLINE IMAGE ANALYSIS UNAVAILABLE`, `IMAGE ANALYSIS PENDING`.
   - Displays visual observations, Qwen3 + ICAR explanation, uncertainty/officer-review warnings, and speaks results via offline TTS.
   - `OfflineLibraryScreen.kt` includes a dedicated `Offline Vision (SmolVLM2-500M)` provisioning card.

---

## 3. Verification Results & Honest Limitations

### Verified in This Session
- **Unit & Regression Tests:** `.\gradlew.bat testDebugUnitTest --no-daemon` passed **200 / 200 tests** (including 8 new tests in `OfflineVisionPipelineTest.kt` and all existing `OnDeviceCropVisionTest`, `OfflineSafetyRulesTest`, and `OfflineModelTest` suites).

### Not Verified in This Session (Requires Physical Hardware & Field Dataset)
- **Physical Device Benchmarks (Phase 5 / Phase 7):** `adb devices -l` returned **no connected Android devices** during this session. Therefore:
  - Model init time, preprocessing time, `SmolVLM2-500M` inference latency, peak RAM, CPU/GPU/NPU utilization, battery, thermal behavior, and 3GB/4GB RAM compatibility are **not measured yet** and are **not claimed**.
  - The 12 Airplane Mode camera tests and on-device logcat proof (`[SmolVLM2] Model loaded locally`, `Image bytes prepared`, `Vision inference executed`) must be executed on a physical Android phone after installing the APK and downloading `SmolVLM2-500M` in `Offline Library`.
- **Field Dataset Evaluation (Phase 6):** Real-world per-class precision, recall, macro F1, confusion matrix, false-positive rate, out-of-domain rejection rate, and calibration quality require an agricultural-expert-reviewed field-image dataset split by plant/farm; no synthetic accuracy numbers are claimed.
