# Archived Features — Bol Kisan

These three features have been temporarily removed from the active Bol Kisan Android application while preserving their complete implementations for future restoration.

## Archive Structure

### 1. `ivr_voice_fallback/`
- `android/OfflineIVRScreen.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/presentation/offline/OfflineIVRScreen.kt`)
- `android/OfflineIVRManager_ivr.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/domain/ivr/OfflineIVRManager.kt`)
- `android/OfflineIVRManager_voice.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/domain/voice/OfflineIVRManager.kt`)
- `android/tests/OfflineIVRTest.kt`, `android/tests/OfflineLatencyBenchmarkTest.kt`
- `backend/ivr.py` & `backend/ivr_service.py` (copied from `backend/app/api/v1/endpoints/ivr.py` & `backend/app/services/ivr_service.py`; backend router remains intact)
- `backend/tests/test_ivr_fallback.py`, `backend/tests/test_ivr_e2e_verification.py`
- `docs/IVR_IMPLEMENTATION_REPORT.md`, `docs/OFFLINE_IVR_IMPLEMENTATION_REPORT.md`

### 2. `sms_fallback/`
- `android/SMSFallbackScreen.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/presentation/sms/SMSFallbackScreen.kt`)
- `android/SMSOfflineManager.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/domain/sms/SMSOfflineManager.kt`)
- `android/SmsSegmentCalculator.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/domain/sms/SmsSegmentCalculator.kt`)
- `android/SMSMessageEntity.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/data/local/entities/SMSMessageEntity.kt`)
- `android/SMSMessageDao.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/data/local/SMSMessageDao.kt`)
- `android/SmsModels.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/data/remote/models/SmsModels.kt`)
- `android/tests/SmsIntegrationTest.kt`, `android/tests/SMSOfflineManagerTest.kt`, `android/tests/OfflineReliabilitySpecialistTest.kt`
- `backend/sms.py` & `backend/sms_service.py` (copied from `backend/app/api/v1/endpoints/sms.py` & `backend/app/services/sms_service.py`; backend router remains intact)
- `backend/tests/test_sms_fallback.py`

### 3. `offline_ai_storage_diagnostics/`
- `android/OfflineLibraryScreen.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/presentation/offline/OfflineLibraryScreen.kt`)
- `android/UnifiedOfflineModelManager.kt` (moved from `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/domain/UnifiedOfflineModelManager.kt`)
- `android/tests/OfflineMultilingualVoiceTest.kt`
- `docs/BUILT_IN_OFFLINE_SLM_IMPLEMENTATION_REPORT.md`, `docs/GEMMA_LITERT_ANDROID_INTEGRATION.md`

## Shared Dependencies Kept in Active Codebase
The following files are shared with active features (`HomeScreen`, `VoiceAssistantScreen`, `DiseaseCameraScreen`, `BolKisanRepository`, `SyncWorker`) and were **not** removed:
- `OfflineInferenceEngine.kt`, `OfflineModelManager.kt`, `OfflineVisionModelManager.kt`
- `IndicOfflineAsrManager.kt`, `IndicOfflineAsrEngine.kt`, `LocalOfflineTtsEngine.kt`, `OfflineSpeechService.kt`
- `OfflineSafetyGate.kt`, `OfflineKnowledgeFormatter.kt`, `SyncWorker.kt`, `MandiSyncWorker.kt`
- `backend/app/api/v1/endpoints/{ivr.py,sms.py}` and `backend/app/services/{ivr_service.py,sms_service.py}` (preserved in backend without breaking existing backend tests)

## Restoration Checklist
1. Move the `android/` files back to their original package directories under `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/` and `app/src/test/java/com/bolkisan/farmer/`.
2. Re-add `SMSMessageEntity::class` and `smsMessageDao()` to `AppDatabase.kt`, `smsDao` to `BolKisanRepository.kt`, and SMS endpoints to `BolKisanApiService.kt`.
3. Re-add `Screen.OfflineIVR`, `Screen.SMSFallback`, `Screen.OfflineLibrary` to `Screen.kt` and `NavHost` in `MainActivity.kt`.
4. Re-add the 3 `SettingsMenuCard` items to `SettingsAndDiagnosticsSheet` in `HomeScreen.kt`.
