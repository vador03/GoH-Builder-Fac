from __future__ import annotations

from goh_faction_builder.catalog import build_catalog
from goh_faction_builder.cli import main as cli_main
from goh_faction_builder.default_breeds import create_default_role_breeds
from goh_faction_builder.generation import build_export_plan
from goh_faction_builder.models import FactionProject
from goh_faction_builder.project_io import load_project, save_project
from goh_faction_builder.skirmish_auto import generate_skirmish_from_weapon_pools
from goh_faction_builder.validation import validate_project


def test_default_role_breeds_are_created_with_catalog_ammo(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.side = "ger"
    project.faction.nationality = "ger"
    project.faction.reference_faction = "ger"
    project.faction.periods = ["mid"]
    catalog = build_catalog(resolver, project)

    created = create_default_role_breeds(project, catalog)

    assert len(created) == 14
    assert {breed.advanced["role"] for breed in created} == {
        "rifleman",
        "leader",
        "assault",
        "machinegunner",
        "anti_tank",
        "sniper",
        "grenadier",
        "radio_operator",
        "flamethrower",
        "at_miner",
        "engineer",
        "medic",
        "tankman",
        "crew",
    }
    rifleman = next(breed for breed in project.breeds if breed.breed_id == "ager_rifleman")
    assert rifleman.path == "mp/ager/mid/ager_rifleman"
    assert rifleman.skin == "ger_heer_43"
    assert rifleman.skin != "ger_regular"
    assert [item.item_id for item in rifleman.inventory] == ["k98", "ager_custom clip ammo", "bandage_ger"]
    assert rifleman.inventory[1].compatible_with == "k98"
    assert rifleman.helmet == "helmet_ger_heer"
    at_miner = next(breed for breed in project.breeds if breed.breed_id == "ager_at_miner")
    assert "mine_detector" in [item.item_id for item in at_miner.inventory]
    assert "dynamite_ger_x3" in [item.item_id for item in at_miner.inventory]
    engineer = next(breed for breed in project.breeds if breed.breed_id == "ager_engineer")
    assert "repair_kit" in [item.item_id for item in engineer.inventory]
    sniper = next(breed for breed in project.breeds if breed.breed_id == "ager_sniper")
    assert "k98_scope" in [item.item_id for item in sniper.inventory]
    grenadier = next(breed for breed in project.breeds if breed.breed_id == "ager_grenadier")
    assert "k98_grenade_launcher" in [item.item_id for item in grenadier.inventory]
    radio = next(breed for breed in project.breeds if breed.breed_id == "ager_radio_operator")
    assert "german_radio" in [item.item_id for item in radio.inventory]
    flamethrower = next(breed for breed in project.breeds if breed.breed_id == "ager_flamethrower")
    assert "fmw_35_flame_thrower" in [item.item_id for item in flamethrower.inventory]
    assert "flame_thrower ammo" in [item.item_id for item in flamethrower.inventory]
    errors = [issue for issue in validate_project(project, catalog) if issue.severity == "erreur"]
    assert {issue.code for issue in errors} <= {"ai_no_multiplayer_units"}


def test_default_role_breeds_do_not_duplicate_existing_roles(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = FactionProject()
    project.faction.faction_id = "ager"
    catalog = build_catalog(resolver, project)

    first = create_default_role_breeds(project, catalog)
    second = create_default_role_breeds(project, catalog)

    assert len(first) == 14
    assert second == []
    assert len(project.breeds) == 14


def test_unified_skirmish_generator_creates_squads_and_localization(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.display_name = "AGER"
    project.faction.side = "ger"
    project.faction.nationality = "ger"
    project.faction.reference_faction = "ger"
    project.faction.periods = ["mid"]
    catalog = build_catalog(resolver, project)

    result = generate_skirmish_from_weapon_pools(project, catalog)
    second = generate_skirmish_from_weapon_pools(project, catalog)

    assert len(result.breeds) == 14
    assert len(result.squads) == 11
    assert len(result.multiplayer) == 11
    assert second.breeds == result.breeds
    assert len(second.squads) == 11
    assert len(second.multiplayer) == 11
    assert len(project.squads) == 11
    assert {entry.squad_id for entry in project.multiplayer} == {squad.squad_id for squad in project.squads}
    assert project.conquest == []
    assert project.research == []
    assert any(entry.context == "desc/squad/ager_mid_rifle_squad(ager)" for entry in project.localization)
    issues = validate_project(project, catalog)
    assert not [issue for issue in issues if issue.severity == "erreur"]
    plan = build_export_plan(project, catalog)
    units = plan.files["resource/set/multiplayer/units/mid/units_ager.set"]
    assert '{"ager_mid_rifle_squad(ager)"' in units
    assert "side(ager)" in units
    assert "generated_skirmish" not in units
    assert not any("/conquest/" in rel for rel in plan.files)
    assert not any("dynamic_campaign" in rel for rel in plan.files)


def test_cli_can_create_default_playable_project(tmp_path, mini_sources, capsys) -> None:
    vanilla, _mod, project_root, _resolver = mini_sources
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.display_name = "AGER"
    project.faction.side = "ger"
    project.faction.nationality = "ger"
    project.faction.reference_faction = "ger"
    project.faction.periods = ["mid"]
    project.sources.goh_root = str(vanilla)
    project.sources.project_resource_root = str(project_root)
    source_path = tmp_path / "source.gohfaction.json"
    output_path = tmp_path / "playable.gohfaction.json"
    save_project(project, source_path)

    result = cli_main(["--project", str(source_path), "--default-playable", "--save-project", str(output_path)])
    output = capsys.readouterr().out
    saved = load_project(output_path)

    assert result == 0
    assert "Escarmouche generee:" in output
    assert "recherches" not in output
    assert len(saved.breeds) == 14
    assert len(saved.squads) == 11
    assert len(saved.multiplayer) == 11
    assert saved.conquest == []
    assert saved.research == []
