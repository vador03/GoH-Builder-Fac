from __future__ import annotations

from pathlib import Path

from goh_faction_builder.catalog import build_catalog
from goh_faction_builder.cli import main as cli_main
from goh_faction_builder.generation import build_export_plan, export_project, generate_breed_file, generate_mod_info, generate_squad_entry
from goh_faction_builder.models import (
    Breed,
    Doctrine,
    FactionProject,
    InventoryItem,
    LocalizationEntry,
    MultiplayerEntry,
    Squad,
    SquadMember,
    VehicleSelection,
    project_from_dict,
    project_to_dict,
)
from goh_faction_builder.project_io import load_project, save_project
from goh_faction_builder.source_reader import SourceResolver
from goh_faction_builder.validation import validate_project


def make_project() -> FactionProject:
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.display_name = "AGER"
    project.faction.side = "ger"
    project.faction.nationality = "ger"
    project.faction.periods = ["mid"]
    project.breeds.append(
        Breed(
            breed_id="ager_rifleman",
            path="mp/ager/mid/ager_rifleman",
            skin="ger_heer_43",
            portrait="ger_regular",
            nationality="ger",
            inventory=[
                InventoryItem("k98", "weapon", filled=True),
                InventoryItem("ager_custom clip ammo", "ammo", 60, compatible_with="k98"),
            ],
        )
    )
    project.squads.append(
        Squad(
            squad_id="squad_ager_rifle",
            display_name="Groupe AGER",
            period="mid",
            cost=80,
            members=[SquadMember("ager_rifleman", 8)],
        )
    )
    project.multiplayer.append(MultiplayerEntry("squad_ager_rifle", period="mid", cost=80))
    project.localization.append(LocalizationEntry("desc/squad/squad_ager_rifle(ger)", "AGER Squad", "Groupe AGER"))
    return project


def test_breed_generation() -> None:
    text = generate_breed_file(make_project().breeds[0])
    assert '{item "k98" filled}' in text
    assert '{item "ager_custom clip ammo" 60}' in text
    assert "{breed" in text


def test_export_plan_writes_ability_include_next_to_breeds() -> None:
    plan = build_export_plan(make_project())
    ability_path = "resource/set/breed/mp/ager/mid/ability.inc"

    assert ability_path in plan.files
    assert '(include "/set/breed/presets/perks/specialties.inc")' in plan.files[ability_path]


def test_validation_rejects_unknown_skin(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = make_project()
    project.breeds[0].skin = "ger_regular"
    catalog = build_catalog(resolver, project)

    issues = validate_project(project, catalog)

    assert "skin_not_found" in {issue.code for issue in issues}


def test_squad_generation_uses_counted_preset() -> None:
    project = make_project()
    squad = project.squads[0]
    text = generate_squad_entry(project, squad, conquest=True)
    assert '"squad_with1types_conquest"' in text
    assert "c1(ager_rifleman:8)" in text

    mp_text = generate_squad_entry(project, squad, conquest=False, multiplayer_entry=project.multiplayer[0])
    assert mp_text.startswith('{"squad_ager_rifle(ager)"')
    assert "side(ager)" in mp_text
    assert '"squad_with1types"' in mp_text
    assert "cd(0)" in mp_text
    assert "ci(180)" in mp_text
    assert "b(inf1)" in mp_text
    assert "t(infantry)" in mp_text
    assert "%cd" not in mp_text
    assert "t()" not in mp_text


def test_export_side_override_allows_existing_visible_lobby_slot() -> None:
    project = make_project()
    project.faction.faction_id = "fib"
    project.quick_multiplayer_templates["export_side_override"] = "ger"
    project.breeds[0].path = "mp/fib/mid/fib_rifleman"
    project.breeds[0].breed_id = "fib_rifleman"
    project.squads[0].squad_id = "fib_rifle_squad"
    project.squads[0].members[0].breed_id = "fib_rifleman"
    project.multiplayer[0].squad_id = "fib_rifle_squad"

    plan = build_export_plan(project)
    inf = plan.files["resource/set/multiplayer/units/mid/inf_fib.set"]
    units = plan.files["resource/set/multiplayer/units/mid/units_fib.set"]

    assert "resource/set/multiplayer/armies/fib.set" in plan.files
    assert "mp/fib/mid/fib_rifleman" in inf
    assert "side(ger)" in inf
    assert '"fib_rifle_squad(ger)"' in units
    assert "side(fib)" not in inf + units


def test_multiplayer_skirmish_and_localization_generation() -> None:
    plan = build_export_plan(make_project())
    assert "resource/set/multiplayer/units/early/units_ager.set" in plan.files
    assert "resource/set/multiplayer/units/mid/units_ager.set" in plan.files
    assert "resource/set/multiplayer/units/late/units_ager.set" in plan.files
    assert "resource/set/multiplayer/units/common.set" in plan.files
    assert "resource/set/multiplayer/units/roster_early.set" in plan.files
    assert "resource/set/multiplayer/units/roster_mid.set" in plan.files
    assert "resource/set/multiplayer/units/roster_late.set" in plan.files
    assert "resource/set/multiplayer/units/only_roster_early.set" in plan.files
    assert "resource/set/multiplayer/units/only_roster_mid.set" in plan.files
    assert "resource/set/multiplayer/units/only_roster_late.set" in plan.files
    assert not any("/conquest/" in rel for rel in plan.files)
    assert not any("dynamic_campaign" in rel for rel in plan.files)
    assert "localizations/default/interface/text/desc/desc_faction_ager.pot" in plan.files
    assert '(include "roster_early.set")' in plan.files["resource/set/multiplayer/units/common.set"]
    assert '(include "roster_mid.set")' in plan.files["resource/set/multiplayer/units/common.set"]
    assert '(include "roster_late.set")' in plan.files["resource/set/multiplayer/units/common.set"]
    assert "only_roster_mid.set" not in plan.files["resource/set/multiplayer/units/common.set"]
    assert "period(early)" in plan.files["resource/set/multiplayer/units/early/units_ager.set"]
    assert "d(mid_ager_allround)" in plan.files["resource/set/multiplayer/units/mid/units_ager.set"]
    assert "period(late)" in plan.files["resource/set/multiplayer/units/late/units_ager.set"]
    assert "d(mid_ager_defensive)" in plan.files["resource/set/multiplayer/units/mid/units_ager.set"]
    assert "d(mid_ager_offensive)" in plan.files["resource/set/multiplayer/units/mid/units_ager.set"]
    assert "d(mid_ager_irregular)" in plan.files["resource/set/multiplayer/units/mid/units_ager.set"]
    assert "d(mid_ager_support)" in plan.files["resource/set/multiplayer/units/mid/units_ager.set"]


def test_custom_doctrines_filter_by_period_and_reference_squads() -> None:
    project = make_project()
    project.doctrines = [
        Doctrine("shock", "Shock", periods=["mid"], squad_ids=["squad_ager_rifle"]),
        Doctrine("reserve", "Reserve", periods=["late"], squad_ids=["squad_ager_rifle"]),
    ]

    plan = build_export_plan(project)
    units = plan.files["resource/set/multiplayer/units/mid/units_ager.set"]
    loc = plan.files["localizations/default/interface/text/desc/desc_faction_ager.pot"]
    issues = validate_project(project)

    assert "d(mid_ager_shock)" in units
    assert "d(mid_ager_reserve)" not in units
    assert 'msgctxt "mp/lobby/doctrine/mid_ager_shock"' in loc
    assert 'msgctxt "mp/lobby/doctrine/mid_ager_reserve"' not in loc
    assert not [issue for issue in issues if issue.code == "doctrine_squad_missing"]


def test_mod_info_uses_non_blocking_max_game_version() -> None:
    text = generate_mod_info(make_project())

    assert '{minGameVersion "1.000"}' in text
    assert '{maxGameVersion "9.999"}' in text


def test_existing_mod_export_repairs_restrictive_mod_info(tmp_path) -> None:
    project = make_project()
    project.sources.output_mode = "existing_mod"
    project.sources.output_path = str(tmp_path)
    (tmp_path / "mod.info").write_text(
        "\n".join(
            [
                "{mod",
                '\t{name "Pax_Ferrum"}',
                '\t{desc "Existing mod"}',
                '\t{minGameVersion "1.500"}',
                '\t{maxGameVersion "1.510"}',
                "}",
                "",
            ]
        ),
        encoding="utf-8",
    )

    result = export_project(project, tmp_path)
    mod_info = (tmp_path / "mod.info").read_text(encoding="utf-8")
    issues = validate_project(project)

    assert tmp_path / "mod.info" in result.files_written
    assert '{name "Pax_Ferrum"}' in mod_info
    assert '{minGameVersion "1.000"}' in mod_info
    assert '{maxGameVersion "9.999"}' in mod_info
    assert not [issue for issue in issues if issue.code == "mod_info_compatibility"]


def test_inf_exports_are_filtered_by_breed_period() -> None:
    project = make_project()
    project.faction.periods = ["early", "mid"]
    project.breeds.append(
        Breed(
            breed_id="ager_early_rifleman",
            path="mp/ager/early/ager_early_rifleman",
            skin="ger_heer_43",
            portrait="ger_regular",
        )
    )

    plan = build_export_plan(project)
    early_inf = plan.files["resource/set/multiplayer/units/early/inf_ager.set"]
    mid_inf = plan.files["resource/set/multiplayer/units/mid/inf_ager.set"]

    assert "mp/ager/early/ager_early_rifleman" in early_inf
    assert "mp/ager/mid/ager_rifleman" not in early_inf
    assert "mp/ager/mid/ager_rifleman" in mid_inf
    assert "mp/ager/early/ager_early_rifleman" not in mid_inf


def test_empty_period_exports_reuse_available_multiplayer_units() -> None:
    project = make_project()
    project.faction.periods = ["early", "mid"]
    project.breeds[0].path = "mp/ager/early/ager_rifleman"
    project.squads[0].period = "early"
    project.multiplayer[0].period = "early"

    plan = build_export_plan(project)
    mid_inf = plan.files["resource/set/multiplayer/units/mid/inf_ager.set"]
    mid_units = plan.files["resource/set/multiplayer/units/mid/units_ager.set"]

    assert "mp/ager/mid/ager_rifleman" in mid_inf
    assert "mp/ager/early/ager_rifleman" not in mid_inf
    assert "resource/set/breed/mp/ager/mid/ager_rifleman.set" in plan.files
    assert "period(mid)" in mid_inf
    assert "period(mid)" in mid_units
    assert "period(early)" not in mid_units
    assert "d(mid_ager_allround)" in mid_units


def test_roster_exports_append_faction_to_vanilla_rosters(mini_sources) -> None:
    vanilla, _mod, _project_root, _resolver = mini_sources
    (vanilla / "set/multiplayer/units/roster_mid.set").write_text(
        ';SDL\n(include "settings.set")\n(include "mid/inf_ger.set")\n(include "mid/units_ger.set")\n',
        encoding="utf-8",
    )
    (vanilla / "set/multiplayer/units/only_roster_mid.set").write_text(
        ';SDL\n{units\n\t(include "roster_mid.set")\n}\n',
        encoding="utf-8",
    )
    (vanilla / "set/multiplayer/units/common.set").write_text(
        ';SDL\n{units\n\t(include "roster_early.set")\n\t(include "roster_mid.set")\n\t(include "roster_late.set")\n}\n',
        encoding="utf-8",
    )
    (vanilla / "set/multiplayer/units/settings.set").write_text("; settings\n", encoding="utf-8")
    (vanilla / "set/multiplayer/units/settings_inf.set").write_text("; settings inf\n", encoding="utf-8")
    catalog = build_catalog(SourceResolver.from_roots(goh_root=str(vanilla)), make_project())

    plan = build_export_plan(make_project(), catalog)
    roster_mid = plan.files["resource/set/multiplayer/units/roster_mid.set"]
    common = plan.files["resource/set/multiplayer/units/common.set"]

    assert '(include "mid/units_ger.set")' in roster_mid
    assert '(include "mid/inf_ager.set")' in roster_mid
    assert '(include "mid/units_ager.set")' in roster_mid
    assert roster_mid.count('mid/units_ager.set') == 1
    assert '(include "roster_early.set")' in common
    assert '(include "roster_mid.set")' in common
    assert '(include "roster_late.set")' in common
    assert plan.files["resource/set/multiplayer/units/settings.set"] == "; settings\n"
    assert plan.files["resource/set/multiplayer/units/settings_inf.set"] == "; settings inf\n"
    assert not any("/conquest/" in rel for rel in plan.files)


def test_multiplayer_alliances_export_append_faction_to_lobby_preset(mini_sources) -> None:
    vanilla, _mod, _project_root, _resolver = mini_sources
    (vanilla / "set/multiplayer/armies").mkdir(parents=True, exist_ok=True)
    (vanilla / "set/multiplayer/games/presets").mkdir(parents=True, exist_ok=True)
    (vanilla / "set/multiplayer/armies/ger.set").write_text(
        '{army\n\t{id 0}\n\t{title "mp/army/ger"}\n\t{icon "/interface/pages/multi/flag_ger"}\n}\n',
        encoding="utf-8",
    )
    (vanilla / "set/multiplayer/armies/fin.set").write_text(
        '{army\n\t{id 4}\n\t{title "mp/army/fin"}\n\t{icon "/interface/pages/multi/flag_fin"}\n}\n',
        encoding="utf-8",
    )
    (vanilla / "set/multiplayer/games/presets/alliances_generic.inc").write_text(
        "\n".join(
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
        ),
        encoding="utf-8",
    )
    (vanilla / "set/multiplayer/games/battle_zones.set").write_text(
        '{game\n\t{teamSettings\n\t\t{armySelectionMode alliance}\n\t\t{alliances\n\t\t\t(include "presets/alliances_generic.inc")\n\t\t}\n\t}\n}\n',
        encoding="utf-8",
    )
    (vanilla / "set/multiplayer/games/presets/presets_battlezones.inc").write_text(
        '; SDL\n(include "preset_mid.inc")\n',
        encoding="utf-8",
    )
    catalog = build_catalog(SourceResolver.from_roots(goh_root=str(vanilla)), make_project())

    plan = build_export_plan(make_project(), catalog)
    alliances = plan.files["resource/set/multiplayer/games/presets/alliances_generic.inc"]
    army_file = plan.files["resource/set/multiplayer/armies/ager.set"]
    battle_zones = plan.files["resource/set/multiplayer/games/battle_zones.set"]
    battlezone_presets = plan.files["resource/set/multiplayer/games/presets/presets_battlezones.inc"]

    assert '{armies "ger"}' in alliances
    assert '{armies "fin"}' in alliances
    assert '{armies "ager"}' in alliances
    assert alliances.count('{armies "ager"}') == 2
    assert "\t{id 20}" in army_file
    assert '(include "presets/alliances_generic.inc")' in battle_zones
    assert '(include "preset_mid.inc")' in battlezone_presets


def test_validation_accepts_complete_minimal_project(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = make_project()
    catalog = build_catalog(resolver, project)
    issues = validate_project(project, catalog)
    assert not [i for i in issues if i.severity == "erreur"]


def test_validation_detects_missing_squad_preset(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = make_project()
    catalog = build_catalog(resolver, project)
    catalog.resources["preset"].pop("squad_with1types")

    issues = validate_project(project, catalog)

    assert any(
        issue.code == "squad_preset_missing" and "squad_with1types" in issue.message
        for issue in issues
    )


def test_validation_rejects_vehicle_gun_as_infantry_weapon(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = make_project()
    project.breeds[0].inventory[0] = InventoryItem("kwk40", "weapon", filled=True)
    catalog = build_catalog(resolver, project)

    issues = validate_project(project, catalog)

    assert any(issue.code == "weapon_not_infantry" for issue in issues)


def test_validation_warns_when_multiplayer_period_does_not_match_breed_path() -> None:
    project = make_project()
    project.faction.periods = ["early", "mid"]
    project.multiplayer[0].period = "early"

    issues = validate_project(project)

    assert any(issue.code == "breed_period_mismatch" for issue in issues)


def test_validation_detects_missing_source_paths(tmp_path: Path) -> None:
    project = make_project()
    project.sources.goh_root = str(tmp_path / "missing_game")
    project.sources.output_mode = "existing_mod"
    project.sources.output_path = str(tmp_path / "missing_mod")

    issues = validate_project(project)

    assert any(issue.code == "source_path_missing" and issue.field == "goh_root" for issue in issues)
    assert any(issue.code == "output_path_missing" and issue.field == "output_path" for issue in issues)


def test_cli_export_refuses_project_with_blocking_errors(tmp_path: Path, capsys) -> None:
    project = make_project()
    path = tmp_path / "project.gohfaction.json"
    save_project(project, path)

    result = cli_main(["--project", str(path), "--export", str(tmp_path / "exported")])
    output = capsys.readouterr().out

    assert result == 2
    assert "[erreur]" in output
    assert not (tmp_path / "exported" / "mod.info").exists()


def test_project_save_and_load(tmp_path: Path) -> None:
    path = tmp_path / "ager.gohfaction.json"
    project = make_project()
    project.resource_category_overrides["weapon/k98"] = "Sniper/Marksman rifle"
    project.vehicles.append(VehicleSelection("ager_tank", crew_count=3, commander_count=1, passenger_count=2))
    save_project(project, path)
    loaded = load_project(path)
    assert loaded.faction.faction_id == "ager"
    assert loaded.breeds[0].inventory[1].item_id == "ager_custom clip ammo"
    assert loaded.resource_category_overrides["weapon/k98"] == "Sniper/Marksman rifle"
    assert loaded.vehicles[0].crew_count == 3
    assert loaded.vehicles[0].commander_count == 1


def test_project_loader_ignores_unknown_future_fields() -> None:
    data = project_to_dict(make_project())
    data["future_top_level"] = True
    data["faction"]["future_field"] = "ignored"
    data["breeds"][0]["future_field"] = "ignored"
    data["breeds"][0]["inventory"][0]["future_field"] = "ignored"
    data["squads"][0]["future_field"] = "ignored"
    data["squads"][0]["members"][0]["future_field"] = "ignored"
    data["multiplayer"][0]["future_field"] = "ignored"
    data["conquest"] = [{"squad_id": "legacy_conquest", "future_field": "ignored"}]
    data["research"] = [{"node_id": "legacy_research", "unlock_id": "legacy(ger)", "future_field": "ignored"}]
    data["localization"][0]["future_field"] = "ignored"

    loaded = project_from_dict(data)

    assert loaded.faction.faction_id == "ager"
    assert loaded.breeds[0].inventory[0].item_id == "k98"
    assert loaded.multiplayer[0].raw_options == ""
    assert loaded.conquest[0].raw_options == ""


def test_complete_export_scenario(tmp_path: Path, mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = make_project()
    project.sources.output_path = str(tmp_path / "exported_mod")
    catalog = build_catalog(resolver, project)
    result = export_project(project, project.sources.output_path, catalog)
    rels = {p.relative_to(result.output_dir).as_posix() for p in result.files_written}
    assert "mod.info" in rels
    assert "resource/set/breed/mp/ager/mid/ager_rifleman.set" in rels
    assert "resource/set/breed/mp/ager/mid/ability.inc" in rels
    assert "resource/set/multiplayer/units/mid/units_ager.set" in rels
    assert "resource/set/multiplayer/units/conquest/units_ager.set" not in rels
    assert "resource/set/dynamic_campaign/unit_research_ager.set" not in rels
    assert "localizations/fr/interface/text/desc/desc_faction_ager.po" in rels
    issues = validate_project(project, catalog)
    assert not [i for i in issues if i.severity == "erreur"]


def test_integrated_custom_vehicle_resources_are_exported(tmp_path: Path, mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = make_project()
    project.vehicles.append(VehicleSelection("ager_tank", source="AGER", mode="integrate", category="tank"))
    project.sources.output_path = str(tmp_path / "exported_mod")
    catalog = build_catalog(resolver, project)

    result = export_project(project, project.sources.output_path, catalog)

    rels = {p.relative_to(result.output_dir).as_posix() for p in result.files_written}
    assert "resource/entity/-vehicle/ager/tank/ager_tank/ager_tank.def" in rels
    assert "resource/entity/-vehicle/ager/tank/ager_tank/ager_vehicle.inc" in rels
    assert "resource/entity/-vehicle/ager/tank/ager_tank/ager_tank.mdl" in rels
    assert "resource/entity/-vehicle/ager/tank/ager_tank/ager_tank.mtl" in rels
    assert "resource/entity/-vehicle/ager/tank/ager_tank/ager_tank.ply" in rels
    assert "resource/texture/ager/ager_tank.dds" in rels
    assert (result.output_dir / "resource/texture/ager/ager_tank.dds").read_text(encoding="utf-8").strip() == "ddsdata"
    issues = validate_project(project, catalog)
    assert not [i for i in issues if i.code == "custom_dependency_missing"]


def test_custom_visual_assets_referenced_by_breeds_are_exported(tmp_path: Path, mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = make_project()
    project.breeds[0].portrait = "/texture/ager/ager_tank.dds"
    project.sources.output_path = str(tmp_path / "exported_mod")
    catalog = build_catalog(resolver, project)

    result = export_project(project, project.sources.output_path, catalog)

    rels = {p.relative_to(result.output_dir).as_posix() for p in result.files_written}
    assert "resource/texture/ager/ager_tank.dds" in rels
    assert not [warning for warning in result.warnings if "Ressource visuelle introuvable" in warning]
