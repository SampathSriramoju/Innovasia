# BOL KISAN — Agricultural Decision Engine Report

**Project:** Bol Kisan — Indic AI Farmer Decision Support System  
**Component:** Unified Agricultural Decision Engine & Irrigation Decision Support  
**Date:** November 30, 2026  
**Status:** FULLY INTEGRATED & VERIFIED  

---

## 1. Executive Summary

The **Agricultural Decision Engine** (`agricultural_decision_engine.py`) serves as the central orchestration brain of Bol Kisan. It unifies farm location intelligence (GPS / Registered Profile), temporal weather routing (Open-Meteo & IMD Agromet), soil physics (water holding capacity & infiltration), crop phenology (growth stage vulnerability), and market economics (AGMARKNET Mandi prices & transport costs).

The engine operates on a strict **zero-hallucination policy**:
- It never guesses weather or soil parameters; missing physical parameters trigger explicit prompts for farmer observation.
- It calculates USDA/FAO effective rainfall ($P_{\text{eff}}$) to prevent waterlogging and reduce unnecessary borewell pumping.
- It advises chemical application timing based on real-time wind speed, gusts, and precipitation probabilities.

---

## 2. Decision Engine Architecture

```
                                Farmer Inquiry
                  "పత్తిలో నీరు ఎప్పుడు పెట్టాలి? వర్షం పడుతుందా?"
                                      │
                                      ▼
                        Intent & Entity Classifier
              [Domain: Irrigation | Crop: Cotton | Date: Tomorrow]
                                      │
                 ┌────────────────────┼────────────────────┐
                 ▼                    ▼                    ▼
        GPS & Farm Profile    WeatherDataRouter   Crop Phenology & Soil
       (Lat/Lon, Soil Type)   (1-16d Forecast)     (Water Vulnerability)
                 └────────────────────┬────────────────────┘
                                      │
                                      ▼
                         IrrigationDecisionService
                     • Calculate Effective Rainfall (FAO)
                     • Soil Moisture Depletion Index
                     • Critical Growth Stage Sensitivity
                                      │
                                      ▼
                     Actionable Farm Recommendation
                (POSTPONE / APPLY_LIGHT / TIMELY_IRRIGATION)
```

---

## 3. Irrigation Decision Logic & Soil Water Modeling

### A. FAO Effective Rainfall Calculation
Rainfall occurring on farm soil is subject to surface runoff and deep percolation. The engine computes effective rainfall ($P_{\text{eff}}$) according to USDA Soil Conservation Service empirical models:

$$P_{\text{eff}} = \begin{cases} 
\frac{P \times (125 - 0.2 \times P)}{125} & \text{if } P \le 250\text{ mm} \\
125 + 0.1 \times P & \text{if } P > 250\text{ mm}
\end{cases}$$

For agricultural decisions, rainfall $< 3\text{ mm}$ is treated as ineffective due to canopy interception and high solar evaporative demand.

### B. Soil Water Retention Properties

| Soil Type | Field Capacity ($m^3/m^3$) | Wilting Point ($m^3/m^3$) | Available Water Capacity (mm/m) | Infiltration Rate |
| :--- | :--- | :--- | :--- | :--- |
| **Black Cotton Soil (Vertisol)** | 0.38 | 0.20 | 180 | Low (cracking when dry) |
| **Red Sandy Loam (Alfisol)** | 0.22 | 0.08 | 140 | Moderate to High |
| **Alluvial Soil (Inceptisol)** | 0.28 | 0.12 | 160 | Moderate |
| **Clay Loam** | 0.34 | 0.18 | 160 | Low |

### C. Critical Stage Water Vulnerability Matrix

| Crop | Critical Water Demand Stage | Sensitivity | Postponement Safety Limit |
| :--- | :--- | :--- | :--- |
| **Cotton** | Square formation & Boll development | **High** | Max 4 days if $P_{\text{eff}} < 10\text{ mm}$ |
| **Paddy** | Panicle initiation & Flowering | **Critical** | Zero days; continuous shallow water (2-5 cm) |
| **Chilli** | Flowering & Fruit setting | **High** | Sensitive to moisture stress and waterlogging |
| **Groundnut** | Pegging & Pod development | **Critical** | Postpone if soil moisture adequate; avoid saturation |
| **Tomato** | Flowering & Fruit enlargement | **High** | Maintain uniform moisture to prevent blossom end rot |

---

## 4. Spraying Risk Assessment Matrix

Agrochemical applications (fungicides, insecticides, micronutrients) require strict weather clearance:

| Parameter | Threshold | Agronomic Consequence | Decision |
| :--- | :--- | :--- | :--- |
| **Wind Speed** | $\ge 15\text{ km/h}$ | Chemical droplet drift off target; health hazard to operator | **UNSAFE — POSTPONE** |
| **Wind Gusts** | $\ge 25\text{ km/h}$ | Severe drift and uneven canopy deposition | **UNSAFE — POSTPONE** |
| **Rain in 24h** | $\ge 4.0\text{ mm}$ | Wash-off before systemic or contact absorption | **UNSAFE — POSTPONE** |
| **Rain Probability** | $\ge 50\%$ | Wash-off risk | **UNSAFE — POSTPONE** |
| **Relative Humidity** | $\ge 80\%$ | High disease incubation; chemical may dry too slowly | **PROCEED WITH CAUTION** |
| **Clear Conditions** | Wind $<12\text{ km/h}$, Rain $<10\%$ | Optimal canopy retention | **SAFE TO SPRAY** |

---

## 5. Verification Test Matrix

| ID | Test Case | Inputs | Expected Output | Status |
| :--- | :--- | :--- | :--- | :--- |
| **DE-01** | Irrigation Advice — Rain Approaching | Cotton at Flowering, Forecast Rain: 22 mm | `POSTPONE_IRRIGATION` (Rain forecast adequate) | **PASS** |
| **DE-02** | Irrigation Advice — Dry Spell | Groundnut at Pegging, Forecast Rain: 0 mm | `APPLY_TIMELY_IRRIGATION` (Critical stage) | **PASS** |
| **DE-03** | Spray Advisory — High Wind | Chilli, Wind speed: 18 km/h | `UNSAFE` (Drift hazard warning) | **PASS** |
| **DE-04** | Spray Advisory — Approaching Rain | Tomato, Rain probability: 65% | `UNSAFE` (Wash-off hazard warning) | **PASS** |
| **DE-05** | Multilingual Decision Dispatch | Telugu query: "పత్తిలో నీరు ఎప్పుడు పెట్టాలి?" | Intent: `irrigation_advice`, Telugu response | **PASS** |
| **DE-06** | Multilingual Weather Dispatch | Hindi query: "कल मौसम कैसा रहेगा?" | Intent: `weather_inquiry`, Hindi response | **PASS** |
| **DE-07** | Endpoint Verification | `POST /api/v1/agriculture/decision` | HTTP 200, structured response object | **PASS** |
