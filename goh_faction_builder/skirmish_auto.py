from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .classification import INFANTRY_WEAPON_CATEGORIES, is_infantry_weapon, is_playable_vehicle, normalize_search_text
from .default_breeds import (
    DEFAULT_BREED_ROLES,
    _add_default_bandage,
    _add_role_equipment,
    _select_ammo,
    _select_helmet,
    _select_weapon,
    select_default_portrait,
    select_default_skin,
)
from .export_rules import export_side
from .models import (
    Breed,
    Catalog,
    Doctrine,
    FactionProject,
    InventoryItem,
    LocalizationEntry,
    MultiplayerEntry,
    PeriodWeaponPool,
    ResourceItem,
    Squad,
    SquadMember,
    VehicleSelection,
)
from .periods import period_from_breed_path
from .quick_multiplayer import QuickMultiplayerSettings, QuickUnitCandidate, estimate_vehicle_cost, normalize_quick_category


WEAPON_POOL_FIELDS = (
    "rifles",
    "smgs",
    "machineguns",
    "semi_auto_rifles",
    "sniper_rifles",
    "antitank_weapons",
    "flamethrowers",
    "pistols",
    "other_weapons",
)
WEAPON_POOL_LABELS = {
    "rifles": "Fusils",
    "smgs": "Pistolets-mitrailleurs",
    "machineguns": "Mitrailleuses",
    "semi_auto_rifles": "Fusils semi-automatiques",
    "sniper_rifles": "Fusils de precision",
    "antitank_weapons": "Armes antichars",
    "flamethrowers": "Lance-flammes",
    "pistols": "Pistolets",
    "other_weapons": "Autres armes compatibles",
}
WEAPON_CATEGORY_TO_POOL = {
    "Rifle": "rifles",
    "SMG": "smgs",
    "LMG": "machineguns",
    "MMG/HMG transportable": "machineguns",
    "Semi-automatic rifle": "semi_auto_rifles",
    "Assault rifle": "semi_auto_rifles",
    "Sniper/Marksman rifle": "sniper_rifles",
    "AT rifle": "antitank_weapons",
    "AT launcher": "antitank_weapons",
    "Rocket launcher": "antitank_weapons",
    "Flamethrower": "flamethrowers",
    "Pistol": "pistols",
    "Revolver": "pistols",
}
ROLE_POOL_PRIORITY = {
    "rifleman": ("rifles", "semi_auto_rifles", "other_weapons"),
    "leader": ("smgs", "semi_auto_rifles", "rifles", "pistols"),
    "assault": ("smgs", "semi_auto_rifles", "rifles"),
    "machinegunner": ("machineguns", "rifles", "other_weapons"),
    "anti_tank": ("antitank_weapons", "rifles", "semi_auto_rifles"),
    "sniper": ("sniper_rifles", "semi_auto_rifles", "rifles"),
    "grenadier": ("semi_auto_rifles", "rifles", "other_weapons"),
    "radio_operator": ("rifles", "smgs", "semi_auto_rifles"),
    "flamethrower": ("flamethrowers", "smgs", "rifles"),
    "at_miner": ("rifles", "smgs", "pistols"),
    "engineer": ("rifles", "smgs", "pistols"),
    "medic": ("rifles", "pistols"),
    "tankman": ("pistols", "smgs", "rifles"),
    "crew": ("pistols", "rifles"),
}
SECONDARY_POOL_PRIORITY = {
    "anti_tank": ("rifles", "pistols"),
    "flamethrower": ("pistols", "rifles"),
    "tankman": ("pistols",),
    "crew": ("pistols",),
}
GRENADE_ROLE_QUANTITY = {
    "rifleman": 2,
    "leader": 2,
    "assault": 4,
    "machinegunner": 1,
    "sniper": 1,
    "grenadier": 6,
    "radio_operator": 1,
    "engineer": 2,
    "at_miner": 2,
}
AT_GRENADE_ROLES = {"anti_tank", "at_miner", "grenadier"}


@dataclass(frozen=True)
class SkirmishSquadBlueprint:
    suffix: str
    label: str
    category: str
    level: str
    members: tuple[tuple[str, int], ...]
    tags: tuple[str, ...] = ("infantry",)


@dataclass
class SkirmishGenerationResult:
    breeds: list[Breed] = field(default_factory=list)
    squads: list[Squad] = field(default_factory=list)
    multiplayer: list[MultiplayerEntry] = field(default_factory=list)
    vehicles: list[VehicleSelection] = field(default_factory=list)
    doctrines: list[Doctrine] = field(default_factory=list)
    localization: list[LocalizationEntry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


SKIRMISH_INFANTRY_BLUEPRINTS: tuple[SkirmishSquadBlueprint, ...] = (
    SkirmishSquadBlueprint("light_infantry", "Escouade d'infanterie legere", "inf1", "lvl1", (("leader", 1), ("rifleman", 5))),
    SkirmishSquadBlueprint("rifle_squad", "Escouade d'infanterie standard", "inf1", "lvl1", (("leader", 1), ("rifleman", 6), ("machinegunner", 1))),
    SkirmishSquadBlueprint("veteran_infantry", "Escouade d'infanterie veterane", "inf2", "lvl2", (("leader", 1), ("assault", 3), ("rifleman", 3), ("machinegunner", 1)), ("infantry", "veteran")),
    SkirmishSquadBlueprint("machinegun_team", "Equipe de mitrailleuse", "support", "lvl1", (("machinegunner", 1), ("rifleman", 2)), ("support", "mg")),
    SkirmishSquadBlueprint("anti_tank_team", "Equipe antichar", "inf2", "lvl2", (("anti_tank", 2), ("rifleman", 3)), ("anti_tank", "support")),
    SkirmishSquadBlueprint("recon_team", "Equipe de reconnaissance", "recon", "lvl2", (("sniper", 1), ("assault", 1), ("rifleman", 2)), ("recon",)),
    SkirmishSquadBlueprint("sniper_team", "Equipe de tireur d'elite", "recon", "lvl2", (("sniper", 1), ("rifleman", 1)), ("recon", "sniper")),
    SkirmishSquadBlueprint("engineer_team", "Equipe d'ingenieurs", "support", "lvl1", (("engineer", 3), ("rifleman", 2)), ("engineer", "support")),
    SkirmishSquadBlueprint("medical_team", "Equipe medicale", "support", "lvl1", (("medic", 1), ("rifleman", 1)), ("medic", "support")),
    SkirmishSquadBlueprint("crew_team", "Equipage", "vehicle", "lvl1", (("crew", 4),), ("crew", "vehicle")),
    SkirmishSquadBlueprint("command_team", "Commandement", "support", "lvl2", (("leader", 1), ("radio_operator", 1), ("rifleman", 2)), ("officer", "support")),
)
COST_LIMITS = {
    "inf1": (35.0, 180.0),
    "inf2": (55.0, 240.0),
    "support": (25.0, 220.0),
    "recon": (30.0, 180.0),
    "vehicle": (35.0, 900.0),
    "tank": (120.0, 1200.0),
    "empl": (50.0, 700.0),
}


def ensure_weapon_pools(project: FactionProject) -> list[PeriodWeaponPool]:
    by_period = {pool.period: pool for pool in project.weapon_pools}
    periods = project.faction.periods or ["early", "mid", "late"]
    for period in periods:
        by_period.setdefault(period, PeriodWeaponPool(period))
    project.weapon_pools = [by_period[period] for period in periods]
    return project.weapon_pools


def autofill_weapon_pools(project: FactionProject, catalog: Catalog | None) -> list[PeriodWeaponPool]:
    pools = ensure_weapon_pools(project)
    if not catalog:
        return pools
    for pool in pools:
        existing = _pool_weapon_set(pool)
        for item in _candidate_weapons_for_period(project, catalog, pool.period):
            if item.resource_id in existing:
                continue
            field_name = WEAPON_CATEGORY_TO_POOL.get(str(item.metadata.get("resource_category", "")), "other_weapons")
            values: list[str] = getattr(pool, field_name)
            limit = 6 if field_name in {"rifles", "smgs", "machineguns", "semi_auto_rifles"} else 4
            if len(values) < limit:
                values.append(item.resource_id)
                existing.add(item.resource_id)
    return pools


def generate_skirmish_from_weapon_pools(
    project: FactionProject,
    catalog: Catalog | None,
    recalculate_costs: bool = False,
) -> SkirmishGenerationResult:
    result = SkirmishGenerationResult()
    pools = ensure_weapon_pools(project)
    if not any(_pool_weapon_set(pool) for pool in pools):
        autofill_weapon_pools(project, catalog)

    old_generated_breeds = [breed for breed in project.breeds if breed.advanced.get("generated_skirmish")]
    old_generated_squads = [squad for squad in project.squads if "generated_skirmish" in squad.tags]
    old_generated_squad_keys = {(squad.squad_id, squad.period) for squad in old_generated_squads}
    generated_localization_contexts = {
        f"desc/human/{breed.path}"
        for breed in old_generated_breeds
        if breed.path
    }
    generated_localization_contexts.update(
        f"desc/squad/{squad.squad_id}({export_side(project)})"
        for squad in old_generated_squads
    )
    generated_localization_contexts.update(
        f"desc/squad/{squad.squad_id}({project.faction.side})"
        for squad in old_generated_squads
    )

    old_mp = {(entry.squad_id, entry.period): entry for entry in project.multiplayer}
    project.breeds = [breed for breed in project.breeds if not breed.advanced.get("generated_skirmish")]
    project.squads = [squad for squad in project.squads if "generated_skirmish" not in squad.tags]
    project.multiplayer = [
        entry
        for entry in project.multiplayer
        if (entry.squad_id, entry.period) not in old_generated_squad_keys
        and not str(entry.raw_options).strip().startswith("generated_skirmish")
    ]
    project.localization = [
        entry
        for entry in project.localization
        if entry.context not in generated_localization_contexts
    ]

    side = (project.faction.reference_faction or project.faction.side or project.faction.nationality or "ger").lower()
    all_role_maps: dict[str, dict[str, str]] = {}
    for pool in pools:
        role_map: dict[str, str] = {}
        for role in DEFAULT_BREED_ROLES:
            breed = _breed_for_role(project, pool, role, side, catalog)
            project.breeds.append(breed)
            result.breeds.append(breed)
            role_map[role.role_id] = breed.breed_id
            result.localization.append(_breed_localization(breed, str(role.label)))
        all_role_maps[pool.period] = role_map

        for blueprint in SKIRMISH_INFANTRY_BLUEPRINTS:
            squad, warning = _squad_from_blueprint(project, pool.period, blueprint, role_map)
            if warning:
                result.warnings.append(warning)
            _apply_cost(project, squad, old_mp, recalculate_costs, catalog)
            project.squads.append(squad)
            result.squads.append(squad)
            mp = _mp_entry_for_squad(squad, old_mp, recalculate_costs)
            project.multiplayer.append(mp)
            result.multiplayer.append(mp)
            result.localization.append(LocalizationEntry(f"desc/squad/{squad.squad_id}({export_side(project)})", squad.display_name, squad.display_name))

    for vehicle in list(project.vehicles):
        if not _vehicle_is_valid(vehicle, catalog):
            continue
        period = vehicle.period if vehicle.period in all_role_maps else (pools[0].period if pools else "mid")
        role_map = all_role_maps.get(period) or next(iter(all_role_maps.values()), {})
        squad = _vehicle_squad_for_selection(project, vehicle, period, role_map, catalog)
        _apply_cost(project, squad, old_mp, recalculate_costs, catalog)
        if not any(existing.squad_id == squad.squad_id for existing in project.squads):
            project.squads.append(squad)
            result.squads.append(squad)
        mp = _mp_entry_for_squad(squad, old_mp, recalculate_costs)
        if not any(entry.squad_id == mp.squad_id and entry.period == mp.period for entry in project.multiplayer):
            project.multiplayer.append(mp)
            result.multiplayer.append(mp)
        result.localization.append(LocalizationEntry(f"desc/squad/{squad.squad_id}({export_side(project)})", squad.display_name, squad.display_name))

    if not project.doctrines:
        project.doctrines = [
            Doctrine("allround", "Polyvalente", periods=[pool.period for pool in pools], categories=["infantry", "support", "vehicle"]),
            Doctrine("offensive", "Offensive", periods=[pool.period for pool in pools], categories=["infantry", "tank"]),
            Doctrine("defensive", "Defensive", periods=[pool.period for pool in pools], categories=["support", "empl"]),
        ]
        result.doctrines.extend(project.doctrines)
    result.localization.extend(_doctrine_localization(project))
    _merge_localization(project, result.localization)
    return result


def weapon_pool_summary(pool: PeriodWeaponPool) -> dict[str, list[str]]:
    return {field_name: list(getattr(pool, field_name)) for field_name in WEAPON_POOL_FIELDS}


def weapons_for_pool_field(catalog: Catalog | None, field_name: str) -> list[ResourceItem]:
    if not catalog:
        return []
    categories = {category for category, pool in WEAPON_CATEGORY_TO_POOL.items() if pool == field_name}
    if field_name == "other_weapons":
        categories = set(INFANTRY_WEAPON_CATEGORIES) - set(WEAPON_CATEGORY_TO_POOL)
    return [
        item
        for item in catalog.resources.get("weapon", {}).values()
        if is_infantry_weapon(item)
        and (
            str(item.metadata.get("resource_category", "")) in categories
            or (field_name == "other_weapons" and str(item.metadata.get("resource_category", "")) not in WEAPON_CATEGORY_TO_POOL)
        )
    ]


def derive_weapon_pools_from_breeds(project: FactionProject, catalog: Catalog | None, clear: bool = False) -> list[PeriodWeaponPool]:
    pools = ensure_weapon_pools(project)
    if clear:
        for pool in pools:
            for field_name in WEAPON_POOL_FIELDS:
                setattr(pool, field_name, [])
    by_period = {pool.period: pool for pool in pools}
    fallback_period = project.faction.periods[0] if project.faction.periods else "mid"
    for breed in project.breeds:
        period = period_from_breed_path(breed.path) or fallback_period
        pool = by_period.get(period)
        if not pool:
            continue
        for inventory_item in breed.inventory:
            if inventory_item.item_type != "weapon" or not inventory_item.item_id:
                continue
            field_name = "other_weapons"
            if catalog:
                weapon = catalog.get("weapon", inventory_item.item_id)
                if weapon and is_infantry_weapon(weapon):
                    field_name = WEAPON_CATEGORY_TO_POOL.get(str(weapon.metadata.get("resource_category", "")), "other_weapons")
            values: list[str] = getattr(pool, field_name)
            if inventory_item.item_id not in values:
                values.append(inventory_item.item_id)
    return project.weapon_pools


def _breed_for_role(project: FactionProject, pool: PeriodWeaponPool, role, side: str, catalog: Catalog | None) -> Breed:
    faction_id = project.faction.faction_id
    breed_id = f"{faction_id}_{pool.period}_{role.suffix}"
    weapon_id = _select_pool_weapon(role.role_id, pool, catalog) or _select_weapon(role, side, catalog)
    inventory: list[InventoryItem] = []
    if weapon_id:
        inventory.append(InventoryItem(weapon_id, "weapon", 1, filled=True))
        ammo_id = _select_ammo(weapon_id, catalog)
        if ammo_id:
            inventory.append(InventoryItem(ammo_id, "ammo", _ammo_quantity(role.role_id, weapon_id, catalog), compatible_with=weapon_id))
    _add_secondary_weapon_if_needed(inventory, role.role_id, pool, catalog)
    _add_role_grenades(inventory, role.role_id, side, catalog)
    _add_default_bandage(inventory, role.role_id, side, catalog)
    _add_role_equipment(inventory, role.role_id, side, catalog)
    return Breed(
        breed_id=breed_id,
        path=f"mp/{faction_id}/{pool.period}/{breed_id}",
        skin=select_default_skin(role.role_id, side, catalog),
        portrait=select_default_portrait(side, catalog),
        icon=role.icon,
        tags=list(dict.fromkeys((*role.tags, "generated_skirmish"))),
        nationality=project.faction.nationality or side,
        helmet=_select_helmet(role.role_id, side, catalog),
        inventory=inventory,
        advanced={"role": role.role_id, "role_label": role.label, "generated_skirmish": True, "weapon_period": pool.period},
    )


def _select_pool_weapon(role_id: str, pool: PeriodWeaponPool, catalog: Catalog | None) -> str:
    weapon_ids = set(catalog.ids("weapon")) if catalog else set()
    for field_name in ROLE_POOL_PRIORITY.get(role_id, ("rifles", "other_weapons")):
        for weapon_id in getattr(pool, field_name):
            if not weapon_id:
                continue
            if not catalog or weapon_id in weapon_ids:
                return weapon_id
    return ""


def _add_secondary_weapon_if_needed(inventory: list[InventoryItem], role_id: str, pool: PeriodWeaponPool, catalog: Catalog | None) -> None:
    existing = {item.item_id for item in inventory}
    for field_name in SECONDARY_POOL_PRIORITY.get(role_id, ()):
        for weapon_id in getattr(pool, field_name):
            if weapon_id in existing:
                continue
            inventory.append(InventoryItem(weapon_id, "weapon", 1, filled=True))
            ammo_id = _select_ammo(weapon_id, catalog)
            if ammo_id:
                inventory.append(InventoryItem(ammo_id, "ammo", 30, compatible_with=weapon_id))
            return


def _add_role_grenades(inventory: list[InventoryItem], role_id: str, side: str, catalog: Catalog | None) -> None:
    if not catalog:
        return
    grenade_id = _select_equipment_by_tokens(catalog, side, ("grenade", "m24", "rgd", "mk2", "mills"), avoid=("at", "smoke"))
    if grenade_id and role_id in GRENADE_ROLE_QUANTITY:
        inventory.append(InventoryItem(grenade_id, "equipment", GRENADE_ROLE_QUANTITY[role_id]))
    at_grenade_id = _select_equipment_by_tokens(catalog, side, ("rpg", "pwm", "sticky", "at_grenade", "gammon"), avoid=())
    if at_grenade_id and role_id in AT_GRENADE_ROLES:
        inventory.append(InventoryItem(at_grenade_id, "equipment", 2))


def _select_equipment_by_tokens(catalog: Catalog, side: str, tokens: tuple[str, ...], avoid: tuple[str, ...]) -> str:
    for item_id, item in sorted(catalog.resources.get("equipment", {}).items()):
        text = normalize_search_text(f"{item_id} {item.path} {item.raw}")
        if side and not (item_id.startswith(f"{side}_") or item_id.startswith(_side_prefix(side)) or not any(item_id.startswith(prefix) for prefix in ("ger_", "sov_", "rus_", "us_", "usa_", "uk_", "eng_", "fin_"))):
            continue
        if any(token in text for token in avoid):
            continue
        if any(token in text for token in tokens):
            return item_id
    return ""


def _side_prefix(side: str) -> str:
    return {"rus": "sov_", "eng": "uk_", "usa": "us_"}.get(side, f"{side}_")


def _ammo_quantity(role_id: str, weapon_id: str, catalog: Catalog | None) -> float:
    category = ""
    if catalog:
        item = catalog.get("weapon", weapon_id)
        category = str(item.metadata.get("resource_category", "")) if item else ""
    if role_id == "machinegunner" or "MG" in category:
        return 200
    if role_id == "anti_tank" or "AT" in category or "launcher" in category.lower():
        return 6
    if role_id == "flamethrower":
        return 120
    if role_id in {"tankman", "crew"}:
        return 30
    return 60


def _squad_from_blueprint(project: FactionProject, period: str, blueprint: SkirmishSquadBlueprint, role_map: dict[str, str]) -> tuple[Squad, str]:
    members: list[SquadMember] = []
    missing: list[str] = []
    fallback = role_map.get("rifleman") or next(iter(role_map.values()), "")
    for role_id, count in blueprint.members:
        breed_id = role_map.get(role_id) or fallback
        if breed_id:
            members.append(SquadMember(breed_id, count))
        else:
            missing.append(role_id)
    squad = Squad(
        squad_id=f"{project.faction.faction_id}_{period}_{blueprint.suffix}",
        display_name=f"{blueprint.label} {period}",
        period=period,
        category=blueprint.category,
        cost=0,
        members=members,
        tags=list(dict.fromkeys((*blueprint.tags, "generated_skirmish"))),
    )
    return squad, f"{squad.squad_id}: roles manquants {', '.join(missing)}" if missing else ""


def _vehicle_squad_for_selection(
    project: FactionProject,
    vehicle: VehicleSelection,
    period: str,
    role_map: dict[str, str],
    catalog: Catalog | None,
) -> Squad:
    item = catalog.get("vehicle", vehicle.vehicle_id) if catalog else None
    category = normalize_quick_category(vehicle.category or (str(item.metadata.get("category", "")) if item else "Other"))
    crew_count = vehicle.crew_count or (int(item.metadata.get("crew_count") or 0) if item else 0) or _default_crew_for_category(category)
    commander = role_map.get("tankman") or role_map.get("leader") or role_map.get("crew") or role_map.get("rifleman")
    crew = role_map.get("crew") or role_map.get("tankman") or commander
    members: list[SquadMember] = []
    if category in {"Light tank", "Medium tank", "Heavy tank", "Tank destroyer", "Assault gun", "SPG", "AA vehicle", "Armored car"} and commander:
        members.append(SquadMember(commander, 1))
        if crew and crew_count > 1:
            members.append(SquadMember(crew, crew_count - 1))
    elif crew:
        members.append(SquadMember(crew, crew_count))
    squad = Squad(
        squad_id=f"{project.faction.faction_id}_{period}_{_clean_id(vehicle.vehicle_id)}",
        display_name=vehicle.vehicle_id,
        period=period,
        category=_mp_category(category),
        cost=vehicle.cost,
        members=members,
        vehicles=[vehicle.vehicle_id],
        tags=["generated_skirmish", "auto_vehicle", category, f"vehicle_icon:{vehicle.vehicle_id}"],
    )
    return squad


def _apply_cost(project: FactionProject, squad: Squad, old_mp: dict[tuple[str, str], MultiplayerEntry], recalculate_costs: bool, catalog: Catalog | None) -> None:
    previous = old_mp.get((squad.squad_id, squad.period))
    if previous and previous.cost and not recalculate_costs:
        squad.cost = previous.cost
        squad.manual_cost = True
        return
    squad.cost = _estimate_squad_cost(project, squad, catalog)


def _mp_entry_for_squad(squad: Squad, old_mp: dict[tuple[str, str], MultiplayerEntry], recalculate_costs: bool) -> MultiplayerEntry:
    previous = old_mp.get((squad.squad_id, squad.period))
    cost = squad.cost
    level = previous.level if previous and previous.level and not recalculate_costs else _level_for_category(squad.category)
    if previous and previous.cost and not recalculate_costs:
        cost = previous.cost
    return MultiplayerEntry(
        squad.squad_id,
        category=squad.category,
        period=squad.period,
        cost=cost,
        level=level,
        cooldown=previous.cooldown if previous else 180,
    )


def _estimate_squad_cost(project: FactionProject, squad: Squad, catalog: Catalog | None) -> float:
    if squad.vehicles:
        vehicle = next((vehicle for vehicle in project.vehicles if vehicle.vehicle_id == squad.vehicles[0]), None)
        if vehicle and vehicle.cost:
            return _clamp_cost(vehicle.cost, squad.category)
        category = "Other"
        if vehicle:
            category = normalize_quick_category(vehicle.category)
            candidate = QuickUnitCandidate(vehicle.vehicle_id, vehicle.vehicle_id, category, vehicle.period, project.faction.faction_id, "Cree dans le projet", vehicle.source, "", vehicle.crew_count, vehicle.commander_count, vehicle.passenger_count, vehicle.cost)
            estimate = estimate_vehicle_cost(candidate, catalog, QuickMultiplayerSettings())
            return _clamp_cost(estimate.cost, squad.category)
    role_by_breed = {breed.breed_id: str(breed.advanced.get("role", "")) for breed in project.breeds}
    role_costs = {
        "leader": 18,
        "rifleman": 12,
        "assault": 15,
        "machinegunner": 22,
        "anti_tank": 26,
        "sniper": 28,
        "grenadier": 17,
        "radio_operator": 20,
        "flamethrower": 32,
        "at_miner": 20,
        "engineer": 17,
        "medic": 18,
        "tankman": 11,
        "crew": 9,
    }
    total = 0.0
    for member in squad.members:
        total += member.count * role_costs.get(role_by_breed.get(member.breed_id, ""), 12)
    if "veteran" in squad.tags:
        total *= 1.2
    return _clamp_cost(_round_5(total or 60), squad.category)


def _clamp_cost(cost: float, category: str) -> float:
    low, high = COST_LIMITS.get(category, (5.0, 900.0))
    return min(high, max(low, _round_5(cost)))


def _round_5(value: float) -> float:
    return float(max(5, round(value / 5) * 5))


def _level_for_category(category: str) -> str:
    if category in {"tank", "empl"}:
        return "lvl2"
    if category in {"inf2", "support", "recon"}:
        return "lvl2"
    return "lvl1"


def _pool_weapon_set(pool: PeriodWeaponPool) -> set[str]:
    ids: set[str] = set()
    for field_name in WEAPON_POOL_FIELDS:
        ids.update(getattr(pool, field_name))
    return {weapon_id for weapon_id in ids if weapon_id}


def _candidate_weapons_for_period(project: FactionProject, catalog: Catalog, period: str) -> list[ResourceItem]:
    side_tokens = {
        project.faction.reference_faction.lower(),
        project.faction.side.lower(),
        project.faction.nationality.lower(),
    }
    result: list[ResourceItem] = []
    for item in catalog.resources.get("weapon", {}).values():
        if not is_infantry_weapon(item):
            continue
        item_period = str(item.metadata.get("period", ""))
        if item_period and item_period != period:
            continue
        faction = str(item.metadata.get("faction", "")).lower()
        if faction and faction not in side_tokens:
            continue
        result.append(item)
    return sorted(result, key=lambda item: (str(item.metadata.get("resource_category", "")), item.origin_kind != "Vanilla", item.resource_id))


def _vehicle_is_valid(vehicle: VehicleSelection, catalog: Catalog | None) -> bool:
    if not catalog:
        return True
    item = catalog.get("vehicle", vehicle.vehicle_id)
    return bool(item and is_playable_vehicle(item))


def _default_crew_for_category(category: str) -> int:
    return {
        "Light tank": 3,
        "Medium tank": 4,
        "Heavy tank": 5,
        "Tank destroyer": 4,
        "Assault gun": 4,
        "SPG": 4,
        "AA vehicle": 4,
        "Armored car": 3,
        "AT gun": 5,
        "Artillery": 5,
        "Infantry gun": 5,
        "Mortar": 3,
        "Towed machine gun": 3,
    }.get(category, 2)


def _mp_category(category: str) -> str:
    if category in {"Light tank", "Medium tank", "Heavy tank", "Tank destroyer", "Assault gun"}:
        return "tank"
    if category in {"AT gun", "Infantry gun", "Artillery", "Rocket artillery", "Mortar", "Towed machine gun"}:
        return "empl"
    if category in {"Recon", "Armored car"}:
        return "recon"
    return "vehicle"


def _clean_id(value: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in value.lower())
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return cleaned.strip("_") or "vehicle"


def _breed_localization(breed: Breed, label: str) -> LocalizationEntry:
    return LocalizationEntry(f"desc/human/{breed.path}", label, label)


def _doctrine_localization(project: FactionProject) -> list[LocalizationEntry]:
    entries: list[LocalizationEntry] = []
    for doctrine in project.doctrines:
        name = doctrine.name or doctrine.doctrine_id.replace("_", " ").title()
        periods = doctrine.periods or project.faction.periods or ["mid"]
        for period in periods:
            entries.append(LocalizationEntry(f"mp/lobby/doctrine/{period}_{project.faction.faction_id}_{doctrine.doctrine_id}", name, name))
    return entries


def _merge_localization(project: FactionProject, entries: Iterable[LocalizationEntry]) -> None:
    by_context = {entry.context: entry for entry in project.localization}
    for entry in entries:
        old = by_context.get(entry.context)
        if old:
            old.english = old.english or entry.english
            old.french = old.french or entry.french
            continue
        project.localization.append(entry)
        by_context[entry.context] = entry
