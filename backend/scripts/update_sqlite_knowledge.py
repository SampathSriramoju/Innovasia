import sqlite3
import uuid
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DB_PATH = BASE_DIR / "bolkisan.db"
BACKEND_DB_PATH = BASE_DIR / "backend" / "bolkisan.db"

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# 1. Check Crop IDs
cur.execute("SELECT id, name_en FROM crops WHERE name_en IN ('Cotton', 'Rice / Paddy', 'Tomato')")
crop_rows = cur.fetchall()
crop_map = {r[1]: r[0] for r in crop_rows}
print("Crops:", crop_map)

# 2. Check Diseases
# Ensure Cotton Bacterial Blight description is exact
cur.execute("""
    UPDATE diseases
    SET symptoms_description = 'Small, water-soaked, angular spots on leaves strictly bounded by veins, turning dark brown to black. Progresses along veins to black arm on stems and oily sunken lesions on bolls.',
        pathogen_type = 'Bacterial (Xanthomonas citri pv. malvacearum)'
    WHERE crop_id = ? AND name_en LIKE '%Bacterial Blight%'
""", (crop_map['Cotton'],))

# Ensure Rice Blast description is exact
cur.execute("""
    UPDATE diseases
    SET symptoms_description = 'Spindle-shaped / diamond-shaped lesions on leaves with dark brown borders and ash-grey centers. Neck blast causes blackening and breaking of panicle neck node, producing empty chaffy grains.',
        pathogen_type = 'Fungal (Magnaporthe oryzae / Pyricularia oryzae)'
    WHERE crop_id = ? AND name_en LIKE '%Rice Blast%'
""", (crop_map['Rice / Paddy'],))

# Ensure Rice Sheath Blight description is exact
cur.execute("""
    UPDATE diseases
    SET symptoms_description = 'Oval or elliptical greenish-grey water-soaked spots on leaf sheaths near waterline with irregular serpent-like / snake-skin pattern bordered by dark brown bands, progressing upward.',
        pathogen_type = 'Fungal (Rhizoctonia solani)'
    WHERE crop_id = ? AND name_en LIKE '%Sheath Blight%'
""", (crop_map['Rice / Paddy'],))

# Ensure Rice BLB description is exact
cur.execute("""
    UPDATE diseases
    SET symptoms_description = 'Water-soaked streaks starting at leaf tips and wavy margins, expanding downward into yellowish-white to greyish-white lesions with milky bacterial exudate in morning dew.',
        pathogen_type = 'Bacterial (Xanthomonas oryzae pv. oryzae)'
    WHERE crop_id = ? AND name_en LIKE '%Bacterial Leaf Blight%'
""", (crop_map['Rice / Paddy'],))

# Ensure Tomato Early Blight description is exact
cur.execute("""
    UPDATE diseases
    SET symptoms_description = 'Concentric dark target-board rings on lower leaves first, surrounded by chlorotic yellow halos; collar rot on stems and sunken leathery dark lesions at stem end of fruits.',
        pathogen_type = 'Fungal (Alternaria solani)'
    WHERE crop_id = ? AND name_en LIKE '%Early Blight%'
""", (crop_map['Tomato'],))

# Ensure Tomato Late Blight description is exact
cur.execute("""
    UPDATE diseases
    SET symptoms_description = 'Water-soaked dark irregular lesions on leaves, petioles, and stems; white delicate fungal downy mildew growth underneath leaves in humid cool conditions; large greasy firm dark brown sunken blotches on fruits.',
        pathogen_type = 'Fungal-like / Oomycete (Phytophthora infestans)'
    WHERE crop_id = ? AND name_en LIKE '%Late Blight%'
""", (crop_map['Tomato'],))

# Ensure Tomato Leaf Curl description is exact
cur.execute("""
    UPDATE diseases
    SET symptoms_description = 'Stunted plant growth, severe upward curling and puckering of leaves, thick leathery brittle leaves, yellowing of interveinal margins, flower bud drop, failure to set marketable fruit.',
        pathogen_type = 'Viral (Tomato leaf curl virus - Begomovirus vectored by Whitefly)'
    WHERE crop_id = ? AND name_en LIKE '%Leaf Curl%'
""", (crop_map['Tomato'],))

# 3. Check Pests
# Cotton Pink Bollworm
cur.execute("""
    UPDATE pests
    SET damage_symptoms = 'Larvae bore into squares, flowers, and bolls. Attacked flowers show characteristic rosette flower symptom (petals tied with silk). Bolls show premature opening, boll bore holes, and stained lint.',
        scientific_name = 'Pectinophora gossypiella'
    WHERE crop_id = ? AND name_en LIKE '%Pink Bollworm%'
""", (crop_map['Cotton'],))

# Cotton Sucking Pests - check if Leafhopper / Jassids exists
cur.execute("""
    UPDATE pests
    SET damage_symptoms = 'Nymphs and adults suck phloem sap from leaf undersides, injecting toxins that cause downward curling, leaf margin yellowing, bronzing, and severe hopper burn.',
        scientific_name = 'Amrasca biguttula biguttula'
    WHERE crop_id = ? AND (name_en LIKE '%Jassid%' OR name_en LIKE '%Leafhopper%')
""", (crop_map['Cotton'],))

# Rice BPH
cur.execute("""
    UPDATE pests
    SET damage_symptoms = 'Both nymphs and adults suck sap at plant stem base above waterline. Severe feeding causes rapid drying, circular patch collapse and lodging known as hopper burn.',
        scientific_name = 'Nilaparvata lugens'
    WHERE crop_id = ? AND (name_en LIKE '%Brown Plant Hopper%' OR name_en LIKE '%BPH%')
""", (crop_map['Rice / Paddy'],))

# 4. Check Tricyclazole in SQLite
cur.execute("SELECT id FROM pesticide_products WHERE trade_name LIKE '%Baan%' OR trade_name LIKE '%Tricyclazole%'")
prod = cur.fetchone()
if not prod:
    prod_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO pesticide_products (id, trade_name, manufacturer, registration_number, formulation_type, toxicity_band, cibrc_status, antidote_statement, created_at)
        VALUES (?, 'Baan 75% WP', 'Bharat Rasayan Ltd / Dow AgroSciences', 'CIR-15420/2014-Tricyclazole(WP)(335)-22', 'Wettable Powder (WP)', 'blue_moderately_toxic', 'approved', 'No specific antidote. Treat symptomatically.', CURRENT_TIMESTAMP)
    """, (prod_id,))
    print(f"Inserted Baan 75% WP into pesticide_products: {prod_id}")
else:
    prod_id = prod[0]
    print(f"Baan 75% WP product exists: {prod_id}")

cur.execute("SELECT id FROM pesticide_labels WHERE active_ingredient LIKE '%Tricyclazole%'")
label = cur.fetchone()
if not label:
    label_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO pesticide_labels (id, product_id, active_ingredient, concentration, cibrc_approval_number, version_number, approval_date, official_leaflet_url, is_current_valid, created_at)
        VALUES (?, ?, 'Tricyclazole 75% WP', '75% WP', 'CIR-15420/2014-Tricyclazole(WP)(335)-22', 'v2025.1', '2014-06-15', 'https://cibrc.gov.in/labels/tricyclazole75wp.pdf', 1, CURRENT_TIMESTAMP)
    """, (label_id, prod_id))
    print(f"Inserted Tricyclazole 75% WP into pesticide_labels: {label_id}")
else:
    label_id = label[0]
    print(f"Tricyclazole label exists: {label_id}")

# Check approved use for Rice Blast
cur.execute("SELECT id FROM diseases WHERE crop_id = ? AND name_en LIKE '%Rice Blast%'", (crop_map['Rice / Paddy'],))
blast_row = cur.fetchone()
blast_id = blast_row[0] if blast_row else None

cur.execute("SELECT id FROM approved_pesticide_uses WHERE label_id = ?", (label_id,))
use_row = cur.fetchone()
if not use_row:
    use_id = str(uuid.uuid4())
    cur.execute("""
        INSERT INTO approved_pesticide_uses (
            id, label_id, crop_id, pest_id, disease_id, dosage_per_hectare, dosage_per_acre,
            dilution_water_liters, pre_harvest_interval_days, max_applications_per_season,
            application_method, safety_precautions, verification_status, created_at
        ) VALUES (
            ?, ?, ?, NULL, ?, '300-400 g', '120-160 g (approx 9.0 g per 15L knapsack pump)',
            '200 liters/acre (500 liters/ha)', 30, 2, 'foliar_spray',
            'Wear chemical-resistant gloves and mask. Toxic to aquatic life. Strictly observe 30-day PHI.',
            'verified_official', CURRENT_TIMESTAMP
        )
    """, (use_id, label_id, crop_map['Rice / Paddy'], blast_id))
    print(f"Inserted approved use for Rice Blast with Tricyclazole: {use_id}")
else:
    print("Approved pesticide use for Tricyclazole exists.")

conn.commit()
conn.close()

# Synchronize backend/bolkisan.db
shutil.copyfile(DB_PATH, BACKEND_DB_PATH)
print(f"Copied updated bolkisan.db to backend/bolkisan.db (Size: {BACKEND_DB_PATH.stat().st_size} bytes)")
