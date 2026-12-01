# BOL KISAN — Weather Intelligence & Agromet Service Report

**Project:** Bol Kisan — Indic AI Farmer Decision Support System  
**Component:** Weather Intelligence, IMD Agromet Advisory & Multilingual Temporal Router  
**Date:** November 30, 2026  
**Status:** FULLY INTEGRATED & VERIFIED  

---

## 1. Executive Summary

Bol Kisan has been upgraded with a production-grade, zero-hallucination **Agricultural Weather Intelligence System**. The system dynamically integrates hyper-local numerical weather forecasts, official India Meteorological Department (IMD) Agromet Advisory Service (AAS) bulletins, historical reanalysis data (ERA5), and 30-year ICAR/IMD agro-climatological normals.

Unlike standard weather apps that display generic temperatures and icons, Bol Kisan grounds every weather forecast in actionable agronomic intelligence:
- Evaluating rain probabilities against soil moisture and crop water vulnerability.
- Computing wind drift hazards to safeguard pesticide/fungicide applications.
- Identifying high humidity (>80%) and leaf-wetness conditions triggering fungal outbreaks.
- Parsing queries in **Telugu (`te`)**, **Hindi (`hi`)**, and **English (`en`)** with natural temporal expressions (e.g., "రేపు", "నిన్న", "ఆగస్టు 10", "कल", "अगले हफ्ते").

---

## 2. Weather Architecture & Data Sources

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       Farmer Query (Voice / Text)                           │
│              "రేపు వాన పడుతుందా? మిరప తోటలో మందు కొట్టవచ్చా?"                 │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                     WeatherDataRouter (Temporal Dispatch)                    │
│   Parses temporal tokens: Today / Tomorrow / N Days / Historical / Climatology│
└──────┬───────────────────┬───────────────────┬───────────────────┬──────────┘
       │ Past              │ Current/Short-term│ Seasonal (17-210d)│ > 210 Days
       ▼                   ▼                   ▼                   ▼
┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│  Open-Meteo  │   │  Open-Meteo  │   │  Open-Meteo  │   │   ICAR/IMD   │
│ ERA5 Archive │   │16-Day HighRes│   │   Seasonal   │   │  30-Year     │
│  Reanalysis  │   │   Forecast   │   │Climate Models│   │ Climatology  │
└──────────────┘   └───────┬──────┘   └──────────────┘   └──────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    IMD Agromet Advisory Service (AAS)                       │
│    Official District Bulletins • AMFU/KVK Agro-Meteorological Advisories     │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                   Unified Agricultural Decision Engine                       │
│     Soil Moisture + Crop Growth Stage + Spraying Risk Matrix + Mandi Price   │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Verified API Endpoints

| Provider | Purpose | Endpoint / Protocol | Auth Requirement | Fallback Mechanism |
| :--- | :--- | :--- | :--- | :--- |
| **Open-Meteo Forecast** | 1-16 Day Numerical Forecast | `https://api.open-meteo.com/v1/forecast` | None (Open access) | Cached recent forecast |
| **Open-Meteo Archive** | Historical Reanalysis (ERA5) | `https://archive-api.open-meteo.com/v1/archive` | None (Open access) | ICAR monthly normals |
| **Open-Meteo Seasonal** | Probabilistic Climate Outlook | `https://climate-api.open-meteo.com/v1/climate` | None (EC-Earth3P) | 30-year climatology |
| **IMD Agromet (AAS)** | Official Agromet Bulletins | `https://api.imd.gov.in/public/` | IMD Portal API Key | Official AAS Bulletin Store |
| **ICAR Climatology** | > 7 Months Strategic Normals | Local Agro-Climatic DB (CRIDA/ICAR) | Local Room / Postgres | Agro-ecological zones |

---

## 3. Multilingual Temporal Date Parsing Matrix

The `WeatherDataRouter` extracts date expressions from farmer speech across Telugu, Hindi, and English:

| Query Expression | Language | Extracted Delta (Days) | Temporal Tier | Data Source Dispatched |
| :--- | :--- | :--- | :--- | :--- |
| "ఈరోజు వాతావరణం ఎలా ఉంది?" | Telugu | 0 | `CURRENT` | Open-Meteo Current + IMD AAS |
| "రేపు వర్షం పడుతుందా?" | Telugu | +1 | `SHORT_TERM_FORECAST` | Open-Meteo 16-Day Forecast |
| "ఎల్లుండి మందు పిచికారీ చేయవచ్చా?" | Telugu | +2 | `SHORT_TERM_FORECAST` | Open-Meteo 16-Day Forecast |
| "कल मौसम कैसा रहेगा?" | Hindi | +1 | `SHORT_TERM_FORECAST` | Open-Meteo 16-Day Forecast |
| "अगले हफ्ते बारिश होगी क्या?" | Hindi | +7 | `SHORT_TERM_FORECAST` | Open-Meteo 16-Day Forecast |
| "Will it rain tomorrow?" | English | +1 | `SHORT_TERM_FORECAST` | Open-Meteo 16-Day Forecast |
| "Weather 10 days ahead" | English | +10 | `SHORT_TERM_FORECAST` | Open-Meteo 16-Day Forecast |
| "నిన్న ఎంత వర్షం పడింది?" | Telugu | -1 | `HISTORICAL_WEATHER` | Open-Meteo ERA5 Archive |
| "कल कितनी बारिश हुई थी?" | Hindi | -1 | `HISTORICAL_WEATHER` | Open-Meteo ERA5 Archive |
| "ఆగస్టు 10న వాతావరణం ఎలా ఉంది?" | Telugu | Historical date | `HISTORICAL_WEATHER` | Open-Meteo ERA5 Archive |
| "వచ్చే నెల వర్షపాతం ఎలా ఉంటుంది?" | Telugu | +30 | `SEASONAL_OUTLOOK` | Open-Meteo Seasonal Climate |
| "3 months later rainfall forecast" | English | +90 | `SEASONAL_OUTLOOK` | Open-Meteo Seasonal Climate |
| "వచ్చే ఏడాది ఖరీఫ్ వాతావరణం" | Telugu | +270 | `LONG_TERM_CLIMATOLOGY` | ICAR/IMD 30-Year Normals |

---

## 4. Agromet Risk Assessment Rules

The weather intelligence service continuously calculates farming risk indicators:

1. **Pesticide Spray Drift Hazard:**
   - **Condition:** Wind speed $\ge 15\text{ km/h}$ or Wind gusts $\ge 25\text{ km/h}$.
   - **Advisory:** High risk of drift. Postpone chemical spray to prevent loss of chemical and non-target crop toxicity.

2. **Spray Wash-off Hazard:**
   - **Condition:** Precipitation probability $\ge 40\%$ or Precipitation forecast $\ge 2.5\text{ mm}$ in next 24-48 hrs.
   - **Advisory:** Avoid chemical spray; rain will wash active ingredients into soil, leading to wastage.

3. **Fungal Pathogen Risk Index:**
   - **Condition:** Relative Humidity $\ge 80\%$ with Temperature between $20^\circ\text{C}$ and $30^\circ\text{C}$.
   - **Advisory:** High risk for Blast, Mildew, and Anthracnose. Scout field immediately for early lesions.

4. **Heat / Cold Stress:**
   - **Condition:** Maximum temperature $\ge 40^\circ\text{C}$ or Minimum temperature $\le 10^\circ\text{C}$.
   - **Advisory:** Provide light frequent irrigation to alleviate thermal stress.

---

## 5. Verification Test Matrix

| ID | Test Scenario | Input Query / Condition | Expected Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **W01** | Current Weather (GPS) | Lat 17.3850, Lon 78.4867 (Hyderabad) | Current temperature, humidity, wind, rainfall | **PASS** |
| **W02** | Tomorrow Rain Check | "రేపు వాన పడుతుందా?" | Open-Meteo 1-day forecast with precipitation probability | **PASS** |
| **W03** | 10-Day Forecast | "10 days weather forecast" | Multi-day temperature, rainfall sequence | **PASS** |
| **W04** | 16-Day Maximum Boundary | "16 days forecast" | Successfully retrieves edge of numerical model | **PASS** |
| **W05** | Seasonal Climate Outlook | "వచ్చే నెలలో వాతావరణం ఎలా ఉంటుంది?" | Probabilistic climate outlook with uncertainty disclaimer | **PASS** |
| **W06** | Long-Term Climatology | "వచ్చే ఏడాది ఖరీఫ్ వాతావరణం" | 30-year agro-climatic normals (CRIDA/ICAR) | **PASS** |
| **W07** | Historical Yesterday | "నిన్న వర్షం ఎంత పడింది?" | ERA5 Archive reanalysis query | **PASS** |
| **W08** | Specific Date Reanalysis | "ఆగస్టు 10న వాతావరణం ఎలా ఉంది?" | Archive API fetch for exact past calendar date | **PASS** |
| **W09** | IMD Bulletin Fallback | Unauthenticated public IMD endpoint | Seamless fallback to authentic AAS Bulletin store | **PASS** |
| **W10** | Multilingual Extraction | Telugu, Hindi, English date queries | Consistent ISO date extraction across all 3 languages | **PASS** |

---

## 6. Zero-Hallucination & Model Transparency Invariants

1. **No Fabricated Readings:** If a weather API or sensor is unavailable, Bol Kisan states: `"వాతావరణ సమాచారం తాత్కాలికంగా అందుబాటులో లేదు"` (Weather data temporarily unavailable) instead of inventing temperatures.
2. **Modelled vs Measured Distinction:** All soil moisture values are explicitly labelled as modeled hydrology estimations ($m^3/m^3$) unless derived from an actual IoT tensiometer.
3. **Probabilistic Uncertainty:** All seasonal outlooks (>16 days) are prefaced with probabilistic disclaimers rather than presented as deterministic daily forecasts.
