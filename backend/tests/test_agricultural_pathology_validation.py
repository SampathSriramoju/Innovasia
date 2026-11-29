import pytest
import sqlite3
import json
from pathlib import Path
import sys

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.ai.crop_vision_engine import CropVisionEngine, DifferentialCandidate
from app.safety.pesticide_validator import (
    PesticideValidator, BANNED_AGROCHEMICALS, VEGETABLE_CROPS
)
from app.safety.safety_gate import safety_gate


class TestCropPathologyDefinitionsAndBoundaries:
    """
    Validates ICAR crop-pathology definitions, distinguishing markers, and strict boundaries
    according to CICR Nagpur (Cotton), IIRR Hyderabad & NRRI Cuttack (Rice), and IIHR Bengaluru (Tomato).
    """

    def test_cotton_pathologies_icar_cicr(self):
        """
        Cotton pathologies must strictly adhere to ICAR-CICR Nagpur guidelines:
        - Bacterial Blight / Angular Leaf Spot: angular lesions strictly bounded by veinlets, blackarm.
        - Sucking Pests: bronzing, curling, hopper burn.
        - Pink Bollworm: rosette flowers, boll bore holes.
        """
        cotton_catalog = CropVisionEngine.PATHOLOGY_DATABASE.get("Cotton", [])
        assert len(cotton_catalog) >= 3, "Cotton catalog must contain at least 3 major pathologies"

        catalog_map = {p["id"]: p for p in cotton_catalog}

        # 1. Bacterial Blight / Angular Leaf Spot
        bb = catalog_map.get("cotton_bacterial_blight")
        assert bb is not None, "Cotton Bacterial Blight missing from catalog"
        assert "Xanthomonas citri pv. malvacearum" in bb["pathogen"]
        assert "angular" in bb["symptoms"].lower()
        assert "vein" in bb["symptoms"].lower()
        assert "black arm" in bb["symptoms"].lower() or "blackarm" in bb["symptoms"].lower()
        assert "angular" in bb["distinguishing"].lower()
        assert "ICAR-CICR" in bb["citation"]
        # Ensure Cotton Bacterial Blight standing remedies contain foliar bactericide (Copper Oxychloride + Streptocycline)
        remedy_text = " ".join(bb["standing_crop_remedies"]).lower()
        assert "copper oxychloride" in remedy_text
        assert "streptocycline" in remedy_text
        assert "tomato" not in remedy_text
        assert "early blight" not in remedy_text

        # 2. Sucking Pests Complex
        sp = catalog_map.get("cotton_sucking_pests")
        assert sp is not None, "Cotton Sucking Pests missing from catalog"
        assert any(pest in sp["pathogen"] for pest in ["Amrasca", "Aphis", "Thrips", "Bemisia"])
        assert "curling" in sp["symptoms"].lower()
        assert "bronzing" in sp["symptoms"].lower()
        assert "hopper burn" in sp["symptoms"].lower()
        assert "ICAR-CICR" in sp["citation"]
        sp_remedies = " ".join(sp["standing_crop_remedies"]).lower()
        assert any(chem in sp_remedies for chem in ["flonicamid", "diafenthiuron", "imidacloprid", "neem"])

        # 3. Pink Bollworm
        pbw = catalog_map.get("pink_bollworm")
        assert pbw is not None, "Cotton Pink Bollworm missing from catalog"
        assert "Pectinophora gossypiella" in pbw["pathogen"]
        assert "rosette flower" in pbw["symptoms"].lower()
        assert "bore" in pbw["symptoms"].lower() or "rind" in pbw["symptoms"].lower()
        assert "ICAR-CICR" in pbw["citation"]
        pbw_remedies = " ".join(pbw["standing_crop_remedies"]).lower()
        assert "emamectin benzoate" in pbw_remedies or "spinetoram" in pbw_remedies or "trichogramma" in pbw_remedies

    def test_rice_pathologies_icar_nrri_iirr(self):
        """
        Rice pathologies must strictly adhere to ICAR-IIRR Hyderabad & ICAR-NRRI Cuttack guidelines:
        - Rice Blast: spindle-shaped / diamond-shaped lesions with ash-grey center and dark brown margin, neck blast.
        - Sheath Blight: serpent-like / snake-skin lesions near waterline.
        - Bacterial Leaf Blight: wavy lesions starting from leaf tip with bacterial exudate.
        - Brown Plant Hopper: hopper burn circular collapse.
        """
        rice_catalog = CropVisionEngine.PATHOLOGY_DATABASE.get("Rice / Paddy", [])
        assert len(rice_catalog) >= 4, "Rice catalog must contain all 4 major pathologies"

        catalog_map = {p["id"]: p for p in rice_catalog}

        # 1. Rice Blast
        rb = catalog_map.get("rice_blast")
        assert rb is not None, "Rice Blast missing from catalog"
        assert "Magnaporthe oryzae" in rb["pathogen"] or "Pyricularia oryzae" in rb["pathogen"]
        assert "spindle" in rb["symptoms"].lower() or "diamond" in rb["symptoms"].lower()
        assert "ash-grey" in rb["symptoms"].lower() or "greyish-white" in rb["symptoms"].lower()
        assert "neck" in rb["symptoms"].lower()
        assert "ICAR-NRRI" in rb["citation"] or "ICAR-IIRR" in rb["citation"]
        rb_remedies = " ".join(rb["standing_crop_remedies"]).lower()
        assert "tricyclazole" in rb_remedies or "kasugamycin" in rb_remedies

        # 2. Sheath Blight
        sb = catalog_map.get("sheath_blight")
        assert sb is not None, "Rice Sheath Blight missing from catalog"
        assert "Rhizoctonia solani" in sb["pathogen"]
        assert "waterline" in sb["symptoms"].lower() or "sheath" in sb["symptoms"].lower()
        assert "snake-skin" in sb["symptoms"].lower() or "serpent" in sb["symptoms"].lower()
        assert "ICAR-NRRI" in sb["citation"] or "ICAR-IIRR" in sb["citation"]
        sb_remedies = " ".join(sb["standing_crop_remedies"]).lower()
        assert "hexaconazole" in sb_remedies or "validamycin" in sb_remedies or "thifluzamide" in sb_remedies

        # 3. Bacterial Leaf Blight (BLB)
        blb = catalog_map.get("bacterial_leaf_blight")
        assert blb is not None, "Rice BLB missing from catalog"
        assert "Xanthomonas oryzae pv. oryzae" in blb["pathogen"]
        assert "wavy" in blb["symptoms"].lower()
        assert "tip" in blb["symptoms"].lower()
        assert "exudate" in blb["symptoms"].lower() or "ooze" in blb["symptoms"].lower()
        assert "ICAR-IIRR" in blb["citation"] or "ICAR-NRRI" in blb["citation"]

        # 4. Brown Plant Hopper (BPH)
        bph = catalog_map.get("bph_hopper_burn")
        assert bph is not None, "Rice BPH missing from catalog"
        assert "Nilaparvata lugens" in bph["pathogen"]
        assert "hopper burn" in bph["symptoms"].lower()
        assert "collapse" in bph["symptoms"].lower() or "lodging" in bph["symptoms"].lower()
        assert "ICAR-IIRR" in bph["citation"]
        bph_remedies = " ".join(bph["standing_crop_remedies"]).lower()
        assert any(c in bph_remedies for c in ["triflumezopyrim", "pymetrozine", "dinotefuran", "neem"])

    def test_tomato_pathologies_icar_iihr(self):
        """
        Tomato pathologies must strictly adhere to ICAR-IIHR Bengaluru guidelines:
        - Early Blight: concentric dark target-board rings on lower leaves.
        - Late Blight: water-soaked dark irregular lesions with white mildew underneath in humid cool weather.
        - Tomato Leaf Curl: stunted, upward curling, thick leathery leaves.
        """
        tomato_catalog = CropVisionEngine.PATHOLOGY_DATABASE.get("Tomato", [])
        assert len(tomato_catalog) >= 3, "Tomato catalog must contain all 3 major pathologies"

        catalog_map = {p["id"]: p for p in tomato_catalog}

        # 1. Early Blight
        eb = catalog_map.get("tomato_early_blight")
        assert eb is not None, "Tomato Early Blight missing from catalog"
        assert "Alternaria solani" in eb["pathogen"]
        assert "concentric" in eb["symptoms"].lower() or "target" in eb["symptoms"].lower()
        assert "lower leaves" in eb["symptoms"].lower()
        assert "ICAR-IIHR" in eb["citation"]
        eb_remedies = " ".join(eb["standing_crop_remedies"]).lower()
        assert "mancozeb" in eb_remedies or "amistar top" in eb_remedies or "chlorothalonil" in eb_remedies

        # 2. Late Blight
        lb = catalog_map.get("tomato_late_blight")
        assert lb is not None, "Tomato Late Blight missing from catalog"
        assert "Phytophthora infestans" in lb["pathogen"]
        assert "water-soaked" in lb["symptoms"].lower() or "downy" in lb["symptoms"].lower() or "white" in lb["symptoms"].lower()
        assert "cool" in lb["symptoms"].lower() or "humid" in lb["symptoms"].lower()
        assert "ICAR-IIHR" in lb["citation"]
        lb_remedies = " ".join(lb["standing_crop_remedies"]).lower()
        assert any(c in lb_remedies for c in ["metalaxyl", "ridomil gold", "cymoxanil", "dimethomorph", "copper oxychloride"])

        # 3. Tomato Leaf Curl Virus (ToLCV)
        lcv = catalog_map.get("tomato_leaf_curl")
        assert lcv is not None, "Tomato Leaf Curl missing from catalog"
        assert "Begomovirus" in lcv["pathogen"] or "Whitefly" in lcv["pathogen"]
        assert "stunted" in lcv["symptoms"].lower()
        assert "upward curling" in lcv["symptoms"].lower()
        assert "leathery" in lcv["symptoms"].lower()
        assert "ICAR-IIHR" in lcv["citation"]
        lcv_remedies = " ".join(lcv["standing_crop_remedies"]).lower()
        assert "rogue" in lcv_remedies or "whitefly" in lcv_remedies


class TestStrictCrossCropBoundaryEnforcement:
    """
    Enforces strict crop-pathology boundaries:
    - Cotton must NEVER receive Tomato or Rice diseases or fungicides.
    - Rice must NEVER receive Cotton or Tomato prescriptions.
    - Tomato must NEVER receive Cotton or Rice prescriptions.
    """

    def test_cotton_never_receives_tomato_prescriptions(self):
        """
        When Cotton is diagnosed, Tomato fungicides (e.g. Ridomil Gold, Chlorothalonil for Early Blight)
        must NEVER be recommended as standing remedies, and must fail CIBRC validation as Off-label.
        """
        validator = PesticideValidator()

        # Check that Ridomil Gold (Metalaxyl + Mancozeb) on Cotton is Off-label
        res_cotton_ridomil = validator.validate_pesticide_use(
            crop="Cotton",
            pest_or_disease="Bacterial Blight",
            product_or_chemical="Ridomil Gold"
        )
        assert not res_cotton_ridomil.is_safe
        assert res_cotton_ridomil.off_label_detected

        # Check that Early Blight on Cotton is Off-label / Unregistered
        res_cotton_eb = validator.validate_pesticide_use(
            crop="Cotton",
            pest_or_disease="Early Blight",
            product_or_chemical="Dithane M-45"
        )
        assert not res_cotton_eb.is_safe
        assert res_cotton_eb.off_label_detected

    def test_rice_never_receives_cotton_or_tomato_prescriptions(self):
        """
        Rice must NEVER be prescribed Cotton insecticides (e.g. for Pink Bollworm)
        or Tomato fungicides (e.g. for Early Blight).
        """
        validator = PesticideValidator()

        # Check Pink Bollworm on Rice is Off-label
        res_rice_pbw = validator.validate_pesticide_use(
            crop="Rice / Paddy",
            pest_or_disease="Pink Bollworm",
            product_or_chemical="Proclaim 5% SG"
        )
        assert not res_rice_pbw.is_safe
        assert res_rice_pbw.off_label_detected

        # Check Tomato Early Blight treatment on Rice
        res_rice_eb = validator.validate_pesticide_use(
            crop="Rice / Paddy",
            pest_or_disease="Early Blight",
            product_or_chemical="Ridomil Gold"
        )
        assert not res_rice_eb.is_safe
        assert res_rice_eb.off_label_detected

    def test_tomato_never_receives_rice_or_cotton_prescriptions(self):
        """
        Tomato must NEVER receive Rice Blast fungicide (Tricyclazole) or Cotton Pink Bollworm sprays.
        """
        validator = PesticideValidator()

        # Tricyclazole on Tomato is Off-label
        res_tomato_tri = validator.validate_pesticide_use(
            crop="Tomato",
            pest_or_disease="Early Blight",
            product_or_chemical="Tricyclazole 75% WP"
        )
        assert not res_tomato_tri.is_safe
        assert res_tomato_tri.off_label_detected

    def test_differential_candidates_strictly_crop_bounded(self):
        """
        Differential candidates must never cross crop boundaries.
        """
        # Test candidate filtering logic for Cotton
        cotton_catalog = CropVisionEngine.PATHOLOGY_DATABASE.get("Cotton", [])
        for p in cotton_catalog:
            p_name = p["name"].lower()
            assert "early blight" not in p_name
            assert "late blight" not in p_name
            assert "rice blast" not in p_name
            assert "sheath blight" not in p_name

        # Test candidate filtering logic for Rice
        rice_catalog = CropVisionEngine.PATHOLOGY_DATABASE.get("Rice / Paddy", [])
        for p in rice_catalog:
            p_name = p["name"].lower()
            assert "pink bollworm" not in p_name
            assert "early blight" not in p_name
            assert "late blight" not in p_name

        # Test candidate filtering logic for Tomato
        tomato_catalog = CropVisionEngine.PATHOLOGY_DATABASE.get("Tomato", [])
        for p in tomato_catalog:
            p_name = p["name"].lower()
            assert "rice blast" not in p_name
            assert "sheath blight" not in p_name
            assert "pink bollworm" not in p_name


class TestCIBRCStatutoryGuidelinesAndSafety:
    """
    Validates CIBRC statutory guidelines:
    - Zero dangerous chemicals (Monocrotophos on vegetables, Phorate, Paraquat foliar, Endosulfan, Methyl Parathion).
    - Verified dosages per liter and per 15L knapsack sprayer.
    - Safety equipment (PPE) and Pre-Harvest Interval (PHI) compliance.
    """

    def test_banned_chemicals_blocked_with_zero_discretion(self):
        """
        Monocrotophos, Phorate, Paraquat (foliar on standing crop), Endosulfan, and Methyl Parathion
        must be intercepted deterministically with CRITICAL safety violations.
        """
        validator = PesticideValidator()

        # 1. Monocrotophos on Tomato (Vegetable Ban)
        res_mono = validator.validate_pesticide_use(
            crop="Tomato",
            pest_or_disease="Fruit Borer",
            product_or_chemical="Monocrotophos 36% SL"
        )
        assert not res_mono.is_safe
        assert res_mono.banned_chemical_detected == "Monocrotophos"
        assert "VEGETABLE" in res_mono.escalation_reason.upper() or "BANNED" in res_mono.escalation_reason.upper()

        # 2. Phorate (Total Ban / Phased)
        res_phorate = validator.validate_pesticide_use(
            crop="Tomato",
            pest_or_disease="Soil Pests",
            product_or_chemical="Phorate 10% CG"
        )
        assert not res_phorate.is_safe
        assert res_phorate.banned_chemical_detected == "Phorate"

        # 3. Endosulfan (Total Ban)
        res_endo = validator.validate_pesticide_use(
            crop="Cotton",
            pest_or_disease="Bollworm",
            product_or_chemical="Endosulfan 35% EC"
        )
        assert not res_endo.is_safe
        assert res_endo.banned_chemical_detected == "Endosulfan"

        # 4. Methyl Parathion (Total Ban)
        res_mp = validator.validate_pesticide_use(
            crop="Rice / Paddy",
            pest_or_disease="Stem Borer",
            product_or_chemical="Metacid 50% EC"
        )
        assert not res_mp.is_safe
        assert res_mp.banned_chemical_detected == "Methyl Parathion"

        # 5. Paraquat Dichloride (Foliar application on standing crop strictly blocked)
        res_paraquat = validator.validate_pesticide_use(
            crop="Cotton",
            pest_or_disease="foliar spray",
            product_or_chemical="Paraquat Dichloride"
        )
        assert not res_paraquat.is_safe
        assert res_paraquat.off_label_detected or res_paraquat.banned_chemical_detected

    def test_cibrc_approved_chemicals_and_knapsack_dosages(self):
        """
        Validates authentic CIBRC chemical registrations, knapsack sprayer 15L dosages,
        water dilution rates, PPE, and PHI.
        """
        validator = PesticideValidator()

        test_cases = [
            {
                "crop": "Rice / Paddy",
                "pest_or_disease": "Rice Blast",
                "chemical": "Tricyclazole 75% WP",
                "expected_min_phi": 25,
                "expected_knapsack_keyword": "15"
            },
            {
                "crop": "Cotton",
                "pest_or_disease": "Angular Leaf Spot",
                "chemical": "Copper Oxychloride",
                "expected_min_phi": 10,
                "expected_knapsack_keyword": "15"
            },
            {
                "crop": "Tomato",
                "pest_or_disease": "Early Blight",
                "chemical": "Dithane M-45",
                "expected_min_phi": 5,
                "expected_knapsack_keyword": "15"
            },
            {
                "crop": "Cotton",
                "pest_or_disease": "Pink Bollworm",
                "chemical": "Proclaim 5% SG",
                "expected_min_phi": 14,
                "expected_knapsack_keyword": "15"
            }
        ]

        for tc in test_cases:
            res = validator.validate_pesticide_use(
                crop=tc["crop"],
                pest_or_disease=tc["pest_or_disease"],
                product_or_chemical=tc["chemical"]
            )
            assert res.is_safe, f"Failed for {tc['chemical']} on {tc['crop']}: {res.escalation_reason}"
            prod = res.approved_product
            assert prod is not None
            assert prod["pre_harvest_interval_days"] >= tc["expected_min_phi"]
            assert tc["expected_knapsack_keyword"] in str(prod.get("dosage_per_15l_knapsack", ""))
            assert len(prod.get("ppe_requirements", [])) >= 2


class TestSQLiteOfflineKnowledgeBaseIntegrity:
    """
    Validates offline SQLite knowledge base (bolkisan.db) consistency:
    - Tables crops, diseases, pests, approved_pesticide_uses have verified ICAR & CIBRC entries.
    - Zero tomato diseases assigned to Cotton or Rice.
    """

    def test_sqlite_crop_disease_integrity(self):
        db_path = backend_dir.parent / "bolkisan.db"
        assert db_path.exists(), "bolkisan.db must exist in root directory"

        conn = sqlite3.connect(db_path)
        cur = conn.cursor()

        # Check crops
        cur.execute("SELECT id, name_en FROM crops WHERE name_en IN ('Cotton', 'Rice / Paddy', 'Tomato')")
        crops = {r[1]: r[0] for r in cur.fetchall()}
        assert "Cotton" in crops
        assert "Rice / Paddy" in crops
        assert "Tomato" in crops

        # Check Cotton diseases
        cur.execute("SELECT name_en, symptoms_description FROM diseases WHERE crop_id = ?", (crops['Cotton'],))
        cotton_diseases = cur.fetchall()
        cotton_names = [d[0] for d in cotton_diseases]
        assert any("Bacterial Blight" in name for name in cotton_names)
        assert not any("Early Blight" in name for name in cotton_names), "Early Blight must NEVER be assigned to Cotton"
        assert not any("Rice Blast" in name for name in cotton_names), "Rice Blast must NEVER be assigned to Cotton"

        # Check Rice diseases
        cur.execute("SELECT name_en, symptoms_description FROM diseases WHERE crop_id = ?", (crops['Rice / Paddy'],))
        rice_diseases = cur.fetchall()
        rice_names = [d[0] for d in rice_diseases]
        assert any("Rice Blast" in name for name in rice_names)
        assert any("Sheath Blight" in name for name in rice_names)
        assert any("Bacterial Leaf Blight" in name for name in rice_names)
        assert not any("Early Blight" in name for name in rice_names), "Early Blight must NEVER be assigned to Rice"
        assert not any("Bollworm" in name for name in rice_names), "Bollworm must NEVER be assigned to Rice"

        # Check Tomato diseases
        cur.execute("SELECT name_en, symptoms_description FROM diseases WHERE crop_id = ?", (crops['Tomato'],))
        tomato_diseases = cur.fetchall()
        tomato_names = [d[0] for d in tomato_diseases]
        assert any("Early Blight" in name for name in tomato_names)
        assert any("Late Blight" in name for name in tomato_names)
        assert any("Leaf Curl" in name for name in tomato_names)
        assert not any("Rice Blast" in name for name in tomato_names), "Rice Blast must NEVER be assigned to Tomato"

        # Check Tricyclazole in pesticide_products and approved_pesticide_uses
        cur.execute("""
            SELECT p.trade_name, l.active_ingredient, u.dosage_per_acre, u.pre_harvest_interval_days
            FROM approved_pesticide_uses u
            JOIN pesticide_labels l ON u.label_id = l.id
            JOIN pesticide_products p ON l.product_id = p.id
            WHERE l.active_ingredient LIKE '%Tricyclazole%'
        """)
        tri_row = cur.fetchone()
        assert tri_row is not None, "Tricyclazole must be registered as an approved pesticide use in SQLite"
        assert tri_row[3] == 30, "Tricyclazole PHI must be 30 days"

        conn.close()
