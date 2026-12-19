from __future__ import annotations

from goh_faction_builder.catalog import build_catalog
from goh_faction_builder.classification import looks_destroyed_vehicle_variant
from goh_faction_builder.generation import build_export_plan
from goh_faction_builder.models import Doctrine, FactionProject, LocalizationEntry, PeriodWeaponPool, Squad, VehicleSelection
from goh_faction_builder.skirmish_auto import generate_skirmish_from_weapon_pools
from goh_faction_builder.validation import validate_project


def test_skirmish_auto_generates_period_breeds_squads_mp_and_doctrines(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = _project_with_weapon_pools(["early", "mid", "late"])
    catalog = build_catalog(resolver, project)

    result = generate_skirmish_from_weapon_pools(project, catalog)
    plan = build_export_plan(project, catalog)
    mid_units = plan.files["resource/set/multiplayer/units/mid/units_ager.set"]

    assert len(result.breeds) == 42
    assert len(result.squads) == 33
    assert len(result.multiplayer) == 33
    assert [doctrine.doctrine_id for doctrine in project.doctrines] == ["allround", "offensive", "defensive"]
    assert '{"ager_mid_rifle_squad(ager)"' in mid_units
    assert "side(ager)" in mid_units
    assert "generated_skirmish" not in mid_units
    assert "d(mid_ager_allround)" in mid_units
    assert not any("/conquest/" in rel for rel in plan.files)
    assert not any("dynamic_campaign" in rel for rel in plan.files)

    rifleman = next(breed for breed in project.breeds if breed.breed_id == "ager_mid_rifleman")
    assert rifleman.skin == "ger_heer_43"
    assert rifleman.helmet == "helmet_ger_heer"
    assert "bandage_ger" in [item.item_id for item in rifleman.inventory]
    assert not [issue for issue in validate_project(project, catalog) if issue.severity == "erreur"]


def test_skirmish_auto_generates_vehicle_squad_with_original_vehicle_icon(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = _project_with_weapon_pools(["mid"])
    project.vehicles = [VehicleSelection("ager_tank", source="AGER", category="tank", period="mid")]
    project.doctrines = [Doctrine("armor", "Armor", periods=["mid"], categories=["tank"])]
    catalog = build_catalog(resolver, project)

    result = generate_skirmish_from_weapon_pools(project, catalog)
    plan = build_export_plan(project, catalog)
    units = plan.files["resource/set/multiplayer/units/mid/units_ager.set"]
    squad = next(squad for squad in project.squads if squad.squad_id == "ager_mid_ager_tank")
    mp = next(entry for entry in project.multiplayer if entry.squad_id == squad.squad_id)

    assert squad in result.squads
    assert squad.vehicles == ["ager_tank"]
    assert sum(member.count for member in squad.members) == 3
    assert "vehicle_icon:ager_tank" in squad.tags
    assert mp.category == "tank"
    assert mp.cost > 0
    assert "vehicle(ager_tank)" in units
    assert '("squad_vehicle2"' in units
    assert "d(mid_ager_armor)" in units
    assert '("squad_vehicle2_doctrine"' in units


def test_skirmish_auto_preserves_manual_mp_cost_until_recalculate(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = _project_with_weapon_pools(["mid"])
    catalog = build_catalog(resolver, project)

    generate_skirmish_from_weapon_pools(project, catalog)
    entry = next(entry for entry in project.multiplayer if entry.squad_id == "ager_mid_rifle_squad")
    entry.cost = 177

    generate_skirmish_from_weapon_pools(project, catalog)
    preserved = next(entry for entry in project.multiplayer if entry.squad_id == "ager_mid_rifle_squad")
    assert preserved.cost == 177

    generate_skirmish_from_weapon_pools(project, catalog, recalculate_costs=True)
    recalculated = next(entry for entry in project.multiplayer if entry.squad_id == "ager_mid_rifle_squad")
    assert recalculated.cost > 0
    assert recalculated.cost != 177


def test_destroyed_vehicle_filter_matches_suffixes_without_middle_x() -> None:
    assert looks_destroyed_vehicle_variant("ager_tank_x", "entity/-vehicle/ager/tank/ager_tank_x/ager_tank_x.def")
    assert looks_destroyed_vehicle_variant("ager_tank_xx", "entity/-vehicle/ager/tank/ager_tank_xx/ager_tank_xx.def")
    assert looks_destroyed_vehicle_variant("ager_wreck", "entity/-vehicle/ager/tank/ager_wreck/ager_wreck.def")
    assert not looks_destroyed_vehicle_variant("valid_xylophone", "entity/-vehicle/ager/test/valid_xylophone.def")


def test_skirmish_regeneration_preserves_manual_localization(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    project = _project_with_weapon_pools(["mid"])
    project.squads = [Squad("ager_custom_squad", display_name="Custom Squad")]
    project.localization = [LocalizationEntry("desc/squad/ager_custom_squad(ger)", "Custom", "Personnalise")]
    catalog = build_catalog(resolver, project)

    generate_skirmish_from_weapon_pools(project, catalog)
    generate_skirmish_from_weapon_pools(project, catalog)

    preserved = [entry for entry in project.localization if entry.context == "desc/squad/ager_custom_squad(ger)"]
    generated = [entry for entry in project.localization if entry.context == "desc/squad/ager_mid_rifle_squad(ager)"]
    assert len(preserved) == 1
    assert preserved[0].french == "Personnalise"
    assert len(generated) == 1


def _project_with_weapon_pools(periods: list[str]) -> FactionProject:
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.display_name = "AGER"
    project.faction.side = "ger"
    project.faction.nationality = "ger"
    project.faction.reference_faction = "ger"
    project.faction.periods = periods
    project.weapon_pools = [
        PeriodWeaponPool(
            period,
            rifles=["k98"],
            machineguns=["k98"],
            sniper_rifles=["k98_scope"],
            antitank_weapons=["k98_grenade_launcher"],
            flamethrowers=["fmw_35_flame_thrower"],
            pistols=["k98"],
        )
        for period in periods
    ]
    return project
