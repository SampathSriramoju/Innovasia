import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
conn = sqlite3.connect(BASE_DIR / "bolkisan.db")
cur = conn.cursor()

print("--- PESTICIDE PRODUCTS ---")
cur.execute("SELECT id, trade_name, manufacturer, registration_number, toxicity_band FROM pesticide_products")
for r in cur.fetchall():
    print(r)

print("\n--- PESTICIDE LABELS ---")
cur.execute("SELECT id, product_id, active_ingredient, concentration, cibrc_approval_number FROM pesticide_labels")
for r in cur.fetchall():
    print(r)

conn.close()
