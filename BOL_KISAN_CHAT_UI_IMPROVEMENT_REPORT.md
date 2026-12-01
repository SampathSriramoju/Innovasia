# BOL KISAN — Chat UI & Formatting Improvement Report

**Date:** 2026-12-01  
**Repository:** `D:\hackathon\innovasia` (Branch: `fix/image-analysis-complete`)  
**APK Version:** `versionCode = 7`, `versionName = "1.0.6"`  
**APK Location:** `C:\Users\Sampath Sriramoju\OneDrive\Desktop\Hacakthon\innovasia\app-debug.apk` (`D:\hackathon\innovasia\app-debug.apk`)

---

## 1. Exact Files Modified

### Android (`D:\hackathon\innovasia\apps\farmer-android`)
| File | Summary of Changes |
| :--- | :--- |
| `app/src/main/java/com/bolkisan/farmer/presentation/home/HomeScreen.kt` | Increased Plus (`+`) & Keyboard button sizes to `44.dp`, Microphone outer container to `64.dp` (inner green circle `52.dp`, icon `26.dp`); added `imePadding().navigationBarsPadding()` to the bottom dock; increased chat bottom spacer to `96.dp`; replaced duplicated citation string with deduplicated **Sources** / **మూలాలు** / **स्रोत** list. |
| `app/src/main/java/com/bolkisan/farmer/presentation/common/FarmerFormattedAdvisoryText.kt` | Upgraded Markdown & structured advisory renderer: added `splitInlineNumberedSteps()` (splits inline `"1. ... 2. ... 3. ..."` onto separate lines without breaking decimals like `2.5`), added Markdown `#`/`##`/`###` & `**Heading**` blocks, inline `` `code` `` & `**bold**` parsing (stripping raw syntax), scrollable Markdown `Table` rendering, warning/action callout boxes, and `deduplicateCitations()`. |
| `app/src/main/java/com/bolkisan/farmer/data/repository/BolKisanRepository.kt` | Applied `deduplicateCitations()` before persisting `VoiceHistoryItem` citations. |
| `app/build.gradle.kts` | Bumped `versionCode` to `7` and `versionName` to `"1.0.6"`. |
| `app/src/test/java/com/bolkisan/farmer/ChatUiFormattingTest.kt` | Added 6 unit tests covering short answers, inline-concatenated numbered steps with decimals, headings/bullets/precautions, Markdown tables, Telugu/Hindi numbered steps, and citation deduplication. |

### Backend (`D:\hackathon\innovasia\backend`)
| File | Summary of Changes |
| :--- | :--- |
| `app/api/v1/endpoints/voice.py` | Deduplicated `citations` list using `dict.fromkeys(...)` so identical chunk sources are never repeated consecutively. |
| `app/ai/gemini_service.py` | Updated `generate_agricultural_response()` formatting instructions to structure answers into short paragraphs, clear section headings, and separate-line numbered steps. *(Image-analysis backend files were not modified.)* |

---

## 2. Previous vs New Bottom Input Control Dimensions

| Control | Previous Dimension | New Dimension | Notes |
| :--- | :--- | :--- | :--- |
| **Plus (`+`) Button** | `28.dp` circle (`15.dp` icon) | **`44.dp` circle (`22.dp` icon)** | Preserves circular green border & `MintCreamBg` |
| **Microphone Button (Outer)** | `40.dp` | **`64.dp`** | Accessible touch & ripple target |
| **Microphone Button (Inner)** | `34.dp` (`18.dp` icon) | **`52.dp` (`26.dp` icon)** | Preserves green/red/amber/blue state styling |
| **Keyboard Button** | `28.dp` circle (`15.dp` icon) | **`44.dp` circle (`21.dp` icon)** | Matches Plus button visually |
| **Bottom Dock Padding & Safe Area** | `vertical = 2.dp`, no IME/nav insets | **`vertical = 8.dp` + `imePadding().navigationBarsPadding()`** | Stays visible above keyboard & system nav bar |
| **Chat List Bottom Spacer** | `48.dp` | **`96.dp`** | Prevents last chat bubble from being obscured |

---

## 3. Markdown Rendering & Citation Deduplication Improvements

- **Inline Numbered List Splitting:** Responses formatted as `"1. Get your soil tested... 2. Add 2.5 tons... 3. Grow green manure..."` are automatically split onto separate numbered step cards without breaking decimal quantities (`2.5`).
- **Clean Typography & Hierarchy:** `#`, `##`, `###`, and standalone `**Heading**` lines render as bold forest-green section headers with zero raw `#` or `**` characters; `15.5.sp` body text uses `1.5x` line height and `8.dp` block spacing.
- **Tables & Inline Code:** Pipe-delimited Markdown tables (`| Market | Distance | Modal Price |`) render as horizontally scrollable, striped green-bordered tables; `` `code` `` renders with monospace pill styling without raw backticks.
- **Citation Deduplication:** Both `voice.py` (backend) and `deduplicateCitations()` + `HomeScreen.kt` (Android) normalize whitespace and deduplicate identical sources so `"ICAR Crop Master 2025 • ICAR Crop Master 2025 • ICAR Crop Master 2025"` is collapsed to a single clean entry under **Sources** / **మూలాలు** / **स्रोत**.

---

## 4. Verification & Build Results

| Check | Status | Observed Evidence |
| :--- | :---: | :--- |
| **Backend Pytest Suite** | **PASS** | `python -m pytest tests/test_image_analysis_regression.py tests/test_disease_api.py tests/test_safety.py tests/test_api.py -q` -> **28 passed, 0 failed** in `3.64s`. |
| **Android Unit Tests (`testDebugUnitTest`)** | **PASS** | `.\gradlew.bat testDebugUnitTest assembleDebug --daemon` -> `BUILD SUCCESSFUL in 1m 44s` (exit code `0`, includes `ChatUiFormattingTest`). |
| **Android APK Build (`assembleDebug`)** | **PASS** | `app-debug.apk` (`1.0.6`) built and staged at `C:\Users\Sampath Sriramoju\OneDrive\Desktop\Hacakthon\innovasia\app-debug.apk`. |
| **Physical Device Interactive UI Check** | **NOT TESTED** | No Android device attached via ADB during this session. |
