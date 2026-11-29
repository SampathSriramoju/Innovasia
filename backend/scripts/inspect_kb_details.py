import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KB_DIR = BASE_DIR / "knowledge-base"

print("\n=== integrated_pest_management_kb06.json ===")
with open(KB_DIR / "disease-information" / "integrated_pest_management_kb06.json", "r", encoding="utf-8") as f:
    ipm_list = json.load(f)

for item in ipm_list:
    crop = item.get('crop_name')
    if crop in ['Cotton', 'Rice / Paddy', 'Tomato']:
        print(f"Crop: {crop} | Target: {item.get('target_pest_disease')}")
        print(f"  Chemical: {item.get('chemical_last_resort_cibrc')}")
        print(f"  Biological: {item.get('biological_controls')}")
        print(f"  Cultural: {item.get('cultural_controls')}")
        print(f"  Citation: {item.get('niphm_citation')}")
