import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KB_DIR = BASE_DIR / "knowledge-base"

with open(KB_DIR / "pesticide-labels" / "cibrc_approved_pesticides_kb07_kb08.json", "r", encoding="utf-8") as f:
    cibrc_list = json.load(f)

for crop_target in ["Cotton", "Rice", "Rice / Paddy", "Tomato"]:
    print(f"\n=================== CIBRC APPROVED FOR: {crop_target} ===================")
    matches = [c for c in cibrc_list if c.get("target_crop") == crop_target]
    print(f"Total approved products: {len(matches)}")
    for m in matches:
        print(f"  Target Pest/Disease: {m.get('target_pest')}")
        print(f"    Product: {m.get('product_trade_name')} | AI: {m.get('active_ingredient')} ({m.get('formulation_type', '')})")
        print(f"    Dose/Acre: {m.get('dosage_per_acre')} | Knapsack (15L): {m.get('dosage_per_15l_knapsack')}")
        print(f"    Water: {m.get('dilution_water_liters')} | PHI: {m.get('pre_harvest_interval_days')} days")
        print(f"    Method: {m.get('application_method')} | Category: {m.get('method_category')}")
        print(f"    Safety: {m.get('safety_precautions')}")
        print(f"    PPE: {m.get('ppe_requirements')}")
        print(f"    CIBRC Reg: {m.get('cibrc_registration_number')}")
