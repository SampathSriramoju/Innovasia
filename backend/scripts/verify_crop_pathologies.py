import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.ai.crop_vision_engine import CropVisionEngine

for c in ['Cotton', 'Rice / Paddy', 'Tomato']:
    print(f"\n=== CROP: {c} ===")
    for p in CropVisionEngine.PATHOLOGY_DATABASE[c]:
        print(f"  ID: {p['id']}")
        print(f"  Name: {p['name']}")
        print(f"  Pathogen: {p['pathogen']}")
        print(f"  Symptoms: {p['symptoms']}")
        print(f"  Distinguishing: {p['distinguishing']}")
        print(f"  Remedies: {p.get('standing_crop_remedies')}")
        print(f"  Citation: {p.get('citation')}")
        print("  ---")
