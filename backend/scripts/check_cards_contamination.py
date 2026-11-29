import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
CARDS_PATH = BASE_DIR / "knowledge-base" / "crop-information" / "crop_knowledge_cards_verified.json"

with open(CARDS_PATH, "r", encoding="utf-8") as f:
    cards = json.load(f)

for crop in ["Cotton", "Rice / Paddy", "Tomato"]:
    crop_cards = [c for c in cards if c.get("crop") == crop or c.get("crop_name") == crop]
    print(f"\nCrop: {crop} | Total Cards: {len(crop_cards)}")
    for c in crop_cards:
        print(f"  [{c.get('category')}] {c.get('title')}")
        content = c.get("content") or c.get("text") or ""
        # Check cross-contamination
        if crop in ["Cotton", "Rice / Paddy"] and any(w in content for w in ["Tomato Early Blight", "Alternaria solani"]):
            print(f"    [ALERT] Tomato Early Blight in {crop} card: {c.get('title')}")
        if crop == "Rice / Paddy" and any(w in content for w in ["Pink Bollworm", "Cotton Leaf Curl"]):
            print(f"    [ALERT] Cotton pest in Rice card: {c.get('title')}")
        if crop == "Tomato" and any(w in content for w in ["Rice Blast", "Magnaporthe", "Sheath Blight", "Pink Bollworm"]):
            print(f"    [ALERT] Rice/Cotton disease in Tomato card: {c.get('title')}")
