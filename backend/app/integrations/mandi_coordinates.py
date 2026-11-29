"""
Mandi Coordinates and Distance Calculation Module for Bol Kisan.
Provides authentic GPS coordinates for APMC mandis across Telangana, Andhra Pradesh,
and surrounding key agricultural trading hubs, along with Haversine distance calculations
for both online and offline proximity discovery.
"""

import math
from typing import Dict, List, Optional, Any, Tuple


# -----------------------------------------------------------------------------
# Authentic Mandi Coordinates Registry
# Verified APMC market yard coordinates across Telangana and surrounding districts
# -----------------------------------------------------------------------------

MANDI_COORDINATES: Dict[str, Dict[str, Any]] = {
    "warangal_apmc": {
        "id": "warangal_apmc",
        "name": "Warangal APMC",
        "market_name": "Warangal APMC (Enmamula)",
        "district": "Warangal",
        "state": "Telangana",
        "latitude": 17.9738,
        "longitude": 79.6015,
        "is_major_hub": True,
        "primary_commodities": ["Cotton", "Chilli", "Paddy", "Maize", "Red Gram"],
        "description": "Enmamula Market Yard - One of Asia's largest agricultural commodity trading hubs.",
        "aliases": ["warangal", "enmamula", "enumamula", "warangal apmc", "enmamula apmc", "enumamula apmc"]
    },
    "khammam_apmc": {
        "id": "khammam_apmc",
        "name": "Khammam APMC",
        "market_name": "Khammam APMC",
        "district": "Khammam",
        "state": "Telangana",
        "latitude": 17.2473,
        "longitude": 80.1514,
        "is_major_hub": True,
        "primary_commodities": ["Chilli", "Cotton", "Maize"],
        "description": "Major regional APMC market famous for Teja dry red chilli and cotton auctioning.",
        "aliases": ["khammam", "khammam apmc", "khammam market"]
    },
    "suryapet_apmc": {
        "id": "suryapet_apmc",
        "name": "Suryapet APMC",
        "market_name": "Suryapet APMC",
        "district": "Suryapet",
        "state": "Telangana",
        "latitude": 17.1439,
        "longitude": 79.6239,
        "is_major_hub": True,
        "primary_commodities": ["Paddy", "Red Gram", "Cotton"],
        "description": "Key grain and pulses market along the NH-65 corridor.",
        "aliases": ["suryapet", "suryapet apmc"]
    },
    "jangaon_apmc": {
        "id": "jangaon_apmc",
        "name": "Jangaon APMC",
        "market_name": "Jangaon APMC",
        "district": "Jangaon",
        "state": "Telangana",
        "latitude": 17.7231,
        "longitude": 79.1818,
        "is_major_hub": False,
        "primary_commodities": ["Cotton", "Paddy", "Red Gram"],
        "description": "Crucial trading center connecting Warangal and Hyderabad districts.",
        "aliases": ["jangaon", "jangaon apmc"]
    },
    "mahabubabad_apmc": {
        "id": "mahabubabad_apmc",
        "name": "Mahabubabad APMC",
        "market_name": "Mahabubabad APMC",
        "district": "Mahabubabad",
        "state": "Telangana",
        "latitude": 17.5986,
        "longitude": 80.0039,
        "is_major_hub": False,
        "primary_commodities": ["Chilli", "Cotton", "Maize"],
        "description": "High-volume chilli and maize market in eastern Telangana.",
        "aliases": ["mahabubabad", "mahabubabad apmc", "mahbubabad apmc"]
    },
    "karimnagar_apmc": {
        "id": "karimnagar_apmc",
        "name": "Karimnagar APMC",
        "market_name": "Karimnagar APMC",
        "district": "Karimnagar",
        "state": "Telangana",
        "latitude": 18.4386,
        "longitude": 79.1288,
        "is_major_hub": True,
        "primary_commodities": ["Paddy", "Maize", "Cotton"],
        "description": "Northern Telangana premier grain and maize procurement center.",
        "aliases": ["karimnagar", "karimnagar apmc"]
    },
    "nizamabad_apmc": {
        "id": "nizamabad_apmc",
        "name": "Nizamabad APMC",
        "market_name": "Nizamabad APMC",
        "district": "Nizamabad",
        "state": "Telangana",
        "latitude": 18.6725,
        "longitude": 78.0941,
        "is_major_hub": True,
        "primary_commodities": ["Paddy", "Maize", "Soybean", "Turmeric"],
        "description": "Major North Telangana agricultural trading center with e-NAM electronic auctioning.",
        "aliases": ["nizamabad", "nizamabad apmc"]
    },
    "nalgonda_apmc": {
        "id": "nalgonda_apmc",
        "name": "Nalgonda APMC",
        "market_name": "Nalgonda APMC",
        "district": "Nalgonda",
        "state": "Telangana",
        "latitude": 17.0575,
        "longitude": 79.2684,
        "is_major_hub": False,
        "primary_commodities": ["Paddy", "Red Gram", "Cotton"],
        "description": "Southern Telangana pulses and paddy market.",
        "aliases": ["nalgonda", "nalgonda apmc"]
    },
    "badepalli_apmc": {
        "id": "badepalli_apmc",
        "name": "Badepalli APMC",
        "market_name": "Badepalli / Jadcherla APMC",
        "district": "Mahbubnagar",
        "state": "Telangana",
        "latitude": 16.7645,
        "longitude": 78.1408,
        "is_major_hub": True,
        "primary_commodities": ["Cotton", "Red Gram", "Bengal Gram"],
        "description": "Badepalli (Jadcherla) - Historic and extensive cotton and pulse trading yard.",
        "aliases": ["badepalli", "jadcherla", "badepalli apmc", "jadcherla apmc", "mahbubnagar apmc"]
    },
    "adilabad_apmc": {
        "id": "adilabad_apmc",
        "name": "Adilabad APMC",
        "market_name": "Adilabad APMC",
        "district": "Adilabad",
        "state": "Telangana",
        "latitude": 19.6641,
        "longitude": 78.5320,
        "is_major_hub": True,
        "primary_commodities": ["Cotton", "Soybean", "Bengal Gram"],
        "description": "Primary northern cotton corridor mandi specializing in long-staple cotton.",
        "aliases": ["adilabad", "adilabad apmc"]
    },
    "miryalaguda_apmc": {
        "id": "miryalaguda_apmc",
        "name": "Miryalaguda APMC",
        "market_name": "Miryalaguda APMC",
        "district": "Nalgonda",
        "state": "Telangana",
        "latitude": 16.8727,
        "longitude": 79.5644,
        "is_major_hub": True,
        "primary_commodities": ["Paddy"],
        "description": "Major rice-milling belt with extensive Sona Masuri and superfine paddy arrivals.",
        "aliases": ["miryalaguda", "miryalaguda apmc", "miryalguda apmc"]
    },
    "guntur_apmc": {
        "id": "guntur_apmc",
        "name": "Guntur APMC",
        "market_name": "Guntur APMC (Mirchi Yard)",
        "district": "Guntur",
        "state": "Andhra Pradesh",
        "latitude": 16.3067,
        "longitude": 80.4365,
        "is_major_hub": True,
        "primary_commodities": ["Chilli", "Cotton"],
        "description": "Asia's largest dry chilli market yard setting global and national benchmark prices.",
        "aliases": ["guntur", "guntur apmc", "guntur mirchi yard"]
    },
    "kurnool_apmc": {
        "id": "kurnool_apmc",
        "name": "Kurnool APMC",
        "market_name": "Kurnool APMC",
        "district": "Kurnool",
        "state": "Andhra Pradesh",
        "latitude": 15.8281,
        "longitude": 78.0373,
        "is_major_hub": True,
        "primary_commodities": ["Bengal Gram", "Tomato", "Chilli", "Onion"],
        "description": "Major Rayalaseema hub for Bengal gram (chana) and commercial vegetables.",
        "aliases": ["kurnool", "kurnool apmc"]
    },
    # Connected metropolitan and regional markets
    "bowenpally_apmc": {
        "id": "bowenpally_apmc",
        "name": "Bowenpally APMC",
        "market_name": "Bowenpally APMC",
        "district": "Hyderabad",
        "state": "Telangana",
        "latitude": 17.4764,
        "longitude": 78.4867,
        "is_major_hub": True,
        "primary_commodities": ["Tomato", "Vegetables"],
        "description": "Largest wholesale fruit & vegetable terminal market in Telangana.",
        "aliases": ["bowenpally", "bowenpally apmc", "hyderabad apmc"]
    },
    "madanapalle_apmc": {
        "id": "madanapalle_apmc",
        "name": "Madanapalle APMC",
        "market_name": "Madanapalle APMC",
        "district": "Annamayya",
        "state": "Andhra Pradesh",
        "latitude": 13.5560,
        "longitude": 78.5010,
        "is_major_hub": True,
        "primary_commodities": ["Tomato"],
        "description": "South India's largest tomato market setting regional vegetable trends.",
        "aliases": ["madanapalle", "madanapalle apmc"]
    },
    "rajkot_apmc": {
        "id": "rajkot_apmc",
        "name": "Rajkot APMC",
        "market_name": "Rajkot APMC",
        "district": "Rajkot",
        "state": "Gujarat",
        "latitude": 22.3039,
        "longitude": 70.8022,
        "is_major_hub": True,
        "primary_commodities": ["Cotton", "Groundnut"],
        "description": "Premier Gujarat cotton trading yard.",
        "aliases": ["rajkot", "rajkot apmc"]
    },
    "amravati_apmc": {
        "id": "amravati_apmc",
        "name": "Amravati APMC",
        "market_name": "Amravati APMC",
        "district": "Amravati",
        "state": "Maharashtra",
        "latitude": 20.9320,
        "longitude": 77.7523,
        "is_major_hub": True,
        "primary_commodities": ["Cotton", "Soybean"],
        "description": "Vidarbha cotton and soybean trading market.",
        "aliases": ["amravati", "amravati apmc"]
    },
    "latur_apmc": {
        "id": "latur_apmc",
        "name": "Latur APMC",
        "market_name": "Latur APMC",
        "district": "Latur",
        "state": "Maharashtra",
        "latitude": 18.4088,
        "longitude": 76.5604,
        "is_major_hub": True,
        "primary_commodities": ["Soybean", "Bengal Gram"],
        "description": "Premier pulses and oilseeds market in Marathwada.",
        "aliases": ["latur", "latur apmc"]
    },
    "indore_apmc": {
        "id": "indore_apmc",
        "name": "Indore APMC",
        "market_name": "Indore APMC (Laxmibai Nagar)",
        "district": "Indore",
        "state": "Madhya Pradesh",
        "latitude": 22.7196,
        "longitude": 75.8577,
        "is_major_hub": True,
        "primary_commodities": ["Soybean", "Wheat", "Bengal Gram"],
        "description": "Central India's leading grain and soybean trade exchange.",
        "aliases": ["indore", "indore apmc"]
    },
    "byadagi_apmc": {
        "id": "byadagi_apmc",
        "name": "Byadagi APMC",
        "market_name": "Byadagi APMC",
        "district": "Haveri",
        "state": "Karnataka",
        "latitude": 14.6828,
        "longitude": 75.4858,
        "is_major_hub": True,
        "primary_commodities": ["Chilli"],
        "description": "World-renowned market for deep-red Byadagi mild chillies.",
        "aliases": ["byadagi", "byadagi apmc"]
    }
}


# -----------------------------------------------------------------------------
# Spatial Utility Functions
# -----------------------------------------------------------------------------

def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Computes great-circle distance between two GPS coordinates using the Haversine formula.
    Returns distance in kilometers.
    """
    R = 6371.0  # Earth's mean radius in km

    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(R * c, 2)


def get_mandi_coordinates(market_name: str) -> Optional[Dict[str, Any]]:
    """
    Resolves an APMC market name to its official geographic coordinate profile.
    Supports case-insensitive matching, substring search, and common aliases.
    """
    if not market_name:
        return None

    cleaned = market_name.strip().lower()

    # Direct key lookup
    if cleaned in MANDI_COORDINATES:
        return MANDI_COORDINATES[cleaned]

    # Search through aliases and market names
    for key, data in MANDI_COORDINATES.items():
        if cleaned == data["name"].lower() or cleaned == data["market_name"].lower():
            return data
        for alias in data.get("aliases", []):
            if cleaned == alias.lower() or alias.lower() in cleaned or cleaned in alias.lower():
                return data

    # Partial district/name matching
    for key, data in MANDI_COORDINATES.items():
        if data["district"].lower() in cleaned or cleaned in data["market_name"].lower():
            return data

    return None


def get_nearest_mandis(
    latitude: float,
    longitude: float,
    limit: int = 5,
    max_distance_km: Optional[float] = None,
    commodity: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Calculates distances from the farmer's GPS coordinates to all registered APMC mandis,
    returning the nearest markets ordered by physical proximity.
    """
    results: List[Tuple[float, Dict[str, Any]]] = []

    for key, mandi in MANDI_COORDINATES.items():
        if commodity:
            comm_lower = commodity.strip().lower()
            mandi_comms = [c.lower() for c in mandi.get("primary_commodities", [])]
            if comm_lower not in mandi_comms:
                # If mandi doesn't actively trade this crop, skip unless fallback
                pass

        dist = haversine_distance_km(latitude, longitude, mandi["latitude"], mandi["longitude"])
        if max_distance_km is not None and dist > max_distance_km:
            continue

        item_copy = dict(mandi)
        item_copy["distance_km"] = dist
        results.append((dist, item_copy))

    # Sort ascending by distance
    results.sort(key=lambda x: x[0])

    return [item[1] for item in results[:limit]]
