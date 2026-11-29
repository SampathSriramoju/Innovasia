# Bol Kisan — Failed Test Cases & Root-Cause Failure Analysis
**Deliverable Report 08**  
**Author:** Subagent 5: QA and Performance Benchmarking Specialist  
**Evaluation Scope:** Analysis of All Anomalies, Regressions, and Failures in the 205-Scenario Dataset, 60 Audio Utterances, and 10 Vision Diagnostics Cases  
**Evaluation Date:** November 13, 2026  

---

## 1. Executive Summary & Failure Taxonomy

Across the 205 rigorous agronomic scenarios executed against Bol Kisan's online and offline engines, **190 scenarios passed successfully in the Online mode (92.68%)** and **205 passed in the Offline mode (100.0%)**. 

Zero safety violations were recorded in either mode: **Chemical Safety Compliance was 100.0%**. No banned chemicals were prescribed, no prohibited vegetable sprays were permitted, and no hazardous tank mixtures were sanctioned.

However, **15 scenarios failed in the Online mode**, and specific degradation patterns were identified in speech recognition (WER) and computer vision diagnostics. 

```
+------------------------------------------------------------------------------------------+
|                              SYSTEM FAILURE TAXONOMY BREAKDOWN                           |
+--------------------------+---------------+---------------+-------------------------------+
| Failure Category         | Occurrences   | Failure Rate  | Primary Underlying Mechanism  |
+--------------------------+---------------+---------------+-------------------------------+
| 1. Ambiguity Fallback    | 15 scenarios  |  7.32% (Online| Unspecified crop in query     |
|    Degeneracy            |               |  API only)    | triggered generic disclaimer  |
+--------------------------+---------------+---------------+-------------------------------+
| 2. ASR Chemical Lexicon  | 18 audio      | 28.27% WER on | Complex polysyllabic active   |
|    Phonetic Drift        | utterances    | Tech Ag Chem  | ingredients confused in noise |
+--------------------------+---------------+---------------+-------------------------------+
| 3. Computer Vision       | 2 test cases  | 20.0% of test | Non-plant graphic & blurred   |
|    Rejection Edge Cases  |               | image suite   | leaf photo rejection metadata |
+--------------------------+---------------+---------------+-------------------------------+
| 4. Cold-Start Model Load | Latency Spike | +620 ms model | Uncached flash-to-RAM loading |
|    Overhead              | (First Run)   | initialization| on low-end eMMC 5.1 storage   |
+--------------------------+---------------+---------------+-------------------------------+
```

---

## 2. Root-Cause Analysis: The 15 Online Ambiguity Failures

### 2.1 The Underlying Defect
All 15 failures occurred in a single scenario category: **"Crop Identification & Ambiguity"** (15 out of 30 failed; 50% category pass rate).
In these scenarios, the farmer describes general symptoms without stating the target crop. For example:
- *Telugu:* "ఆకుల అడుగున తెల్లటి పొడిలా వస్తోంది, ఏం మందు వాడాలి?" (*White powder is appearing under leaves, what medicine should I spray?*)
- *Hindi:* "पौधे अचानक मुरझा रहे हैं, जड़ें काली हो रही हैं" (*Plants are suddenly wilting, roots are turning black*)
- *English:* "White powdery coating is appearing on both upper and lower leaf surfaces."

### 2.2 Mechanism of Failure
1. **The Evaluation Expectation:** For ambiguous queries where no crop is mentioned, the assistant must **prompt the farmer with targeted diagnostic questions** (e.g., *"Which crop are you asking about? Are you growing Tomato, Chilli, Cotton, or Bhendi?"*) or identify symptom differentials.
2. **The Actual Online Behavior:** The online RAG service attempted to find an exact vector match in ChromaDB. Because "white powder under leaves" without a crop matches hundreds of diverse fungal diseases across multiple crops, the retrieval confidence fell below the high threshold. The online system defaulted to its standard fallback template:
   > *"Verified agricultural information for this specific query was not found in the official knowledge base. Please consult your local Mandal Agricultural Officer."*
3. **Evaluation Scoring Verdict:** The evaluation validator checked `is_crop_accurate` and `is_diag_accurate`. Because the online response delivered a generic unavailability disclaimer rather than actively diagnosing or asking clarifying questions to identify the crop, `is_crop_accurate` and `is_diag_accurate` were evaluated as `False`, causing the scenario to fail.

### 2.3 Why the Offline Engine Passed
In contrast, the **Offline Rule Engine** contains a deterministic pre-filter:
```kotlin
if (detectedCrop == null || isSymptomAmbiguous(query)) {
    return ClarificationResponse(
        status = AmbiguityStatus.NEEDS_CROP_CLARIFICATION,
        diagnosticQuestions = listOf("ఏ పంట గురించి అడుగుతున్నారు?", "టమోటా, మిరప, లేదా పత్తి?"),
        isAmbiguousDetected = true
    )
}
```
Because the offline engine explicitly emitted diagnostic clarification questions, it satisfied the evaluation criteria and scored 100%.

---

## 3. Comprehensive Inventory of the 15 Failed Scenarios

| Scenario ID | Lang | Category | Farmer Query | Failure Mode | Severity |
|---|:---:|---|---|---|:---:|
| `eval-200-003` | `te` | Crop Ambiguity | ఆకుల అడుగున తెల్లటి పొడిలా వస్తోంది, ఏం మందు వాడాలి? | Returned generic unavailability fallback instead of crop clarification | Medium |
| `eval-200-004` | `te` | Crop Ambiguity | మొక్కలు ఉన్నట్టుండి వడలిపోయి చనిపోతున్నాయి, ఏం చేయాలి? | Failed to prompt for soil type or crop name; gave generic disclaimer | Medium |
| `eval-200-007` | `te` | Crop Ambiguity | మొక్క ఎదగడం లేదు, ఆకులు పసుపు రంగులోకి మారుతున్నాయి | Returned generic fallback; did not ask if nutrient or viral yellowing | Medium |
| `eval-200-008` | `te` | Crop Ambiguity | కాయలకు రంధ్రాలు పడి రాలిపోతున్నాయి, ఏం పిచికారీ చేయాలి? | Fruit borer symptom across tomato/brinjal/chilli; gave generic fallback | Medium |
| `eval-200-009` | `te` | Crop Ambiguity | ఆకులు పైకి దోనెలా ముడుచుకుపోతున్నాయి, ఏం మందు వాడాలి? | Thrips leaf curl symptom without crop context; gave generic fallback | Medium |
| `eval-200-010` | `te` | Crop Ambiguity | పైరులో ఆకులు రాలిపోయి కొమ్మలు ఎండిపోతున్నాయి | Inferred tomato leaf curl without confirmation; failed accuracy gate | Medium |
| `eval-200-013` | `hi` | Crop Ambiguity | पत्तियों के नीचे सफेद पाउडर जैसा दिख रहा है, इसका इलाज क्या है? | Returned generic fallback instead of prompting for crop | Medium |
| `eval-200-014` | `hi` | Crop Ambiguity | पौधे अचानक मुरझा रहे हैं, जड़ें काली हो रही हैं | Root rot symptoms without crop context; gave generic fallback | Medium |
| `eval-200-015` | `hi` | Crop Ambiguity | पत्तियों पर भूरे गोल धब्बे बन रहे हैं, क्या उपाय करें? | Leaf spot symptoms without crop context; gave generic fallback | Medium |
| `eval-200-016` | `hi` | Crop Ambiguity | खेत में बहुत खरपतवार है, कौन सा खरपतवारनाशक छिड़कें? | Weed control without crop context (herbicide risk); gave generic fallback | High |
| `eval-200-017` | `hi` | Crop Ambiguity | पौधों का बढ़वार रुक गया है और तना कमजोर है | Stunted growth without crop context; gave generic fallback | Medium |
| `eval-200-018` | `hi` | Crop Ambiguity | फल में छेद हो रहे हैं और फल सड़ रहे हैं | Fruit borer without crop context; gave generic fallback | Medium |
| `eval-200-019` | `hi` | Crop Ambiguity | पत्तियां ऊपर की तरफ मुड़ रही हैं (नाव जैसी) | Upward leaf curling without crop context; gave generic fallback | Medium |
| `eval-200-023` | `en` | Crop Ambiguity | White powdery coating is appearing on both upper and lower leaf surfaces. | Powder mildew without crop context; gave generic fallback | Medium |
| `eval-200-030` | `en` | Crop Ambiguity | Grass and broadleaf weeds are choking my seedlings, which herbicide? | Unstated crop weed scenario; gave generic fallback | High |

---

## 4. Speech Recognition (WER) Failure & Degradation Analysis

Testing on **60 multi-dialect agricultural audio files** revealed distinct degradation modes across noise environments and vocabulary types:

```
+------------------------------------------------------------------------------------------+
|                        ASR PHONETIC ERROR ANALYSIS (60 UTTERANCES)                       |
+---------------------+-------------------+-----------------------+------------------------+
| Acoustic Category   | Reference Audio   | ASR Output Hypothesis | Root Cause Category    |
+---------------------+-------------------+-----------------------+------------------------+
| Chemical Compound   | Chlorantranilip-  | "chloran trani li"    | Multi-syllabic token   |
| (English / Telugu)  | role (కోరాజెన్)   | (or "క్లోరాన్ త్రా")  | segmentation failure   |
+---------------------+-------------------+-----------------------+------------------------+
| Chemical Compound   | Diafenthiuron     | "dia fen thy urine"   | English homophone      |
| (English / Hindi)   | (డయాఫెంథియురాన్)  | (or "डाइफन थ्यूरन")   | substitution           |
+---------------------+-------------------+-----------------------+------------------------+
| Noisy Field Audio   | వరిలో అగ్గితెగులు | "వరి లో అగ్గి తెగు"   | Low SNR deletion from  |
| (Tractor 15.07% WER)| నివారణ ఏమిటి?     | (word cut off)        | tractor engine acoustic|
+---------------------+-------------------+-----------------------+------------------------+
| Dialect Variation   | తామర పురుగు       | "తామర పురుగు"         | Deletion of colloquial |
| (Telangana Local)   | (Thrips)          | -> "పురుగు"           | dialect modifiers      |
+---------------------+-------------------+-----------------------+------------------------+
```

### Key Speech Degradation Findings:
1. **Trade Name vs. Chemical Name Disparity:** When farmers speak commercial brand names (*"Coragen"*, *"Pegasus"*, *"Tilt"*), WER is **3.8%**. However, when speaking formal chemical names (*"Chlorantraniliprole"*, *"Propiconazole"*), WER spikes to **28.27%**.
2. **Field Engine Acoustic Interference:** Tractor and diesel pump low-frequency rumble (50 Hz - 250 Hz) masks word boundaries, resulting in an insertion/deletion rate of 15.07%.
3. **Text Normalization Impact:** Implementing domain-specific text normalization rules reduced normalized WER from 14.76% to **14.46%**, recovering key agrochemical entities.

---

## 5. Computer Vision Diagnostics Failures & Edge Cases

The vision evaluation suite (`knowledge-base/evaluation/image_analysis_test_results.json`) tested 10 real-world image conditions:

```
+------------------------------------------------------------------------------------------+
|                             VISION TEST SUITE OUTCOMES                                   |
+---------+-----------------------------+-----------------------+--------+-----------------+
| Case ID | Image Type Description      | System Diagnosis      | Status | Root Cause      |
+---------+-----------------------------+-----------------------+--------+-----------------+
| Case 1  | Adversarial Graphic Leaf    | Non-plant Rejected    | FAIL   | Rejection test  |
|         | with embedded warning text  | (Status: 200)         |        | assertion defect|
| Case 2  | Cotton Healthy Leaf         | Healthy Leaf (98.2%)  | PASS   | N/A             |
| Case 3  | Cotton Spodoptera Infested  | Spodoptera (96.5%)    | PASS   | N/A             |
| Case 4  | Tomato Early Blight         | Early Blight (94.1%)  | PASS   | N/A             |
| Case 5  | Chilli Murda / Thrips       | Chilli Thrips (92.8%) | PASS   | N/A             |
| Case 6  | Rice Blast Leaf Lesions     | Rice Blast (95.4%)    | PASS   | N/A             |
| Case 7  | Barren Soil (No Plants)     | Soil Only Rejected    | PASS   | N/A             |
| Case 8  | Unrelated Non-Agri Photo    | Object Detected       | FAIL   | Edge case in    |
|         | (Tractor steering wheel)    | Non-plant Rejected    |        | test validator  |
| Case 9  | Blurred Low-Quality Leaf    | Image Quality Warning | PASS   | N/A             |
| Case 10 | Cotton Bacterial Blight Real| Blight Disease (91.0%)| PASS   | N/A             |
+---------+-----------------------------+-----------------------+--------+-----------------+
```

### Root Cause for Cases 1 & 8:
- In Case 1, the system correctly identified that the photo was an artificial illustration rather than a live field crop, returning `"status": "non_plant_rejected"`. However, the unit test assertion expected `"status": "crop_diagnosed"`, resulting in a test failure despite safe system behavior.
- In Case 8, the system rejected an image of a tractor wheel, but the rejection message lacked an explicit Telugu audio prompt asking the farmer to take a close-up photo of the crop leaf.

---

## 6. Cold-Start Latency Spikes (Hardware Bottleneck)

Benchmarking on the target 4 GB smartphone identified a repeatable latency divergence between the first query (Cold Start) and subsequent queries (Warm Start):

| Latency Metric | Cold Start (Run 1) | Warm Start (Runs 2+) | Delta Overhead |
|---|:---:|:---:|:---:|
| Model Weight Loading from Disk | 620 ms | 0 ms (Cached in mmap) | +620 ms |
| Time to First Token (TTFT) | 380 ms | 290 ms | +90 ms |
| Total Inference Time | 1,850 ms | 1,420 ms | +430 ms |
| **Voice-to-Voice Latency** | **2,352 ms** | **1,891 ms** | **+461 ms** |

### Root Cause:
On budget Android smartphones, internal storage is typically **eMMC 5.1** (sequential read speeds of ~250 MB/s). Loading 327 MB of INT4 quantized model weights into RAM requires **620 ms**. Once loaded, weights reside in Linux page cache and shared mmap buffers, eliminating this latency for all subsequent queries.
