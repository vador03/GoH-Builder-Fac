from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .breed_import import breed_from_raw, read_resource_text
from .export_rules import export_side
from .goh_parser import GoHNode, GoHParseError, parse
from .models import (
    Breed,
    Catalog,
    ConquestEntry,
    Doctrine,
    FactionProject,
    LocalizationEntry,
    MultiplayerEntry,
    ResearchNode,
    ResourceItem,
    Squad,
    SquadMember,
    VehicleSelection,
)


BREED_ID_RE = re.compile(r"^mp/(?P<faction>[^/]+)/(?P<period>[^/]+)/(?P<breed>[^/]+)$", re.IGNORECASE)
BREED_PATH_RE = re.compile(
    r"^set/breed/mp/(?P<faction>[^/]+)/(?P<period>[^/]+)/(?P<breed>[^/.]+)\.set$",
    re.IGNORECASE,
)
UNIT_FILE_RE = re.compile(r"^set/multiplayer/units/(?:conquest/|[^/]+/)?(?:inf|units)_([^/.]+)\.set$", re.IGNORECASE)
INF_FILE_RE = re.compile(r"^set/multiplayer/units/(?:conquest/|[^/]+/)?inf_([^/.]+)\.set$", re.IGNORECASE)
MEMBER_KEY_RE = re.compile(r"^(?:c(\d+)|crew\w*)$", re.IGNORECASE)
MEMBER_REF_RE = re.compile(r"\b((?:c\d+|crew\w*)\()([A-Za-z0-9_./()-]+)(:\d+(?:\.\d+)?\))", re.IGNORECASE)
D_REF_RE = re.compile(r"\bd\(([A-Za-z0-9_./()-]+)\)")
SIDE_REF_RE = re.compile(r"\bside\(([A-Za-z0-9_./()-]+)\)")
NAME_REF_RE = re.compile(r"\bname\(([A-Za-z0-9_./()-]+)\)")
FIRST_QUOTED_RE = re.compile(r'^(\{\s*)"([^"]+)"')
DOCTRINE_LOBBY_CONTEXT_RE = re.compile(r"^mp/lobby/doctrine/([^_]+)_([^_]+)_(.+)$")
VEHICLE_KEYS = {"vehicle", "cannon"}
SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_]+")
KNOWN_UNIT_OPTIONS = {"side", "period", "name", "lvl", "level", "cost", "min_stage", "max_stage", "vehicle", "cannon"}


@dataclass
class FactionImportResult:
    source_faction: str
    periods: list[str] = field(default_factory=list)
    breeds: list[Breed] = field(default_factory=list)
    squads: list[Squad] = field(default_factory=list)
    multiplayer: list[MultiplayerEntry] = field(default_factory=list)
    conquest: list[ConquestEntry] = field(default_factory=list)
    vehicles: list[VehicleSelection] = field(default_factory=list)
    doctrines: list[Doctrine] = field(default_factory=list)
    research: list[ResearchNode] = field(default_factory=list)
    localization: list[LocalizationEntry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def total_created(self) -> int:
        return (
            len(self.breeds)
            + len(self.squads)
            + len(self.multiplayer)
            + len(self.conquest)
            + len(self.vehicles)
            + len(self.doctrines)
            + len(self.research)
            + len(self.localization)
        )


@dataclass(frozen=True)
class ParsedUnitEntry:
    entry_id: str
    preset: str
    name: str
    side: str
    period: str
    category: str
    level: str
    cost: float
    min_stage: int
    max_stage: int
    members: tuple[tuple[str, int], ...]
    vehicles: tuple[str, ...]
    raw_options: str
    raw_entry: str


@dataclass(frozen=True)
class ParsedInfEntry:
    source_path: str
    source_breed_id: str
    preset: str
    side: str
    period: str
    cost: float
    raw_entry: str
    conquest: bool


def catalog_factions(catalog: Catalog) -> list[str]:
    factions: set[str] = set()
    for item in catalog.all_items():
        factions.update(_factions_from_item(item))
    return sorted(factions)


def catalog_factions_for_source(catalog: Catalog, origin_name: str = "", origin_kind: str = "Mod personnel") -> list[str]:
    factions: set[str] = set()
    for item in catalog.all_items():
        if origin_kind and item.origin_kind != origin_kind:
            continue
        if origin_name and item.origin_name != origin_name:
            continue
        factions.update(_factions_from_item(item))
    return sorted(factions)


def catalog_faction_display_name(catalog: Catalog, faction_id: str) -> str:
    army_context = f"mp/army/{faction_id}"
    for item in sorted(catalog.resources.get("localization", {}).values(), key=lambda i: i.path):
        raw = item.raw or read_resource_text(item)
        for entry in _parse_po_entries(raw):
            if entry.context == army_context:
                return entry.msgstr or entry.msgid
    return ""


def catalog_periods_for_faction(catalog: Catalog, faction_id: str) -> list[str]:
    periods: set[str] = set()
    for item in catalog.all_items():
        parts = _breed_parts(item)
        if parts and parts[0] == faction_id and parts[1]:
            periods.add(parts[1])
        period = item.metadata.get("period")
        faction = item.metadata.get("faction")
        if faction == faction_id and isinstance(period, str) and period:
            periods.add(period)
    return sorted(periods)


def import_faction_from_catalog(
    project: FactionProject,
    catalog: Catalog,
    source_faction: str,
    periods: list[str] | tuple[str, ...] | set[str] | None = None,
    preserve_ids: bool = False,
) -> FactionImportResult:
    source_faction = source_faction.strip()
    selected_periods = {period for period in periods or [] if period}
    result = FactionImportResult(source_faction=source_faction)
    if not source_faction:
        result.warnings.append("Faction source vide.")
        return result

    breed_map = _import_breeds(project, catalog, source_faction, selected_periods, result, preserve_ids)
    _import_inf_declarations(project, catalog, source_faction, selected_periods, breed_map)
    squad_map: dict[tuple[str, str], str] = {}
    _import_units(project, catalog, source_faction, selected_periods, breed_map, squad_map, result, preserve_ids)
    _import_localization(project, catalog, source_faction, selected_periods, breed_map, squad_map, result)
    _import_doctrine_definitions(project, source_faction, selected_periods, result)
    if not result.periods:
        result.periods = sorted({breed.path.split("/")[2] for breed in result.breeds if breed.path.count("/") >= 3})
    for period in result.periods:
        if period and period not in project.faction.periods:
            project.faction.periods.append(period)
    return result


def _import_breeds(
    project: FactionProject,
    catalog: Catalog,
    source_faction: str,
    selected_periods: set[str],
    result: FactionImportResult,
    preserve_ids: bool,
) -> dict[tuple[str, str], str]:
    existing_ids = {breed.breed_id for breed in project.breeds}
    existing_by_source = {
        str(breed.advanced.get("source_breed")): breed.breed_id
        for breed in project.breeds
        if breed.advanced.get("source_breed")
    }
    breed_map: dict[tuple[str, str], str] = {}

    for item in sorted(catalog.resources.get("breed", {}).values(), key=lambda i: i.resource_id):
        parts = _breed_parts(item)
        if not parts:
            continue
        faction, period, source_breed_id = parts
        if faction != source_faction:
            continue
        if selected_periods and period not in selected_periods:
            continue

        if item.resource_id in existing_by_source:
            breed_map[(period, source_breed_id)] = existing_by_source[item.resource_id]
            continue

        base_target_id = _target_id(source_breed_id, project.faction.faction_id, source_faction, preserve_ids)
        if base_target_id in existing_ids:
            breed_map[(period, source_breed_id)] = base_target_id
            continue

        target_id = _unique_id(base_target_id, existing_ids)
        raw = item.raw or read_resource_text(item)
        target_path = f"mp/{project.faction.faction_id}/{period}/{target_id}"
        breed = breed_from_raw(raw, target_id, target_path, catalog)
        breed.source_raw = raw
        breed.advanced["source_breed"] = item.resource_id
        breed.advanced["source_origin"] = f"{item.origin_kind} [{item.origin_name}]"
        breed.advanced["preserve_source_raw"] = True
        breed.advanced["imported_faction"] = source_faction
        if not breed.nationality:
            breed.nationality = project.faction.nationality
        project.breeds.append(breed)
        existing_ids.add(target_id)
        breed_map[(period, source_breed_id)] = target_id
        result.breeds.append(breed)
        if period not in result.periods:
            result.periods.append(period)

    return breed_map


def _import_inf_declarations(
    project: FactionProject,
    catalog: Catalog,
    source_faction: str,
    selected_periods: set[str],
    breed_map: dict[tuple[str, str], str],
) -> None:
    breeds_by_id = {breed.breed_id: breed for breed in project.breeds}
    for item in _inf_file_items(catalog):
        file_faction = _unit_path_faction(item.path)
        if file_faction and file_faction != source_faction:
            continue
        raw = item.raw or read_resource_text(item)
        if not raw.strip():
            continue
        for entry in _parse_inf_entries(raw, item.path):
            if entry.conquest:
                continue
            if entry.side and entry.side != source_faction and file_faction != source_faction:
                continue
            if selected_periods and entry.period not in selected_periods:
                continue
            target_breed_id = _map_breed_id_silent(breed_map, entry.period, entry.source_breed_id)
            if target_breed_id == entry.source_breed_id:
                continue
            breed = breeds_by_id.get(target_breed_id)
            if not breed:
                continue
            key = "inf_raw_entry_mp"
            cost_key = "inf_cost_mp"
            preset_key = "inf_preset_mp"
            if not breed.advanced.get(key):
                breed.advanced[key] = _remap_inf_raw_entry(
                    entry.raw_entry,
                    entry.source_path,
                    breed.path,
                    source_faction,
                    project.faction.faction_id,
                    export_side(project),
                    entry.period,
                )
            breed.advanced.setdefault(cost_key, entry.cost)
            breed.advanced.setdefault(preset_key, entry.preset)


def _import_units(
    project: FactionProject,
    catalog: Catalog,
    source_faction: str,
    selected_periods: set[str],
    breed_map: dict[tuple[str, str], str],
    squad_map: dict[tuple[str, str], str],
    result: FactionImportResult,
    preserve_ids: bool,
) -> None:
    existing_squads = {squad.squad_id for squad in project.squads}
    existing_mp = {(entry.squad_id, entry.period) for entry in project.multiplayer}
    unit_files = _unit_file_items(catalog)

    for item in unit_files:
        raw = item.raw or read_resource_text(item)
        if not raw.strip():
            continue
        conquest = "/conquest/" in item.path.lower()
        if conquest:
            continue
        file_faction = _unit_path_faction(item.path)
        for entry_index, entry in enumerate(_parse_unit_entries(raw, item.path), start=1):
            if entry.side and entry.side != source_faction and file_faction != source_faction:
                continue
            if not entry.side and file_faction and file_faction != source_faction:
                continue
            if selected_periods and entry.period not in selected_periods:
                continue
            if not entry.name:
                source_squad_id = entry.entry_id or f"{entry.preset}_{entry_index}"
            else:
                source_squad_id = entry.entry_id or entry.name
            map_key = (entry.period, source_squad_id)
            target_squad_id = squad_map.get(map_key)
            if not target_squad_id:
                base_squad_id = _target_id(source_squad_id, project.faction.faction_id, source_faction, preserve_ids)
                target_squad_id = base_squad_id if base_squad_id in existing_squads else _unique_id(base_squad_id, existing_squads)
                squad_map[map_key] = target_squad_id

            members = [
                SquadMember(_map_breed_id(breed_map, entry.period, source_breed_id, result), count)
                for source_breed_id, count in entry.members
                if count > 0
            ]
            raw_entry = _remap_raw_entry(
                entry.raw_entry,
                source_faction,
                project.faction.faction_id,
                export_side(project),
                entry.period,
                entry.name,
                source_squad_id,
                target_squad_id,
                breed_map,
            )
            if target_squad_id not in existing_squads:
                squad = Squad(
                    squad_id=target_squad_id,
                    display_name=_display_name_from_id(source_squad_id),
                    period=entry.period,
                    category=entry.category,
                    min_stage=entry.min_stage,
                    max_stage=entry.max_stage,
                    cost=entry.cost,
                    members=members,
                    vehicles=list(entry.vehicles),
                    tags=["imported_catalog", f"source:{source_faction}"],
                )
                project.squads.append(squad)
                existing_squads.add(target_squad_id)
                result.squads.append(squad)

            for vehicle_id in entry.vehicles:
                _ensure_vehicle(project, catalog, vehicle_id, entry.period, result)

            key = (target_squad_id, entry.period)
            if key not in existing_mp:
                mp = MultiplayerEntry(
                    target_squad_id,
                    category=entry.category,
                    period=entry.period,
                    cost=entry.cost,
                    level=entry.level,
                    raw_options=entry.raw_options,
                    raw_entry=raw_entry,
                )
                project.multiplayer.append(mp)
                existing_mp.add(key)
                result.multiplayer.append(mp)

            if entry.period not in result.periods:
                result.periods.append(entry.period)


def _import_localization(
    project: FactionProject,
    catalog: Catalog,
    source_faction: str,
    selected_periods: set[str],
    breed_map: dict[tuple[str, str], str],
    squad_map: dict[tuple[str, str], str],
    result: FactionImportResult,
) -> None:
    context_map = _localization_context_map(project, source_faction, breed_map, squad_map)
    pending: dict[str, LocalizationEntry] = {}
    for item in sorted(catalog.resources.get("localization", {}).values(), key=lambda i: i.path):
        raw = item.raw or read_resource_text(item)
        if not raw.strip():
            continue
        language = str(item.metadata.get("language", "") or item.path.split("/", 1)[0]).lower()
        for entry in _parse_po_entries(raw):
            if not entry.msgid and not entry.msgstr:
                continue
            target_context = _remap_localization_context(
                entry.context,
                project.faction.faction_id,
                source_faction,
                selected_periods,
                context_map,
            )
            if not target_context:
                continue
            localized = pending.setdefault(target_context, LocalizationEntry(target_context))
            if language == "fr":
                localized.french = entry.msgstr or entry.msgid or localized.french
                if entry.msgid and not localized.english:
                    localized.english = entry.msgid
            else:
                localized.english = entry.msgid or entry.msgstr or localized.english
                if entry.msgstr and not localized.french:
                    localized.french = entry.msgstr

    existing = {entry.context: entry for entry in project.localization}
    for context, imported in sorted(pending.items()):
        if not imported.english:
            imported.english = imported.french
        if not imported.french:
            imported.french = imported.english
        current = existing.get(context)
        if current:
            if imported.english and not current.english:
                current.english = imported.english
            if imported.french and not current.french:
                current.french = imported.french
            continue
        project.localization.append(imported)
        existing[context] = imported
        result.localization.append(imported)


def _import_doctrine_definitions(
    project: FactionProject,
    source_faction: str,
    selected_periods: set[str],
    result: FactionImportResult,
) -> None:
    by_id = {doctrine.doctrine_id: doctrine for doctrine in project.doctrines}
    localized_names: dict[str, str] = {}
    localized_periods: dict[str, set[str]] = {}
    context_re = re.compile(rf"^mp/lobby/doctrine/({'|'.join(('early', 'mid', 'late'))})_{re.escape(project.faction.faction_id)}_(.+)$")
    for entry in project.localization:
        match = context_re.match(entry.context)
        if not match:
            continue
        period, doctrine_id = match.group(1), match.group(2)
        if selected_periods and period not in selected_periods:
            continue
        localized_names.setdefault(doctrine_id, entry.french or entry.english)
        localized_periods.setdefault(doctrine_id, set()).add(period)

    squad_refs: dict[str, set[str]] = {}
    squad_periods: dict[str, set[str]] = {}
    for mp in project.multiplayer:
        for doctrine_ref in D_REF_RE.findall(f"{mp.raw_entry} {mp.raw_options}"):
            parsed = _parse_doctrine_ref(doctrine_ref, project.faction.faction_id, source_faction)
            if not parsed:
                continue
            period, doctrine_id = parsed
            if selected_periods and period not in selected_periods:
                continue
            squad_refs.setdefault(doctrine_id, set()).add(mp.squad_id)
            squad_periods.setdefault(doctrine_id, set()).add(period)

    all_doctrine_ids = sorted(set(localized_names) | set(localized_periods) | set(squad_refs))
    for doctrine_id in all_doctrine_ids:
        doctrine = by_id.get(doctrine_id)
        created = False
        if not doctrine:
            doctrine = Doctrine(doctrine_id, localized_names.get(doctrine_id, doctrine_id.replace("_", " ").title()))
            project.doctrines.append(doctrine)
            by_id[doctrine_id] = doctrine
            result.doctrines.append(doctrine)
            created = True
        if not doctrine.name and doctrine_id in localized_names:
            doctrine.name = localized_names[doctrine_id]
        for period in sorted(localized_periods.get(doctrine_id, set()) | squad_periods.get(doctrine_id, set())):
            if period and period not in doctrine.periods:
                doctrine.periods.append(period)
        for squad_id in sorted(squad_refs.get(doctrine_id, set())):
            if squad_id and squad_id not in doctrine.exclusive_squad_ids:
                doctrine.exclusive_squad_ids.append(squad_id)
        if created and not doctrine.categories:
            doctrine.categories = _doctrine_categories_from_squads(project, doctrine.exclusive_squad_ids)


def _parse_doctrine_ref(value: str, target_faction: str, source_faction: str) -> tuple[str, str] | None:
    parts = value.split("_", 2)
    if len(parts) != 3:
        return None
    period, faction, doctrine_id = parts
    if period not in {"early", "mid", "late"}:
        return None
    if faction not in {target_faction, source_faction}:
        return None
    return period, doctrine_id


def _doctrine_categories_from_squads(project: FactionProject, squad_ids: list[str]) -> list[str]:
    squad_by_id = {squad.squad_id: squad for squad in project.squads}
    categories: list[str] = []
    for squad_id in squad_ids:
        squad = squad_by_id.get(squad_id)
        if not squad:
            continue
        if squad.vehicles:
            value = "vehicle" if squad.category not in {"tank", "empl"} else squad.category
        elif squad.category in {"inf1", "inf2"}:
            value = "infantry"
        else:
            value = squad.category or "support"
        if value and value not in categories:
            categories.append(value)
    return categories


def _parse_inf_entries(raw: str, path: str) -> list[ParsedInfEntry]:
    try:
        root = parse(raw)
    except GoHParseError:
        return []

    entries: list[ParsedInfEntry] = []
    conquest = "/conquest/" in path.lower()
    for group in root.children:
        if group.kind != "group" or group.opener != "{":
            continue
        source_path = group.text_value(0)
        match = BREED_ID_RE.match(source_path)
        if not match:
            continue
        inf_group = _first_inf_child(group)
        if not inf_group:
            continue
        calls = _option_calls(inf_group)
        period = _first_call(calls, "period") or match.group("period") or _period_from_unit_path(path) or "mid"
        entries.append(
            ParsedInfEntry(
                source_path=source_path,
                source_breed_id=match.group("breed"),
                preset=inf_group.text_value(0),
                side=_first_call(calls, "side"),
                period=period,
                cost=_float_or_zero(_first_call(calls, "cost")),
                raw_entry=_node_text(group),
                conquest=conquest,
            )
        )
    return entries


def _first_inf_child(group: GoHNode) -> GoHNode | None:
    for child in group.children:
        if child.kind == "group" and child.opener == "(" and child.text_value(0).startswith("inf_"):
            return child
    return None


def _remap_inf_raw_entry(
    raw_entry: str,
    source_path: str,
    target_path: str,
    source_faction: str,
    target_faction: str,
    target_side: str,
    period: str,
) -> str:
    if not raw_entry.strip():
        return ""
    text = raw_entry.strip()
    text = FIRST_QUOTED_RE.sub(lambda match: f'{match.group(1)}"{target_path}"', text, count=1)
    text = text.replace(source_path, target_path)
    text = SIDE_REF_RE.sub(lambda _match: f"side({target_side})", text)
    text = re.sub(r"\bperiod\([^)]+\)", f"period({period})", text)
    text = text.replace(f"/{source_faction}/", f"/{target_faction}/")
    return text


@dataclass(frozen=True)
class ParsedPoEntry:
    context: str
    msgid: str
    msgstr: str


def _parse_po_entries(raw: str) -> list[ParsedPoEntry]:
    entries: list[ParsedPoEntry] = []
    current = {"msgctxt": "", "msgid": "", "msgstr": ""}
    active = ""

    def finish() -> None:
        if current["msgctxt"]:
            entries.append(
                ParsedPoEntry(
                    current["msgctxt"],
                    current["msgid"],
                    current["msgstr"],
                )
            )

    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("msgctxt "):
            finish()
            current = {"msgctxt": _po_unquote(stripped[len("msgctxt ") :]), "msgid": "", "msgstr": ""}
            active = "msgctxt"
            continue
        if stripped.startswith("msgid "):
            current["msgid"] = _po_unquote(stripped[len("msgid ") :])
            active = "msgid"
            continue
        if stripped.startswith("msgstr "):
            current["msgstr"] = _po_unquote(stripped[len("msgstr ") :])
            active = "msgstr"
            continue
        if stripped.startswith('"') and active:
            current[active] += _po_unquote(stripped)
    finish()
    return entries


def _po_unquote(value: str) -> str:
    value = value.strip()
    if not value.startswith('"'):
        return value
    if len(value) < 2 or not value.endswith('"'):
        return value.strip('"')
    result: list[str] = []
    inner = value[1:-1]
    index = 0
    while index < len(inner):
        char = inner[index]
        if char != "\\" or index + 1 >= len(inner):
            result.append(char)
            index += 1
            continue
        escaped = inner[index + 1]
        result.append({"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}.get(escaped, f"\\{escaped}"))
        index += 2
    return "".join(result)


def _localization_context_map(
    project: FactionProject,
    source_faction: str,
    breed_map: dict[tuple[str, str], str],
    squad_map: dict[tuple[str, str], str],
) -> dict[str, str]:
    mapping: dict[str, str] = {}
    breeds_by_id = {breed.breed_id: breed for breed in project.breeds}
    for (period, source_breed_id), target_breed_id in breed_map.items():
        target_breed = breeds_by_id.get(target_breed_id)
        target_path = target_breed.path if target_breed else f"mp/{project.faction.faction_id}/{period}/{target_breed_id}"
        mapping[f"desc/human/mp/{source_faction}/{period}/{source_breed_id}"] = f"desc/human/{target_path}"

    for (_period, source_squad_id), target_squad_id in squad_map.items():
        source_without_side = _strip_side_suffix(source_squad_id, source_faction)
        target_with_side = f"{target_squad_id}({export_side(project)})"
        mapping[f"desc/squad/{source_without_side}"] = f"desc/squad/{target_squad_id}"
        mapping[f"desc/squad/{source_without_side}({source_faction})"] = f"desc/squad/{target_with_side}"
        mapping[f"desc/squad/{source_squad_id}"] = (
            f"desc/squad/{target_with_side}" if source_squad_id != source_without_side else f"desc/squad/{target_squad_id}"
        )
    return mapping


def _remap_localization_context(
    context: str,
    target_faction: str,
    source_faction: str,
    selected_periods: set[str],
    context_map: dict[str, str],
) -> str:
    if context in context_map:
        return context_map[context]
    match = DOCTRINE_LOBBY_CONTEXT_RE.match(context)
    if match and match.group(2) == source_faction:
        period = match.group(1)
        if selected_periods and period not in selected_periods:
            return ""
        return f"mp/lobby/doctrine/{period}_{target_faction}_{match.group(3)}"
    return ""


def _strip_side_suffix(value: str, side: str) -> str:
    suffix = f"({side})"
    return value[: -len(suffix)] if value.endswith(suffix) else value


def _parse_unit_entries(raw: str, path: str) -> list[ParsedUnitEntry]:
    try:
        root = parse(raw)
    except GoHParseError:
        return []

    entries: list[ParsedUnitEntry] = []
    for index, group in enumerate(root.children, start=1):
        if group.kind != "group":
            continue
        if group.opener == "(" and _is_unit_preset(group.text_value(0)):
            parsed = _parsed_entry_from_group("", group, (), path, _node_text(group))
            if parsed:
                entries.append(parsed)
            continue
        if group.opener != "{":
            continue
        entry_id = group.text_value(0)
        unit_group = _first_unit_child(group)
        if not unit_group:
            continue
        meta_groups = tuple(
            child
            for child in group.children
            if child.kind == "group" and child.opener == "(" and child is not unit_group
        )
        parsed = _parsed_entry_from_group(entry_id or f"unit_{index}", unit_group, meta_groups, path, _node_text(group))
        if parsed:
            entries.append(parsed)
    return entries


def _import_research(
    project: FactionProject,
    catalog: Catalog,
    source_faction: str,
    squad_map: dict[tuple[str, str], str],
    result: FactionImportResult,
    existing_research: set[str],
    existing_research_nodes: set[str],
) -> None:
    item = catalog.get("research_tree", source_faction)
    if not item:
        return
    raw = item.raw or read_resource_text(item)
    if not raw.strip():
        return
    try:
        root = parse(raw)
    except GoHParseError:
        result.warnings.append(f"Arbre de recherche illisible: {source_faction}")
        return
    id_map = _research_id_map(source_faction, project.faction.faction_id, export_side(project), squad_map)
    for group in root.children:
        if group.kind != "group" or group.opener != "{":
            continue
        if group.head() in {"IconGap", "positions"}:
            continue
        parsed = _research_node_from_group(group, id_map)
        if not parsed:
            continue
        if parsed.unlock_id in existing_research or parsed.node_id in existing_research_nodes:
            continue
        project.research.append(parsed)
        existing_research.add(parsed.unlock_id)
        existing_research_nodes.add(parsed.node_id)
        result.research.append(parsed)


def _research_node_from_group(group: GoHNode, id_map: dict[str, str]) -> ResearchNode | None:
    is_tech = group.head() == "tech"
    source_id = group.text_value(1 if is_tech else 0)
    if not source_id:
        return None
    unlock_id = _remap_research_ref(source_id, id_map)
    requires = [
        _remap_research_ref(part, id_map)
        for part in _research_field(group, "requires").split()
        if part
    ]
    costs = _int_or_default(_research_field(group, "costs"), 1)
    x, y = _research_position(group)
    raw_entry = _remap_research_raw(_node_text(group), id_map, unlock_id, requires)
    return ResearchNode(unlock_id, unlock_id, costs, requires, x, y, raw_entry=raw_entry)


def _research_field(group: GoHNode, key: str) -> str:
    for index, child in enumerate(group.children[:-1]):
        if child.kind == "atom" and child.value == key:
            return group.children[index + 1].value if group.children[index + 1].kind in {"atom", "string"} else ""
    return ""


def _research_position(group: GoHNode) -> tuple[int, int]:
    for index, child in enumerate(group.children[:-2]):
        if child.kind == "atom" and child.value == "position":
            return (
                _int_or_default(group.children[index + 1].value, 0),
                _int_or_default(group.children[index + 2].value, 0),
            )
    return 0, 0


def _research_id_map(
    source_faction: str,
    target_faction: str,
    target_side: str,
    squad_map: dict[tuple[str, str], str],
) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for (_period, source_id), target_id in squad_map.items():
        mapping[source_id] = target_id
        mapping[f"{source_id}({source_faction})"] = f"{target_id}({target_side})"
    return mapping


def _remap_research_ref(value: str, id_map: dict[str, str]) -> str:
    return id_map.get(value, value)


def _remap_research_raw(raw: str, id_map: dict[str, str], unlock_id: str, requires: list[str]) -> str:
    text = raw
    for source_id, target_id in sorted(id_map.items(), key=lambda item: len(item[0]), reverse=True):
        text = _replace_research_token(text, source_id, target_id)
    text = re.sub(r'requires\("([^"]*)"\)', f'requires("{" ".join(requires)}")', text)
    return text


def _replace_research_token(text: str, source_id: str, target_id: str) -> str:
    pattern = r"(?<![A-Za-z0-9_])" + re.escape(source_id) + r"(?![A-Za-z0-9_])"
    return re.sub(pattern, target_id, text)


def _parsed_entry_from_group(
    entry_id: str,
    group: GoHNode,
    meta_groups: tuple[GoHNode, ...],
    path: str,
    raw_entry: str,
) -> ParsedUnitEntry | None:
    preset = group.text_value(0)
    if not _is_unit_preset(preset):
        return None
    calls = _option_calls(group)
    meta_calls = [call for meta in meta_groups for call in _option_calls(meta)]
    doctrine_meta = next((meta for meta in meta_groups if meta.text_value(0).startswith("doctrine_")), None)
    category = "doctrine" if doctrine_meta else (_first_call(calls, "category") or _category_from_unit_path(path))
    level = doctrine_meta.text_value(0) if doctrine_meta else (_first_call(calls, "lvl") or _first_call(calls, "level") or "lvl1")
    return ParsedUnitEntry(
        entry_id=entry_id,
        preset=preset,
        name=_first_call(calls, "name"),
        side=_first_call(calls, "side"),
        period=_first_call(calls, "period") or _period_from_unit_path(path) or "mid",
        category=category,
        level=level,
        cost=_float_or_zero(_first_call(meta_calls, "cost") or _first_call(calls, "cost")),
        min_stage=_int_or_default(_first_call(calls, "min_stage"), 1),
        max_stage=_int_or_default(_first_call(calls, "max_stage"), 99),
        members=tuple(_member_calls(calls)),
        vehicles=tuple(_vehicle_calls(calls)),
        raw_options=_raw_options(calls + meta_calls),
        raw_entry=raw_entry,
    )


def _option_calls(group: GoHNode) -> list[tuple[str, list[str], str]]:
    calls: list[tuple[str, list[str], str]] = []
    index = 1
    while index < len(group.children) - 1:
        key_node = group.children[index]
        value_node = group.children[index + 1]
        if key_node.kind == "atom" and value_node.kind == "group" and value_node.opener == "(":
            values = [child.value for child in value_node.children if child.kind in {"atom", "string"}]
            text = f"{key_node.value}(" + _children_text(value_node.children) + ")"
            calls.append((key_node.value, values, text))
            index += 2
            continue
        index += 1
    return calls


def _member_calls(calls: list[tuple[str, list[str], str]]) -> list[tuple[str, int]]:
    members: list[tuple[int, str, int]] = []
    fallback_index = 100
    for key, values, _text in calls:
        match = MEMBER_KEY_RE.match(key)
        if not match or not values:
            continue
        member_text = values[0]
        breed_id, count = _split_member(member_text)
        index_text = match.group(1)
        index = int(index_text) if index_text else fallback_index
        fallback_index += 1
        members.append((index, breed_id, count))
    return [(breed_id, count) for _index, breed_id, count in sorted(members)]


def _vehicle_calls(calls: list[tuple[str, list[str], str]]) -> list[str]:
    vehicles: list[str] = []
    for key, values, _text in calls:
        if not values:
            continue
        if key in VEHICLE_KEYS or key.startswith("vehicle") or key.startswith("cannon"):
            vehicles.append(values[0])
    return vehicles


def _split_member(value: str) -> tuple[str, int]:
    if ":" not in value:
        return value, 1
    breed_id, count_text = value.rsplit(":", 1)
    try:
        count = max(1, int(float(count_text)))
    except ValueError:
        count = 1
    return breed_id, count


def _first_call(calls: list[tuple[str, list[str], str]], key: str) -> str:
    for call_key, values, _text in calls:
        if call_key == key and values:
            return values[0]
    return ""


def _all_calls(calls: list[tuple[str, list[str], str]], key: str) -> list[str]:
    return [values[0] for call_key, values, _text in calls if call_key == key and values]


def _raw_options(calls: list[tuple[str, list[str], str]]) -> str:
    preserved: list[str] = []
    for key, _values, text in calls:
        if key in KNOWN_UNIT_OPTIONS or MEMBER_KEY_RE.match(key):
            continue
        preserved.append(text)
    return " ".join(preserved)


def _is_unit_preset(value: str) -> bool:
    return value.startswith("squad_") or value.startswith("towed_gun")


def _first_unit_child(group: GoHNode) -> GoHNode | None:
    for child in group.children:
        if child.kind == "group" and child.opener == "(" and _is_unit_preset(child.text_value(0)):
            return child
    return None


def _remap_raw_entry(
    raw_entry: str,
    source_faction: str,
    target_faction: str,
    target_side: str,
    period: str,
    source_name: str,
    source_entry_id: str,
    target_entry_id: str,
    breed_map: dict[tuple[str, str], str],
) -> str:
    if not raw_entry.strip():
        return ""
    text = raw_entry.strip()
    text = FIRST_QUOTED_RE.sub(lambda match: f'{match.group(1)}"{target_entry_id}"', text, count=1)
    text = SIDE_REF_RE.sub(lambda _match: f"side({target_side})", text)
    if source_name:
        text = NAME_REF_RE.sub(lambda match: f"name({target_entry_id})" if match.group(1) == source_name else match.group(0), text)
    text = D_REF_RE.sub(lambda match: f"d({_remap_doctrine_id(match.group(1), source_faction, target_faction)})", text)

    def member_replace(match: re.Match[str]) -> str:
        source_breed_id = match.group(2)
        target_breed_id = _map_breed_id_silent(breed_map, period, source_breed_id)
        return f"{match.group(1)}{target_breed_id}{match.group(3)}"

    text = MEMBER_REF_RE.sub(member_replace, text)
    if source_entry_id and source_entry_id != target_entry_id:
        text = text.replace(source_entry_id, target_entry_id)
    text = text.replace(f"_{source_faction}_", f"_{target_faction}_")
    return text


def _remap_doctrine_id(value: str, source_faction: str, target_faction: str) -> str:
    return value.replace(f"_{source_faction}_", f"_{target_faction}_")


def _node_text(node: GoHNode) -> str:
    if node.kind == "atom":
        return _format_value(node.value)
    if node.kind == "string":
        return '"' + node.value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if node.kind == "group":
        return node.opener + _children_text(node.children) + node.closer
    return ""


def _children_text(children: list[GoHNode]) -> str:
    parts: list[str] = []
    index = 0
    while index < len(children):
        child = children[index]
        if (
            index + 1 < len(children)
            and child.kind in {"atom", "string"}
            and children[index + 1].kind == "group"
            and children[index + 1].opener == "("
        ):
            parts.append(_node_text(child) + _node_text(children[index + 1]))
            index += 2
            continue
        parts.append(_node_text(child))
        index += 1
    return " ".join(part for part in parts if part)


def _format_value(value: str) -> str:
    if not value or any(char.isspace() for char in value) or any(char in value for char in '"(){}'):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return value


def _unit_file_items(catalog: Catalog) -> list[ResourceItem]:
    by_source: dict[str, ResourceItem] = {}
    for item in catalog.all_items():
        if item.resource_type not in {"unit", "squad", "preset"}:
            continue
        if not item.path.lower().startswith("set/multiplayer/units/"):
            continue
        key = item.source_path or item.path
        by_source.setdefault(key, item)
    return sorted(by_source.values(), key=lambda item: item.path)


def _inf_file_items(catalog: Catalog) -> list[ResourceItem]:
    by_source: dict[str, ResourceItem] = {}
    for item in catalog.all_items():
        if item.resource_type not in {"unit", "squad", "preset"}:
            continue
        if not INF_FILE_RE.match(item.path):
            continue
        key = item.source_path or item.path
        by_source.setdefault(key, item)
    return sorted(by_source.values(), key=lambda item: item.path)


def _breed_parts(item: ResourceItem) -> tuple[str, str, str] | None:
    match = BREED_ID_RE.match(item.resource_id)
    if match:
        return match.group("faction"), match.group("period"), match.group("breed")
    match = BREED_PATH_RE.match(item.path)
    if match:
        return match.group("faction"), match.group("period"), match.group("breed")
    return None


def _map_breed_id(
    breed_map: dict[tuple[str, str], str],
    period: str,
    source_breed_id: str,
    result: FactionImportResult,
) -> str:
    mapped = breed_map.get((period, source_breed_id))
    if mapped:
        return mapped
    for (_period, breed_id), target in breed_map.items():
        if breed_id == source_breed_id:
            return target
    result.warnings.append(f"Breed source absent dans le catalogue: {source_breed_id}")
    return source_breed_id


def _map_breed_id_silent(
    breed_map: dict[tuple[str, str], str],
    period: str,
    source_breed_id: str,
) -> str:
    mapped = breed_map.get((period, source_breed_id))
    if mapped:
        return mapped
    for (_period, breed_id), target in breed_map.items():
        if breed_id == source_breed_id:
            return target
    return source_breed_id


def _ensure_vehicle(
    project: FactionProject,
    catalog: Catalog,
    vehicle_id: str,
    period: str,
    result: FactionImportResult,
) -> None:
    if not vehicle_id or any(vehicle.vehicle_id == vehicle_id for vehicle in project.vehicles):
        return
    item = catalog.get("vehicle", vehicle_id)
    crew_count = _int_or_default(str(item.metadata.get("crew_count", "")), 0) if item else 0
    vehicle = VehicleSelection(
        vehicle_id=vehicle_id,
        source=item.origin_name if item else "",
        mode="dependency",
        category=str(item.metadata.get("category", "")) if item else "",
        period=period,
        role=str(item.metadata.get("role", "")) if item else "",
        crew_count=crew_count,
        commander_count=1 if crew_count > 1 else 0,
    )
    project.vehicles.append(vehicle)
    result.vehicles.append(vehicle)


def _target_id(source_id: str, target_faction: str, source_faction: str, preserve_ids: bool = False) -> str:
    source_id = _strip_side_suffix(source_id.strip(), source_faction)
    clean = SAFE_ID_RE.sub("_", source_id).strip("_") or "imported"
    if preserve_ids:
        return clean
    clean = clean.replace(f"_{source_faction}_", "_")
    if clean.startswith(f"{source_faction}_"):
        clean = clean[len(source_faction) + 1 :]
    if clean.endswith(f"_{source_faction}"):
        clean = clean[: -(len(source_faction) + 1)]
    if clean.startswith(f"{target_faction}_"):
        return clean
    return f"{target_faction}_{clean}"


def _unique_id(base: str, existing: set[str]) -> str:
    candidate = base
    index = 2
    while candidate in existing:
        candidate = f"{base}_{index}"
        index += 1
    return candidate


def _display_name_from_id(value: str) -> str:
    return value.replace("_", " ").title()


def _period_from_unit_path(path: str) -> str:
    parts = PurePosixPath(path).parts
    if len(parts) >= 4 and parts[0] == "set" and parts[1] == "multiplayer" and parts[2] == "units":
        if parts[3] != "conquest":
            return parts[3]
    return ""


def _unit_path_faction(path: str) -> str:
    match = UNIT_FILE_RE.match(path)
    return match.group(1) if match else ""


def _factions_from_item(item: ResourceItem) -> set[str]:
    factions: set[str] = set()
    faction = str(item.metadata.get("faction", "")).strip()
    if faction and item.resource_type in {"breed", "unit", "squad", "army"}:
        factions.add(faction)
    parts = _breed_parts(item)
    if parts:
        factions.add(parts[0])
    match = UNIT_FILE_RE.match(item.path)
    if match:
        factions.add(match.group(1))
    if item.resource_type == "army" and item.resource_id:
        factions.add(item.resource_id)
    return factions


def _category_from_unit_path(path: str) -> str:
    name = PurePosixPath(path).name.lower()
    if name.startswith("inf_"):
        return "inf1"
    return "inf1"


def _float_or_zero(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        return 0.0


def _int_or_default(value: str, default: int) -> int:
    try:
        return int(float(value))
    except ValueError:
        return default
