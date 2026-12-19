from __future__ import annotations

import re
import unicodedata
from pathlib import PurePosixPath
from typing import Any


INFANTRY_WEAPON_CATEGORIES = (
    "Pistol",
    "Revolver",
    "SMG",
    "Rifle",
    "Semi-automatic rifle",
    "Assault rifle",
    "Sniper/Marksman rifle",
    "Shotgun",
    "LMG",
    "MMG/HMG transportable",
    "AT rifle",
    "AT launcher",
    "Rocket launcher",
    "Grenade launcher",
    "Flamethrower",
    "Other infantry weapon",
    "Unknown/Unclassified",
)

VEHICLE_WEAPON_CATEGORIES = (
    "Tank gun",
    "Autocannon",
    "Vehicle machine gun",
    "Artillery gun",
    "Howitzer",
    "Mortar",
    "Rocket weapon",
    "Coaxial weapon",
    "Hull weapon",
    "AA weapon",
    "Unknown/Unclassified",
)

EQUIPMENT_CATEGORIES = (
    "Helmet/headgear",
    "Uniform",
    "Body protection",
    "Grenade",
    "Mine",
    "Explosive",
    "Binoculars",
    "Medical kit",
    "Tool",
    "Inventory item",
    "Ammo/clip",
    "Unknown/Unclassified",
)

KNOWN_PERIODS = ("early", "mid", "late")


def normalize_search_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return without_accents.casefold()


def resource_override_key(resource_type: str, resource_id: str) -> str:
    return f"{resource_type}/{resource_id}"


def classify_weapon(resource_id: str, path: str, raw: str) -> dict[str, Any]:
    haystack = _haystack(resource_id, path, raw)
    path_l = path.lower()
    scope = "infantry"
    category = "Other infantry weapon"
    confidence = "rules"

    if _looks_vehicle_weapon(path_l, haystack):
        scope = "vehicle"
        category = _vehicle_weapon_category(path_l, haystack)
    else:
        category = _infantry_weapon_category(path_l, haystack)
        if category == "Unknown/Unclassified":
            scope = "unknown"
            confidence = "low"

    return {
        "resource_category": category,
        "weapon_scope": scope,
        "classification_confidence": confidence,
    }


def classify_equipment(resource_id: str, path: str, raw: str) -> dict[str, Any]:
    haystack = _haystack(resource_id, path, raw)
    category = _path_segment(path, 2).lower()
    if category == "head":
        resource_category = "Helmet/headgear"
    elif category == "body":
        resource_category = "Body protection" if any(token in haystack for token in ("armor", "armour", "vest", "protection")) else "Uniform"
    elif category in {"grenade", "grenades"} or "grenade" in haystack:
        resource_category = "Grenade"
    elif "mine" in haystack:
        resource_category = "Mine"
    elif category in {"explosive", "explosives"} or any(token in haystack for token in ("dynamite", "satchel", "tnt", "charge")):
        resource_category = "Explosive"
    elif any(token in haystack for token in ("binocular", "binocle")):
        resource_category = "Binoculars"
    elif category in {"med", "medical"} or any(token in haystack for token in ("bandage", "medkit", "first_aid")):
        resource_category = "Medical kit"
    elif category in {"tool", "tools", "special"} or any(token in haystack for token in ("repair_kit", "mine_detector", "shovel", "wirecutter", "tool")):
        resource_category = "Tool"
    elif category in {"ammo", "clip"}:
        resource_category = "Ammo/clip"
    else:
        resource_category = "Inventory item" if resource_id else "Unknown/Unclassified"
    return {"resource_category": resource_category}


def classify_ammo(resource_id: str, path: str, raw: str) -> dict[str, Any]:
    haystack = _haystack(resource_id, path, raw)
    if "flame" in haystack:
        category = "Flamethrower ammo"
    elif any(token in haystack for token in ("rocket", "bazooka", "panzerfaust", "panzerschreck")):
        category = "Rocket ammo"
    elif any(token in haystack for token in ("grenade", "he")):
        category = "Explosive ammo"
    elif any(token in haystack for token in ("mgun", "belt", "drum")):
        category = "MG ammo"
    elif any(token in haystack for token in ("rifle", "clip", "pistol")):
        category = "Small arms ammo"
    else:
        category = "Unknown/Unclassified"
    return {"resource_category": category}


def vehicle_metadata_from_raw(path: str, raw: str) -> dict[str, Any]:
    haystack = _haystack(PurePosixPath(path).stem, path, raw)
    crew_count = _first_int(
        raw,
        (
            r"\{crew\s+(\d+)",
            r"\{crew_count\s+(\d+)",
            r"\{personnel\s+(\d+)",
            r"crew\((\d+)\)",
        ),
    )
    passenger_count = _first_int(raw, (r"\{passengers?\s+(\d+)", r"passengers?\((\d+)\)"))
    destroyed_variant = looks_destroyed_vehicle_variant(PurePosixPath(path).stem, path, raw)
    return {
        "crew_count": crew_count,
        "passenger_count": passenger_count,
        "playable": not destroyed_variant,
        "destroyed_variant": destroyed_variant,
    }


def detect_period_from_path(path: str) -> str:
    parts = [part.lower() for part in PurePosixPath(path).parts]
    for period in KNOWN_PERIODS:
        if period in parts:
            return period
    return ""


def detect_faction_from_path(path: str) -> str:
    parts = PurePosixPath(path).parts
    lowered = [part.lower() for part in parts]
    if "mp" in lowered:
        index = lowered.index("mp")
        if len(parts) > index + 1:
            return parts[index + 1]
    if len(parts) > 2 and lowered[0] in {"set", "breed"}:
        return parts[2]
    if len(parts) > 1 and lowered[0] in {"-vehicle", "entity"}:
        return parts[2] if lowered[0] == "entity" and len(parts) > 2 else parts[1]
    return ""


def is_infantry_weapon(item: Any) -> bool:
    return (
        getattr(item, "resource_type", "") == "weapon"
        and item.metadata.get("weapon_scope") == "infantry"
        and item.metadata.get("resource_category") in INFANTRY_WEAPON_CATEGORIES
        and item.metadata.get("resource_category") != "Unknown/Unclassified"
    )


def is_vehicle_weapon(item: Any) -> bool:
    return getattr(item, "resource_type", "") == "weapon" and item.metadata.get("weapon_scope") == "vehicle"


def is_headgear(item: Any) -> bool:
    return (
        getattr(item, "resource_type", "") == "equipment"
        and (
            item.metadata.get("category") == "head"
            or item.metadata.get("resource_category") == "Helmet/headgear"
        )
    )


def is_playable_vehicle(item: Any) -> bool:
    if getattr(item, "resource_type", "") != "vehicle":
        return False
    return item.metadata.get("playable", True) is not False and not looks_destroyed_vehicle_variant(
        getattr(item, "resource_id", ""),
        getattr(item, "path", ""),
        getattr(item, "raw", ""),
    )


def looks_destroyed_vehicle_variant(resource_id: str, path: str = "", raw: str = "") -> bool:
    """Return true for non-buyable wreck/destroyed vehicle variants.

    GoH vehicle wreck variants commonly end in a standalone ``x`` or ``xx``
    path/id segment. A middle letter x, like in ``m3_halftrack``, is not enough.
    """
    text = normalize_search_text(f"{resource_id} {path} {raw}")
    parts = [part for part in re.split(r"[/\\_\s.-]+", text) if part]
    if any(part in {"wreck", "wrecked", "destroyed", "dead", "broken", "damaged"} for part in parts):
        return True
    for value in (resource_id, PurePosixPath(path).stem, PurePosixPath(path).parent.name):
        lowered = normalize_search_text(value)
        if re.search(r"(^|[_\s.-])(x|xx)$", lowered):
            return True
    return False


def _infantry_weapon_category(path_l: str, haystack: str) -> str:
    if "flame" in haystack:
        return "Flamethrower"
    if "grenade_launcher" in haystack or ("grenade" in haystack and "launcher" in haystack):
        return "Grenade launcher"
    if any(token in haystack for token in ("panzerfaust", "panzerschreck", "bazooka", "piat", "at4", "rpg")):
        return "AT launcher"
    if "launcher" in haystack:
        return "Rocket launcher"
    if any(token in haystack for token in ("ptrd", "ptrs", "lahti_l39", "anti_tank_rifle")):
        return "AT rifle"
    if "shotgun" in haystack or "/shotgun/" in path_l:
        return "Shotgun"
    if any(token in haystack for token in ("scope", "sniper", "marksman")):
        return "Sniper/Marksman rifle"
    if any(token in haystack for token in ("stg", "fg42", "assault_rifle")):
        return "Assault rifle"
    if any(token in haystack for token in ("svt", "g43", "garand")):
        return "Semi-automatic rifle"
    if any(token in haystack for token in ("mgun", "/mgun/", "mg34", "mg42", "bren", "bar", "dp_", "maxim", "vickers")):
        if any(token in haystack for token in ("tripod", "stand", "maxim", "vickers")):
            return "MMG/HMG transportable"
        return "LMG"
    if any(token in haystack for token in ("smg", "/smg/", "mp40", "ppsh", "pps", "sten", "thompson", "suomi", "greasegun")):
        return "SMG"
    if any(token in haystack for token in ("revolver", "webley", "nagant")):
        return "Revolver"
    if any(token in haystack for token in ("pistol", "/pistol/", "luger", "m1911", "tt33", "p38")):
        return "Pistol"
    if any(token in haystack for token in ("rifle", "/rifle/", "k98", "mosin", "enfield", "carbine")):
        return "Rifle"
    return "Unknown/Unclassified"


def _vehicle_weapon_category(path_l: str, haystack: str) -> str:
    if any(token in haystack for token in ("coax", "coaxial")):
        return "Coaxial weapon"
    if "hull" in haystack:
        return "Hull weapon"
    if any(token in haystack for token in ("aa", "flak", "antiair")):
        return "AA weapon"
    if "mortar" in haystack:
        return "Mortar"
    if "howitzer" in haystack:
        return "Howitzer"
    if any(token in haystack for token in ("rocket", "werfer")):
        return "Rocket weapon"
    if any(token in haystack for token in ("autocannon", "kwk38", "20mm", "37mm")):
        return "Autocannon"
    if "/mgun/" in path_l or "machine_gun" in haystack:
        return "Vehicle machine gun"
    if any(token in haystack for token in ("artillery", "field_gun")):
        return "Artillery gun"
    if "/cannon/" in path_l or "cannon" in haystack or "gun" in haystack:
        return "Tank gun"
    return "Unknown/Unclassified"


def _looks_vehicle_weapon(path_l: str, haystack: str) -> bool:
    if any(token in path_l for token in ("/cannon/", "/artillery/", "/howitzer/", "/mortar/")):
        return True
    return any(
        token in haystack
        for token in (
            "tank_gun",
            "vehicle_weapon",
            "coaxial",
            "hull_mg",
            "autocannon",
            "howitzer",
            "field_gun",
        )
    )


def _first_int(raw: str, patterns: tuple[str, ...]) -> int:
    for pattern in patterns:
        match = re.search(pattern, raw, re.IGNORECASE)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                return 0
    return 0


def _haystack(resource_id: str, path: str, raw: str) -> str:
    return normalize_search_text(f"{resource_id} {path} {raw}")


def _path_segment(path: str, index: int) -> str:
    parts = PurePosixPath(path).parts
    return parts[index] if len(parts) > index else ""
