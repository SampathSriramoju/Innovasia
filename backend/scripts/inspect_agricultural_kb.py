import os
import sys
import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
KB_DIR = BASE_DIR / "knowledge-base"
BACKEND_DIR = BASE_DIR / "backend"

print(f"Base Directory: {BASE_DIR}")
print(f"KB Directory: {KB_DIR.exists()}")
print(f"Backend Directory: {BACKEND_DIR.exists()}")

# 1. Inspect SQLite databases
for db_name in ["bolkisan.db", "backend/bolkisan.db"]:
    db_path = BASE_DIR / db_name
    if db_path.exists():
        print(f"\n--- Checking SQLite DB: {db_name} (Size: {db_path.stat().st_size} bytes) ---")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = [r[0] for r in cur.fetchall()]
        print(f"Tables: {tables}")
        for t in tables:
            cur.execute(f"SELECT COUNT(*) FROM \"{t}\"")
            cnt = cur.fetchone()[0]
            cur.execute(f"PRAGMA table_info(\"{t}\")")
            cols = [c[1] for c in cur.fetchall()]
            print(f"  Table: {t} | Rows: {cnt} | Columns: {cols[:8]}...")
        conn.close()

# 2. Inspect Knowledge Base JSON files for diseases and pests
print("\n--- Checking Knowledge Base JSON Files ---")
disease_files = list((KB_DIR / "disease-information").glob("*.json"))
for df in disease_files:
    print(f"\nFile: {df.name} (Size: {df.stat().st_size} bytes)")
    try:
        with open(df, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            print(f"  Total items: {len(data)}")
            crops = set(item.get("crop_name") or item.get("crop") for item in data if isinstance(item, dict))
            print(f"  Crops found: {crops}")
            for item in data[:3]:
                print(f"  Sample item: id={item.get('id')}, name={item.get('name_en') or item.get('name')}, crop={item.get('crop_name') or item.get('crop')}")
        elif isinstance(data, dict):
            print(f"  Dict keys: {list(data.keys())[:10]}")
    except Exception as e:
        print(f"  Error reading {df.name}: {e}")

# 3. Check Crop Knowledge Cards
cards_path = KB_DIR / "crop-information" / "crop_knowledge_cards_verified.json"
if cards_path.exists():
    print(f"\n--- Checking Crop Knowledge Cards: {cards_path.name} ---")
    with open(cards_path, "r", encoding="utf-8") as f:
        cards = json.load(f)
    print(f"Cards keys/crops: {list(cards.keys()) if isinstance(cards, dict) else len(cards)}")

# 4. Check CIBRC Approved Pesticides
pesticide_path = KB_DIR / "pesticide-labels" / "cibrc_approved_pesticides_kb07_kb08.json"
if pesticide_path.exists():
    print(f"\n--- Checking CIBRC Approved Pesticides: {pesticide_path.name} ---")
    with open(pesticide_path, "r", encoding="utf-8") as f:
        pest_data = json.load(f)
    print(f"Pesticides count: {len(pest_data) if isinstance(pest_data, list) else len(pest_data.keys())}")
