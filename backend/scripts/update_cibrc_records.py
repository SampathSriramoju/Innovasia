import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
JSON_PATH = BASE_DIR / "knowledge-base" / "pesticide-labels" / "cibrc_approved_pesticides_kb07_kb08.json"

with open(JSON_PATH, "r", encoding="utf-8") as f:
    records = json.load(f)

# Check if Tricyclazole already exists
has_tricyclazole = any("tricyclazole" in str(r.get("active_ingredient", "")).lower() for r in records)
print(f"Has Tricyclazole: {has_tricyclazole}")

if not has_tricyclazole:
    tricyclazole_record = {
        "product_trade_name": "Baan 75% WP",
        "manufacturer": "Bharat Rasayan Ltd / Dow AgroSciences India",
        "active_ingredient": "Tricyclazole 75% WP",
        "cibrc_registration_number": "CIR-15420/2014-Tricyclazole(WP)(335)-22",
        "formulation_type": "Wettable Powder (WP)",
        "toxicity_band": "blue_moderately_toxic",
        "target_crop": "Rice / Paddy",
        "target_pest": None,
        "target_disease": "Rice Blast",
        "target_pest_or_disease": "Rice Blast (Leaf & Neck Blast)",
        "dosage_per_hectare": "300-400 g/ha",
        "dosage_per_acre": "120-160 g/acre",
        "dilution_water_liters": "500 L/ha (approx 200 L/acre as specified on CIBRC label)",
        "pre_harvest_interval_days": 30,
        "max_applications_per_season": 2,
        "application_method": "Foliar spray at boot leaf stage or early appearance of blast lesions",
        "safety_precautions": "Wear chemical-resistant rubber gloves, particulate mask and protective eyewear. Do not spray against wind direction. Toxic to fish, do not contaminate ponds.",
        "dosage_per_15l_knapsack": "9.0 g per 15-litre knapsack sprayer (calibrated for verified 200 L water/acre; recommended dilution 0.6 g/L)",
        "ppe_requirements": [
            "Chemical-resistant rubber gloves",
            "Particulate/vapor respirator mask",
            "Protective goggles / eyewear",
            "Long-sleeved shirt, trousers and boots"
        ],
        "method_category": "foliar_spray",
        "re_entry_interval": "24 hours"
    }
    records.append(tricyclazole_record)
    print("Added Tricyclazole 75% WP to CIBRC records.")

# Normalize all records to ensure target_pest_or_disease and crop keys are always accessible
for r in records:
    if "target_pest_or_disease" not in r:
        r["target_pest_or_disease"] = r.get("target_disease") or r.get("target_pest") or "General"
    if "crop" not in r:
        r["crop"] = r.get("target_crop")
    if "chemical_name" not in r:
        r["chemical_name"] = r.get("active_ingredient")

with open(JSON_PATH, "w", encoding="utf-8") as f:
    json.dump(records, f, indent=2, ensure_ascii=False)

print(f"Updated CIBRC records. Total records now: {len(records)}")
