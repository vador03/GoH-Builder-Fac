from __future__ import annotations

import re
from collections import defaultdict
from pathlib import PurePosixPath

from .models import Catalog, CatalogConflict, FactionProject, ResourceItem
from .source_reader import ASSET_SUFFIXES
from .source_reader import SourceFile, SourceResolver
from .classification import (
    classify_ammo,
    classify_equipment,
    classify_weapon,
    detect_faction_from_path,
    detect_period_from_path,
    resource_override_key,
    vehicle_metadata_from_raw,
)


FILLING_RE = re.compile(r"\{filling\s+(?:\"([^\"]+)\"|([^\s{}]+))(?:\s+([-+]?\d+(?:\.\d+)?))?", re.IGNORECASE)
TUPLE_FILLING_RE = re.compile(
    r'\(\s*"filling"\s+(?:"([^"]+)"|([^\s(){}]+))(?:\(([-+]?\d+(?:\.\d+)?)\)|\s+([-+]?\d+(?:\.\d+)?))?',
    re.IGNORECASE,
)
ENTITY_ITEM_RE = re.compile(r"\{item\s+\"([^\"]+)\"", re.IGNORECASE)
UNIT_NAME_RE = re.compile(r"name\(([^)]+)\)")
OUTER_ID_RE = re.compile(r"^\s*\{\s*\"([^\"]+)\"", re.MULTILINE)
SQUAD_PRESET_RE = re.compile(r'\(\s*"([^"]+)"')
ARMY_ID_RE = re.compile(r"\{id\s+(-?\d+)\}", re.IGNORECASE)
DEPENDENCY_REF_SUFFIXES = (
    "def",
    "inc",
    "mdl",
    "ply",
    "mtl",
    "dds",
    "tga",
    "png",
    "wav",
    "ogg",
    "set",
    "txt",
)
DEPENDENCY_REF_RE = re.compile(r'"([^"]+\.(?:' + "|".join(DEPENDENCY_REF_SUFFIXES) + r'))"', re.IGNORECASE)
COPYABLE_PREFIXES = (
    "inventory/",
    "-vehicle/",
    "entity/inventory/",
    "entity/-vehicle/",
    "texture/",
    "sound/",
    "interface/",
    "properties/",
)
TEXT_DEPENDENCY_SUFFIXES = (".set", ".def", ".inc", ".mdl", ".mtl", ".txt", ".pot", ".po")
REFERENCE_RESOURCE_TYPES = {"skin", "portrait", "icon"}
FILLING_AMMO_ALIASES = {
    "fuel": ("flame_thrower ammo",),
}
NON_AMMO_FILLING_REFS = {"light"}


def build_catalog(
    resolver: SourceResolver,
    project: FactionProject | None = None,
    include_raw: bool = True,
) -> Catalog:
    catalog = Catalog(source_count=len(resolver.files))
    seen: dict[tuple[str, str], list[ResourceItem]] = defaultdict(list)

    for file in resolver.iter_files():
        for item in _items_from_file(resolver, file, include_raw):
            seen[(item.resource_type, item.resource_id)].append(item)

    for key, items in seen.items():
        items.sort(key=lambda i: i.priority, reverse=True)
        catalog.add(items[0])
        origins = {(item.origin_kind, item.origin_name, item.priority) for item in items}
        if key[0] not in REFERENCE_RESOURCE_TYPES and len(items) > 1 and len(origins) > 1:
            catalog.conflicts.append(
                CatalogConflict(key[0], key[1], items, items[0])
            )

    if project:
        _apply_project_category_overrides(catalog, project)
    catalog.weapon_ammo_index, catalog.unresolved_weapon_refs = build_weapon_ammo_index(catalog, project)
    _fill_used_by(catalog)
    return catalog


def _items_from_file(resolver: SourceResolver, file: SourceFile, include_raw: bool) -> list[ResourceItem]:
    path = file.virtual_path
    lower = path.lower()
    if lower.endswith(".mdl"):
        raw = _read_if_needed(resolver, file, include_raw)
        return [
            ResourceItem(
                resource_id=PurePosixPath(path).stem,
                resource_type="model",
                origin_kind=file.origin_kind,
                origin_name=file.origin_name,
                path=path,
                priority=file.priority,
                source_path=file.display_source(),
                dependencies=_safe_dependencies(raw),
                raw=raw if include_raw else "",
                metadata={"category": "mdl"},
            )
        ]
    raw = _read_if_needed(resolver, file, include_raw)
    dependencies = _safe_dependencies(raw)
    stored_raw = raw if include_raw or lower.startswith("set/stuff/") else ""
    item = ResourceItem(
        resource_id="",
        resource_type="file",
        origin_kind=file.origin_kind,
        origin_name=file.origin_name,
        path=path,
        priority=file.priority,
        source_path=file.display_source(),
        dependencies=dependencies,
        raw=stored_raw,
    )

    if lower.startswith("set/breed/") and lower.endswith(".set"):
        item.resource_type = "breed"
        item.resource_id = _without_suffix(path[len("set/breed/") :], ".set")
        item.metadata = _breed_metadata(raw)
        return [item, *_breed_reference_items(item)]

    if lower.startswith("set/ability/") and lower.endswith(".set"):
        item.resource_type = "perk"
        item.resource_id = PurePosixPath(path).stem
        item.metadata = {"category": "ability"}
        return [item]

    if lower.startswith("set/stuff/"):
        item.resource_type = _stuff_type(path, raw)
        item.resource_id = stuff_item_id(path, raw)
        item.metadata = {
            "category": _path_segment(path, 2),
            "filling": filling_refs(raw),
            "period": detect_period_from_path(path),
            "faction": detect_faction_from_path(path),
        }
        if item.resource_type == "weapon":
            item.metadata.update(classify_weapon(item.resource_id, path, raw))
        elif item.resource_type == "ammo":
            item.metadata.update(classify_ammo(item.resource_id, path, raw))
        elif item.resource_type == "equipment":
            item.metadata.update(classify_equipment(item.resource_id, path, raw))
        return [item] if item.resource_id else []

    if _is_inventory_path(lower):
        item.resource_type = _inventory_type(path)
        item.resource_id = entity_item_id(path, raw)
        item.metadata = {"entity": PurePosixPath(path).stem, "category": _inventory_category(path)}
        return [item] if item.resource_id else []

    if _is_humanskin_def(lower):
        item.resource_type = "skin"
        item.resource_id = PurePosixPath(path).stem
        item.metadata = {"category": "humanskin"}
        return [item] if item.resource_id else []

    if _is_vehicle_def(lower):
        item.resource_type = "vehicle"
        item.resource_id = PurePosixPath(path).stem
        item.metadata = {
            **_vehicle_metadata(path),
            **vehicle_metadata_from_raw(path, raw),
            "period": detect_period_from_path(path),
            "faction": detect_faction_from_path(path),
        }
        return [item]

    if lower.startswith("set/multiplayer/armies/") and lower.endswith(".set"):
        item.resource_type = "army"
        item.resource_id = PurePosixPath(path).stem
        item.metadata = {"stem": PurePosixPath(path).stem}
        army_id = _army_id_from_raw(raw)
        if army_id is not None:
            item.metadata["army_id"] = army_id
        return [item]

    if lower.startswith("set/multiplayer/games/") and lower.endswith((".inc", ".set")):
        item.resource_type = "preset_support" if lower.startswith("set/multiplayer/games/presets/") else "game_support"
        item.resource_id = path
        item.metadata = {"stem": PurePosixPath(path).stem}
        return [item]

    if lower.startswith("set/multiplayer/units/") and lower.endswith(".set"):
        name = PurePosixPath(path).name.lower()
        if name.startswith(("roster_", "only_roster_")) or name in {"common.set", "settings.set", "settings_inf.set"}:
            item.resource_type = "unit_support"
            item.resource_id = path
            item.metadata = {"stem": PurePosixPath(path).stem}
            return [item]
        return _unit_items(file, raw, include_raw)

    if lower.startswith("set/dynamic_campaign/unit_research_") and lower.endswith(".set"):
        item.resource_type = "research_tree"
        item.resource_id = PurePosixPath(path).stem.removeprefix("unit_research_")
        return [item]

    if lower.endswith(".pot") or lower.endswith(".po"):
        item.resource_type = "localization"
        item.resource_id = path
        item.metadata = {"language": path.split("/", 1)[0], "stem": PurePosixPath(path).stem}
        return [item]

    if file.origin_kind != "Vanilla" and _is_copyable_resource_path(lower):
        suffix = PurePosixPath(path).suffix.lower()
        item.resource_type = "asset" if suffix in ASSET_SUFFIXES else "file"
        item.resource_id = path
        item.metadata = {"suffix": suffix, "category": _path_segment(path, 0)}
        return [item]

    return []


def _unit_items(file: SourceFile, raw: str, include_raw: bool) -> list[ResourceItem]:
    items: list[ResourceItem] = []
    path = file.virtual_path
    for match in OUTER_ID_RE.finditer(raw):
        block_id = match.group(1)
        if block_id.startswith(";"):
            continue
        resource_type = "squad" if "squad" in block_id else "unit"
        items.append(
            ResourceItem(
                _unit_resource_id(path, block_id),
                resource_type,
                file.origin_kind,
                file.origin_name,
                file.virtual_path,
                file.priority,
                source_path=file.display_source(),
                raw=raw if include_raw else "",
                metadata={"unit_id": block_id},
            )
        )
    for match in UNIT_NAME_RE.finditer(raw):
        unit_id = match.group(1)
        items.append(
            ResourceItem(
                _unit_resource_id(path, unit_id),
                "squad",
                file.origin_kind,
                file.origin_name,
                file.virtual_path,
                file.priority,
                source_path=file.display_source(),
                raw=raw if include_raw else "",
                metadata={"unit_id": unit_id},
            )
        )
    for match in SQUAD_PRESET_RE.finditer(raw):
        preset = match.group(1)
        if not preset.startswith("squad_"):
            continue
        items.append(
            ResourceItem(
                preset,
                "preset",
                file.origin_kind,
                file.origin_name,
                file.virtual_path,
                file.priority,
                source_path=file.display_source(),
                raw=raw if include_raw else "",
            )
        )
    return items


def _unit_resource_id(path: str, unit_id: str) -> str:
    return f"{path}::{unit_id}"


def _army_id_from_raw(raw: str) -> int | None:
    match = ARMY_ID_RE.search(raw)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def build_weapon_ammo_index(
    catalog: Catalog,
    project: FactionProject | None = None,
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    ammo_ids = set(catalog.ids("ammo")) | set(catalog.ids("ammunition"))
    index: dict[str, list[str]] = {}
    unresolved: dict[str, list[str]] = {}
    for weapon_id, weapon in catalog.resources.get("weapon", {}).items():
        matches: set[str] = set()
        missing: list[str] = []
        for ref, _qty in filling_refs(weapon.raw):
            candidates = ammo_candidates_for_filling(ref, ammo_ids)
            if candidates:
                matches.update(candidates)
            elif normalize_item_ref(ref) not in NON_AMMO_FILLING_REFS:
                missing.append(ref)
        if project:
            for manual in project.manual_weapon_ammo_links.get(weapon_id, []):
                matches.add(manual)
        index[weapon_id] = sorted(matches)
        if missing:
            unresolved[weapon_id] = missing
    if project:
        for weapon_id, ammo in project.manual_weapon_ammo_links.items():
            index.setdefault(weapon_id, [])
            index[weapon_id] = sorted(set(index[weapon_id]) | set(ammo))
    return index, unresolved


def ammo_candidates_for_filling(ref: str, ammo_ids: set[str]) -> list[str]:
    normalized = normalize_item_ref(ref)
    candidates: set[str] = set()
    if normalized in ammo_ids:
        candidates.add(normalized)
    if normalized.startswith("ammo "):
        exact = normalize_item_ref(normalized[5:] + " ammo")
        if exact in ammo_ids:
            candidates.add(exact)
    if normalized.endswith(" ammo") and normalized in ammo_ids:
        candidates.add(normalized)
    family = normalized.removeprefix("ammo ").removesuffix(" ammo").strip()
    for alias in FILLING_AMMO_ALIASES.get(family, ()):
        if alias in ammo_ids:
            candidates.add(alias)
    for ammo_id in ammo_ids:
        if ammo_id == f"{family} ammo":
            candidates.add(ammo_id)
        if ammo_id.startswith(f"{family} ") and ammo_id.endswith(" ammo"):
            candidates.add(ammo_id)
    return sorted(candidates)


def filling_refs(raw: str) -> list[tuple[str, float | None]]:
    refs: list[tuple[str, float | None]] = []
    for match in FILLING_RE.finditer(raw):
        ref = match.group(1) or match.group(2) or ""
        qty = float(match.group(3)) if match.group(3) else None
        if ref:
            refs.append((ref, qty))
    for match in TUPLE_FILLING_RE.finditer(raw):
        ref = match.group(1) or match.group(2) or ""
        quantity_text = match.group(3) or match.group(4)
        qty = float(quantity_text) if quantity_text else None
        if ref:
            refs.append((ref, qty))
    return refs


def stuff_item_id(path: str, raw: str = "") -> str:
    name = PurePosixPath(path).name
    if name.endswith(".ammo"):
        return normalize_item_ref(name[: -len(".ammo")] + " ammo")
    if name.endswith(".weapon"):
        return normalize_item_ref(name[: -len(".weapon")])
    if name.endswith(".pattern") or name in {".presets"}:
        return normalize_item_ref(name)
    entity_match = ENTITY_ITEM_RE.search(raw)
    if entity_match:
        return normalize_item_ref(entity_match.group(1))
    return normalize_item_ref(name)


def entity_item_id(path: str, raw: str) -> str:
    match = ENTITY_ITEM_RE.search(raw)
    if match:
        return normalize_item_ref(match.group(1))
    return normalize_item_ref(PurePosixPath(path).stem)


def normalize_item_ref(value: str) -> str:
    value = value.strip().strip('"').replace(".", " ")
    if value.startswith("ammo "):
        value = value[5:] + " ammo"
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _stuff_type(path: str, raw: str) -> str:
    lower = path.lower()
    if lower.endswith(".ammo") or raw.lstrip().startswith("{bullet"):
        return "ammo"
    if lower.endswith(".pattern") or PurePosixPath(path).name == ".presets":
        return "preset"
    if "filling" in raw or any(token in lower for token in ("/rifle/", "/mgun/", "/smg/", "/pistol/", "/bazooka/", "/cannon/")):
        return "weapon"
    if "/body/" in lower:
        return "equipment"
    return "equipment"


def _inventory_type(path: str) -> str:
    lower = path.lower()
    if "/-weapon/" in lower:
        return "weapon_entity"
    if "/-ammo/" in lower:
        return "ammo_entity"
    return "entity"


def _is_humanskin_def(lower_path: str) -> bool:
    return lower_path.startswith("entity/humanskin/") and lower_path.endswith(".def")


def _safe_dependencies(raw: str) -> list[str]:
    if not raw:
        return []
    deps = re.findall(r"\((?:include|from)\s+\"([^\"]+)\"", raw)
    deps.extend(re.findall(r"\{from\s+\"([^\"]+)\"", raw))
    deps.extend(DEPENDENCY_REF_RE.findall(raw))
    return sorted(set(deps))


def _breed_metadata(raw: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for key in ("behaviour", "skin", "portrait", "icon", "nationality"):
        match = re.search(r"\{" + key + r"\s+(?:\"([^\"]+)\"|([^\s{}]+))", raw)
        if match:
            meta[key] = match.group(1) or match.group(2) or ""
    return meta


def _breed_reference_items(breed_item: ResourceItem) -> list[ResourceItem]:
    items: list[ResourceItem] = []
    for resource_type in ("skin", "portrait", "icon"):
        resource_id = breed_item.metadata.get(resource_type, "")
        if not resource_id:
            continue
        items.append(
            ResourceItem(
                resource_id,
                resource_type,
                breed_item.origin_kind,
                breed_item.origin_name,
                breed_item.path,
                breed_item.priority,
                source_path=breed_item.source_path,
                metadata={"source_breed": breed_item.resource_id, "category": "breed_reference"},
            )
        )
    return items


def _read_if_needed(resolver: SourceResolver, file: SourceFile, include_raw: bool) -> str:
    lower = file.virtual_path.lower()
    custom_dependency_text = (
        file.origin_kind != "Vanilla"
        and _is_copyable_resource_path(lower)
        and lower.endswith(TEXT_DEPENDENCY_SUFFIXES)
    )
    needs_text = (
        lower.startswith("set/breed/")
        or lower.startswith("set/stuff/")
        or lower.startswith("set/multiplayer/units/")
        or _is_vehicle_def(lower)
        or custom_dependency_text
        or (include_raw and lower.endswith((".set", ".def", ".inc", ".pot", ".po", ".txt")))
    )
    if not needs_text:
        return ""
    try:
        text = resolver.read_text(file)
    except Exception:
        return ""
    if include_raw:
        return text
    if lower.startswith("set/breed/") or lower.startswith("set/stuff/") or lower.startswith("set/multiplayer/units/") or _is_vehicle_def(lower):
        return text
    return ""


def _path_segment(path: str, index: int) -> str:
    parts = PurePosixPath(path).parts
    return parts[index] if len(parts) > index else ""


def _without_suffix(value: str, suffix: str) -> str:
    return value[: -len(suffix)] if value.endswith(suffix) else value


def _is_inventory_path(lower: str) -> bool:
    return lower.startswith("inventory/") or lower.startswith("entity/inventory/")


def _is_vehicle_def(lower: str) -> bool:
    return lower.endswith(".def") and (lower.startswith("-vehicle/") or lower.startswith("entity/-vehicle/"))


def _is_copyable_resource_path(lower: str) -> bool:
    return lower.startswith(COPYABLE_PREFIXES)


def _vehicle_metadata(path: str) -> dict[str, str]:
    parts = PurePosixPath(path).parts
    if len(parts) > 1 and parts[0] == "entity" and parts[1] == "-vehicle":
        return {
            "side": parts[2] if len(parts) > 2 else "",
            "category": parts[3] if len(parts) > 3 else "",
        }
    return {
        "side": parts[1] if len(parts) > 1 else "",
        "category": parts[2] if len(parts) > 2 else "",
    }


def _inventory_category(path: str) -> str:
    parts = PurePosixPath(path).parts
    if len(parts) > 1 and parts[0] == "entity" and parts[1] == "inventory":
        return parts[2] if len(parts) > 2 else ""
    return parts[1] if len(parts) > 1 else ""


def _fill_used_by(catalog: Catalog) -> None:
    index: dict[tuple[str, str], ResourceItem] = {}
    for resource_type, bucket in catalog.resources.items():
        for resource_id, item in bucket.items():
            index[(resource_type, resource_id)] = item
    for weapon_id, ammo_ids in catalog.weapon_ammo_index.items():
        for ammo_id in ammo_ids:
            item = catalog.get("ammo", ammo_id) or catalog.get("ammunition", ammo_id)
            if item and weapon_id not in item.used_by:
                item.used_by.append(weapon_id)


def _apply_project_category_overrides(catalog: Catalog, project: FactionProject) -> None:
    for item in catalog.all_items():
        key = resource_override_key(item.resource_type, item.resource_id)
        override = project.resource_category_overrides.get(key)
        if not override:
            continue
        item.metadata["resource_category"] = override
        item.metadata["manual_category"] = True
