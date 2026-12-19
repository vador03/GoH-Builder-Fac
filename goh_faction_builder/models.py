from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Literal


PROJECT_VERSION = 1
VALID_PERIODS = ("early", "mid", "late")


OriginKind = Literal["Vanilla", "Mod personnel", "Cree dans le projet"]
Severity = Literal["erreur", "avertissement", "info"]


@dataclass
class ModSource:
    name: str
    path: str
    enabled: bool = True


@dataclass
class SourceConfig:
    goh_root: str = ""
    vanilla_extracted_root: str = ""
    mods_root: str = ""
    personal_mods: list[ModSource] = field(default_factory=list)
    project_resource_root: str = ""
    output_mode: Literal["new_mod", "existing_mod"] = "new_mod"
    output_path: str = ""


@dataclass
class FactionInfo:
    faction_id: str = "new_faction"
    tag: str = "NEW"
    display_name: str = "Nouvelle faction"
    nationality: str = "ger"
    side: str = "ger"
    periods: list[str] = field(default_factory=lambda: ["mid"])
    description: str = ""
    color: str = "#506070"
    icon: str = ""
    portraits: list[str] = field(default_factory=list)
    reference_faction: str = "ger"


@dataclass
class InventoryItem:
    item_id: str
    item_type: str = "equipment"
    quantity: float = 1.0
    secondary_quantity: float | None = None
    filled: bool = False
    compatible_with: str = ""
    manual: bool = False


@dataclass
class Breed:
    breed_id: str
    path: str
    behaviour: str = "soldier"
    skin: str = ""
    portrait: str = ""
    icon: str = "rifle"
    icon_priority: int = 0
    tags: list[str] = field(default_factory=lambda: ["soldier"])
    nationality: str = ""
    helmet: str = ""
    armor: str = ""
    perks: list[str] = field(default_factory=list)
    veterancy: list[str] = field(default_factory=list)
    inventory: list[InventoryItem] = field(default_factory=list)
    in_hands: int = 0
    source_raw: str = ""
    advanced: dict[str, Any] = field(default_factory=dict)


@dataclass
class VehicleSelection:
    vehicle_id: str
    source: str = ""
    mode: Literal["dependency", "integrate"] = "dependency"
    category: str = ""
    period: str = "mid"
    role: str = ""
    cost: float = 0.0
    level: str = ""
    crew_count: int = 0
    commander_count: int = 0
    passenger_count: int = 0


@dataclass
class SquadMember:
    breed_id: str
    count: int = 1


@dataclass
class Squad:
    squad_id: str
    display_name: str = ""
    period: str = "mid"
    category: str = "inf1"
    min_stage: int = 1
    max_stage: int = 99
    cost: float = 0.0
    manual_cost: bool = False
    members: list[SquadMember] = field(default_factory=list)
    vehicles: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class MultiplayerEntry:
    squad_id: str
    category: str = "inf1"
    period: str = "mid"
    cost: float = 0.0
    level: str = "lvl1"
    cooldown: int = 180
    raw_options: str = ""
    raw_entry: str = ""


@dataclass
class ConquestEntry:
    squad_id: str
    category: str = "inf1"
    period: str = "mid"
    min_stage: int = 1
    max_stage: int = 99
    cost: float = 0.0
    raw_options: str = ""
    raw_entry: str = ""


@dataclass
class PeriodWeaponPool:
    period: str = "mid"
    rifles: list[str] = field(default_factory=list)
    smgs: list[str] = field(default_factory=list)
    machineguns: list[str] = field(default_factory=list)
    semi_auto_rifles: list[str] = field(default_factory=list)
    sniper_rifles: list[str] = field(default_factory=list)
    antitank_weapons: list[str] = field(default_factory=list)
    flamethrowers: list[str] = field(default_factory=list)
    pistols: list[str] = field(default_factory=list)
    other_weapons: list[str] = field(default_factory=list)


@dataclass
class Doctrine:
    doctrine_id: str
    name: str = ""
    description: str = ""
    icon: str = ""
    periods: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    squad_ids: list[str] = field(default_factory=list)
    exclusive_squad_ids: list[str] = field(default_factory=list)
    raw_entries: list[str] = field(default_factory=list)


@dataclass
class ResearchNode:
    node_id: str
    unlock_id: str
    costs: int = 1
    prerequisites: list[str] = field(default_factory=list)
    x: int = 0
    y: int = 0
    raw_entry: str = ""


@dataclass
class LocalizationEntry:
    context: str
    english: str = ""
    french: str = ""


@dataclass
class ExportOptions:
    integrate_custom_resources: bool = False
    create_backups: bool = True
    write_preview_first: bool = True


@dataclass
class FactionProject:
    version: int = PROJECT_VERSION
    sources: SourceConfig = field(default_factory=SourceConfig)
    faction: FactionInfo = field(default_factory=FactionInfo)
    breeds: list[Breed] = field(default_factory=list)
    vehicles: list[VehicleSelection] = field(default_factory=list)
    squads: list[Squad] = field(default_factory=list)
    multiplayer: list[MultiplayerEntry] = field(default_factory=list)
    conquest: list[ConquestEntry] = field(default_factory=list)
    weapon_pools: list[PeriodWeaponPool] = field(default_factory=list)
    doctrines: list[Doctrine] = field(default_factory=list)
    research: list[ResearchNode] = field(default_factory=list)
    localization: list[LocalizationEntry] = field(default_factory=list)
    manual_weapon_ammo_links: dict[str, list[str]] = field(default_factory=dict)
    resource_category_overrides: dict[str, str] = field(default_factory=dict)
    quick_multiplayer_templates: dict[str, Any] = field(default_factory=dict)
    export_options: ExportOptions = field(default_factory=ExportOptions)
    export_path: str = ""


@dataclass
class ResourceItem:
    resource_id: str
    resource_type: str
    origin_kind: OriginKind
    origin_name: str
    path: str
    priority: int
    source_path: str = ""
    dependencies: list[str] = field(default_factory=list)
    used_by: list[str] = field(default_factory=list)
    raw: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class CatalogConflict:
    resource_type: str
    resource_id: str
    candidates: list[ResourceItem]
    selected: ResourceItem


@dataclass
class Catalog:
    resources: dict[str, dict[str, ResourceItem]] = field(default_factory=dict)
    conflicts: list[CatalogConflict] = field(default_factory=list)
    weapon_ammo_index: dict[str, list[str]] = field(default_factory=dict)
    unresolved_weapon_refs: dict[str, list[str]] = field(default_factory=dict)
    source_count: int = 0

    def add(self, item: ResourceItem) -> None:
        bucket = self.resources.setdefault(item.resource_type, {})
        existing = bucket.get(item.resource_id)
        if existing is None or item.priority >= existing.priority:
            bucket[item.resource_id] = item

    def all_items(self) -> list[ResourceItem]:
        items: list[ResourceItem] = []
        for bucket in self.resources.values():
            items.extend(bucket.values())
        return sorted(items, key=lambda r: (r.resource_type, r.resource_id, -r.priority))

    def get(self, resource_type: str, resource_id: str) -> ResourceItem | None:
        return self.resources.get(resource_type, {}).get(resource_id)

    def ids(self, resource_type: str) -> list[str]:
        return sorted(self.resources.get(resource_type, {}))


@dataclass
class ValidationIssue:
    severity: Severity
    code: str
    message: str
    tab: str = ""
    field: str = ""
    path: str = ""


def project_to_dict(project: FactionProject) -> dict[str, Any]:
    return asdict(project)


def _dataclass_from_dict(cls: type[Any], data: dict[str, Any], required: dict[str, Any] | None = None) -> Any:
    allowed = {f.name for f in fields(cls)}
    kwargs = dict(required or {})
    kwargs.update({key: value for key, value in data.items() if key in allowed})
    return cls(**kwargs)


def project_from_dict(data: dict[str, Any]) -> FactionProject:
    project = FactionProject()
    project.version = int(data.get("version", PROJECT_VERSION))

    if isinstance(data.get("sources"), dict):
        sources_data = data["sources"]
        mods = [
            _dataclass_from_dict(ModSource, m, {"name": "", "path": ""})
            for m in sources_data.get("personal_mods", [])
            if isinstance(m, dict)
        ]
        project.sources = SourceConfig(
            goh_root=sources_data.get("goh_root", ""),
            vanilla_extracted_root=sources_data.get("vanilla_extracted_root", ""),
            mods_root=sources_data.get("mods_root", ""),
            personal_mods=mods,
            project_resource_root=sources_data.get("project_resource_root", ""),
            output_mode=sources_data.get("output_mode", "new_mod"),
            output_path=sources_data.get("output_path", ""),
        )
    if isinstance(data.get("faction"), dict):
        project.faction = _dataclass_from_dict(FactionInfo, data["faction"])

    project.breeds = [_breed_from_dict(b) for b in data.get("breeds", []) if isinstance(b, dict)]
    project.vehicles = [
        _dataclass_from_dict(VehicleSelection, v, {"vehicle_id": ""})
        for v in data.get("vehicles", [])
        if isinstance(v, dict)
    ]
    project.squads = [_squad_from_dict(s) for s in data.get("squads", []) if isinstance(s, dict)]
    project.multiplayer = [
        _dataclass_from_dict(MultiplayerEntry, m, {"squad_id": ""})
        for m in data.get("multiplayer", [])
        if isinstance(m, dict)
    ]
    project.conquest = [
        _dataclass_from_dict(ConquestEntry, c, {"squad_id": ""})
        for c in data.get("conquest", [])
        if isinstance(c, dict)
    ]
    project.weapon_pools = [
        _weapon_pool_from_dict(pool)
        for pool in data.get("weapon_pools", [])
        if isinstance(pool, dict)
    ]
    project.doctrines = [
        _doctrine_from_dict(doctrine)
        for doctrine in data.get("doctrines", [])
        if isinstance(doctrine, dict)
    ]
    project.research = [
        _dataclass_from_dict(ResearchNode, r, {"node_id": "", "unlock_id": ""})
        for r in data.get("research", [])
        if isinstance(r, dict)
    ]
    project.localization = [
        _dataclass_from_dict(LocalizationEntry, l, {"context": ""})
        for l in data.get("localization", [])
        if isinstance(l, dict)
    ]
    project.manual_weapon_ammo_links = dict(data.get("manual_weapon_ammo_links", {}))
    project.resource_category_overrides = dict(data.get("resource_category_overrides", {}))
    project.quick_multiplayer_templates = dict(data.get("quick_multiplayer_templates", {}))
    if isinstance(data.get("export_options"), dict):
        project.export_options = ExportOptions(**{**asdict(ExportOptions()), **data["export_options"]})
    project.export_path = data.get("export_path", "")
    return project


def _breed_from_dict(data: dict[str, Any]) -> Breed:
    inventory = [
        _dataclass_from_dict(InventoryItem, item, {"item_id": ""})
        for item in data.get("inventory", [])
        if isinstance(item, dict)
    ]
    clean = {key: value for key, value in data.items() if key != "inventory"}
    return _dataclass_from_dict(Breed, {**clean, "inventory": inventory}, {"breed_id": "", "path": ""})


def _squad_from_dict(data: dict[str, Any]) -> Squad:
    members = [
        _dataclass_from_dict(SquadMember, member, {"breed_id": ""})
        for member in data.get("members", [])
        if isinstance(member, dict)
    ]
    clean = {key: value for key, value in data.items() if key != "members"}
    return _dataclass_from_dict(Squad, {**clean, "members": members}, {"squad_id": ""})


def _weapon_pool_from_dict(data: dict[str, Any]) -> PeriodWeaponPool:
    pool = _dataclass_from_dict(PeriodWeaponPool, data)
    for field_name in (
        "rifles",
        "smgs",
        "machineguns",
        "semi_auto_rifles",
        "sniper_rifles",
        "antitank_weapons",
        "flamethrowers",
        "pistols",
        "other_weapons",
    ):
        value = getattr(pool, field_name)
        setattr(pool, field_name, [str(item) for item in value if str(item).strip()] if isinstance(value, list) else [])
    return pool


def _doctrine_from_dict(data: dict[str, Any]) -> Doctrine:
    doctrine = _dataclass_from_dict(Doctrine, data, {"doctrine_id": ""})
    for field_name in ("periods", "categories", "squad_ids", "exclusive_squad_ids", "raw_entries"):
        value = getattr(doctrine, field_name)
        setattr(doctrine, field_name, [str(item) for item in value if str(item).strip()] if isinstance(value, list) else [])
    return doctrine


def default_project_path(project: FactionProject, folder: str | Path) -> Path:
    return Path(folder) / f"{project.faction.faction_id}.gohfaction.json"
