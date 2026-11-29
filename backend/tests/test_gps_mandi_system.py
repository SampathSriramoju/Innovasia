"""
Comprehensive Test Suite for GPS-Based Farmer Location & Nearby Agricultural Market Intelligence.
Tests:
- A. Live farmer location payload acceptance (Section B)
- B. Escalation tickets with verified consented location & Google Maps directions URL
- C. Verified Mandi Database directory & exact market yard coordinates (Section C)
- D. 100 km proximity search & Haversine calculation (Section D)
- E. 3-tier smart recommendations (Nearest, Highest Price, Best Net Returns) (Section F)
- F. Transparent cost deduction & net realization (Section 5)
"""

import sys
import os
import unittest
from datetime import datetime, timezone

# Add backend to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.mandi_location_service import (
    mandi_location_service,
    haversine_distance_km,
    resolve_mandi_coordinates,
    get_verified_mandi_entry,
    VERIFIED_MANDI_DIRECTORY,
    VERIFIED_MANDI_COORDINATES
)
from app.api.v1.endpoints.farmers import FarmerLocationUpdate
from app.database.session import SessionLocal
from app.database.models import User, FarmerProfile, AgriculturalTicket, ExtensionOfficer


class TestGpsMandiSystem(unittest.TestCase):

    def test_section_b_farmer_location_payload(self):
        """Validates that Section B's exact payload schema is supported."""
        payload_data = {
            "latitude": 17.9944,
            "longitude": 79.6206,
            "accuracy_meters": 12.5,
            "location_timestamp": "2026-11-21T10:30:00Z",
            "village": "Dharmaram",
            "mandal": "Geesugonda",
            "district": "Warangal",
            "state": "Telangana"
        }
        loc_update = FarmerLocationUpdate(**payload_data)
        self.assertEqual(loc_update.latitude, 17.9944)
        self.assertEqual(loc_update.longitude, 79.6206)
        self.assertEqual(loc_update.accuracy_meters, 12.5)
        self.assertEqual(loc_update.mandal, "Geesugonda")
        self.assertEqual(loc_update.village, "Dharmaram")

    def test_section_c_verified_mandi_directory(self):
        """Verifies market directory contains unique IDs, verified yard coordinates, addresses, and sources."""
        directory = mandi_location_service.get_verified_directory()
        self.assertGreater(len(directory), 10, "Verified directory must contain key APMC market yards")

        # Check Enumamula APMC (Warangal)
        enumamula = next((m for m in directory if m["market_id"] == "TS_APMC_ENUM_001"), None)
        self.assertIsNotNone(enumamula, "Enumamula APMC must be present in directory")
        self.assertEqual(enumamula["state"], "Telangana")
        self.assertEqual(enumamula["district"], "Warangal")
        self.assertAlmostEqual(enumamula["latitude"], 17.9944, places=3)
        self.assertAlmostEqual(enumamula["longitude"], 79.6206, places=3)
        self.assertIn("Enumamula Market Yard", enumamula["official_address"])
        self.assertIn("google.com/maps/dir", enumamula["google_maps_directions_url"])

        # Check Guntur Chilli Yard
        guntur = next((m for m in directory if m["market_id"] == "AP_APMC_GUNT_001"), None)
        self.assertIsNotNone(guntur, "Guntur Chilli Yard must be present in directory")
        self.assertAlmostEqual(guntur["latitude"], 16.2975, places=3)
        self.assertAlmostEqual(guntur["longitude"], 80.4412, places=3)

        # Check Byadagi Chilli Yard (Karnataka)
        byadagi = next((m for m in directory if m["market_id"] == "KA_APMC_BYAD_001"), None)
        self.assertIsNotNone(byadagi, "Byadagi Chilli Yard must be present in directory")
        self.assertAlmostEqual(byadagi["latitude"], 14.6782, places=3)

    def test_section_d_nearby_market_discovery_100km(self):
        """Tests 100 km radius filtering and Haversine calculation from farmer GPS fix."""
        # Farmer GPS in Dharmaram, Warangal (17.9944, 79.6206)
        res = mandi_location_service.get_nearby_mandis(
            latitude=17.9944,
            longitude=79.6206,
            radius_km=100.0,
            commodity="Paddy",
            sort_by="distance"
        )
        self.assertTrue(res["total"] > 0, "Should find registered APMC mandis within 100 km")
        self.assertLessEqual(res["radius_km"], 100.0)

        records = res["records"]
        # Distance must be non-decreasing when sorted by distance
        for i in range(len(records) - 1):
            self.assertLessEqual(records[i]["distance_km"], records[i + 1]["distance_km"])

        # All records within 100km
        for rec in records:
            self.assertLessEqual(rec["distance_km"], 100.0)
            self.assertGreater(rec["modal_price"], 0, "No zero prices allowed")
            self.assertIsNotNone(rec.get("google_maps_directions_url"))

    def test_section_f_three_tier_recommendations(self):
        """Tests generation of the 3 distinct recommendations (Nearest, Highest, Best Net Return)."""
        recs = mandi_location_service.get_three_tier_recommendations(
            latitude=17.9944,
            longitude=79.6206,
            radius_km=100.0,
            commodity="Paddy"
        )
        self.assertIsNotNone(recs)
        self.assertIn("nearest_mandi", recs)
        self.assertIn("highest_price_mandi", recs)
        self.assertIn("best_net_returns_mandi", recs)

        nearest = recs["nearest_mandi"]
        highest = recs["highest_price_mandi"]
        best_net = recs["best_net_returns_mandi"]

        # Nearest must have smallest distance
        self.assertLessEqual(nearest["distance_km"], highest["distance_km"])

        # Highest price must have modal_price >= nearest
        self.assertGreaterEqual(highest["modal_price"], nearest["modal_price"])

        # Best net returns must deduct transport cost
        self.assertIn("estimated_net_realization_per_qtl", best_net)
        self.assertIn("estimated_transport_cost_per_qtl", best_net)
        self.assertTrue(best_net["is_transport_cost_estimated"])
        self.assertIn("google.com/maps/dir", nearest["google_maps_directions_url"])
        self.assertIn("google.com/maps/dir", best_net["google_maps_directions_url"])

    def test_ticket_exif_and_directions_url(self):
        """Tests that tickets produce valid GPS coordinates and directions URLs without placeholder defaults."""
        from app.api.v1.endpoints.tickets import build_exif_data

        ticket = AgriculturalTicket(
            ticket_number="BK-TEST-001",
            farmer_id="usr-test",
            farmer_latitude=17.9944,
            farmer_longitude=79.6206,
            farmer_location_accuracy=15.0,
            farmer_location_timestamp=datetime.now(timezone.utc),
            state="Telangana",
            district="Warangal",
            mandal="Geesugonda",
            village="Dharmaram",
            status="PENDING",
            priority="high",
            escalation_reason="Test pest escalation",
            original_question_transcript="Cotton pest problem"
        )

        exif = build_exif_data(ticket, "Dharmaram")
        self.assertEqual(exif["latitude"], 17.9944)
        self.assertEqual(exif["longitude"], 79.6206)
        self.assertTrue(exif["is_gps_verified"])
        self.assertTrue(exif["is_location_verified"])
        self.assertIn("https://www.google.com/maps/dir/?api=1&destination=17.9944,79.6206", exif["google_maps_directions_url"])


if __name__ == "__main__":
    unittest.main()
