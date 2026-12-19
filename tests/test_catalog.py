from __future__ import annotations

from goh_faction_builder.catalog import ammo_candidates_for_filling, build_catalog, filling_refs
from goh_faction_builder.classification import is_infantry_weapon, is_playable_vehicle, is_vehicle_weapon, normalize_search_text
from goh_faction_builder.models import FactionProject


def test_source_priority_mod_overrides_vanilla(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    catalog = build_catalog(resolver)
    k98 = catalog.get("weapon", "k98")
    assert k98 is not None
    assert k98.origin_name == "AGER"
    assert any(c.resource_id == "k98" for c in catalog.conflicts)


def test_weapon_and_ammo_detection(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    catalog = build_catalog(resolver)
    assert "k98" in catalog.ids("weapon")
    assert "kwk40" in catalog.ids("weapon")
    assert "ager_custom clip ammo" in catalog.ids("ammo")
    assert "rifle_ger clip ammo" in catalog.ids("ammo")


def test_weapon_classification_separates_infantry_and_vehicle_weapons(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    catalog = build_catalog(resolver)
    k98 = catalog.get("weapon", "k98")
    kwk40 = catalog.get("weapon", "kwk40")
    assert k98 is not None and is_infantry_weapon(k98)
    assert k98.metadata["resource_category"] == "Rifle"
    assert kwk40 is not None and is_vehicle_weapon(kwk40)
    assert kwk40.metadata["resource_category"] == "Tank gun"


def test_accent_insensitive_search_normalization() -> None:
    assert normalize_search_text("Mitrailleuse légère Élite") == "mitrailleuse legere elite"


def test_manual_category_override_is_applied_after_rescan(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    project = FactionProject()
    project.resource_category_overrides["weapon/k98"] = "Sniper/Marksman rifle"
    catalog = build_catalog(resolver, project)
    assert catalog.get("weapon", "k98").metadata["resource_category"] == "Sniper/Marksman rifle"  # type: ignore[union-attr]
    assert catalog.get("weapon", "k98").metadata["manual_category"] is True  # type: ignore[union-attr]


def test_vehicle_detection_from_resource_entity_tree(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    catalog = build_catalog(resolver)
    vehicle = catalog.get("vehicle", "ager_tank")
    assert vehicle is not None
    assert vehicle.origin_name == "AGER"
    assert vehicle.path == "entity/-vehicle/ager/tank/ager_tank/ager_tank.def"
    assert vehicle.metadata["side"] == "ager"
    assert vehicle.metadata["category"] == "tank"
    assert vehicle.metadata["crew_count"] == 3


def test_destroyed_vehicle_variants_are_marked_non_playable(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    catalog = build_catalog(resolver)
    normal = catalog.get("vehicle", "ager_tank")
    destroyed = catalog.get("vehicle", "ager_tank_x")
    assert normal is not None and is_playable_vehicle(normal)
    assert destroyed is not None and not is_playable_vehicle(destroyed)


def test_squad_preset_detection_from_units_files(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    catalog = build_catalog(resolver)
    assert "squad_with1types" in catalog.ids("preset")
    assert "squad_with4types" in catalog.ids("preset")
    assert "squad_with1types_conquest" in catalog.ids("preset")
    assert "squad_with4types_conquest" in catalog.ids("preset")


def test_breed_visual_references_and_perks_are_cataloged(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    catalog = build_catalog(resolver)
    assert "ger_heer_43" in catalog.ids("skin")
    assert "ger_regular" in catalog.ids("portrait")
    assert "rifle" in catalog.ids("icon")
    assert "grenadier" in catalog.ids("perk")
    assert not [conflict for conflict in catalog.conflicts if conflict.resource_type in {"skin", "portrait", "icon"}]


def test_compatible_ammunition_from_real_filling_fields(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    catalog = build_catalog(resolver)
    assert catalog.weapon_ammo_index["k98"] == ["ager_custom clip ammo"]
    assert catalog.weapon_ammo_index["ager_custom_rifle"] == ["ager_custom clip ammo"]
    assert catalog.weapon_ammo_index["fmw_35_flame_thrower"] == ["flame_thrower ammo"]


def test_manual_weapon_ammo_links_are_reused(mini_sources) -> None:
    _vanilla, _mod, _project, resolver = mini_sources
    project = FactionProject()
    project.manual_weapon_ammo_links["k98"] = ["manual_special ammo"]
    catalog = build_catalog(resolver, project)
    assert "manual_special ammo" in catalog.weapon_ammo_index["k98"]


def test_ammo_candidate_normalization() -> None:
    ammo = {"rifle_ger clip ammo", "mgun_ger belt ammo", "mgun_ger drum ammo", "flame_thrower ammo"}
    assert ammo_candidates_for_filling("ammo rifle_ger clip", ammo) == ["rifle_ger clip ammo"]
    assert ammo_candidates_for_filling("mgun_ger", ammo) == ["mgun_ger belt ammo", "mgun_ger drum ammo"]
    assert ammo_candidates_for_filling("fuel", ammo) == ["flame_thrower ammo"]


def test_tuple_filling_refs_from_flame_throwers_are_detected() -> None:
    assert filling_refs('{from "pattern flame_thrower"}\n("filling" fuel(100))') == [("fuel", 100.0)]


def test_non_ammo_fillings_do_not_create_unresolved_ammo_warnings(mini_sources) -> None:
    vanilla, _mod, _project, _resolver = mini_sources
    path = vanilla / "set/stuff/rifle/binocular"
    path.write_text('{from "pattern binocular"\n    {filling "light" 1}\n}\n', encoding="utf-8")
    from goh_faction_builder.source_reader import SourceResolver

    catalog = build_catalog(SourceResolver.from_roots(goh_root=str(vanilla)))

    assert "binocular" not in catalog.unresolved_weapon_refs
