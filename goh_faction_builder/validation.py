from __future__ import annotations

import re
from collections import Counter
from pathlib import Path, PurePosixPath

from .goh_parser import validate_balance
from .export_rules import export_side
from .generation import build_export_plan, collect_integrated_vehicle_resources, localization_with_defaults, mod_info_for_export
from .classification import is_headgear, is_infantry_weapon, normalize_search_text
from .models import Catalog, FactionProject, InventoryItem, ResearchNode, Squad, ValidationIssue
from .periods import period_from_breed_path


STRICT_ID_RE = re.compile(r"^[a-z0-9_][a-z0-9_()-]*$")
PATH_ID_RE = re.compile(r"^[A-Za-z0-9_./()-]+$")
IMAGE_SUFFIXES = {".dds", ".png", ".tga"}


def validate_project(project: FactionProject, catalog: Catalog | None = None) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    _validate_sources(project, catalog, issues)
    _validate_faction(project, issues)
    _validate_duplicates(project, issues)
    _validate_breeds(project, catalog, issues)
    _validate_squads(project, issues)
    _validate_multiplayer(project, issues)
    _validate_doctrines(project, issues)
    _validate_skirmish_ai_readiness(project, issues)
    _validate_localization(project, issues)
    if catalog:
        _validate_catalog(project, catalog, issues)
    _validate_generated_files(project, issues)
    return issues


def _validate_sources(project: FactionProject, catalog: Catalog | None, issues: list[ValidationIssue]) -> None:
    sources = project.sources
    for field, label, value in (
        ("goh_root", "Dossier Gates of Hell", sources.goh_root),
        ("vanilla_extracted_root", "Dossier Vanilla extrait", sources.vanilla_extracted_root),
        ("mods_root", "Dossier des mods", sources.mods_root),
        ("project_resource_root", "Ressources du projet", sources.project_resource_root),
    ):
        _validate_optional_dir(field, label, value, issues)

    for mod in sources.personal_mods:
        if not mod.enabled:
            continue
        if not mod.path:
            issues.append(ValidationIssue("erreur", "source_path_missing", f"Chemin manquant pour le mod personnel: {mod.name}", "Projet", "personal_mods"))
            continue
        if not Path(mod.path).exists():
            issues.append(ValidationIssue("erreur", "source_path_missing", f"Mod personnel introuvable: {mod.name} -> {mod.path}", "Projet", "personal_mods"))

    if not sources.output_path:
        issues.append(ValidationIssue("avertissement", "output_path_missing", "Dossier de sortie non defini.", "Projet", "output_path"))
    else:
        output = Path(sources.output_path)
        if sources.output_mode == "existing_mod" and not output.exists():
            issues.append(ValidationIssue("erreur", "output_path_missing", f"Mod existant introuvable: {sources.output_path}", "Projet", "output_path"))
        if sources.output_mode == "new_mod" and not output.exists() and not output.parent.exists():
            issues.append(ValidationIssue("erreur", "output_parent_missing", f"Parent du dossier de sortie introuvable: {output.parent}", "Projet", "output_path"))
        if sources.output_mode == "existing_mod" and output.exists():
            mod_info_warnings: list[str] = []
            mod_info_for_export(project, mod_info_warnings)
            for warning in mod_info_warnings:
                issues.append(ValidationIssue("avertissement", "mod_info_compatibility", warning, "Projet", "output_path"))

    has_source = bool(sources.goh_root or sources.vanilla_extracted_root or sources.project_resource_root or any(mod.enabled and mod.path for mod in sources.personal_mods))
    if catalog is None and not has_source:
        issues.append(ValidationIssue("avertissement", "catalog_missing", "Aucune source analysee. Reanalysez les ressources avant une validation complete.", "Projet"))
    if catalog is not None and has_source and catalog.source_count == 0:
        issues.append(ValidationIssue("erreur", "catalog_empty", "Catalogue vide malgre les sources configurees.", "Projet"))


def _validate_optional_dir(field: str, label: str, value: str, issues: list[ValidationIssue]) -> None:
    if value and not Path(value).exists():
        issues.append(ValidationIssue("erreur", "source_path_missing", f"{label} introuvable: {value}", "Projet", field))


def _validate_faction(project: FactionProject, issues: list[ValidationIssue]) -> None:
    faction = project.faction
    if not faction.faction_id or not STRICT_ID_RE.match(faction.faction_id):
        issues.append(ValidationIssue("erreur", "faction_id", "Identifiant de faction invalide.", "Faction", "identifiant"))
    if not faction.display_name:
        issues.append(ValidationIssue("erreur", "faction_name", "Nom affiche de faction manquant.", "Faction", "nom"))
    if not faction.side:
        issues.append(ValidationIssue("erreur", "faction_side", "Cote utilise par le jeu manquant.", "Faction", "side"))
    for period in faction.periods:
        if period not in {"early", "mid", "late"}:
            issues.append(ValidationIssue("avertissement", "period", f"Periode non standard: {period}", "Faction", "periodes"))


def _validate_duplicates(project: FactionProject, issues: list[ValidationIssue]) -> None:
    for label, values, tab in (
        ("breed", [b.breed_id for b in project.breeds], "Breeds"),
        ("squad", [s.squad_id for s in project.squads], "Squads"),
    ):
        for value, count in Counter(values).items():
            if count > 1:
                issues.append(ValidationIssue("erreur", f"duplicate_{label}", f"Identifiant duplique: {value}", tab))


def _validate_breeds(project: FactionProject, catalog: Catalog | None, issues: list[ValidationIssue]) -> None:
    for breed in project.breeds:
        if not STRICT_ID_RE.match(breed.breed_id):
            issues.append(ValidationIssue("erreur", "breed_id", f"Identifiant de breed invalide: {breed.breed_id}", "Breeds"))
        if not PATH_ID_RE.match(breed.path):
            issues.append(ValidationIssue("erreur", "breed_path", f"Chemin de breed invalide: {breed.path}", "Breeds"))
        if not breed.skin:
            issues.append(ValidationIssue("avertissement", "skin_missing", f"Skin manquant pour {breed.breed_id}.", "Breeds"))
        elif catalog:
            skin_ids = set(catalog.ids("skin"))
            if skin_ids and breed.skin not in skin_ids:
                issues.append(
                    ValidationIssue(
                        "erreur",
                        "skin_not_found",
                        f"Skin introuvable pour {breed.breed_id}: {breed.skin}.",
                        "Breeds",
                        "skin",
                    )
                )
        if not breed.portrait:
            issues.append(ValidationIssue("avertissement", "portrait_missing", f"Portrait manquant pour {breed.breed_id}.", "Breeds"))
        if catalog and breed.helmet:
            helmet = catalog.get("equipment", breed.helmet)
            if helmet and not is_headgear(helmet):
                issues.append(
                    ValidationIssue(
                        "avertissement",
                        "helmet_not_headgear",
                        f"{breed.helmet} n'est pas classe comme casque/couvre-chef.",
                        "Breeds",
                    )
                )
        for item in breed.inventory:
            _validate_inventory_item(project, breed.breed_id, item, catalog, issues)


def _validate_inventory_item(
    project: FactionProject,
    breed_id: str,
    item: InventoryItem,
    catalog: Catalog | None,
    issues: list[ValidationIssue],
) -> None:
    if item.quantity < 0:
        issues.append(ValidationIssue("erreur", "negative_quantity", f"Quantite negative dans {breed_id}: {item.item_id}", "Breeds"))
    if not catalog:
        return
    if item.item_type == "weapon":
        weapon = catalog.get("weapon", item.item_id)
        if not weapon:
            issues.append(ValidationIssue("erreur", "weapon_missing", f"Arme introuvable: {item.item_id}", "Breeds"))
        elif not is_infantry_weapon(weapon):
            category = weapon.metadata.get("resource_category", "Unknown/Unclassified")
            issues.append(
                ValidationIssue(
                    "erreur",
                    "weapon_not_infantry",
                    f"{item.item_id} est classe {category}; ce n'est pas une arme principale de fantassin.",
                    "Breeds",
                )
            )
    if item.item_type == "ammo":
        ammo_exists = catalog.get("ammo", item.item_id) or catalog.get("ammunition", item.item_id)
        if not ammo_exists and not item.manual:
            issues.append(ValidationIssue("erreur", "ammo_missing", f"Munition introuvable: {item.item_id}", "Breeds"))
        if item.compatible_with:
            compatible = set(catalog.weapon_ammo_index.get(item.compatible_with, []))
            manual = set(project.manual_weapon_ammo_links.get(item.compatible_with, []))
            if item.item_id not in compatible | manual:
                issues.append(
                    ValidationIssue(
                        "avertissement",
                        "ammo_incompatible",
                        f"{item.item_id} n'est pas detectee compatible avec {item.compatible_with}.",
                        "Breeds",
                    )
                )


def _validate_squads(project: FactionProject, issues: list[ValidationIssue]) -> None:
    breed_ids = {b.breed_id for b in project.breeds}
    for squad in project.squads:
        if not STRICT_ID_RE.match(squad.squad_id):
            issues.append(ValidationIssue("erreur", "squad_id", f"Identifiant de squad invalide: {squad.squad_id}", "Squads"))
        if squad.period not in {"early", "mid", "late"}:
            issues.append(ValidationIssue("avertissement", "period", f"Periode non standard dans {squad.squad_id}: {squad.period}", "Squads"))
        if not squad.members:
            issues.append(ValidationIssue("avertissement", "squad_empty", f"Squad vide: {squad.squad_id}", "Squads"))
        for member in squad.members:
            if member.count <= 0:
                issues.append(ValidationIssue("erreur", "member_count", f"Nombre invalide dans {squad.squad_id}.", "Squads"))
            if member.breed_id not in breed_ids:
                issues.append(ValidationIssue("erreur", "breed_missing", f"Breed absent utilise par {squad.squad_id}: {member.breed_id}", "Squads"))
        _validate_vehicle_crew(project, squad, issues)


def _validate_vehicle_crew(project: FactionProject, squad, issues: list[ValidationIssue]) -> None:
    if not squad.vehicles:
        return
    required = sum(vehicle.crew_count for vehicle in project.vehicles if vehicle.vehicle_id in squad.vehicles)
    if not required:
        return
    role_by_breed = {breed.breed_id: breed.advanced.get("role", "") for breed in project.breeds}
    crew_roles = {"crew", "tankman", "leader", "radio_operator", "engineer"}
    available = sum(
        member.count
        for member in squad.members
        if role_by_breed.get(member.breed_id) in crew_roles
        or any(token in member.breed_id.lower() for token in ("crew", "tankman", "commander"))
    )
    if available < required:
        issues.append(
            ValidationIssue(
                "avertissement",
                "vehicle_crew_mismatch",
                f"{squad.squad_id}: equipage insuffisant ({available}/{required}).",
                "Squads",
            )
        )


def _validate_multiplayer(project: FactionProject, issues: list[ValidationIssue]) -> None:
    mp_ids = {entry.squad_id for entry in project.multiplayer}
    squad_by_id = {s.squad_id: s for s in project.squads}
    squad_ids = set(squad_by_id)
    breed_periods = {breed.breed_id: period_from_breed_path(breed.path) for breed in project.breeds}
    for squad_id in squad_ids - mp_ids:
        if _is_imported_catalog_squad(squad_by_id[squad_id]):
            continue
        issues.append(ValidationIssue("avertissement", "missing_mp", f"Squad absente du Multiplayer: {squad_id}", "Multiplayer"))
    for entry_id in mp_ids:
        if entry_id not in squad_ids:
            issues.append(ValidationIssue("erreur", "entry_squad_missing", f"Entree reference une squad absente: {entry_id}"))
    for entry in project.multiplayer:
        if entry.period not in {"early", "mid", "late"}:
            issues.append(ValidationIssue("avertissement", "period", f"Periode Multiplayer non standard: {entry.period}", "Multiplayer"))
        if entry.cost <= 0:
            issues.append(ValidationIssue("erreur", "mp_cost_missing", f"Cout Multiplayer manquant pour {entry.squad_id}.", "Multiplayer"))
        if not entry.category:
            issues.append(ValidationIssue("erreur", "mp_category_missing", f"Categorie Multiplayer manquante pour {entry.squad_id}.", "Multiplayer"))
        _validate_entry_period_members(entry.squad_id, entry.period, squad_by_id, breed_periods, "Multiplayer", issues)


def _validate_entry_period_members(
    squad_id: str,
    entry_period: str,
    squad_by_id,
    breed_periods: dict[str, str],
    tab: str,
    issues: list[ValidationIssue],
) -> None:
    squad = squad_by_id.get(squad_id)
    if not squad:
        return
    for member in squad.members:
        breed_period = breed_periods.get(member.breed_id, "")
        if breed_period and entry_period and breed_period != entry_period:
            issues.append(
                ValidationIssue(
                    "avertissement",
                    "breed_period_mismatch",
                    f"{squad_id}: {member.breed_id} est {breed_period}, entree {entry_period}.",
                    tab,
                )
            )


def _validate_research(project: FactionProject, issues: list[ValidationIssue]) -> None:
    nodes = project.research
    if not nodes:
        for squad in project.squads:
            issues.append(ValidationIssue("avertissement", "research_missing", f"Squad absente de l'arbre de recherche: {squad.squad_id}", "Arbre de recherche"))
        return
    by_unlock = {node.unlock_id: node for node in nodes}
    side = export_side(project)
    squad_unlocks = {f"{s.squad_id}({side})" for s in project.squads}
    placed = {node.unlock_id for node in nodes}
    for missing in squad_unlocks - placed:
        squad_id = missing.rsplit("(", 1)[0]
        squad = next((candidate for candidate in project.squads if candidate.squad_id == squad_id), None)
        if squad and _is_imported_catalog_squad(squad):
            continue
        issues.append(ValidationIssue("avertissement", "research_unplaced", f"Unite non placee dans l'arbre: {missing}", "Arbre de recherche"))
    graph: dict[str, list[str]] = {node.unlock_id: list(node.prerequisites) for node in nodes}
    for node in nodes:
        for prereq in node.prerequisites:
            if prereq and prereq not in by_unlock:
                issues.append(ValidationIssue("info", "research_external", f"Prerequis externe ou Vanilla: {prereq}", "Arbre de recherche"))
    _detect_cycles(graph, issues)
    _detect_unreachable(nodes, issues)


def _detect_cycles(graph: dict[str, list[str]], issues: list[ValidationIssue]) -> None:
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str, stack: list[str]) -> None:
        if node in visiting:
            issues.append(ValidationIssue("erreur", "research_cycle", "Dependance circulaire: " + " -> ".join(stack + [node]), "Arbre de recherche"))
            return
        if node in visited:
            return
        visiting.add(node)
        for prereq in graph.get(node, []):
            if prereq in graph:
                visit(prereq, stack + [node])
        visiting.remove(node)
        visited.add(node)

    for node in graph:
        visit(node, [])


def _detect_unreachable(nodes: list[ResearchNode], issues: list[ValidationIssue]) -> None:
    graph = {node.unlock_id: node.prerequisites for node in nodes}
    roots = {node.unlock_id for node in nodes if not node.prerequisites}
    reachable = set(roots)
    changed = True
    while changed:
        changed = False
        for node, prereqs in graph.items():
            if node in reachable:
                continue
            local_prereqs = [p for p in prereqs if p in graph]
            if all(p in reachable for p in local_prereqs):
                reachable.add(node)
                changed = True
    for node in set(graph) - reachable:
        issues.append(ValidationIssue("avertissement", "research_unreachable", f"Noeud inaccessible: {node}", "Arbre de recherche"))


def _validate_doctrines(project: FactionProject, issues: list[ValidationIssue]) -> None:
    squad_ids = {squad.squad_id for squad in project.squads}
    seen: set[str] = set()
    for doctrine in getattr(project, "doctrines", []):
        if not doctrine.doctrine_id or not STRICT_ID_RE.match(doctrine.doctrine_id):
            issues.append(ValidationIssue("erreur", "doctrine_id", f"Identifiant de doctrine invalide: {doctrine.doctrine_id}", "Doctrines"))
        if doctrine.doctrine_id in seen:
            issues.append(ValidationIssue("erreur", "duplicate_doctrine", f"Doctrine dupliquee: {doctrine.doctrine_id}", "Doctrines"))
        seen.add(doctrine.doctrine_id)
        for squad_id in [*doctrine.squad_ids, *doctrine.exclusive_squad_ids]:
            if squad_id not in squad_ids:
                issues.append(ValidationIssue("erreur", "doctrine_squad_missing", f"Doctrine {doctrine.doctrine_id}: squad absente {squad_id}", "Doctrines"))


def _validate_skirmish_ai_readiness(project: FactionProject, issues: list[ValidationIssue]) -> None:
    if not project.multiplayer:
        issues.append(ValidationIssue("erreur", "ai_no_multiplayer_units", "Aucune entree Multiplayer: l'IA n'a rien a acheter en escarmouche.", "Validation et export"))
        return
    squad_by_id = {squad.squad_id: squad for squad in project.squads}
    role_by_breed = {breed.breed_id: _ai_role_for_breed(breed) for breed in project.breeds}
    periods = project.faction.periods or sorted({entry.period for entry in project.multiplayer}) or ["mid"]
    for period in periods:
        entries = [entry for entry in project.multiplayer if entry.period == period]
        if not entries:
            issues.append(ValidationIssue("erreur", "ai_period_empty", f"Aucune entree Multiplayer pour la periode {period}.", "Validation et export"))
            continue
        infantry_entries = [
            entry
            for entry in entries
            if (entry.category or squad_by_id.get(entry.squad_id, Squad(entry.squad_id)).category) in {"inf1", "inf2", "support", "recon"}
        ]
        if len(infantry_entries) < 3:
            issues.append(ValidationIssue("avertissement", "ai_too_few_infantry", f"{period}: moins de 3 squads d'infanterie/support achetables.", "Validation et export"))
        roles: set[str] = set()
        categories: set[str] = set()
        for entry in entries:
            squad = squad_by_id.get(entry.squad_id)
            if not squad:
                continue
            categories.add(entry.category or squad.category)
            for member in squad.members:
                role = role_by_breed.get(member.breed_id, "")
                if role:
                    roles.add(role)
        missing_roles = {"rifleman", "leader"} - roles
        if missing_roles:
            issues.append(ValidationIssue("avertissement", "ai_core_roles_missing", f"{period}: roles IA de base manquants: {', '.join(sorted(missing_roles))}.", "Validation et export"))
        if not (categories & {"inf1", "inf2"}):
            issues.append(ValidationIssue("erreur", "ai_no_infantry_category", f"{period}: aucune categorie inf1/inf2.", "Validation et export"))
        if not (categories & {"support", "recon", "empl", "vehicle", "tank"}):
            issues.append(ValidationIssue("avertissement", "ai_no_support_category", f"{period}: aucun support/recon/vehicule achetable.", "Validation et export"))


def _ai_role_for_breed(breed) -> str:
    explicit = str(getattr(breed, "advanced", {}).get("role", ""))
    if explicit:
        return explicit
    text = normalize_search_text(" ".join([breed.breed_id, breed.icon, *breed.tags]))
    checks = (
        ("leader", ("leader", "officer", "commander", "nco", "sgt", "chef")),
        ("rifleman", ("rifleman", "rifle", "fusilier", "soldier")),
        ("machinegunner", ("machinegunner", "mgun", "mg")),
        ("anti_tank", ("anti_tank", "antitank", "bazooka", "panzerschreck", "at")),
        ("sniper", ("sniper", "marksman", "scope")),
        ("engineer", ("engineer", "pio", "repair")),
        ("medic", ("medic", "medical")),
        ("tankman", ("tankman", "tank crew")),
        ("crew", ("crew",)),
    )
    for role, tokens in checks:
        if any(token in text for token in tokens):
            return role
    return ""


def _validate_localization(project: FactionProject, issues: list[ValidationIssue]) -> None:
    for entry in localization_with_defaults(project):
        if not entry.english:
            issues.append(ValidationIssue("avertissement", "loc_en_missing", f"Localisation anglaise manquante: {entry.context}", "Localisation"))
        if not entry.french:
            issues.append(ValidationIssue("avertissement", "loc_fr_missing", f"Localisation francaise manquante: {entry.context}", "Localisation"))


def _validate_catalog(project: FactionProject, catalog: Catalog, issues: list[ValidationIssue]) -> None:
    for conflict in catalog.conflicts:
        issues.append(
            ValidationIssue(
                "avertissement",
                "catalog_conflict",
                f"Conflit {conflict.resource_type}/{conflict.resource_id}: {conflict.selected.origin_name} sera utilise.",
                "Catalogue",
            )
        )
    used_weapons = {
        item.item_id
        for breed in project.breeds
        for item in breed.inventory
        if item.item_type == "weapon"
    }
    for weapon_id, refs in catalog.unresolved_weapon_refs.items():
        if refs:
            if weapon_id not in used_weapons:
                continue
            issues.append(
                ValidationIssue(
                    "info",
                    "weapon_ammo_unresolved",
                    f"Compatibilite non determinee pour {weapon_id}: {', '.join(refs)}",
                    "Catalogue",
                )
            )
    for vehicle in project.vehicles:
        if vehicle.period not in {"early", "mid", "late"}:
            issues.append(ValidationIssue("avertissement", "period", f"Periode vehicule non standard: {vehicle.period}", "Vehicules et canons"))
        catalog_vehicle = catalog.get("vehicle", vehicle.vehicle_id)
        if not catalog_vehicle:
            issues.append(
                ValidationIssue(
                    "erreur",
                    "vehicle_missing",
                    f"Vehicule introuvable: {vehicle.vehicle_id}",
                    "Vehicules et canons",
                )
            )
            continue
        if catalog_vehicle.metadata.get("playable", True) is False:
            issues.append(
                ValidationIssue(
                    "avertissement",
                    "vehicle_destroyed_variant",
                    f"Variante detruite non jouable selectionnee: {vehicle.vehicle_id}",
                    "Vehicules et canons",
                )
            )
        crew_count = int(catalog_vehicle.metadata.get("crew_count") or 0)
        if crew_count and not vehicle.crew_count:
            vehicle.crew_count = crew_count
        passenger_count = int(catalog_vehicle.metadata.get("passenger_count") or 0)
        if passenger_count and not vehicle.passenger_count:
            vehicle.passenger_count = passenger_count
    _validate_squad_presets(project, catalog, issues)
    _integrated_items, missing_dependencies = collect_integrated_vehicle_resources(project, catalog)
    for message in missing_dependencies:
        issues.append(ValidationIssue("erreur", "custom_dependency_missing", message, "Vehicules et canons"))
    _validate_visual_assets(project, catalog, issues)


def _is_imported_catalog_squad(squad) -> bool:
    return "imported_catalog" in getattr(squad, "tags", [])


def _validate_squad_presets(project: FactionProject, catalog: Catalog, issues: list[ValidationIssue]) -> None:
    preset_ids = set(catalog.ids("preset"))
    if not any(_is_squad_preset_id(preset_id) for preset_id in preset_ids):
        return
    multiplayer_squads = {entry.squad_id for entry in project.multiplayer}
    for squad in project.squads:
        type_count = max(1, len(squad.members))
        if squad.squad_id in multiplayer_squads:
            preset = f"squad_with{type_count}types"
            if preset not in preset_ids:
                issues.append(
                    ValidationIssue(
                        "erreur",
                        "squad_preset_missing",
                        f"Preset Multiplayer absent pour {squad.squad_id}: {preset}",
                        "Squads",
                    )
                )


def _is_squad_preset_id(preset_id: str) -> bool:
    return bool(re.fullmatch(r"squad_with\d+types(?:_conquest)?", preset_id))


def _validate_generated_files(project: FactionProject, issues: list[ValidationIssue]) -> None:
    plan = build_export_plan(project)
    for rel, text in plan.files.items():
        if rel.endswith((".set", ".def", ".info")):
            for error in validate_balance(text):
                issues.append(ValidationIssue("erreur", "generated_syntax", f"{rel}: {error}", "Validation et export", path=rel))


def _validate_visual_assets(project: FactionProject, catalog: Catalog, issues: list[ValidationIssue]) -> None:
    asset_paths = {
        item.path.lower()
        for item in catalog.resources.get("asset", {}).values()
        if PurePosixPath(item.path).suffix.lower() in IMAGE_SUFFIXES
    }
    if not asset_paths:
        return
    asset_names = {PurePosixPath(path).name.lower() for path in asset_paths}
    for breed in project.breeds:
        if breed.portrait:
            _validate_visual_ref(breed.portrait, f"Portrait introuvable pour {breed.breed_id}", "Breeds", asset_paths, asset_names, issues)
            _validate_portrait_variants(breed.portrait, f"Portrait incomplet pour {breed.breed_id}", "Breeds", asset_paths, asset_names, issues)
        if breed.icon:
            _validate_visual_ref(breed.icon, f"Icone introuvable pour {breed.breed_id}", "Breeds", asset_paths, asset_names, issues)
    for portrait in project.faction.portraits:
        _validate_visual_ref(portrait, "Portrait de faction introuvable", "Faction", asset_paths, asset_names, issues)
        _validate_portrait_variants(portrait, "Portrait de faction incomplet", "Faction", asset_paths, asset_names, issues)


def _validate_visual_ref(
    ref: str,
    message: str,
    tab: str,
    asset_paths: set[str],
    asset_names: set[str],
    issues: list[ValidationIssue],
) -> None:
    if not _is_explicit_visual_ref(ref):
        return
    if _visual_ref_exists(ref, asset_paths, asset_names):
        return
    issues.append(ValidationIssue("avertissement", "visual_missing", f"{message}: {ref}", tab))


def _validate_portrait_variants(
    ref: str,
    message: str,
    tab: str,
    asset_paths: set[str],
    asset_names: set[str],
    issues: list[ValidationIssue],
) -> None:
    if not _is_explicit_visual_ref(ref):
        return
    base = _visual_base(ref)
    present: set[int] = set()
    for index in range(4):
        stems = [f"{base}_{index:02d}{suffix}" for suffix in IMAGE_SUFFIXES]
        if any(candidate in asset_paths or PurePosixPath(candidate).name.lower() in asset_names for candidate in stems):
            present.add(index)
    if present and present != {0, 1, 2, 3}:
        missing = ", ".join(f"_{index:02d}" for index in sorted({0, 1, 2, 3} - present))
        issues.append(ValidationIssue("avertissement", "portrait_variants_missing", f"{message}: variantes manquantes {missing}", tab))


def _visual_ref_exists(ref: str, asset_paths: set[str], asset_names: set[str]) -> bool:
    normalized = _normalize_visual_ref(ref)
    suffix = PurePosixPath(normalized).suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return normalized in asset_paths or PurePosixPath(normalized).name.lower() in asset_names
    base = normalized.lower()
    name = PurePosixPath(base).name.lower()
    for path in asset_paths:
        stem = PurePosixPath(path).stem.lower()
        if path.startswith(f"{base}_") or path == base or stem == name or stem.startswith(f"{name}_"):
            return True
    return False


def _is_explicit_visual_ref(ref: str) -> bool:
    return "/" in ref or "\\" in ref or PurePosixPath(ref).suffix.lower() in IMAGE_SUFFIXES


def _visual_base(ref: str) -> str:
    normalized = _normalize_visual_ref(ref)
    suffix = PurePosixPath(normalized).suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return normalized[: -len(suffix)]
    return normalized


def _normalize_visual_ref(ref: str) -> str:
    value = ref.replace("\\", "/").strip().strip('"').lstrip("/").lower()
    if value.startswith("resource/"):
        return value[len("resource/") :]
    return value
