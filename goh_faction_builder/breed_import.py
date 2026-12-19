from __future__ import annotations

import zipfile
from pathlib import Path, PurePosixPath

from .catalog import normalize_item_ref
from .goh_parser import GoHNode, GoHParseError, parse
from .models import Breed, Catalog, FactionProject, InventoryItem, ResourceItem


def clone_breed_from_catalog_item(
    item: ResourceItem,
    project: FactionProject,
    catalog: Catalog | None = None,
) -> Breed:
    raw = item.raw or read_resource_text(item)
    base_id = PurePosixPath(item.resource_id).name or "breed"
    breed_id = _unique_id(f"{base_id}_copy", {breed.breed_id for breed in project.breeds})
    period = project.faction.periods[0] if project.faction.periods else "mid"
    path = f"mp/{project.faction.faction_id}/{period}/{breed_id}"
    breed = breed_from_raw(raw, breed_id, path, catalog)
    breed.source_raw = raw
    if not breed.behaviour:
        breed.behaviour = item.metadata.get("behaviour", "soldier")
    if not breed.skin:
        breed.skin = item.metadata.get("skin", "")
    if not breed.portrait:
        breed.portrait = item.metadata.get("portrait", "")
    if not breed.icon:
        breed.icon = item.metadata.get("icon", "rifle")
    if not breed.nationality:
        breed.nationality = item.metadata.get("nationality", project.faction.nationality)
    breed.advanced["source_breed"] = item.resource_id
    breed.advanced["source_origin"] = f"{item.origin_kind} [{item.origin_name}]"
    breed.advanced["preserve_source_raw"] = True
    return breed


def breed_from_raw(
    raw: str,
    breed_id: str,
    path: str,
    catalog: Catalog | None = None,
) -> Breed:
    breed = Breed(breed_id=breed_id, path=path)
    if not raw.strip():
        return breed
    try:
        root = parse(raw)
    except GoHParseError:
        breed.source_raw = raw
        return breed

    breed_group = _first_direct_group(root, "breed") or root
    breed.behaviour = _direct_value(breed_group, "behaviour", "soldier")
    breed.skin = _direct_value(breed_group, "skin", "")
    breed.portrait = _direct_value(breed_group, "portrait", "")
    breed.icon = _direct_value(breed_group, "icon", "rifle")
    breed.icon_priority = _direct_int(breed_group, "icon_priority", 0)
    breed.nationality = _direct_value(breed_group, "nationality", "")

    tags = _direct_values(breed_group, "tags")
    if tags:
        breed.tags = _split_words(tags)

    armors = _first_direct_group(breed_group, "armors")
    if armors:
        breed.helmet = _direct_value(armors, "head", "")
        breed.armor = _direct_value(armors, "body", "")

    perks = _first_direct_group(breed_group, "perks")
    if perks:
        breed.perks = _ability_entries(perks)
    veterancy = _first_direct_group(breed_group, "veterancy")
    if veterancy:
        breed.veterancy = _ability_entries(veterancy)

    inventory = _first_direct_group(breed_group, "inventory")
    if inventory:
        breed.inventory = [
            parsed
            for child in inventory.children
            if child.kind == "group" and child.head() == "item"
            for parsed in [_inventory_item(child, catalog)]
            if parsed is not None
        ]
        breed.in_hands = _direct_int(inventory, "in_hands", 0)

    breed.source_raw = raw
    return breed


def read_resource_text(item: ResourceItem) -> str:
    if not item.source_path:
        return ""
    if "!" in item.source_path:
        archive_path, inner_path = item.source_path.split("!", 1)
        with zipfile.ZipFile(archive_path) as archive:
            data = archive.read(inner_path)
    else:
        data = Path(item.source_path).read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _inventory_item(group: GoHNode, catalog: Catalog | None) -> InventoryItem | None:
    values = _node_values(group, 1)
    if not values:
        return None
    item_id = normalize_item_ref(values[0])
    rest = values[1:]
    filled = any(value.lower() == "filled" for value in rest)
    numbers = [_float_value(value) for value in rest]
    numbers = [value for value in numbers if value is not None]
    quantity = numbers[0] if numbers else 1.0
    secondary = numbers[1] if len(numbers) > 1 else None
    return InventoryItem(
        item_id,
        _inventory_type(item_id, filled, catalog),
        quantity,
        secondary_quantity=secondary,
        filled=filled,
    )


def _inventory_type(item_id: str, filled: bool, catalog: Catalog | None) -> str:
    if catalog:
        if catalog.get("weapon", item_id):
            return "weapon"
        if catalog.get("ammo", item_id) or catalog.get("ammunition", item_id):
            return "ammo"
        if catalog.get("equipment", item_id):
            return "equipment"
    if filled:
        return "weapon"
    if item_id.endswith(" ammo"):
        return "ammo"
    return "equipment"


def _first_direct_group(parent: GoHNode, head: str) -> GoHNode | None:
    for child in parent.children:
        if child.kind == "group" and child.head() == head:
            return child
    return None


def _direct_value(parent: GoHNode, head: str, default: str = "") -> str:
    values = _direct_values(parent, head)
    return values[0] if values else default


def _direct_values(parent: GoHNode, head: str) -> list[str]:
    group = _first_direct_group(parent, head)
    return _node_values(group, 1) if group else []


def _direct_int(parent: GoHNode, head: str, default: int) -> int:
    value = _direct_value(parent, head, "")
    if not value:
        return default
    try:
        return int(float(value))
    except ValueError:
        return default


def _ability_entries(group: GoHNode) -> list[str]:
    entries: list[str] = []
    for child in group.children[1:]:
        if child.kind != "group" or child.head() == "include":
            continue
        values = _node_values(child, 0 if child.opener == "(" else 1)
        if values:
            entries.append(values[0])
    return entries


def _node_values(group: GoHNode | None, start: int) -> list[str]:
    if group is None:
        return []
    values: list[str] = []
    for child in group.children[start:]:
        if child.kind in {"atom", "string"}:
            values.append(child.value)
    return values


def _split_words(values: list[str]) -> list[str]:
    words: list[str] = []
    for value in values:
        words.extend(part for part in value.split() if part)
    return words


def _float_value(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def _unique_id(base: str, existing: set[str]) -> str:
    candidate = base
    index = 2
    while candidate in existing:
        candidate = f"{base}_{index}"
        index += 1
    return candidate
