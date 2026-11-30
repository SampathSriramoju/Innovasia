# Bol Kisan — Offline AI & Voice Archive (`offline-archive/`)

This directory preserves **all** offline AI, speech, vision, IVR, SMS, Room database, and background sync components from Bol Kisan so the active Android app can ship as a lightweight **online-only** build while retaining 100% of the offline implementation for future restoration.

---

## 1. Archive Structure

```text
offline-archive/
├── README.md                              # This restoration & inventory guide
├── models/                                # Archived binaries, tokens, manifests & native AAR
│   ├── bolkisan_qwen3_0_6b_int4.litertlm  # Qwen3-0.6B INT4 LiteRT-LM SLM (343,490,560 B)
│   ├── bolkisan_crop_vision_v1.tflite     # MobileNet-V2 PlantVillage classifier (11,572,700 B)
│   ├── crop_disease_labels.txt            # 56 crop/disease labels
│   ├── indic_asr_tokens.txt               # Indic ASR vocabulary tokens
│   ├── model_manifest.json                # Model manifest v2.2
│   └── sherpa-onnx-2.0.3.aar              # Prebuilt sherpa-onnx v2.0.3 Android AAR (52,411,426 B)
├── android-source/                        # Full Kotlin package tree of offline components
│   ├── domain/
│   │   ├── OfflineModelManager.kt         # Qwen3-0.6B provisioning & capability manager
│   │   ├── OfflineInferenceEngine.kt      # LiteRT-LM Engine/Conversation & RAG runner
│   │   ├── OfflineKnowledgeFormatter.kt   # Multilingual farmer-friendly formatter
│   │   ├── UnifiedOfflineModelManager.kt  # 8-component unified offline model manager
│   │   ├── OfflineSafetyGate.kt           # Agricultural safety gate
│   │   ├── asr/                           # IndicConformer INT8 / FastConformer ASR
│   │   ├── vision/                        # SmolVLM2-500M + OnDeviceCropVisionEngine
│   │   ├── ivr/                           # Offline IVR manager & speech service
│   │   ├── sms/                           # SMS fallback & segment calculator
│   │   └── voice/                         # LocalOfflineTtsEngine (Piper VITS), OfflineIVRManager
│   ├── data/
│   │   ├── local/                         # AppDatabase, KnowledgePrepopulator, DAOs, Entities
│   │   └── worker/                        # SyncWorker, MandiSyncWorker
│   └── presentation/
│       ├── offline/                       # OfflineLibraryScreen, OfflineIVRScreen
│       └── sms/                           # SMSFallbackScreen
├── tests/                                 # 14 archived offline unit test suites
├── gradle-config/                         # Original build.gradle.kts & AndroidManifest.xml
└── docs/                                  # OFFLINE_IMAGE_ANALYSIS_REPORT.md, OFFLINE_MULTILINGUAL_VOICE_REPORT.md
```

---

## 2. Archived Model & Runtime Inventory (Verified SHA-256)

| Artifact | Purpose | Version / Format | License | Size (Bytes) | SHA-256 Checksum |
|---|---|---|---|---|---|
| `bolkisan_qwen3_0_6b_int4.litertlm` | On-device agricultural SLM | LiteRT-LM 0.19.1 INT4 | Apache-2.0 | `343,490,560` | `bf1aba9ce8d963124407353c6aa4cbf72eba78db21ae133de983eac672ce83e0` |
| `bolkisan_crop_vision_v1.tflite` | PlantVillage 38-class TFLite | TFLite 2.14.0 | Apache-2.0 | `11,572,700` | `12993cc3e05489be62470803a026c958d918f076f0ff23e3c045d6b8b52dd46e` |
| `crop_disease_labels.txt` | Vision class labels | Text (56 classes) | Apache-2.0 | `1,240` | `bae796d65898f10fbbc07d83bffc6223e02699145ffc8f905101907fd7a05e43` |
| `indic_asr_tokens.txt` | Indic ASR token table | Text | MIT | `67,605` | `ee60967630213f31951817ac8b402b92ec18cce80718a24a49b388e56672dfb2` |
| `model_manifest.json` | Offline model manifest | JSON v2.2 | Apache-2.0 | `3,713` | `e734309bce46a244af3b08c3227f982009b690bd21eba20bb901f6e999117081` |
| `sherpa-onnx-2.0.3.aar` | Offline ASR & TTS runtime | sherpa-onnx v2.0.3 | Apache-2.0 | `52,411,426` | `4c766e2e74c9d33d595338c21fe3b305c73ba45d47e96a235675c33142a2ec50` |

### Downloadable On-Demand Models (Managed by `UnifiedOfflineModelManager.kt`)
- **Offline Vision (`SmolVLM2-500M.litertlm`):** `363,085,824` bytes, Apache-2.0, SHA-256 `7b432bbc0a5c54ba15ecb2f039a7711c1cfb1fe38badec01397a076b5043f74e`
- **Telugu & Hindi ASR (`meetsync/indic-conformer-onnx-sherpa`):** `196,977,855` bytes, MIT, SHA-256 `b99a01834cd1a72cd9be682a0b9543df6b152ef7dfceba88d3dbf59fbb77075d`
- **English ASR (`sherpa-onnx-nemo-fast-conformer-ctc-en-24500-int8.tar.bz2`):** `104,402,565` bytes, CC-BY-4.0
- **Telugu TTS (`te_IN-maya-medium.onnx`):** `62,950,044` bytes, MIT, SHA-256 `c3518ad4e3ca8ea6059c1e002f3772068f634960f58b237a96ff629db1c6200e`
- **Hindi TTS (`vits-piper-hi_IN-pratham-medium-int8.tar.bz2`):** `20,987,965` bytes, MIT
- **English TTS (`vits-piper-en_US-amy-low-int8.tar.bz2`):** `21,099,246` bytes, MIT

---

## 3. Restoration Procedure

To restore offline functionality in a future release:
1. Copy `offline-archive/models/sherpa-onnx-2.0.3.aar` to `apps/farmer-android/app/libs/`.
2. Copy `bolkisan_crop_vision_v1.tflite`, `crop_disease_labels.txt`, `indic_asr_tokens.txt`, and `model_manifest.json` back into `apps/farmer-android/app/src/main/assets/models/`.
3. Copy `offline-archive/android-source/*` back into `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/`.
4. Copy `offline-archive/tests/*` back into `apps/farmer-android/app/src/test/java/com/bolkisan/farmer/`.
5. Restore `apps/farmer-android/app/build.gradle.kts` from `offline-archive/gradle-config/build.gradle.kts` (re-enabling `litertlm-android`, `tensorflow-lite`, `sherpa-onnx-2.0.3.aar`, `commons-compress`, `room`, and `prepareOfflineModelAsset`).
6. Re-wire `BolKisanApp.kt`, `MainActivity.kt`, `BolKisanRepository.kt`, `VoiceAssistantManager.kt`, `HomeScreen.kt`, `DiseaseCameraScreen.kt`, and `NetworkStatusBar.kt` to invoke `OfflineInferenceEngine`, `OnDeviceCropVisionEngine`, `IndicOfflineAsrEngine`, `LocalOfflineTtsEngine`, and `OfflineLibraryScreen`.
7. Run `.\gradlew.bat testDebugUnitTest assembleDebug --no-daemon` and verify on target hardware.
