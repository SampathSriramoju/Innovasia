# BOL KISAN — Crop Planning, Rotation & Profit Report

**Project:** Bol Kisan — Indic AI Farmer Decision Support System  
**Component:** Crop Planning, Agronomic Rotation & Mandi Profit Optimization  
**Date:** November 30, 2026  
**Status:** FULLY INTEGRATED & VERIFIED  

---

## 1. Executive Summary

The **Crop Planning and Profit Optimization Engine** empowers smallholder farmers to make scientifically grounded crop choices and maximize their economic net return. Rather than making generic suggestions, Bol Kisan integrates:
1. **Soil & Climate Suitability:** Matching soil types (Black cotton vertisols, Red sandy loams) and water availability with suitable cultivars.
2. **Agronomic Crop Rotation Rules (PJTSAU / ICAR):** Breaking monoculture pest cycles (e.g., Pink Bollworm in cotton) and fixing atmospheric nitrogen by recommending pulses/legumes.
3. **Realistic Cultivation Cost Breakdown:** Computing itemized costs per acre for seeds, field preparation, fertilizers, plant protection, labour, and harvesting.
4. **Mandi Selling Optimization:** Scanning live and cached AGMARKNET APMC mandi prices within the farmer's district/state, factoring in vehicle transport costs ($\approx \text{Rs } 3.50/\text{Quintal}/\text{km}$), and calculating **Net In-Hand Realization**.

---

## 2. Agronomic Crop Rotation Rules

The `CropPlanningService` enforces strict agronomic rotation principles:

| Previous Harvested Crop | High-Recommended Rotation Crops | Unfavorable / Restricted Crops | Agronomic Justification |
| :--- | :--- | :--- | :--- |
| **Cotton** | **Chickpea (Bengal Gram), Groundnut, Black Gram, Green Gram** | Avoid Cotton (monoculture) | Legumes break the Pink Bollworm (*Pectinophora gossypiella*) lifecycle and replenish soil nitrogen via *Rhizobium* root nodules. |
| **Paddy (Wetland)** | **Groundnut, Maize, Black Gram, Sesamum** | Avoid consecutive Wetland Paddy under water stress | Aerobic pulses utilize residual moisture without exhausting groundwater tables. |
| **Chilli / Tomato** | **Maize, Sorghum, Cowpea, Marigold** | Avoid Chilli, Tomato, Brinjal (Solanaceae) | Solanaceous crops share soil-borne pathogens (*Fusarium*, *Ralstonia*) and root-knot nematodes (*Meloidogyne spp.*). Grasses or Marigold disrupt nematode cycles. |
| **Maize** | **Chickpea, Soybean, Mustard, Sunflower** | Avoid repetitive cereals | Balances nutrient uptake; prevents heavy potash and nitrogen depletion. |

---

## 3. Cost of Cultivation & Economic Profit Modeling

Based on Professor Jayashankar Telangana State Agricultural University (PJTSAU) and ICAR Cost of Cultivation statistics for Southern India (per acre):

| Crop | Land Prep & Sowing | Seeds & Nursery | Nutrients & Fertilizers | Plant Protection | Irrigation & Weeding | Harvesting & Transport | Total Cost / Acre | Avg Yield (Q/Acre) | Baseline Price (Rs/Q) | Gross Revenue (Rs) | Net Profit (Rs/Acre) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Cotton** | ₹4,500 | ₹2,200 | ₹6,500 | ₹7,000 | ₹5,500 | ₹7,500 | **₹33,200** | 9.0 | ₹7,500 | ₹67,500 | **₹34,300** |
| **Chilli (Dry)** | ₹6,000 | ₹4,500 | ₹12,000 | ₹14,000 | ₹8,000 | ₹13,500 | **₹58,000** | 18.0 | ₹14,500 | ₹2,61,000 | **₹2,03,000** |
| **Groundnut** | ₹4,000 | ₹5,500 | ₹4,500 | ₹3,000 | ₹3,500 | ₹5,500 | **₹26,000** | 10.0 | ₹6,800 | ₹68,000 | **₹42,000** |
| **Chickpea** | ₹3,500 | ₹3,200 | ₹3,500 | ₹2,800 | ₹2,500 | ₹4,000 | **₹19,500** | 7.5 | ₹5,800 | ₹43,500 | **₹24,000** |
| **Maize** | ₹3,800 | ₹2,800 | ₹6,000 | ₹2,500 | ₹3,200 | ₹5,200 | **₹23,500** | 24.0 | ₹2,100 | ₹50,400 | **₹26,900** |
| **Tomato** | ₹5,500 | ₹3,800 | ₹9,500 | ₹8,000 | ₹6,000 | ₹11,000 | **₹43,800** | 120.0 | ₹1,200 | ₹1,44,000 | **₹1,00,200** |

---

## 4. Multi-Mandi Smart Selling Optimizer

When a farmer asks where to sell their harvested produce, Bol Kisan evaluates nearby APMC markets from the database:

$$\text{Net Realization} = (\text{Quantity} \times P_{\text{mandi}}) - (\text{Quantity} \times D_{\text{km}} \times C_{\text{transport}})$$

Where:
- $P_{\text{mandi}}$ = Modal Mandi Price per Quintal.
- $D_{\text{km}}$ = Haulage distance from farm to mandi (computed via Haversine formula from GPS coordinates).
- $C_{\text{transport}}$ = Transport rate per quintal per km ($\approx \text{Rs } 3.50$).

### Example: Selling 20 Quintals of Tomato from Hyderabad Outskirts

| Mandi Market | Distance (km) | Modal Price (Rs/Q) | Gross Value (Rs) | Transport Cost (Rs) | Net In-Hand Realization (Rs) | Recommendation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Bowenpally APMC** | 18 km | ₹1,450 | ₹29,000 | ₹1,260 | **₹27,740** | 🏆 **TOP RECOMMENDATION** |
| **Gudimalkapur APMC** | 26 km | ₹1,400 | ₹28,000 | ₹1,820 | ₹26,180 | Viable Alternate |
| **Warangal APMC** | 135 km | ₹1,550 | ₹31,000 | ₹9,450 | ₹21,550 | **REJECTED** (High transport cost eats profit) |

---

## 5. Verification Test Matrix

| ID | Test Case | Inputs | Expected Output | Status |
| :--- | :--- | :--- | :--- | :--- |
| **CP-01** | Crop Rotation After Cotton | Previous crop: Cotton, Soil: Black cotton | Chickpea, Groundnut, Black Gram recommended | **PASS** |
| **CP-02** | Crop Planning Limited Water | Irrigation: Rainfed, Season: Rabi | Chickpea / Safflower recommended | **PASS** |
| **CP-03** | Cultivation Profit Estimation | Crop: Chilli, Acres: 2.0 | Itemized cost ₹1,16,000, Net return ₹4,06,000 | **PASS** |
| **CP-04** | Mandi Selling Comparison | Crop: Tomato, Quantity: 20 Q | Identifies highest net in-hand realization APMC | **PASS** |
| **CP-05** | API Crop Planning Endpoint | `POST /api/v1/agriculture/crop-planning` | HTTP 200, structured ranked options | **PASS** |
| **CP-06** | API Profit Estimate Endpoint | `POST /api/v1/agriculture/profit-estimate` | HTTP 200, economic breakdown object | **PASS** |
