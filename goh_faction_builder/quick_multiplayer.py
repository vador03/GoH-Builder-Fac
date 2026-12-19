from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from statistics import median

from .classification import KNOWN_PERIODS, is_playable_vehicle, looks_destroyed_vehicle_variant, normalize_search_text
from .default_breeds import create_default_role_breeds
from .models import (
    Catalog,
    FactionProject,
    LocalizationEntry,
    MultiplayerEntry,
    ResourceItem,
    Squad,
    SquadMember,
    VehicleSelection,
)


QUICK_UNIT_CATEGORIES = (
    "Infantry",
    "Support infantry",
    "Recon",
    "Transport",
    "Supply",
    "Armored car",
    "Light tank",
    "Medium tank",
    "Heavy tank",
    "Tank destroyer",
    "Assault gun",
    "SPG",
    "AA vehicle",
    "Towed machine gun",
    "Mortar",
    "AT gun",
    "Infantry gun",
    "Artillery",
    "Rocket artillery",
    "Other",
)
VEHICLE_CATEGORIES = QUICK_UNIT_CATEGORIES[3:]
PERIOD_ORDER = {period: index for index, period in enumerate(KNOWN_PERIODS)}
INFANTRY_BLUEPRINTS = (
    ("rifle_squad", "Rifle Squad", "inf1", (("leader", 1), ("rifleman", 6), ("machinegunner", 1)), 1),
    ("assault_squad", "Assault Squad", "inf2", (("leader", 1), ("assault", 5), ("rifleman", 2)), 2),
    ("support_squad", "Support Squad", "inf2", (("leader", 1), ("machinegunner", 2), ("rifleman", 4), ("medic", 1)), 2),
    ("anti_tank_squad", "Anti-Tank Squad", "inf2", (("leader", 1), ("anti_tank", 2), ("at_miner", 1), ("rifleman", 3)), 2),
    ("recon_squad", "Recon Squad", "inf2", (("sniper", 2), ("assault", 1), ("rifleman", 2)), 2),
)
SUPPORT_BLUEPRINTS = (
    ("medic_team", "Medic Team", "support", (("medic", 1), ("rifleman", 1)), 1),
    ("engineer_team", "Engineer Team", "support", (("engineer", 3), ("rifleman", 2)), 1),
    ("at_miner_team", "Demolition Team", "support", (("at_miner", 2), ("engineer", 1), ("rifleman", 2)), 2),
    ("sniper_team", "Sniper Team", "recon", (("sniper", 2),), 2),
    ("radio_team", "Radio Team", "support", (("radio_operator", 1), ("rifleman", 2)), 2),
)
COST_RE = re.compile(r"cost\(([-+]?\d+(?:\.\d+)?)\)", re.IGNORECASE)
VEHICLE_RE = re.compile(r"vehicle\(([^)]+)\)", re.IGNORECASE)
CATEGORY_RE = re.compile(r"category\(([^)]+)\)", re.IGNORECASE)


@dataclass
class QuickUnitCandidate:
    unit_id: str
    label: str
    category: str
    period: str
    faction: str
    origin_kind: str
    origin_name: str
    path: str
    crew_count: int = 0
    commander_count: int = 0
    passenger_count: int = 0
    cost: float = 0.0
    crew_detected: bool = True


@dataclass
class QuickCostEstimate:
    unit_id: str
    cost: float
    references: list[str]
    reasons: list[str]
    confidence: str
    locked: bool = False


@dataclass
class QuickMultiplayerSettings:
    faction_id: str = ""
    period: str = "mid"
    roster_name: str = ""
    allowed_origins: list[str] = field(default_factory=lambda: ["Vanilla", "Mod personnel", "Cree dans le projet"])
    period_filter: str = "exact"
    min_period: str = "early"
    max_period: str = "late"
    include_unknown_period: bool = True
    selected_breed_ids: list[str] = field(default_factory=list)
    selected_unit_ids: list[str] = field(default_factory=list)
    selected_categories: list[str] = field(default_factory=list)
    manual_costs: dict[str, float] = field(default_factory=dict)
    locked_costs: list[str] = field(default_factory=list)
    existing_roster_mode: str = "merge"
    template_name: str = "default"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class QuickMultiplayerPlan:
    squads: list[Squad]
    multiplayer: list[MultiplayerEntry]
    vehicles: list[VehicleSelection]
    cost_estimates: dict[str, QuickCostEstimate]
    warnings: list[str]
    errors: list[str]
    selected_units: list[QuickUnitCandidate]


@dataclass
class QuickMultiplayerInstallResult:
    plan: QuickMultiplayerPlan
    breeds_created: int
    squads_written: int
    multiplayer_written: int
    vehicles_written: int
    localization_written: int


def default_quick_settings(project: FactionProject) -> QuickMultiplayerSettings:
    period = project.faction.periods[0] if project.faction.periods else "mid"
    return QuickMultiplayerSettings(
        faction_id=project.faction.faction_id,
        period=period,
        roster_name=f"{project.faction.faction_id}_{period}_quick",
        template_name=f"{project.faction.faction_id}_{period}",
    )


def list_quick_unit_candidates(
    project: FactionProject,
    catalog: Catalog | None,
    settings: QuickMultiplayerSettings | None = None,
) -> list[QuickUnitCandidate]:
    settings = settings or default_quick_settings(project)
    candidates: dict[str, QuickUnitCandidate] = {}
    if catalog:
        for item in catalog.resources.get("vehicle", {}).values():
            if not is_playable_vehicle(item):
                continue
            if looks_destroyed_vehicle_variant(item.resource_id, item.path, item.raw):
                continue
            candidate = _candidate_from_catalog_vehicle(item)
            if not _candidate_allowed(candidate, settings):
                continue
            candidates[candidate.unit_id] = candidate
    for vehicle in project.vehicles:
        if vehicle.vehicle_id in candidates:
            selected = candidates[vehicle.vehicle_id]
            selected.cost = vehicle.cost or selected.cost
            selected.crew_count = vehicle.crew_count or selected.crew_count
            selected.commander_count = vehicle.commander_count or selected.commander_count
            selected.passenger_count = vehicle.passenger_count or selected.passenger_count
            continue
        candidate = QuickUnitCandidate(
            vehicle.vehicle_id,
            vehicle.vehicle_id,
            normalize_quick_category(vehicle.category or vehicle.role or "Other"),
            vehicle.period,
            project.faction.faction_id,
            "Cree dans le projet",
            vehicle.source or "Projet",
            "",
            vehicle.crew_count,
            vehicle.commander_count,
            vehicle.passenger_count,
            vehicle.cost,
            bool(vehicle.crew_count),
        )
        if _candidate_allowed(candidate, settings):
            candidates[candidate.unit_id] = candidate
    return sorted(candidates.values(), key=lambda item: (QUICK_UNIT_CATEGORIES.index(item.category), item.origin_name, item.unit_id))


def filter_quick_unit_candidates(
    candidates: list[QuickUnitCandidate],
    search: str = "",
    categories: list[str] | None = None,
    faction: str = "",
    source: str = "",
    max_cost: float = 0,
    weapon_type: str = "",
) -> list[QuickUnitCandidate]:
    needle = normalize_search_text(search)
    category_set = set(categories or [])
    result: list[QuickUnitCandidate] = []
    for candidate in candidates:
        haystack = normalize_search_text(
            f"{candidate.unit_id} {candidate.label} {candidate.category} {candidate.period} "
            f"{candidate.faction} {candidate.origin_kind} {candidate.origin_name} {candidate.path}"
        )
        if needle and needle not in haystack:
            continue
        if category_set and candidate.category not in category_set:
            continue
        if faction and candidate.faction != faction:
            continue
        if source and source not in {candidate.origin_kind, candidate.origin_name}:
            continue
        if max_cost and candidate.cost and candidate.cost > max_cost:
            continue
        if weapon_type and normalize_search_text(weapon_type) not in haystack:
            continue
        result.append(candidate)
    return result


def build_quick_multiplayer_plan(
    project: FactionProject,
    catalog: Catalog | None,
    settings: QuickMultiplayerSettings,
) -> QuickMultiplayerPlan:
    warnings: list[str] = []
    errors: list[str] = []
    period = settings.period or (project.faction.periods[0] if project.faction.periods else "mid")
    candidates = list_quick_unit_candidates(project, catalog, settings)
    selected_ids = set(settings.selected_unit_ids)
    selected_categories = set(settings.selected_categories)
    if selected_ids:
        selected_units = [candidate for candidate in candidates if candidate.unit_id in selected_ids]
    elif selected_categories:
        selected_units = [candidate for candidate in candidates if candidate.category in selected_categories]
    else:
        selected_units = _auto_pick_units(candidates)
    role_map = _role_breeds(project, settings.selected_breed_ids)
    squads: list[Squad] = []
    multiplayer: list[MultiplayerEntry] = []
    vehicles: list[VehicleSelection] = []
    cost_estimates: dict[str, QuickCostEstimate] = {}

    for index, (suffix, label, category, members, level) in enumerate(INFANTRY_BLUEPRINTS):
        squad, member_warnings = _squad_from_roles(project, period, suffix, label, category, members, role_map)
        warnings.extend(member_warnings)
        estimate = estimate_infantry_cost(project, squad, settings)
        squads.append(squad)
        multiplayer.append(MultiplayerEntry(squad.squad_id, category=category, period=period, cost=estimate.cost, level=f"lvl{level}"))
        cost_estimates[squad.squad_id] = estimate

    for suffix, label, category, members, level in SUPPORT_BLUEPRINTS:
        if not any(role in role_map for role, _count in members):
            continue
        squad, member_warnings = _squad_from_roles(project, period, suffix, label, category, members, role_map)
        if not squad.members:
            continue
        warnings.extend(member_warnings)
        estimate = estimate_infantry_cost(project, squad, settings)
        squads.append(squad)
        multiplayer.append(MultiplayerEntry(squad.squad_id, category=category, period=period, cost=estimate.cost, level=f"lvl{level}"))
        cost_estimates[squad.squad_id] = estimate

    existing_vehicle_ids = {vehicle.vehicle_id for vehicle in project.vehicles}
    for candidate in selected_units:
        if not candidate.crew_detected:
            warnings.append(f"{candidate.unit_id}: equipage non declare, estimation par categorie ({candidate.crew_count}).")
        squad = _vehicle_squad(project, period, candidate, role_map, warnings)
        estimate = estimate_vehicle_cost(candidate, catalog, settings)
        squads.append(squad)
        multiplayer.append(
            MultiplayerEntry(
                squad.squad_id,
                category=_mp_category(candidate.category),
                period=period,
                cost=estimate.cost,
                level=_mp_level(candidate.category),
            )
        )
        cost_estimates[candidate.unit_id] = estimate
        if candidate.unit_id not in existing_vehicle_ids:
            vehicles.append(
                VehicleSelection(
                    candidate.unit_id,
                    source=candidate.origin_name,
                    category=candidate.category,
                    period=period,
                    cost=estimate.cost,
                    level=_mp_level(candidate.category),
                    crew_count=candidate.crew_count,
                    commander_count=1 if _needs_tank_commander(candidate.category) and candidate.crew_count else 0,
                    passenger_count=candidate.passenger_count,
                )
            )

    errors.extend(validate_quick_multiplayer_plan(project, squads, multiplayer, selected_units))
    return QuickMultiplayerPlan(squads, multiplayer, vehicles, cost_estimates, warnings, errors, selected_units)


def install_quick_multiplayer(
    project: FactionProject,
    catalog: Catalog | None,
    settings: QuickMultiplayerSettings,
) -> QuickMultiplayerInstallResult:
    before_breeds = len(project.breeds)
    create_default_role_breeds(project, catalog)
    if settings.period and settings.period not in project.faction.periods:
        project.faction.periods.append(settings.period)
    plan = build_quick_multiplayer_plan(project, catalog, settings)
    if plan.errors:
        return QuickMultiplayerInstallResult(plan, len(project.breeds) - before_breeds, 0, 0, 0, 0)

    vehicles_written = _merge_vehicles(project, plan.vehicles)
    squads_written = _merge_squads(project, plan.squads, settings.existing_roster_mode)
    multiplayer_written = _merge_multiplayer(project, plan.multiplayer, settings.existing_roster_mode)
    localization_written = _merge_quick_localization(project, plan.squads)
    _save_quick_template(project, settings, plan)
    return QuickMultiplayerInstallResult(
        plan,
        len(project.breeds) - before_breeds,
        squads_written,
        multiplayer_written,
        vehicles_written,
        localization_written,
    )


def estimate_infantry_cost(project: FactionProject, squad: Squad, settings: QuickMultiplayerSettings) -> QuickCostEstimate:
    if squad.squad_id in settings.locked_costs:
        return QuickCostEstimate(squad.squad_id, settings.manual_costs.get(squad.squad_id, squad.cost), ["manual"], ["Cout verrouille manuellement."], "manual", True)
    breed_by_id = {breed.breed_id: breed for breed in project.breeds}
    total = 0.0
    reasons: list[str] = []
    for member in squad.members:
        breed = breed_by_id.get(member.breed_id)
        role = str(breed.advanced.get("role", "")) if breed else ""
        base = {
            "leader": 18,
            "assault": 16,
            "machinegunner": 20,
            "anti_tank": 24,
            "at_miner": 18,
            "sniper": 26,
            "medic": 18,
            "engineer": 17,
            "radio_operator": 20,
            "flamethrower": 28,
        }.get(role, 12)
        inventory_bonus = len(breed.inventory) * 1.5 if breed else 0
        total += member.count * (base + inventory_bonus)
        if role:
            reasons.append(f"{member.count}x {role}")
    cost = _round_vanilla(total or squad.cost or 60)
    if squad.squad_id in settings.manual_costs:
        cost = settings.manual_costs[squad.squad_id]
    return QuickCostEstimate(squad.squad_id, cost, ["composition infantry"], reasons or ["Composition estimee."], "medium")


def estimate_vehicle_cost(
    candidate: QuickUnitCandidate,
    catalog: Catalog | None,
    settings: QuickMultiplayerSettings,
) -> QuickCostEstimate:
    if candidate.unit_id in settings.locked_costs:
        return QuickCostEstimate(candidate.unit_id, settings.manual_costs.get(candidate.unit_id, candidate.cost), ["manual"], ["Cout verrouille manuellement."], "manual", True)
    if candidate.cost:
        return QuickCostEstimate(candidate.unit_id, candidate.cost, [candidate.unit_id], ["Cout deja present dans le projet."], "high")
    exact = _exact_catalog_vehicle_cost(candidate.unit_id, catalog)
    if exact:
        return QuickCostEstimate(candidate.unit_id, exact[0], [exact[1]], ["Cout Vanilla repris exactement depuis une entree Multiplayer."], "exact")
    references = _vehicle_cost_references(candidate.category, catalog)
    if references:
        ref_costs = [cost for _ref, cost, _cat in references[:3]]
        base = float(median(ref_costs))
        adjustment = 0.0
        if candidate.crew_count:
            adjustment += max(0, candidate.crew_count - 3) * 5
        if candidate.passenger_count:
            adjustment += candidate.passenger_count * 2
        cost = _round_vanilla(base + adjustment)
        if candidate.unit_id in settings.manual_costs:
            cost = settings.manual_costs[candidate.unit_id]
        return QuickCostEstimate(
            candidate.unit_id,
            cost,
            [ref for ref, _cost, _cat in references[:3]],
            [f"Compare avec {len(references[:3])} references {candidate.category}.", "Ajustement crew/passagers applique."],
            "medium",
        )
    fallback = _category_base_cost(candidate.category) + max(0, candidate.crew_count - 2) * 5 + candidate.passenger_count * 2
    cost = _round_vanilla(fallback)
    if candidate.unit_id in settings.manual_costs:
        cost = settings.manual_costs[candidate.unit_id]
    return QuickCostEstimate(candidate.unit_id, cost, [], ["Aucune reference fiable, base categorie utilisee."], "low")


def validate_quick_multiplayer_plan(
    project: FactionProject,
    squads: list[Squad],
    multiplayer: list[MultiplayerEntry],
    selected_units: list[QuickUnitCandidate],
) -> list[str]:
    errors: list[str] = []
    breed_ids = {breed.breed_id for breed in project.breeds}
    squad_ids: set[str] = set()
    for squad in squads:
        if squad.squad_id in squad_ids:
            errors.append(f"Identifiant squad duplique: {squad.squad_id}")
        squad_ids.add(squad.squad_id)
        if not squad.members:
            errors.append(f"Squad sans membres: {squad.squad_id}")
        for member in squad.members:
            if member.breed_id not in breed_ids:
                errors.append(f"Breed inexistant dans {squad.squad_id}: {member.breed_id}")
            if member.count <= 0:
                errors.append(f"Nombre invalide dans {squad.squad_id}: {member.breed_id}")
    mp_squads = {entry.squad_id for entry in multiplayer}
    for squad in squads:
        if squad.squad_id not in mp_squads:
            errors.append(f"Squad absente du Multiplayer: {squad.squad_id}")
    for entry in multiplayer:
        if entry.cost <= 0:
            errors.append(f"Cout Multiplayer manquant: {entry.squad_id}")
    return errors


def normalize_quick_category(value: str) -> str:
    text = normalize_search_text(value.replace("_", " "))
    if any(token in text for token in ("rocket", "werfer", "katyusha")):
        return "Rocket artillery"
    if any(token in text for token in ("tank destroyer", "jagd", "td", "su 85", "su 100", "marder", "hellcat")):
        return "Tank destroyer"
    if any(token in text for token in ("assault gun", "stug", "sturmpanzer")):
        return "Assault gun"
    if any(token in text for token in ("spg", "self propelled", "wespe", "hummel", "priest", "su 76")):
        return "SPG"
    if any(token in text for token in ("aa", "flak", "antiair")):
        return "AA vehicle"
    if "mortar" in text:
        return "Mortar"
    if any(token in text for token in ("at gun", "pak", "anti tank")):
        return "AT gun"
    if any(token in text for token in ("infantry gun", "leig")):
        return "Infantry gun"
    if any(token in text for token in ("artillery", "howitzer", "field gun", "cannon")):
        return "Artillery"
    if any(token in text for token in ("supply", "ammo", "munition")):
        return "Supply"
    if any(token in text for token in ("transport", "truck", "halftrack", "apc", "carrier")):
        return "Transport"
    if any(token in text for token in ("armored car", "armoured car", "scout car", "ba 64", "sdkfz 222")):
        return "Armored car"
    if "heavy" in text and "tank" in text:
        return "Heavy tank"
    if "medium" in text and "tank" in text:
        return "Medium tank"
    if "light" in text and "tank" in text:
        return "Light tank"
    if "tank" in text:
        return "Medium tank"
    if "mgun" in text or "machine gun" in text:
        return "Towed machine gun"
    if value in QUICK_UNIT_CATEGORIES:
        return value
    return "Other"


def _candidate_from_catalog_vehicle(item: ResourceItem) -> QuickUnitCandidate:
    category = normalize_quick_category(" ".join(str(item.metadata.get(key, "")) for key in ("category", "role")) + " " + item.path + " " + item.resource_id)
    raw_crew = int(item.metadata.get("crew_count") or 0)
    return QuickUnitCandidate(
        item.resource_id,
        item.resource_id,
        category,
        str(item.metadata.get("period", "")),
        str(item.metadata.get("faction", "")),
        item.origin_kind,
        item.origin_name,
        item.path,
        raw_crew or _default_crew_for_category(category),
        1 if _needs_tank_commander(category) else 0,
        int(item.metadata.get("passenger_count") or 0),
        0.0,
        bool(raw_crew),
    )


def _candidate_allowed(candidate: QuickUnitCandidate, settings: QuickMultiplayerSettings) -> bool:
    if settings.allowed_origins and candidate.origin_kind not in settings.allowed_origins:
        return False
    return _period_allowed(candidate.period, settings)


def _period_allowed(period: str, settings: QuickMultiplayerSettings) -> bool:
    if not period:
        return settings.include_unknown_period
    if settings.period_filter == "all":
        return True
    if settings.period_filter == "range":
        lo = PERIOD_ORDER.get(settings.min_period, 0)
        hi = PERIOD_ORDER.get(settings.max_period, len(PERIOD_ORDER) - 1)
        return lo <= PERIOD_ORDER.get(period, lo) <= hi
    return period == settings.period


def _auto_pick_units(candidates: list[QuickUnitCandidate]) -> list[QuickUnitCandidate]:
    picked: list[QuickUnitCandidate] = []
    wanted = {"AT gun", "Transport", "Supply", "Armored car", "Light tank", "Medium tank", "Tank destroyer", "Artillery", "SPG"}
    seen_categories: set[str] = set()
    for candidate in candidates:
        if candidate.category in wanted and candidate.category not in seen_categories:
            picked.append(candidate)
            seen_categories.add(candidate.category)
    return picked[:10]


def _role_breeds(project: FactionProject, selected_breed_ids: list[str]) -> dict[str, str]:
    allowed = set(selected_breed_ids)
    by_role: dict[str, str] = {}
    for breed in project.breeds:
        if allowed and breed.breed_id not in allowed:
            continue
        role = str(breed.advanced.get("role", ""))
        if role:
            by_role.setdefault(role, breed.breed_id)
        for token in [breed.icon, *breed.tags, breed.breed_id]:
            detected = _role_from_token(token)
            if detected:
                by_role.setdefault(detected, breed.breed_id)
    if "rifleman" not in by_role and project.breeds:
        by_role["rifleman"] = next((breed.breed_id for breed in project.breeds if not allowed or breed.breed_id in allowed), "")
    return {role: breed_id for role, breed_id in by_role.items() if breed_id}


def _role_from_token(token: str) -> str:
    text = normalize_search_text(token)
    checks = (
        ("machinegunner", ("machinegunner", "mg", "mgun")),
        ("anti_tank", ("anti_tank", "antitank", "bazooka", "panzerschreck", "at")),
        ("at_miner", ("miner", "mine")),
        ("assault", ("assault", "smg")),
        ("sniper", ("sniper", "recon", "scope")),
        ("medic", ("medic", "medical")),
        ("engineer", ("engineer", "repair")),
        ("radio_operator", ("radio",)),
        ("tankman", ("tankman", "tank crew")),
        ("crew", ("crew",)),
        ("leader", ("leader", "officer", "commander")),
        ("rifleman", ("rifle", "rifleman", "soldier")),
    )
    for role, tokens in checks:
        if any(part in text for part in tokens):
            return role
    return ""


def _squad_from_roles(
    project: FactionProject,
    period: str,
    suffix: str,
    label: str,
    category: str,
    members: tuple[tuple[str, int], ...],
    role_map: dict[str, str],
) -> tuple[Squad, list[str]]:
    faction_id = project.faction.faction_id
    warnings: list[str] = []
    rows: list[SquadMember] = []
    fallback = role_map.get("rifleman") or next(iter(role_map.values()), "")
    for role, count in members:
        breed_id = role_map.get(role) or fallback
        if not breed_id:
            warnings.append(f"Aucun breed disponible pour {suffix}:{role}.")
            continue
        if role not in role_map:
            warnings.append(f"{suffix}: role {role} remplace par {breed_id}.")
        rows.append(SquadMember(breed_id, count))
    squad = Squad(
        f"{faction_id}_{suffix}",
        label,
        period=period,
        category=category,
        cost=0,
        members=rows,
        tags=["quick_multiplayer"],
    )
    return squad, warnings


def _vehicle_squad(
    project: FactionProject,
    period: str,
    candidate: QuickUnitCandidate,
    role_map: dict[str, str],
    warnings: list[str],
) -> Squad:
    members: list[SquadMember] = []
    crew_total = candidate.crew_count or _default_crew_for_category(candidate.category)
    if _needs_tank_commander(candidate.category):
        commander = role_map.get("tankman") or role_map.get("leader") or role_map.get("crew") or role_map.get("rifleman")
        crew = role_map.get("tankman") or role_map.get("crew") or commander
        if commander:
            members.append(SquadMember(commander, 1))
        if crew and crew_total > 1:
            members.append(SquadMember(crew, crew_total - 1))
    else:
        crew = role_map.get("crew") or role_map.get("rifleman")
        if crew:
            members.append(SquadMember(crew, crew_total))
    if not members:
        warnings.append(f"{candidate.unit_id}: aucun breed d'equipage disponible.")
    return Squad(
        f"{project.faction.faction_id}_{_clean_id(candidate.unit_id)}",
        candidate.label,
        period=period,
        category=_mp_category(candidate.category),
        cost=0,
        members=members,
        vehicles=[candidate.unit_id],
        tags=["quick_multiplayer", candidate.category],
    )


def _merge_squads(project: FactionProject, squads: list[Squad], mode: str) -> int:
    by_id = {squad.squad_id: index for index, squad in enumerate(project.squads)}
    written = 0
    for squad in squads:
        if squad.squad_id in by_id:
            if mode in {"replace", "merge"}:
                project.squads[by_id[squad.squad_id]] = squad
                written += 1
            continue
        project.squads.append(squad)
        written += 1
    return written


def _merge_multiplayer(project: FactionProject, entries: list[MultiplayerEntry], mode: str) -> int:
    by_key = {(entry.squad_id, entry.period): index for index, entry in enumerate(project.multiplayer)}
    written = 0
    for entry in entries:
        key = (entry.squad_id, entry.period)
        if key in by_key:
            old = project.multiplayer[by_key[key]]
            if mode == "update_costs":
                old.cost = entry.cost
            elif mode in {"replace", "merge"}:
                entry.raw_options = old.raw_options
                project.multiplayer[by_key[key]] = entry
            written += 1
            continue
        project.multiplayer.append(entry)
        written += 1
    return written


def _merge_vehicles(project: FactionProject, vehicles: list[VehicleSelection]) -> int:
    existing = {vehicle.vehicle_id for vehicle in project.vehicles}
    written = 0
    for vehicle in vehicles:
        if vehicle.vehicle_id in existing:
            continue
        project.vehicles.append(vehicle)
        existing.add(vehicle.vehicle_id)
        written += 1
    return written


def _merge_quick_localization(project: FactionProject, squads: list[Squad]) -> int:
    existing = {entry.context for entry in project.localization}
    written = 0
    for squad in squads:
        context = f"desc/squad/{squad.squad_id}({project.faction.side})"
        if context in existing:
            continue
        project.localization.append(LocalizationEntry(context, squad.display_name, squad.display_name))
        existing.add(context)
        written += 1
    return written


def _save_quick_template(project: FactionProject, settings: QuickMultiplayerSettings, plan: QuickMultiplayerPlan) -> None:
    faction_id = settings.faction_id or project.faction.faction_id
    period = settings.period or (project.faction.periods[0] if project.faction.periods else "mid")
    name = settings.template_name
    if not name or name == "default":
        name = f"{faction_id}_{period}"
    data = settings.to_dict()
    data["faction_id"] = faction_id
    data["period"] = period
    data["last_costs"] = {unit_id: estimate.cost for unit_id, estimate in plan.cost_estimates.items()}
    data["last_units"] = [unit.unit_id for unit in plan.selected_units]
    project.quick_multiplayer_templates[name] = data


def _exact_catalog_vehicle_cost(vehicle_id: str, catalog: Catalog | None) -> tuple[float, str] | None:
    if not catalog:
        return None
    for item in list(catalog.resources.get("squad", {}).values()) + list(catalog.resources.get("unit", {}).values()):
        raw = item.raw
        if vehicle_id not in raw:
            continue
        if not any(match.group(1).strip('"') == vehicle_id for match in VEHICLE_RE.finditer(raw)):
            continue
        cost_match = COST_RE.search(raw)
        if cost_match:
            return float(cost_match.group(1)), str(item.metadata.get("unit_id") or item.resource_id)
    return None


def _vehicle_cost_references(category: str, catalog: Catalog | None) -> list[tuple[str, float, str]]:
    if not catalog:
        return []
    refs: list[tuple[str, float, str]] = []
    for item in list(catalog.resources.get("squad", {}).values()) + list(catalog.resources.get("unit", {}).values()):
        raw = item.raw
        cost_match = COST_RE.search(raw)
        if not cost_match:
            continue
        category_match = CATEGORY_RE.search(raw)
        raw_category = normalize_quick_category(category_match.group(1) if category_match else raw)
        if raw_category != category:
            continue
        refs.append((str(item.metadata.get("unit_id") or item.resource_id), float(cost_match.group(1)), raw_category))
    return sorted(refs, key=lambda ref: ref[1])


def _category_base_cost(category: str) -> float:
    return {
        "Transport": 80,
        "Supply": 120,
        "Armored car": 140,
        "Light tank": 180,
        "Medium tank": 260,
        "Heavy tank": 420,
        "Tank destroyer": 280,
        "Assault gun": 260,
        "SPG": 300,
        "AA vehicle": 240,
        "AT gun": 130,
        "Artillery": 250,
        "Rocket artillery": 340,
        "Mortar": 110,
        "Infantry gun": 130,
        "Towed machine gun": 90,
    }.get(category, 120)


def _default_crew_for_category(category: str) -> int:
    if category in {"Medium tank", "Heavy tank", "Tank destroyer", "Assault gun", "SPG", "AA vehicle"}:
        return 4
    if category in {"Light tank", "Armored car", "Transport", "Supply"}:
        return 2
    if category in {"Artillery", "Rocket artillery", "AT gun", "Infantry gun"}:
        return 5
    if category in {"Mortar", "Towed machine gun"}:
        return 3
    return 2


def _needs_tank_commander(category: str) -> bool:
    return category in {"Light tank", "Medium tank", "Heavy tank", "Tank destroyer", "Assault gun", "SPG", "AA vehicle", "Armored car"}


def _mp_category(category: str) -> str:
    if category in {"Light tank", "Medium tank", "Heavy tank", "Tank destroyer", "Assault gun"}:
        return "tank"
    if category in {"AT gun", "Infantry gun", "Artillery", "Rocket artillery", "Mortar", "Towed machine gun"}:
        return "empl"
    if category in {"Recon", "Armored car"}:
        return "recon"
    return "vehicle" if category in VEHICLE_CATEGORIES else "inf2"


def _mp_level(category: str) -> str:
    if category in {"Heavy tank", "Rocket artillery"}:
        return "lvl4"
    if category in {"Medium tank", "Tank destroyer", "Assault gun", "SPG", "Artillery"}:
        return "lvl3"
    if category in {"Light tank", "Armored car", "AA vehicle", "AT gun"}:
        return "lvl2"
    return "lvl1"


def _round_vanilla(value: float) -> float:
    return float(max(5, round(value / 5) * 5))


def _clean_id(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]+", "_", value).strip("_").lower()


def _looks_destroyed_unit(unit_id: str, path: str) -> bool:
    return looks_destroyed_vehicle_variant(unit_id, path)
