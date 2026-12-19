from __future__ import annotations

import argparse
import json
from pathlib import Path

from .catalog import build_catalog
from .default_breeds import create_default_role_breeds
from .faction_import import import_faction_from_catalog
from .generation import build_export_plan, export_project
from .models import FactionProject, ModSource
from .project_io import load_project, save_project
from .skirmish_auto import autofill_weapon_pools, generate_skirmish_from_weapon_pools
from .source_reader import SourceResolver
from .validation import validate_project


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="goh-faction-builder")
    parser.add_argument("--goh-root", default="", help="Dossier d'installation Gates of Hell")
    parser.add_argument("--mod", action="append", default=[], help="Dossier d'un mod personnel")
    parser.add_argument("--project", default="", help="Fichier .gohfaction.json")
    parser.add_argument("--create-project", default="", help="Cree un nouveau projet .gohfaction.json")
    parser.add_argument("--faction-id", default="", help="Identifiant technique de la faction cible")
    parser.add_argument("--faction-name", default="", help="Nom affiche de la faction cible")
    parser.add_argument("--side", default="", help="Cote GoH exporte pour la faction cible")
    parser.add_argument("--nationality", default="", help="Nationalite exportee dans les breeds")
    parser.add_argument("--reference-faction", default="", help="Faction Vanilla utilisee comme reference")
    parser.add_argument("--scan", action="store_true", help="Analyse les sources et affiche un resume")
    parser.add_argument("--compatible", default="", help="Affiche les munitions compatibles avec une arme")
    parser.add_argument("--validate", action="store_true", help="Valide le projet")
    parser.add_argument("--export", default="", help="Exporte le projet vers ce dossier")
    parser.add_argument("--preview", action="store_true", help="Affiche la liste des fichiers generes")
    parser.add_argument("--import-faction", default="", help="Importe une faction source du catalogue dans le projet")
    parser.add_argument("--import-period", action="append", default=[], help="Limite l'import catalogue a une periode")
    parser.add_argument("--default-roles", action="store_true", help="Cree les breeds de roles par defaut dans le projet")
    parser.add_argument("--default-playable", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--autofill-weapons", action="store_true", help="Remplit les listes d'armes Early/Mid/Late depuis la faction reference")
    parser.add_argument("--generate-skirmish", action="store_true", help="Genere automatiquement breeds, squads, doctrines et entrees Multiplayer depuis les listes d'armes")
    parser.add_argument("--recalculate-costs", action="store_true", help="Recalcule aussi les couts verrouilles lors de --generate-skirmish")
    parser.add_argument("--save-project", default="", help="Enregistre le projet modifie apres import")
    args = parser.parse_args(argv)

    if not any(
        (
            args.scan,
            args.compatible,
            args.validate,
            args.export,
            args.preview,
            args.import_faction,
            args.default_roles,
            args.default_playable,
            args.autofill_weapons,
            args.generate_skirmish,
            args.create_project,
        )
    ):
        from .gui.main_window import run

        return run()

    project = load_project(args.project) if args.project else (FactionProject() if args.create_project else None)
    if project:
        _apply_cli_project_fields(project, args)
    save_target = args.save_project or args.create_project
    goh_root = args.goh_root or (project.sources.goh_root if project else "")
    mods = [ModSource(Path(path).name, path) for path in args.mod]
    if project and not mods:
        mods = project.sources.personal_mods
    resolver = SourceResolver.from_roots(
        goh_root=goh_root,
        personal_mods=mods,
        project_root=project.sources.project_resource_root if project else "",
        vanilla_extracted_root=project.sources.vanilla_extracted_root if project else "",
    )
    catalog = build_catalog(resolver, project, include_raw=False)

    if args.import_faction:
        if not project:
            print("[erreur] --import-faction demande un --project ou --create-project.")
            return 2
        result = import_faction_from_catalog(project, catalog, args.import_faction, args.import_period or None)
        print(
            "Import catalogue: "
            f"{len(result.breeds)} breeds, {len(result.squads)} squads, "
            f"{len(result.multiplayer)} MP, "
            f"{len(result.vehicles)} vehicules, {len(result.doctrines)} doctrines, "
            f"{len(result.localization)} localisations."
        )
        for warning in result.warnings:
            print(f"[avertissement] {warning}")
        if save_target:
            save_project(project, save_target)
            print(f"Projet enregistre: {save_target}")

    if args.default_roles:
        if not project:
            print("[erreur] --default-roles demande un --project ou --create-project.")
            return 2
        created = create_default_role_breeds(project, catalog)
        print(f"Roles defaut: {len(created)} breeds crees.")

    if args.default_playable:
        if not project:
            print("[erreur] --default-playable demande un --project ou --create-project.")
            return 2
        result = generate_skirmish_from_weapon_pools(project, catalog, recalculate_costs=args.recalculate_costs)
        print(
            "Escarmouche generee: "
            f"{len(result.breeds)} breeds, {len(result.squads)} squads, "
            f"{len(result.multiplayer)} entrees MP, {len(result.doctrines)} doctrines."
        )

    if args.autofill_weapons:
        if not project:
            print("[erreur] --autofill-weapons demande un --project ou --create-project.")
            return 2
        pools = autofill_weapon_pools(project, catalog)
        print(f"Listes d'armes remplies: {len(pools)} periodes.")

    if args.generate_skirmish:
        if not project:
            print("[erreur] --generate-skirmish demande un --project ou --create-project.")
            return 2
        result = generate_skirmish_from_weapon_pools(project, catalog, recalculate_costs=args.recalculate_costs)
        print(
            "Escarmouche generee: "
            f"{len(result.breeds)} breeds, {len(result.squads)} squads, "
            f"{len(result.multiplayer)} entrees MP, {len(result.doctrines)} doctrines."
        )
        for warning in result.warnings:
            print(f"[avertissement] {warning}")

    if (args.default_roles or args.default_playable or args.autofill_weapons or args.generate_skirmish) and save_target and project:
        save_project(project, save_target)
        print(f"Projet enregistre: {save_target}")

    if args.create_project and not any((args.import_faction, args.default_roles, args.default_playable, args.autofill_weapons, args.generate_skirmish)) and project:
        save_project(project, args.create_project)
        print(f"Projet cree: {args.create_project}")

    if args.scan:
        counts = {kind: len(bucket) for kind, bucket in sorted(catalog.resources.items())}
        print(json.dumps({"sources": catalog.source_count, "counts": counts, "conflicts": len(catalog.conflicts)}, indent=2))

    if args.compatible:
        ammo = catalog.weapon_ammo_index.get(args.compatible, [])
        if ammo:
            print("\n".join(ammo))
        else:
            refs = catalog.unresolved_weapon_refs.get(args.compatible, [])
            print("Compatibilite non determinee" + (f": {', '.join(refs)}" if refs else ""))

    if args.validate and project:
        for issue in validate_project(project, catalog):
            print(f"[{issue.severity}] {issue.code}: {issue.message}")

    if args.preview and project:
        plan = build_export_plan(project, catalog)
        for rel in sorted(plan.files):
            print(rel)
        for rel in sorted(plan.binary_files):
            print(rel)

    if args.export and project:
        project.sources.output_path = args.export
        issues = validate_project(project, catalog)
        errors = [issue for issue in issues if issue.severity == "erreur"]
        if errors:
            for issue in errors:
                print(f"[erreur] {issue.code}: {issue.message}")
            return 2
        result = export_project(project, args.export, catalog)
        print(f"Fichiers ecrits: {len(result.files_written)}")
        if result.backup_dir:
            print(f"Sauvegarde: {result.backup_dir}")
        for warning in result.warnings:
            print(f"[avertissement] {warning}")

    return 0


def _apply_cli_project_fields(project: FactionProject, args: argparse.Namespace) -> None:
    if args.goh_root:
        project.sources.goh_root = args.goh_root
    if args.mod:
        project.sources.personal_mods = [ModSource(Path(path).name, path) for path in args.mod]
        if not project.sources.output_path:
            project.sources.output_path = args.mod[0]
            project.sources.output_mode = "existing_mod"
    if args.faction_id:
        project.faction.faction_id = args.faction_id
    elif args.create_project and args.import_faction:
        project.faction.faction_id = args.import_faction
    if args.faction_name:
        project.faction.display_name = args.faction_name
    elif args.create_project and project.faction.faction_id:
        project.faction.display_name = project.faction.faction_id.upper()
    if args.side:
        project.faction.side = args.side
    elif args.create_project and args.import_faction:
        project.faction.side = args.import_faction
    if args.nationality:
        project.faction.nationality = args.nationality
    elif args.create_project and args.import_faction:
        project.faction.nationality = args.import_faction
    if args.reference_faction:
        project.faction.reference_faction = args.reference_faction
    elif args.create_project and args.import_faction:
        project.faction.reference_faction = args.import_faction
