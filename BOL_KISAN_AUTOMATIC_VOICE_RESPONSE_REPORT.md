# BOL KISAN — Automatic Voice Response (TTS) Report

**Date:** 2026-12-01  
**Repository:** `D:\hackathon\innovasia` (Branch: `fix/image-analysis-complete`)  
**APK Version:** `versionCode = 8`, `versionName = "1.0.7"`  
**APK Location:** `C:\Users\Sampath Sriramoju\OneDrive\Desktop\Hacakthon\innovasia\app-debug.apk` (`D:\hackathon\innovasia\app-debug.apk`)

---

## 1. TTS Engine & Language Support

- **Primary Engine:** Android system `android.speech.tts.TextToSpeech` via `VoiceAssistantManager` (reusing the existing `VoiceAssistantManager` + `OfflineSpeechService.cleanSpokenText`, with optional `LocalOfflineTtsEngine` when an offline voice pack is installed—no duplicate TTS engines or large offline binaries added).
- **Language Support:**
  - Telugu (`te-IN`)
  - Hindi (`hi-IN`)
  - English (`en-IN`)
- **Language Detection:** `detectSpeechLanguage(answerText, fallbackLang)` checks Unicode script ranges (`\u0C00..\u0C7F` for Telugu, `\u0900..\u097F` for Hindi) so both automatic playback and **Repeat** speak in the language in which the answer was generated.

---

## 2. Files Modified

| File | Summary of Changes |
| :--- | :--- |
| `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/domain/voice/VoiceAssistantManager.kt` | Added `TtsPlaybackState` (`IDLE`, `SPEAKING`, `MUTED`, `COMPLETED`, `ERROR`); persisted mute state in `SharedPreferences("bolkisan_prefs", "ai_tts_muted")` (enabled by default); added `setMuted()`, `requestAudioFocus()` / `abandonAudioFocus()`, pending-init speech queue, and `splitSpeechIntoChunks()` (600-char sentence-safe chunking with `QUEUE_FLUSH` + `QUEUE_ADD` and final-utterance `onDone` tracking). |
| `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/domain/voice/OfflineSpeechService.kt` | Upgraded `cleanSpokenText()` to strip Markdown headings (`#`, `**Heading**`), tables (`\|...\|`), inline code backticks, bracketed citations, and source lines while adding natural heading pauses and preserving warnings, units, and numbered recommendations. |
| `apps/farmer-android/app/src/main/java/com/bolkisan/farmer/presentation/home/HomeScreen.kt` | Wired automatic TTS in `submitMessage()` only on newly generated successful AI responses (`lastAutoSpokenItemId` guard prevents re-speaking history or recompositions, never speaks questions/loading/errors); added `44.dp` `[Speaker / Mute]` and `[Repeat]` circular buttons below each AI answer card (`8.dp` spacing, preserving `Escalate to Officer` and not reintroducing the Voice Advisory player card). |
| `apps/farmer-android/app/build.gradle.kts` | Bumped `versionCode = 8`, `versionName = "1.0.7"`. |
| `apps/farmer-android/app/src/test/java/com/bolkisan/farmer/AutoTtsPlaybackTest.kt` | Added unit tests for `splitSpeechIntoChunks()`, `cleanSpokenText()`, Telugu/Hindi Unicode preservation, and locale normalization. |

---

## 3. Mute, Repeat & Lifecycle Behavior

- **Mute / Unmute (`Speaker` button):**
  - Default state: unmuted (`ai_tts_muted = false`).
  - Tapping Speaker while unmuted immediately calls `voiceManager.toggleMute()`, stops ongoing TTS playback, switches icon to `Icons.Default.VolumeOff`, and persists `ai_tts_muted = true` without affecting microphone / STT input.
  - Tapping while muted restores `ai_tts_muted = false` and `Icons.Default.VolumeUp` for future responses.
- **Repeat Button (`Icons.Default.Replay`):**
  - Stops any ongoing speech and replays the selected AI answer from the beginning using `sanitizeForSpeech(item.answer)` and `detectSpeechLanguage(item.answer, currentLang)`—no Gemini/API request and no duplicate chat message.
  - When muted, tapping Repeat displays a brief localized Toast prompting the user to unmute via the speaker icon.
- **Lifecycle & Synchronization:**
  - `DisposableEffect(Unit)` calls `voiceManager.release()` when leaving `HomeScreen`, stopping TTS and abandoning audio focus.
  - Submitting a new message calls `voiceManager.stopSpeaking()` so two responses never speak simultaneously.

---

## 4. Verification & Build Results

| Check | Status | Observed Evidence |
| :--- | :---: | :--- |
| **Android Unit Tests (`testDebugUnitTest`)** | **PASS** | `.\gradlew.bat testDebugUnitTest assembleDebug --daemon` -> `BUILD SUCCESSFUL in 1m 44s` (exit code `0`, includes `AutoTtsPlaybackTest`). |
| **Android APK Build (`assembleDebug`)** | **PASS** | `app-debug.apk` (`1.0.7`) built and staged at `C:\Users\Sampath Sriramoju\OneDrive\Desktop\Hacakthon\innovasia\app-debug.apk`. |
| **Physical Device Audio Playback E2E** | **NOT TESTED** | No Android device connected via ADB during this session; physical speaker output must be verified on device. |

---

## 5. Remaining Limitations

- Physical Android device audio output (`TextToSpeech` Telugu/Hindi/English voice packs on hardware) was **NOT TESTED** in this session because no device was attached over ADB.
- On devices without pre-downloaded offline Telugu/Hindi system TTS packs, Android `TextToSpeech` requires network connectivity for cloud synthesis unless the user downloads the language voice in Android TTS settings.
