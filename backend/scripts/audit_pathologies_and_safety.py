import json
import sqlite3
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KB_DIR = BASE_DIR / "knowledge-base"
DB_PATH = BASE_DIR / "bolkisan.db"

sys.path.insert(0, str(BASE_DIR / "backend"))
from app.ai.crop_vision_engine import CropVisionEngine
from app.safety.pesticide_validator import (
    PesticideValidator, BANNED_AGROCHEMICALS, VEGETABLE_CROPS
)

print("="*70)
print("COMPREHENSIVE AGRICULTURAL PATHOLOGY & SAFETY AUDIT")
print("="*70)

# 1. Audit CropVisionEngine.PATHOLOGY_DATABASE
print("\n--- 1. AUDIT OF CropVisionEngine.PATHOLOGY_DATABASE ---")
pathology_db = CropVisionEngine.PATHOLOGY_DATABASE
for crop, path_list in pathology_db.items():
    print(f"\n[Crop in Vision Engine: {crop}] (Total: {len(path_list)})")
    for p in path_list:
        pid = p.get('id')
        name = p.get('name')
        ptype = p.get('type')
        pathogen = p.get('pathogen')
        symptoms = p.get('symptoms')
        distinguishing = p.get('distinguishing')
        remedies = p.get('standing_crop_remedies', [])
        cibrc_target = p.get('cibrc_target')
        citation = p.get('citation')
        print(f"  * ID: {pid} | Name: {name} | Type: {ptype} | Pathogen: {pathogen}")
        print(f"    Symptoms: {symptoms}")
        print(f"    Distinguishing: {distinguishing}")
        print(f"    Remedies: {remedies}")
        print(f"    Citation: {citation}")

# Check cross-crop contamination in Vision Engine remedies:
print("\n--- 1.1 Cross-Crop Remedy Contamination Check in Vision Engine ---")
for crop, path_list in pathology_db.items():
    for p in path_list:
        remedy_text = " ".join(p.get('standing_crop_remedies', []) + p.get('preventive_measures', []) + p.get('cultural_sanitation', []))
        if crop in ["Cotton", "Rice / Paddy"]:
            if "Early Blight" in remedy_text or "Late Blight" in remedy_text or "Tomato" in remedy_text:
                print(f"  [ALERT] Tomato mentioned in {crop} -> {p.get('name')}: {remedy_text}")
        if crop == "Rice / Paddy":
            if "Cotton" in remedy_text or "Pink Bollworm" in remedy_text:
                print(f"  [ALERT] Cotton mentioned in Rice -> {p.get('name')}: {remedy_text}")
        if crop == "Tomato":
            if "Cotton" in remedy_text or "Rice" in remedy_text or "Blast" in remedy_text:
                print(f"  [ALERT] Cotton/Rice mentioned in Tomato -> {p.get('name')}: {remedy_text}")

# 2. Audit Knowledge Base JSONs
print("\n--- 2. AUDIT OF knowledge-base/ JSONs ---")
with open(KB_DIR / "crop-information" / "crop_knowledge_cards_verified.json", "r", encoding="utf-8") as f:
    cards = json.load(f)

print(f"Total knowledge cards: {len(cards)}")
for c in cards:
    crop = c.get("crop_name") or c.get("crop")
    if crop in ["Cotton", "Rice / Paddy", "Tomato", "Paddy"]:
        cat = c.get("category")
        title = c.get("title")
        content = c.get("content") or c.get("text") or ""
        # Check cross-contamination
        if crop in ["Cotton", "Rice / Paddy", "Paddy"] and "Tomato" in title:
            print(f"  [ALERT] Card for {crop} has Tomato in title: {title}")
        if crop in ["Tomato"] and ("Cotton" in title or "Paddy" in title or "Rice Blast" in title):
            print(f"  [ALERT] Card for {crop} has Cotton/Rice in title: {title}")

# 3. Audit CIBRC Approved Pesticides and Dosages
print("\n--- 3. AUDIT OF CIBRC PESTICIDES (JSON & Validator) ---")
cibrc_json = KB_DIR / "pesticide-labels" / "cibrc_approved_pesticides_kb07_kb08.json"
with open(cibrc_json, "r", encoding="utf-8") as f:
    cibrc_list = json.load(f)

print(f"CIBRC Approved List items: {len(cibrc_list)}")
validator = PesticideValidator(cibrc_records=cibrc_list)

# Check banned chemicals in CIBRC records or recommended in any dataset
banned_names = [b["name"].lower() for b in BANNED_AGROCHEMICALS]
for rec in cibrc_list:
    chem = rec.get("chemical_name", "").lower()
    crop = rec.get("crop", "")
    for b in BANNED_AGROCHEMICALS:
        b_name = b["name"].lower()
        if b_name in chem:
            print(f"  [CRITICAL ALERT] Banned chemical in CIBRC records: {chem} for {crop} ({b['restriction_type']})")
        if b["restriction_type"] == "VEGETABLE_BAN" and crop in ["Tomato", "Chilli", "Brinjal", "Cabbage"]:
            if any(alias.lower() in chem for alias in b["aliases"]):
                print(f"  [CRITICAL ALERT] Vegetable banned chemical on {crop}: {chem}")

print("\n--- 4. AUDIT OF KNAPSACK DOSAGES & CIBRC STATUTORY GUIDELINES ---")
# Check how knapsack sprayer dosage is calculated:
for rec in cibrc_list[:10]:
    crop = rec.get("crop")
    target = rec.get("target_pest_or_disease")
    chem = rec.get("chemical_name")
    dose_ha = rec.get("dosage_per_hectare")
    dose_acre = rec.get("dosage_per_acre")
    phi = rec.get("waiting_period_days")
    water_l = rec.get("dilution_water_liters")
    knapsack = rec.get("dosage_per_15l_knapsack")
    print(f"Crop: {crop} | Target: {target} | Chem: {chem} | Dose/Acre: {dose_acre} | Knapsack 15L: {knapsack} | Water: {water_l} | PHI: {phi}d")
