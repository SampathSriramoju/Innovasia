import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KB04_PATHS = [
    BASE_DIR / "knowledge-base" / "disease-information" / "crop_diseases_kb04.json",
    BASE_DIR / "knowledge-base" / "structured-data" / "KB04-diseases" / "records.json"
]

for p in KB04_PATHS:
    if not p.exists():
        continue
    with open(p, "r", encoding="utf-8") as f:
        records = json.load(f)

    updated_count = 0
    for r in records:
        crop = r.get("crop_name")
        name = r.get("name_en")
        
        # Cotton Bacterial Blight
        if crop == "Cotton" and "Bacterial Blight" in name:
            r["symptoms"] = "Small, water-soaked, angular spots strictly bounded by veins on leaves, turning dark brown to black. Progresses along veins to black arm on stems and oily sunken lesions on developing bolls."
            r["citation"] = "ICAR-CICR Nagpur Disease Guide 2025"
            updated_count += 1
            
        # Rice Blast
        elif crop == "Rice / Paddy" and "Rice Blast" in name:
            r["symptoms"] = "Spindle-shaped / diamond-shaped lesions on leaves with dark brown borders and ash-grey centers. Neck blast causes blackening and breaking of panicle neck node, producing empty chaffy grains."
            r["citation"] = "ICAR-NRRI Cuttack & ICAR-IIRR Hyderabad Rice Disease Compendium 2025"
            updated_count += 1

        # Rice Sheath Blight
        elif crop == "Rice / Paddy" and "Sheath Blight" in name:
            r["symptoms"] = "Oval or elliptical greenish-grey water-soaked spots on leaf sheaths near waterline with irregular serpent-like / snake-skin pattern bordered by dark brown bands, spreading upward to flag leaf."
            r["citation"] = "ICAR-NRRI Cuttack & PJTSAU Rice Pathology Advisory 2025"
            updated_count += 1

        # Rice BLB
        elif crop == "Rice / Paddy" and "Bacterial Leaf Blight" in name:
            r["symptoms"] = "Water-soaked streaks starting at leaf tips and wavy margins, expanding downward into yellowish-white to greyish-white lesions with milky bacterial exudate in early morning dew."
            r["citation"] = "ICAR-IIRR Hyderabad & ICAR-NRRI Cuttack Rice BLB Protocol 2025"
            updated_count += 1

        # Tomato Early Blight
        elif crop == "Tomato" and "Early Blight" in name:
            r["symptoms"] = "Concentric dark target-board rings on lower leaves first, surrounded by chlorotic yellow halos; collar rot on stems and sunken leathery dark lesions at stem end of fruits."
            r["citation"] = "ICAR-IIHR Bengaluru Tomato Pathology Manual 2025"
            updated_count += 1

        # Tomato Late Blight
        elif crop == "Tomato" and "Late Blight" in name:
            r["symptoms"] = "Water-soaked dark irregular lesions on leaves, petioles, and stems; white delicate fungal downy mildew growth underneath leaves in humid cool conditions; large greasy firm dark brown sunken blotches on fruits."
            r["citation"] = "ICAR-IIHR Bengaluru Vegetable Pathology Advisory 2025"
            updated_count += 1

        # Tomato Leaf Curl
        elif crop == "Tomato" and "Leaf Curl" in name:
            r["symptoms"] = "Stunted plant growth, severe upward curling and puckering of leaves, thick leathery brittle leaves, yellowing of interveinal margins, flower bud drop, failure to set marketable fruit."
            r["citation"] = "ICAR-IIHR Bengaluru Tomato Disease Factsheet 2025"
            updated_count += 1

    with open(p, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)
    print(f"Updated {updated_count} records in {p.name}")
