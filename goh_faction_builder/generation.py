from __future__ import annotations

import difflib
import re
import shutil
import zipfile
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path, PurePosixPath

from .breed_import import read_resource_text
from .export_rules import export_side
from .models import (
    Breed,
    Catalog,
    ConquestEntry,
    FactionProject,
    InventoryItem,
    LocalizationEntry,
    MultiplayerEntry,
    ResearchNode,
    ResourceItem,
    Squad,
    VALID_PERIODS,
)
from .periods import period_from_breed_path, set_breed_path_period


VISUAL_SUFFIXES = {".dds", ".tga", ".png"}
CUSTOM_ARMY_ID_PREFERRED_START = 20
CUSTOM_ARMY_ID_FALLBACK_START = 20
CUSTOM_ARMY_ID_MAX = 99
KNOWN_STOCK_ARMY_IDS = {
    "ger",
    "rus",
    "fin",
    "usa",
    "eng",
    "fra",
    "ita",
    "hun",
    "pol",
    "jap",
    "uk",
    "usaf",
    "axis",
    "allies",
    "enus",
    "usuk",
    "frabri",
    "gerita",
    "itahun",
    "ost",
}
ABILITY_INC = "\n".join(
    [
        '(include "/set/breed/presets/perks/specialties.inc")',
        '(include "/set/breed/presets/perks/veterancy.inc")',
        "",
    ]
)


@dataclass
class ExportPlan:
    files: dict[str, str]
    warnings: list[str]
    binary_files: dict[str, bytes] = field(default_factory=dict)


@dataclass
class ExportResult:
    output_dir: Path
    files_written: list[Path]
    backup_dir: Path | None
    warnings: list[str]


def build_export_plan(project: FactionProject, catalog: Catalog | None = None) -> ExportPlan:
    files: dict[str, str] = {}
    binary_files: dict[str, bytes] = {}
    warnings: list[str] = []
    faction_id = project.faction.faction_id

    mod_info = mod_info_for_export(project, warnings)
    if mod_info is not None:
        files["mod.info"] = mod_info

    for period in _multiplayer_export_periods(project):
        for breed in _breeds_for_inf_file(project, period, conquest=False):
            path = _breed_path_for_period(project, breed, period, conquest=False)
            files[f"resource/set/breed/{path}.set"] = generate_breed_file(breed)
            ability_path = PurePosixPath("resource/set/breed") / PurePosixPath(path).parent / "ability.inc"
            files.setdefault(ability_path.as_posix(), ABILITY_INC)

    files[f"resource/set/multiplayer/armies/{faction_id}.set"] = generate_army_file(project, catalog)
    for path, text in generate_multiplayer_preset_files(catalog).items():
        files[f"resource/{path}"] = text
    files["resource/set/multiplayer/games/presets/alliances_generic.inc"] = generate_alliances_file(project, catalog)
    for path, text in generate_multiplayer_game_files(catalog).items():
        files[f"resource/{path}"] = text

    for period in _multiplayer_export_periods(project):
        files[f"resource/set/multiplayer/units/{period}/inf_{faction_id}.set"] = generate_inf_file(project, period, conquest=False)
        files[f"resource/set/multiplayer/units/{period}/units_{faction_id}.set"] = generate_units_file(project, period, conquest=False)
        files[f"resource/set/multiplayer/units/roster_{period}.set"] = generate_roster_file(project, period, conquest=False, catalog=catalog)
        files[f"resource/set/multiplayer/units/only_roster_{period}.set"] = generate_only_roster_file(period, conquest=False, catalog=catalog)
    for path, text in generate_unit_settings_files(catalog).items():
        files[f"resource/{path}"] = text
    files["resource/set/multiplayer/units/common.set"] = generate_units_common_file(project, catalog)

    loc_files = generate_localization_files(project)
    files.update(loc_files)

    if catalog:
        for vehicle in project.vehicles:
            item = catalog.get("vehicle", vehicle.vehicle_id)
            if not item:
                warnings.append(f"Vehicule introuvable dans le catalogue: {vehicle.vehicle_id}")
        integrated_items, missing = collect_integrated_vehicle_resources(project, catalog)
        for item in integrated_items:
            rel = output_path_for_resource(item)
            if rel in files:
                warnings.append(f"Ressource non copiee car un fichier genere existe deja: {rel}")
                continue
            try:
                binary_files[rel] = read_resource_bytes(item)
            except Exception as exc:
                warnings.append(f"Ressource illisible {item.path}: {exc}")
        for message in missing:
            warnings.append(message)
        visual_items, missing_visuals = collect_visual_resources(project, catalog)
        for item in visual_items:
            rel = output_path_for_resource(item)
            if rel in files or rel in binary_files:
                continue
            try:
                binary_files[rel] = read_resource_bytes(item)
            except Exception as exc:
                warnings.append(f"Ressource visuelle illisible {item.path}: {exc}")
        for message in missing_visuals:
            warnings.append(message)

    return ExportPlan(files=files, warnings=warnings, binary_files=binary_files)


def export_project(project: FactionProject, output_dir: str | Path, catalog: Catalog | None = None) -> ExportResult:
    output = Path(output_dir)
    plan = build_export_plan(project, catalog)
    backup_dir: Path | None = None
    export_rels = sorted(set(plan.files) | set(plan.binary_files))
    existing = [output / rel for rel in export_rels if (output / rel).exists()]
    if existing and project.export_options.create_backups:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = output / "_gohfb_backups" / stamp
        for old in existing:
            target = backup_dir / old.relative_to(output)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, target)

    written: list[Path] = []
    for rel, content in plan.files.items():
        target = output / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        written.append(target)
    for rel, content in plan.binary_files.items():
        target = output / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        written.append(target)
    return ExportResult(output, written, backup_dir, plan.warnings)


def collect_integrated_vehicle_resources(project: FactionProject, catalog: Catalog) -> tuple[list[ResourceItem], list[str]]:
    path_index = {item.path.lower(): item for item in catalog.all_items()}
    selected: dict[str, ResourceItem] = {}
    missing: list[str] = []
    seen_missing: set[tuple[str, str]] = set()

    for vehicle in project.vehicles:
        if vehicle.mode != "integrate":
            continue
        seed = catalog.get("vehicle", vehicle.vehicle_id)
        if not seed or not _copyable_origin(seed):
            continue
        queue = [seed]
        vehicle_dir = _parent_prefix(seed.path)
        for candidate in path_index.values():
            if (
                _same_origin(seed, candidate)
                and candidate.path.lower().startswith(vehicle_dir)
                and _copyable_origin(candidate)
            ):
                queue.append(candidate)

        while queue:
            item = queue.pop(0)
            key = item.path.lower()
            if key in selected or not _copyable_origin(item):
                continue
            selected[key] = item
            for dependency in item.dependencies:
                dependency_item = _resolve_dependency(item.path, dependency, path_index)
                if dependency_item:
                    if _copyable_origin(dependency_item):
                        queue.append(dependency_item)
                    continue
                if _dependency_needs_resolution(dependency):
                    missing_key = (vehicle.vehicle_id, dependency)
                    if missing_key not in seen_missing:
                        seen_missing.add(missing_key)
                        missing.append(f"Dependance introuvable pour {vehicle.vehicle_id}: {dependency}")

    return sorted(selected.values(), key=lambda item: item.path.lower()), missing


def collect_visual_resources(project: FactionProject, catalog: Catalog) -> tuple[list[ResourceItem], list[str]]:
    path_index = {
        item.path.lower(): item
        for item in catalog.resources.get("asset", {}).values()
        if PurePosixPath(item.path).suffix.lower() in VISUAL_SUFFIXES
    }
    selected: dict[str, ResourceItem] = {}
    missing: list[str] = []
    for ref in _project_visual_refs(project):
        if not _is_explicit_visual_ref(ref):
            continue
        matches = _resolve_visual_ref(ref, path_index)
        if matches:
            for item in matches:
                if _copyable_origin(item):
                    selected[item.path.lower()] = item
        else:
            missing.append(f"Ressource visuelle introuvable: {ref}")
    return sorted(selected.values(), key=lambda item: item.path.lower()), sorted(set(missing))


def output_path_for_resource(item: ResourceItem) -> str:
    path = _normalize_resource_ref(item.path)
    if path.lower().startswith(("default/", "fr/")):
        return f"localizations/{path}"
    return f"resource/{path}"


def read_resource_bytes(item: ResourceItem) -> bytes:
    if "!" in item.source_path:
        archive_path, inner_path = item.source_path.split("!", 1)
        with zipfile.ZipFile(archive_path) as archive:
            return archive.read(inner_path)
    return Path(item.source_path).read_bytes()


def _project_visual_refs(project: FactionProject) -> list[str]:
    refs = [project.faction.icon, *project.faction.portraits]
    for breed in project.breeds:
        refs.extend([breed.portrait, breed.icon])
    return [ref for ref in refs if ref]


def _is_explicit_visual_ref(ref: str) -> bool:
    normalized = _normalize_resource_ref(ref)
    return "/" in normalized or PurePosixPath(normalized).suffix.lower() in VISUAL_SUFFIXES


def _resolve_visual_ref(ref: str, path_index: dict[str, ResourceItem]) -> list[ResourceItem]:
    normalized = _normalize_resource_ref(ref).lower()
    candidates = [normalized]
    suffix = PurePosixPath(normalized).suffix.lower()
    if suffix not in VISUAL_SUFFIXES:
        candidates.extend(f"{normalized}{ext}" for ext in VISUAL_SUFFIXES)
        for index in range(4):
            candidates.extend(f"{normalized}_{index:02d}{ext}" for ext in VISUAL_SUFFIXES)
    matches: dict[str, ResourceItem] = {}
    for candidate in candidates:
        item = path_index.get(candidate)
        if item:
            matches[item.path.lower()] = item
    if matches:
        return sorted(matches.values(), key=lambda item: item.path.lower())
    name = PurePosixPath(normalized).name
    suffix_matches = [
        item
        for path, item in path_index.items()
        if path.endswith(f"/{name}") or PurePosixPath(path).stem.lower() == name
    ]
    if len(suffix_matches) == 1:
        return suffix_matches
    return []


def preview_diff(existing_text: str, new_text: str, fromfile: str = "existant", tofile: str = "nouveau") -> str:
    return "\n".join(
        difflib.unified_diff(
            existing_text.splitlines(),
            new_text.splitlines(),
            fromfile=fromfile,
            tofile=tofile,
            lineterm="",
        )
    )


def generate_mod_info(project: FactionProject) -> str:
    name = project.faction.display_name or project.faction.faction_id
    desc = project.faction.description or f"Faction generee par GoH Faction Builder: {name}"
    return "\n".join(
        [
            "{mod",
            f'\t{{name "{_escape(name)}"}}',
            f'\t{{desc "{_escape(desc)}"}}',
            '\t{tags "mod gameplay faction"}',
            '\t{minGameVersion "1.000"}',
            '\t{maxGameVersion "9.999"}',
            "}",
            "",
        ]
    )


def mod_info_for_export(project: FactionProject, warnings: list[str] | None = None) -> str | None:
    if project.sources.output_mode == "new_mod":
        return generate_mod_info(project)
    output_path = project.sources.output_path
    if not output_path:
        return None
    mod_info_path = Path(output_path) / "mod.info"
    if not mod_info_path.exists():
        if warnings is not None:
            warnings.append("mod.info absent dans le mod existant; un mod.info compatible sera cree.")
        return generate_mod_info(project)
    try:
        original = mod_info_path.read_text(encoding="utf-8")
    except OSError as exc:
        if warnings is not None:
            warnings.append(f"mod.info existant illisible: {exc}")
        return None
    fixed = ensure_mod_info_game_version(original)
    if fixed != original and warnings is not None:
        warnings.append("mod.info existant ajuste: minGameVersion 1.000, maxGameVersion 9.999.")
    return fixed if fixed != original else None


def ensure_mod_info_game_version(text: str) -> str:
    if not text.strip():
        return text
    result = _set_mod_info_version_field(text.rstrip(), "minGameVersion", "1.000")
    result = _set_mod_info_version_field(result, "maxGameVersion", "9.999")
    return result.rstrip() + "\n"


def _set_mod_info_version_field(text: str, field_name: str, value: str) -> str:
    pattern = re.compile(rf'(?m)^(\s*)\{{{re.escape(field_name)}\s+"[^"]*"\}}')
    replacement = rf'\1{{{field_name} "{value}"}}'
    if pattern.search(text):
        return pattern.sub(replacement, text, count=1)
    insert = text.rfind("}")
    line = f'\t{{{field_name} "{value}"}}'
    if insert >= 0:
        return text[:insert].rstrip() + "\n" + line + "\n" + text[insert:].lstrip()
    return text.rstrip() + "\n" + line


def generate_army_file(project: FactionProject, catalog: Catalog | None = None) -> str:
    faction = project.faction
    icon = faction.icon or f"/interface/pages/multi/flag_{faction.reference_faction}"
    army_id = _army_id_for_project(project, catalog)
    return "\n".join(
        [
            "{army",
            f"\t{{id {army_id}}}",
            f'\t{{title "mp/army/{_escape(faction.faction_id)}"}}',
            f'\t{{icon "{_escape(icon)}"}}',
            "}",
            "",
        ]
    )


def generate_alliances_file(project: FactionProject, catalog: Catalog | None = None) -> str:
    source_path = "set/multiplayer/games/presets/alliances_generic.inc"
    raw = _catalog_resource_text(catalog, "preset_support", source_path)
    text = raw.strip() if raw.strip() else _minimal_alliances_file()
    alliance = _alliance_for_project(project)
    text = _append_army_to_alliance(text, project.faction.faction_id, alliance)
    other_alliance = "Axis" if alliance == "Allies" else "Allies"
    return _append_army_to_alliance(text, project.faction.faction_id, other_alliance) + "\n"


def generate_multiplayer_game_files(catalog: Catalog | None = None) -> dict[str, str]:
    if not catalog:
        return {}
    files: dict[str, str] = {}
    for path, item in sorted(catalog.resources.get("game_support", {}).items()):
        raw = item.raw or read_resource_text(item)
        if 'alliances_generic.inc' not in raw:
            continue
        files[path] = raw.rstrip() + "\n"
    return files


def generate_multiplayer_preset_files(catalog: Catalog | None = None) -> dict[str, str]:
    if not catalog:
        return {}
    files: dict[str, str] = {}
    for path, item in sorted(catalog.resources.get("preset_support", {}).items()):
        if not path.startswith("set/multiplayer/games/presets/"):
            continue
        raw = item.raw or read_resource_text(item)
        files[path] = raw.rstrip() + "\n"
    return files


def generate_breed_file(breed: Breed) -> str:
    if breed.source_raw and breed.advanced.get("preserve_source_raw"):
        return breed.source_raw.rstrip() + "\n"
    lines = ["{breed"]
    lines.append(f"\t{{behaviour {breed.behaviour or 'soldier'}}}")
    if breed.skin:
        lines.append(f'\t{{skin "{_escape(breed.skin)}"}}')
    if breed.portrait:
        lines.append(f'\t{{portrait "{_escape(breed.portrait)}"}}')
    lines.append(f'\t{{icon "{_escape(breed.icon or "rifle")}"}}')
    lines.append(f"\t{{icon_priority {int(breed.icon_priority)}}}")
    if breed.tags:
        lines.append(f'\t{{tags "{_escape(" ".join(breed.tags))}"}}')
    if breed.nationality:
        lines.append(f"\t{{nationality {breed.nationality}}}")
    if breed.helmet or breed.armor:
        lines.append("\t{armors")
        if breed.helmet:
            lines.append(f"\t\t{{head {breed.helmet}}}")
        if breed.armor:
            lines.append(f"\t\t{{body {breed.armor}}}")
        lines.append("\t}")
    lines.append("\t{perks")
    lines.append('\t\t(include "ability.inc")')
    for perk in breed.perks:
        lines.append(f'\t\t("{_escape(perk)}")')
    lines.append("\t}")
    lines.append("\t{veterancy")
    lines.append('\t\t(include "ability.inc")')
    for vet in breed.veterancy or ["veterancy_lvl_0"]:
        lines.append(f'\t\t("{_escape(vet)}")')
    lines.append("\t}")
    lines.append("\t{inventory")
    for item in breed.inventory:
        lines.append("\t\t" + generate_inventory_item(item))
    lines.append(f"\t\t{{in_hands {int(breed.in_hands)}}}")
    lines.append("\t}")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def generate_inventory_item(item: InventoryItem) -> str:
    if item.filled:
        return f'{{item "{_escape(item.item_id)}" filled}}'
    if item.secondary_quantity is not None:
        return f'{{item "{_escape(item.item_id)}" {_num(item.quantity)} {_num(item.secondary_quantity)}}}'
    if item.quantity != 1:
        return f'{{item "{_escape(item.item_id)}" {_num(item.quantity)}}}'
    return f'{{item "{_escape(item.item_id)}"}}'


def generate_inf_file(project: FactionProject, period: str, conquest: bool) -> str:
    faction = project.faction
    side = export_side(project)
    lines = [
        "; Generated by GoH Faction Builder",
        "; Breed declarations. Syntax based on Vanilla inf_*.set files.",
        "",
    ]
    seen_paths: set[str] = set()
    for breed in _breeds_for_inf_file(project, period, conquest):
        path = _breed_path_for_period(project, breed, period, conquest)
        if path in seen_paths:
            continue
        seen_paths.add(path)
        cost = _breed_cost(project, breed.breed_id)
        options = f"side({side}) cost({_num(cost)})"
        if not conquest:
            options = f"side({side}) period({period}) cost({_num(cost)})"
            raw_entry = str(breed.advanced.get("inf_raw_entry_mp", "")).strip()
        else:
            raw_entry = str(breed.advanced.get("inf_raw_entry_conquest", "")).strip()
        if raw_entry:
            lines.append(_adapt_inf_raw_entry(raw_entry, path, side, period, conquest))
        else:
            lines.append(f'{{"{path}"\t("inf_tier2" {options})}}')
    lines.append("")
    return "\n".join(lines)


def generate_units_file(project: FactionProject, period: str, conquest: bool) -> str:
    lines = [
        "; Generated by GoH Faction Builder",
        "; Squad entries follow Vanilla squad_withXtypes(_conquest) style.",
        "",
    ]
    entries: list[MultiplayerEntry | ConquestEntry]
    entries = project.conquest if conquest else _multiplayer_entries_for_period(project, period)
    if not conquest:
        doctrine_text = generate_doctrine_entries(project, period)
        if doctrine_text:
            lines.append(doctrine_text)
    for entry in entries:
        squad = _squad(project, entry.squad_id)
        if not squad:
            continue
        if conquest:
            assert isinstance(entry, ConquestEntry)
            lines.append(generate_squad_entry(project, squad, conquest=True, conquest_entry=entry))
        else:
            assert isinstance(entry, MultiplayerEntry)
            lines.append(generate_squad_entry(project, squad, conquest=False, multiplayer_entry=entry))
    lines.append("")
    return "\n".join(lines)


def generate_doctrine_entries(project: FactionProject, period: str) -> str:
    squads = _doctrine_source_squads(project, period)
    if not squads:
        return ""
    lines = [
        "; Auto-generated doctrine unlocks required by the skirmish lobby.",
        "",
    ]
    doctrines = _doctrine_definitions(project, period, squads)
    for index, (doctrine_id, explicit_squads) in enumerate(doctrines):
        selected_squads = explicit_squads or [squads[index % len(squads)]]
        for squad_index, squad in enumerate(selected_squads):
            lines.append(_generate_doctrine_entry(project, squad, period, doctrine_id, index + squad_index))
    return "\n".join(lines)


def _doctrine_definitions(project: FactionProject, period: str, source_squads: list[Squad]) -> list[tuple[str, list[Squad]]]:
    if not project.doctrines:
        return [(doctrine_id, []) for doctrine_id in _default_doctrine_names()]
    squad_by_id = {squad.squad_id: squad for squad in project.squads}
    definitions: list[tuple[str, list[Squad]]] = []
    for doctrine in project.doctrines:
        if doctrine.periods and period not in doctrine.periods:
            continue
        squad_ids = [*doctrine.squad_ids, *doctrine.exclusive_squad_ids]
        squads = [squad_by_id[squad_id] for squad_id in squad_ids if squad_id in squad_by_id]
        if not squads and doctrine.categories:
            squads = _squads_matching_doctrine_categories(source_squads, doctrine.categories)
        definitions.append((doctrine.doctrine_id, squads))
    return definitions or [(doctrine_id, []) for doctrine_id in _default_doctrine_names()]


def _doctrine_source_squads(project: FactionProject, period: str) -> list[Squad]:
    entries = _multiplayer_entries_for_period(project, period)
    ordered_ids = [entry.squad_id for entry in entries]
    by_id = {squad.squad_id: squad for squad in project.squads}
    squads = [
        by_id[squad_id]
        for squad_id in ordered_ids
        if squad_id in by_id and by_id[squad_id].members
    ]
    if squads:
        return squads
    return [squad for squad in project.squads if squad.members]


def _squads_matching_doctrine_categories(squads: list[Squad], categories: list[str]) -> list[Squad]:
    normalized_categories = {_normalize_doctrine_category(category) for category in categories if category}
    if not normalized_categories:
        return []
    return [
        squad
        for squad in squads
        if _squad_matches_doctrine_categories(squad, normalized_categories)
    ]


def _normalize_doctrine_category(category: str) -> str:
    value = category.strip().lower()
    aliases = {
        "inf": "infantry",
        "infanterie": "infantry",
        "support infantry": "support",
        "soutien": "support",
        "reconnaissance": "recon",
        "vehicles": "vehicle",
        "vehicule": "vehicle",
        "vehicules": "vehicle",
        "chars": "tank",
        "tanks": "tank",
        "artillerie": "artillery",
        "emplacement": "empl",
        "emplacements": "empl",
    }
    return aliases.get(value, value)


def _squad_matches_doctrine_categories(squad: Squad, categories: set[str]) -> bool:
    squad_category = (squad.category or "").lower()
    tags = {tag.lower() for tag in squad.tags}
    if "infantry" in categories and (squad_category in {"inf1", "inf2"} or "infantry" in tags):
        return True
    if "support" in categories and (squad_category == "support" or "support" in tags):
        return True
    if "recon" in categories and (squad_category == "recon" or "recon" in tags):
        return True
    if "tank" in categories and (squad_category in {"tank", "tanks"} or "tank" in tags):
        return True
    if "vehicle" in categories and (squad.vehicles or squad_category in {"vehicle", "vehicles", "tank", "tanks", "empl"}):
        return True
    if "artillery" in categories and (squad_category in {"empl", "artillery"} or "artillery" in tags):
        return True
    if "empl" in categories and squad_category == "empl":
        return True
    return squad_category in categories or bool(tags & categories)


def _generate_doctrine_entry(
    project: FactionProject,
    squad: Squad,
    period: str,
    doctrine_id: str,
    index: int,
) -> str:
    if squad.vehicles:
        return _generate_vehicle_doctrine_entry(project, squad, period, doctrine_id, index)
    preset = f"squad_with{max(1, len(squad.members))}types_doctrine"
    member_options = [
        f"c{member_index}({member.breed_id}:{member.count})"
        for member_index, member in enumerate(squad.members, start=1)
    ]
    outer_id = f"doctrine_{period}_{project.faction.faction_id}_{doctrine_id}_{squad.squad_id}"
    options = [
        f"side({export_side(project)})",
        "t( infsquad )",
        f"period({period})",
        *member_options,
        "cw(1)",
        "cp(5)",
    ]
    doctrine_key = f"{period}_{project.faction.faction_id}_{doctrine_id}"
    return "\n".join(
        [
            f'{{"{_escape(outer_id)}"',
            f'\t("{preset}" ' + " ".join(options) + ")",
            f'\t("doctrine_t1" cool(90) d({doctrine_key}) cost({10 + index * 5}))',
            '\t{tags "limit10"}',
            "}",
            "",
        ]
    )


def _generate_vehicle_doctrine_entry(
    project: FactionProject,
    squad: Squad,
    period: str,
    doctrine_id: str,
    index: int,
) -> str:
    vehicle_id = squad.vehicles[0]
    crew_options = _crew_options(squad)
    crew_count = max(1, len(crew_options))
    preset = "squad_vehicle_doctrine" if crew_count == 1 else f"squad_vehicle{crew_count}_doctrine"
    doctrine_key = f"{period}_{project.faction.faction_id}_{doctrine_id}"
    outer_id = f"doctrine_{period}_{project.faction.faction_id}_{doctrine_id}_{squad.squad_id}"
    options = [
        f"side({export_side(project)})",
        f"period({period})",
        f"vehicle({vehicle_id})",
        *crew_options,
    ]
    return "\n".join(
        [
            f'{{"{_escape(outer_id)}"',
            f'\t("{preset}" ' + " ".join(options) + ")",
            f'\t("doctrine_t1" cool(180) d({doctrine_key}) cost({10 + index * 5}))',
            '\t{tags "limit5"}',
            "}",
            "",
        ]
    )


def _multiplayer_entries_for_period(project: FactionProject, period: str) -> list[MultiplayerEntry]:
    entries = [entry for entry in project.multiplayer if entry.period == period]
    if entries:
        return entries
    if not project.multiplayer:
        return []
    return [replace(entry, period=period) for entry in project.multiplayer]


def generate_roster_file(
    project: FactionProject,
    period: str,
    conquest: bool,
    catalog: Catalog | None = None,
) -> str:
    faction_id = project.faction.faction_id
    source_path = "set/multiplayer/units/roster_conquest.set" if conquest else f"set/multiplayer/units/roster_{period}.set"
    raw = _catalog_support_text(catalog, source_path)
    text = raw.strip() if raw.strip() else _minimal_roster(period, conquest)
    prefix = "conquest" if conquest else period
    includes = [f'{prefix}/inf_{faction_id}.set', f'{prefix}/units_{faction_id}.set']
    return _append_roster_includes(text, includes, insert_before_final_brace=conquest) + "\n"


def generate_only_roster_file(
    period: str,
    conquest: bool,
    catalog: Catalog | None = None,
) -> str:
    source_path = "set/multiplayer/units/only_roster_conquest.set" if conquest else f"set/multiplayer/units/only_roster_{period}.set"
    raw = _catalog_support_text(catalog, source_path)
    if raw.strip():
        return raw.strip() + "\n"
    roster_name = "roster_conquest.set" if conquest else f"roster_{period}.set"
    return "\n".join([";SDL", "{units", f'\t(include "{roster_name}")', "}", ""])


def generate_unit_settings_files(catalog: Catalog | None = None) -> dict[str, str]:
    if not catalog:
        return {}
    files: dict[str, str] = {}
    for path in (
        "set/multiplayer/units/settings.set",
        "set/multiplayer/units/settings_inf.set",
    ):
        raw = _catalog_support_text(catalog, path)
        if raw.strip():
            files[path] = raw.rstrip() + "\n"
    return files


def generate_units_common_file(project: FactionProject, catalog: Catalog | None = None) -> str:
    raw = _catalog_support_text(catalog, "set/multiplayer/units/common.set")
    text = raw.strip() if raw.strip() else _minimal_units_common(project)
    includes = [f"roster_{period}.set" for period in _multiplayer_export_periods(project)]
    return _append_common_roster_includes(text, includes) + "\n"


def _minimal_units_common(project: FactionProject) -> str:
    lines = [";SDL", "{units"]
    for period in _multiplayer_export_periods(project):
        lines.append(f'\t(include "roster_{period}.set")')
    lines.append("}")
    return "\n".join(lines)


def generate_squad_entry(
    project: FactionProject,
    squad: Squad,
    conquest: bool,
    multiplayer_entry: MultiplayerEntry | None = None,
    conquest_entry: ConquestEntry | None = None,
) -> str:
    count = max(1, len(squad.members))
    preset = f"squad_with{count}types_conquest" if conquest else f"squad_with{count}types"
    period = conquest_entry.period if conquest_entry else (multiplayer_entry.period if multiplayer_entry else squad.period)
    raw_entry = conquest_entry.raw_entry if conquest_entry else (multiplayer_entry.raw_entry if multiplayer_entry else "")
    if raw_entry.strip():
        return raw_entry.strip()
    if squad.vehicles:
        return _generate_vehicle_squad_entry(project, squad, conquest, period, multiplayer_entry, conquest_entry)
    exported_raw_options = _exported_raw_options(multiplayer_entry.raw_options if multiplayer_entry else "")
    side = export_side(project)
    options = [f"side({side})", f"period({period})"]
    if conquest:
        entry = conquest_entry or ConquestEntry(squad.squad_id)
        options.extend([f"min_stage({entry.min_stage})", f"max_stage({entry.max_stage})"])
        exported_raw_options = _exported_raw_options(entry.raw_options)
        if exported_raw_options:
            options.append(exported_raw_options)
    elif multiplayer_entry:
        options.extend(
            [
                "cd(0)",
                f"ci({max(0, int(multiplayer_entry.cooldown or 0))})",
                f"g({_safe_atom(_group_for_squad(squad))})",
                f"b({_button_for_category(multiplayer_entry.category or squad.category)})",
                f"t({_safe_atom(_tags_for_squad(squad, multiplayer_entry.category))})",
                f"lvl({multiplayer_entry.level})",
                f"cost({_num(multiplayer_entry.cost or squad.cost)})",
            ]
        )
        if exported_raw_options:
            options.append(exported_raw_options)
    options.append(f"name({squad.squad_id})")
    for idx, member in enumerate(squad.members, start=1):
        options.append(f"c{idx}({member.breed_id}:{member.count})")
    for vehicle in squad.vehicles:
        options.append(f"vehicle({vehicle})")
    outer_id = f"{squad.squad_id}({side})"
    return "\n".join(
        [
            f'{{"{outer_id}"',
            f'\t("{preset}" ' + " ".join(options) + ")",
            "}",
        ]
    )


def _generate_vehicle_squad_entry(
    project: FactionProject,
    squad: Squad,
    conquest: bool,
    period: str,
    multiplayer_entry: MultiplayerEntry | None,
    conquest_entry: ConquestEntry | None,
) -> str:
    vehicle_id = squad.vehicles[0]
    crew_options = _crew_options(squad)
    crew_count = max(1, len(crew_options))
    preset = "squad_vehicle" if crew_count == 1 else f"squad_vehicle{crew_count}"
    category = (
        conquest_entry.category
        if conquest_entry
        else (multiplayer_entry.category if multiplayer_entry else squad.category)
    )
    side = export_side(project)
    options = [f"side({side})", f"period({period})"]
    if conquest:
        entry = conquest_entry or ConquestEntry(squad.squad_id)
        options.extend([f"min_stage({entry.min_stage})", f"max_stage({entry.max_stage})", "cw(1)", "cp(0)"])
        exported_raw_options = _exported_raw_options(entry.raw_options)
        if exported_raw_options:
            options.append(exported_raw_options)
    else:
        cooldown = max(0, int(multiplayer_entry.cooldown if multiplayer_entry else 180))
        options.extend(
            [
                "cd(0)",
                f"ci({cooldown})",
                f"t({_safe_atom(_tags_for_squad(squad, category))})",
                f"g({_safe_atom(_group_for_squad(squad))})",
                f"b({_button_for_category(category)})",
                "cw(1)",
                "cp(0)",
            ]
        )
        exported_raw_options = _exported_raw_options(multiplayer_entry.raw_options if multiplayer_entry else "")
        if exported_raw_options:
            options.append(exported_raw_options)
    options.append(f"vehicle({vehicle_id})")
    options.extend(crew_options)
    outer_id = f"{squad.squad_id}({side})"
    return "\n".join(
        [
            f'{{"{outer_id}"',
            f'\t("{preset}" ' + " ".join(options) + ")",
            "}",
        ]
    )


def _crew_options(squad: Squad) -> list[str]:
    options: list[str] = []
    for index, member in enumerate(squad.members, start=1):
        key = "crew" if len(squad.members) == 1 else f"crew{index}"
        options.append(f"{key}({member.breed_id}:{member.count})")
    if not options:
        options.append("crew(rifleman:1)")
    return options


def _exported_raw_options(raw_options: str) -> str:
    value = raw_options.strip()
    if value == "generated_skirmish":
        return ""
    return value


def _group_for_squad(squad: Squad) -> str:
    if squad.vehicles:
        return squad.squad_id
    if squad.category in {"inf1", "inf2", "support", "recon"}:
        return squad.squad_id
    return squad.category or squad.squad_id


def _button_for_category(category: str) -> str:
    normalized = (category or "").lower()
    if normalized in {"tank", "tanks"}:
        return "tanks"
    if normalized in {"vehicle", "vehicles", "recon"}:
        return "vehicles"
    if normalized in {"empl", "emplacement", "artillery", "support_weapon"}:
        return "empl"
    if normalized == "doctrine":
        return "doctrine"
    if normalized in {"inf1", "inf2"}:
        return normalized
    return "inf2"


def _tags_for_squad(squad: Squad, category: str) -> str:
    internal_tags = {"quick_multiplayer", "generated_skirmish"}
    tags = [tag for tag in squad.tags if tag and tag not in internal_tags]
    if squad.vehicles:
        tags.append(category or squad.category or "vehicle")
    if not tags:
        normalized = (category or squad.category or "").lower()
        tags.append("infantry" if normalized in {"", "inf1", "inf2"} else normalized)
    return " ".join(dict.fromkeys(tags))


def _safe_atom(value: str) -> str:
    return value.replace("(", "_").replace(")", "_").replace('"', "").strip()


def generate_research_file(project: FactionProject) -> str:
    nodes = project.research or [
        ResearchNode(
            node_id=s.squad_id,
            unlock_id=f"{s.squad_id}({export_side(project)})",
            costs=1,
            x=index * 2,
            y=2,
        )
        for index, s in enumerate(project.squads)
    ]
    lines = ["{IconGap 28}", "\t{positions"]
    for node in nodes:
        lines.append(f'\t\t{{"{_escape(node.unlock_id)}" {node.x} {node.y}}}')
    lines.append("\t}")
    lines.append("")
    for node in nodes:
        requires = " ".join(node.prerequisites)
        if node.raw_entry.strip():
            lines.append("\t" + node.raw_entry.strip())
        else:
            lines.append(
                f'\t{{"{_escape(node.unlock_id)}"\trequires\t"{_escape(requires)}"\tcosts {node.costs}  position {node.x} {node.y}}}'
            )
    lines.append("")
    return "\n".join(lines)


def generate_localization_files(project: FactionProject) -> dict[str, str]:
    entries = localization_with_defaults(project)
    faction_id = project.faction.faction_id
    pot = _po_header(project, "en", pot=True) + "\n" + "\n".join(
        _pot_entry(entry.context, entry.english) for entry in entries
    )
    po_fr = _po_header(project, "fr", pot=False) + "\n" + "\n".join(
        _po_entry(entry.context, entry.english, entry.french) for entry in entries
    )
    return {
        f"localizations/default/interface/text/desc/desc_faction_{faction_id}.pot": pot,
        f"localizations/fr/interface/text/desc/desc_faction_{faction_id}.po": po_fr,
    }


def localization_with_defaults(project: FactionProject) -> list[LocalizationEntry]:
    by_context = {entry.context: entry for entry in project.localization}
    defaults: list[LocalizationEntry] = [
        LocalizationEntry(f"mp/army/{project.faction.faction_id}", project.faction.display_name, project.faction.display_name),
    ]
    for period in _multiplayer_export_periods(project):
        for breed in _breeds_for_inf_file(project, period, conquest=False):
            path = _breed_path_for_period(project, breed, period, conquest=False)
            name = breed.breed_id.replace("_", " ").title()
            defaults.append(LocalizationEntry(f"desc/human/{path}", name, name))
    for breed in project.breeds:
        if period_from_breed_path(breed.path):
            continue
        name = breed.breed_id.replace("_", " ").title()
        defaults.append(LocalizationEntry(f"desc/human/{breed.path}", name, name))
    for squad in project.squads:
        name = squad.display_name or squad.squad_id.replace("_", " ").title()
        defaults.append(LocalizationEntry(f"desc/squad/{squad.squad_id}({export_side(project)})", name, name))
        if squad.category == "doctrine" or squad.squad_id.startswith("doctrine_"):
            defaults.append(LocalizationEntry(f"desc/squad/{squad.squad_id}", name, name))
    for period in _multiplayer_export_periods(project):
        for doctrine_id, label in _doctrine_names(project).items():
            doctrine = next((item for item in project.doctrines if item.doctrine_id == doctrine_id), None)
            if doctrine and doctrine.periods and period not in doctrine.periods:
                continue
            context = f"mp/lobby/doctrine/{period}_{project.faction.faction_id}_{doctrine_id}"
            defaults.append(LocalizationEntry(context, label, label))
    for default in defaults:
        by_context.setdefault(default.context, default)
    return sorted(by_context.values(), key=lambda entry: entry.context)


def _default_doctrine_names() -> dict[str, str]:
    return {
        "allround": "All-Round",
        "defensive": "Defensive",
        "offensive": "Offensive",
        "irregular": "Irregular",
        "support": "Support",
    }


def _doctrine_names(project: FactionProject) -> dict[str, str]:
    if not project.doctrines:
        return _default_doctrine_names()
    return {
        doctrine.doctrine_id: doctrine.name or doctrine.doctrine_id.replace("_", " ").title()
        for doctrine in project.doctrines
    }


def _po_header(project: FactionProject, language: str, pot: bool) -> str:
    return "\n".join(
        [
            "#, fuzzy" if pot else "",
            'msgid ""',
            'msgstr ""',
            f'"Project-Id-Version: GoH Faction Builder {project.faction.faction_id}\\n"',
            '"POT-Creation-Date: \\n"',
            '"PO-Revision-Date: \\n"',
            '"Last-Translator: \\n"',
            f'"Language: {language}\\n"',
            '"MIME-Version: 1.0\\n"',
            '"Content-Type: text/plain; charset=UTF-8\\n"',
            '"Content-Transfer-Encoding: 8bit\\n"',
        ]
    ).strip()


def _pot_entry(context: str, msgid: str) -> str:
    return f'\nmsgctxt "{_escape(context)}"\nmsgid "{_escape(msgid)}"\nmsgstr ""\n'


def _po_entry(context: str, msgid: str, msgstr: str) -> str:
    return f'\nmsgctxt "{_escape(context)}"\nmsgid "{_escape(msgid)}"\nmsgstr "{_escape(msgstr)}"\n'


def _breed_cost(project: FactionProject, breed_id: str) -> float:
    for squad in project.squads:
        for member in squad.members:
            if member.breed_id == breed_id and squad.cost:
                return max(1.0, squad.cost / max(1, sum(m.count for m in squad.members)))
    return 8.0


def _squad(project: FactionProject, squad_id: str) -> Squad | None:
    for squad in project.squads:
        if squad.squad_id == squad_id:
            return squad
    return None


def _army_id_for_project(project: FactionProject, catalog: Catalog | None) -> int:
    faction_id = project.faction.faction_id
    used = _catalog_army_ids(catalog, exclude=faction_id)
    existing = _catalog_army_id(catalog, faction_id)
    if existing is not None and existing not in used and (
        _is_valid_custom_army_id(existing) or faction_id in KNOWN_STOCK_ARMY_IDS
    ):
        return existing
    for candidate in range(CUSTOM_ARMY_ID_PREFERRED_START, CUSTOM_ARMY_ID_MAX + 1):
        if candidate not in used:
            return candidate
    for candidate in range(CUSTOM_ARMY_ID_FALLBACK_START, CUSTOM_ARMY_ID_PREFERRED_START):
        if candidate not in used:
            return candidate
    return _stable_army_id(faction_id)


def _is_valid_custom_army_id(value: int) -> bool:
    return CUSTOM_ARMY_ID_FALLBACK_START <= value <= CUSTOM_ARMY_ID_MAX


def _catalog_army_ids(catalog: Catalog | None, exclude: str = "") -> set[int]:
    if not catalog:
        return set()
    used: set[int] = set()
    for army_id, item in catalog.resources.get("army", {}).items():
        if army_id == exclude:
            continue
        value = item.metadata.get("army_id")
        if isinstance(value, int):
            used.add(value)
            continue
        parsed = _army_id_from_text(item.raw or read_resource_text(item))
        if parsed is not None:
            used.add(parsed)
    return used


def _catalog_army_id(catalog: Catalog | None, faction_id: str) -> int | None:
    if not catalog:
        return None
    item = catalog.get("army", faction_id)
    if not item:
        return None
    value = item.metadata.get("army_id")
    if isinstance(value, int):
        return value
    return _army_id_from_text(item.raw or read_resource_text(item))


def _army_id_from_text(text: str) -> int | None:
    match = re.search(r"\{id\s+(-?\d+)\}", text, flags=re.IGNORECASE)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _stable_army_id(faction_id: str) -> int:
    weighted = sum((index + 1) * ord(char) for index, char in enumerate(faction_id))
    return CUSTOM_ARMY_ID_PREFERRED_START + weighted % (CUSTOM_ARMY_ID_MAX - CUSTOM_ARMY_ID_PREFERRED_START + 1)


def _alliance_for_project(project: FactionProject) -> str:
    tokens = {
        (project.faction.side or "").lower(),
        (project.faction.reference_faction or "").lower(),
        (project.faction.nationality or "").lower(),
    }
    axis_tokens = {"axis", "ger", "fin", "ita", "rom", "hun", "bul", "jap", "den"}
    return "Axis" if tokens & axis_tokens else "Allies"


def _minimal_alliances_file() -> str:
    return "\n".join(
        [
            '{"Allies"',
            '\t{title "mp/alliance/allies"}',
            '\t{armies "rus"}',
            '\t{armies "usa"}',
            '\t{armies "eng"}',
            '\t{icon "/interface/pages/multi/flag_allies"}',
            "}",
            '{"Axis"',
            '\t{title "mp/alliance/axis"}',
            '\t{armies "ger"}',
            '\t{armies "fin"}',
            '\t{icon "/interface/pages/multi/flag_axis"}',
            "}",
        ]
    )


def _append_army_to_alliance(text: str, faction_id: str, alliance: str) -> str:
    clean = text.rstrip()
    army_line = f'\t{{armies "{faction_id}"}}'

    lines = clean.splitlines()
    start = _find_named_sdl_block(lines, alliance)
    if start is None:
        return "\n".join(
            [
                clean,
                f'{{"{alliance}"',
                f'\t{{title "mp/alliance/{alliance.lower()}"}}',
                army_line,
                f'\t{{icon "/interface/pages/multi/flag_{alliance.lower()}"}}',
                "}",
            ]
        ).rstrip()

    end, last_army = _block_end_and_last_army(lines, start)
    block = "\n".join(lines[start : end + 1])
    if f'{{armies "{faction_id}"}}' in block:
        return clean
    insert_at = (last_army + 1) if last_army is not None else end
    lines.insert(insert_at, army_line)
    return "\n".join(lines).rstrip()


def _find_named_sdl_block(lines: list[str], name: str) -> int | None:
    pattern = re.compile(r'^\s*\{\s*"' + re.escape(name) + r'"(?:\s|$)')
    for index, line in enumerate(lines):
        if pattern.search(line):
            return index
    return None


def _block_end_and_last_army(lines: list[str], start: int) -> tuple[int, int | None]:
    depth = 0
    last_army: int | None = None
    for index in range(start, len(lines)):
        line = lines[index]
        if re.search(r'\{armies\s+"[^"]+"\}', line):
            last_army = index
        depth += line.count("{") - line.count("}")
        if index > start and depth <= 0:
            return index, last_army
    return len(lines), last_army


def _catalog_resource_text(catalog: Catalog | None, resource_type: str, path: str) -> str:
    if not catalog:
        return ""
    item = catalog.get(resource_type, path)
    if not item:
        return ""
    return item.raw or read_resource_text(item)


def _catalog_support_text(catalog: Catalog | None, path: str) -> str:
    return _catalog_resource_text(catalog, "unit_support", path)


def _minimal_roster(period: str, conquest: bool) -> str:
    if conquest:
        return "\n".join(
            [
                ";SDL",
                "{units",
                '\t(include "conquest/settings.set")',
                '\t(include "conquest/settings_inf.set")',
                "}",
            ]
        )
    return "\n".join(
        [
            ";SDL",
            '\t(include "settings.set")',
            '\t(include "settings_inf.set")',
            f"; roster {period}",
        ]
    )


def _append_roster_includes(text: str, includes: list[str], insert_before_final_brace: bool) -> str:
    clean = text.rstrip()
    lines = [f'\t(include "{include}")' for include in includes if f'"{include}"' not in clean]
    if not lines:
        return clean
    block = "\n; Added by GoH Faction Builder\n" + "\n".join(lines)
    if insert_before_final_brace:
        index = clean.rfind("}")
        if index >= 0:
            return clean[:index].rstrip() + block + "\n" + clean[index:].lstrip()
    return clean + block


def _append_common_roster_includes(text: str, includes: list[str]) -> str:
    clean = text.rstrip()
    lines = [f'\t(include "{include}")' for include in includes if f'"{include}"' not in clean]
    if not lines:
        return clean
    index = clean.rfind("}")
    if index >= 0:
        return clean[:index].rstrip() + "\n" + "\n".join(lines) + "\n" + clean[index:].lstrip()
    return clean + "\n" + "\n".join(lines)


def _breeds_for_inf_file(project: FactionProject, period: str, conquest: bool) -> list[Breed]:
    if conquest:
        return list(project.breeds)
    matches = [
        breed
        for breed in project.breeds
        if not period_from_breed_path(breed.path) or period_from_breed_path(breed.path) == period
    ]
    if matches:
        return matches
    default_period = _default_multiplayer_period(project)
    default_matches = [
        breed
        for breed in project.breeds
        if not period_from_breed_path(breed.path) or period_from_breed_path(breed.path) == default_period
    ]
    return default_matches or list(project.breeds)


def _breed_path_for_period(project: FactionProject, breed: Breed, period: str, conquest: bool) -> str:
    path = breed.path or f"mp/{project.faction.faction_id}/{period}/{breed.breed_id}"
    source_period = period_from_breed_path(path)
    if conquest or not source_period or source_period == period:
        return path
    return set_breed_path_period(path, period, project.faction.faction_id, breed.breed_id)


def _adapt_inf_raw_entry(raw_entry: str, path: str, side: str, period: str, conquest: bool) -> str:
    text = raw_entry.strip()
    text = re.sub(r'^\s*\{\s*"[^"]+"', f'{{"{_escape(path)}"', text, count=1)
    text = re.sub(r"\bside\([^)]+\)", f"side({side})", text)
    if not conquest:
        text = re.sub(r"\bperiod\([^)]+\)", f"period({period})", text)
    return text


def _multiplayer_export_periods(project: FactionProject) -> list[str]:
    configured = [period for period in project.faction.periods if period]
    custom = [period for period in configured if period not in VALID_PERIODS]
    return list(dict.fromkeys([*VALID_PERIODS, *custom] or ["mid"]))


def _default_multiplayer_period(project: FactionProject) -> str:
    periods = [period for period in project.faction.periods if period in {"early", "mid", "late"}]
    if "mid" in periods:
        return "mid"
    return periods[0] if periods else "mid"


def _copyable_origin(item: ResourceItem) -> bool:
    return item.origin_kind in {"Mod personnel", "Cree dans le projet"}


def _same_origin(left: ResourceItem, right: ResourceItem) -> bool:
    return left.origin_kind == right.origin_kind and left.origin_name == right.origin_name


def _parent_prefix(path: str) -> str:
    parent = PurePosixPath(path).parent.as_posix().lower()
    return f"{parent}/" if parent and parent != "." else ""


def _resolve_dependency(owner_path: str, dependency: str, path_index: dict[str, ResourceItem]) -> ResourceItem | None:
    dep = _normalize_resource_ref(dependency)
    if not dep:
        return None
    candidates = [dep]
    if not _has_resource_root(dep):
        parent = PurePosixPath(owner_path).parent.as_posix()
        if parent and parent != ".":
            candidates.append(f"{parent}/{dep}")

    seen: set[str] = set()
    for candidate in candidates:
        normalized = _normalize_resource_ref(candidate).lower()
        if normalized in seen:
            continue
        seen.add(normalized)
        item = path_index.get(normalized)
        if item:
            return item

    dep_lower = dep.lower()
    suffix_matches = [
        item
        for path, item in path_index.items()
        if path.endswith(f"/{dep_lower}") or PurePosixPath(path).name.lower() == dep_lower
    ]
    if len(suffix_matches) == 1:
        return suffix_matches[0]
    return None


def _normalize_resource_ref(path: str) -> str:
    value = path.replace("\\", "/").strip().strip('"').lstrip("/")
    for prefix in ("resource/", "localizations/"):
        if value.lower().startswith(prefix):
            return value[len(prefix) :]
    return value


def _has_resource_root(path: str) -> bool:
    return path.lower().startswith(
        (
            "set/",
            "inventory/",
            "-vehicle/",
            "entity/",
            "texture/",
            "sound/",
            "interface/",
            "properties/",
            "default/",
            "fr/",
        )
    )


def _dependency_needs_resolution(path: str) -> bool:
    suffix = PurePosixPath(_normalize_resource_ref(path)).suffix.lower()
    return suffix in {".def", ".inc", ".mdl", ".ply", ".mtl", ".dds", ".tga", ".png", ".wav", ".ogg", ".set", ".txt"}


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _num(value: float | int) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
