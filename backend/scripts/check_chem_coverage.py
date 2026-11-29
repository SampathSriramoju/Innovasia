import json
import re
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))
from app.ai.crop_vision_engine import CropVisionEngine

with open(BASE_DIR / "knowledge-base" / "pesticide-labels" / "cibrc_approved_pesticides_kb07_kb08.json", "r", encoding="utf-8") as f:
    cibrc_list = json.load(f)

print("=== CHECKING PATHOLOGY DATABASE CHEMICALS AGAINST CIBRC LIST ===")
for crop in ["Cotton", "Rice / Paddy", "Tomato"]:
    pathologies = CropVisionEngine.PATHOLOGY_DATABASE.get(crop, [])
    print(f"\nCrop: {crop}")
    for p in pathologies:
        print(f"  Pathology: {p['name']}")
        for rem in p.get("standing_crop_remedies", []):
            print(f"    Remedy: {rem}")
            # Check matching in cibrc_list
            found = False
            for c in cibrc_list:
                ai = c.get("active_ingredient", "").lower()
                trade = c.get("product_trade_name", "").lower()
                c_crop = (c.get("target_crop") or "").lower()
                # Check if chem mentioned in remedy
                # Extract first word or chemical name
                for part in ai.split():
                    if len(part) > 5 and part in rem.lower():
                        print(f"      -> Matched CIBRC: {c.get('product_trade_name')} ({c.get('active_ingredient')}) for {c.get('target_crop')}")
                        found = True
                        break
                if found:
                    break
