from __future__ import annotations

from pathlib import Path

from goh_faction_builder.catalog import build_catalog
from goh_faction_builder.cli import main as cli_main
from goh_faction_builder.faction_import import catalog_factions, catalog_factions_for_source, catalog_periods_for_faction, import_faction_from_catalog
from goh_faction_builder.generation import generate_breed_file, generate_inf_file, generate_localization_files, generate_squad_entry
from goh_faction_builder.models import FactionProject, ModSource
from goh_faction_builder.project_io import load_project, save_project
from goh_faction_builder.skirmish_auto import derive_weapon_pools_from_breeds
from goh_faction_builder.source_reader import SourceResolver
from goh_faction_builder.validation import validate_project


def test_catalog_faction_import_clones_breeds_squads_rosters_and_raw_options(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _write(
        vanilla / "set/multiplayer/units/mid/units_ger_extra.set",
        """
("squad_with2types" side(ger) period(mid) name(ger_special_squad) category(inf2) lvl(lvl3) cost(125) cooldown(45) score(2) spawn(zone("front line")) c1(rifleman_1:2) c2(rifleman_1:1) vehicle(ager_tank))
""",
    )
    _write(
        vanilla / "set/multiplayer/units/mid/inf_ger.set",
        """
{"mp/ger/mid/rifleman_1" ("inf_miner" side(ger) period(mid) cost(40) cp(2))}
""",
    )
    _write(
        vanilla / "set/multiplayer/units/conquest/inf_ger.set",
        """
{"mp/ger/mid/rifleman_1" ("inf_miner" side(ger) cost(35) cp(2))}
""",
    )
    _write(
        vanilla / "set/dynamic_campaign/unit_research_ger.set",
        """
{IconGap 28}
    {positions
        {"ger_special_squad(ger)" 3 4}
    }
    {"ger_special_squad(ger)" requires "squad_preset_1(ger)" costs 2 position 3 4}
""",
    )
    _write(
        vanilla / "fr/interface/text/desc/desc_breed_mp_ger.po",
        """
msgctxt "desc/human/mp/ger/mid/rifleman_1"
msgid "Rifleman"
msgstr "Fusilier"
""",
    )
    _write(
        vanilla / "default/interface/text/desc/desc_squad_ger.pot",
        """
msgctxt "desc/squad/ger_special_squad(ger)"
msgid "Special Squad"
msgstr ""
""",
    )
    _write(
        vanilla / "fr/interface/text/desc/desc_squad_ger.po",
        """
msgctxt "desc/squad/ger_special_squad(ger)"
msgid "Special Squad"
msgstr "Groupe special"
""",
    )
    _write(
        vanilla / "default/interface/text/desc/desc_doctrine_ger.pot",
        """
msgctxt "mp/lobby/doctrine/mid_ger_allround"
msgid "All-Round Doctrine"
msgstr ""
""",
    )
    _write(
        vanilla / "fr/interface/text/desc/desc_doctrine_ger.po",
        """
msgctxt "mp/lobby/doctrine/mid_ger_allround"
msgid "All-Round Doctrine"
msgstr "Doctrine polyvalente"
""",
    )
    resolver = SourceResolver.from_roots(
        goh_root=str(vanilla),
        personal_mods=[ModSource("AGER", str(mod))],
        project_root=str(project_root),
    )
    catalog = build_catalog(resolver, include_raw=False)
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.side = "ger"
    project.faction.nationality = "ger"
    project.faction.periods = ["mid"]

    result = import_faction_from_catalog(project, catalog, "ger", periods=["mid"])

    assert "ger" in catalog_factions(catalog)
    assert catalog_periods_for_faction(catalog, "ger") == ["mid"]
    assert result.breeds
    imported_breed = next(breed for breed in project.breeds if breed.breed_id == "ager_rifleman_1")
    assert imported_breed.path == "mp/ager/mid/ager_rifleman_1"
    assert imported_breed.advanced["source_breed"] == "mp/ger/mid/rifleman_1"
    assert imported_breed.advanced["preserve_source_raw"] is True
    assert imported_breed.advanced["inf_raw_entry_mp"].startswith('{"mp/ager/mid/ager_rifleman_1"')
    assert "inf_raw_entry_conquest" not in imported_breed.advanced
    assert [item.item_id for item in imported_breed.inventory] == ["k98", "rifle_ger clip ammo"]
    assert "{icon_priority 2}" in generate_breed_file(imported_breed)
    assert '("inf_miner" side(ager) period(mid) cost(40) cp(2))' in generate_inf_file(project, "mid", conquest=False)

    special_squad = next(squad for squad in project.squads if squad.squad_id == "ager_special_squad")
    assert [(member.breed_id, member.count) for member in special_squad.members] == [
        ("ager_rifleman_1", 2),
        ("ager_rifleman_1", 1),
    ]
    assert special_squad.vehicles == ["ager_tank"]
    assert project.vehicles[0].vehicle_id == "ager_tank"
    assert project.vehicles[0].crew_count == 3

    mp = next(entry for entry in project.multiplayer if entry.squad_id == "ager_special_squad")
    assert mp.category == "inf2"
    assert mp.level == "lvl3"
    assert mp.cost == 125
    assert "cooldown(45)" in mp.raw_options
    assert "score(2)" in mp.raw_options
    assert 'spawn(zone("front line"))' in mp.raw_options
    generated = generate_squad_entry(project, special_squad, conquest=False, multiplayer_entry=mp)
    assert "cooldown(45)" in generated
    assert "score(2)" in generated
    assert 'spawn(zone("front line"))' in generated
    assert project.research == []
    loc = {entry.context: entry for entry in project.localization}
    assert loc["desc/human/mp/ager/mid/ager_rifleman_1"].english == "Rifleman"
    assert loc["desc/human/mp/ager/mid/ager_rifleman_1"].french == "Fusilier"
    assert loc["desc/squad/ager_special_squad(ager)"].english == "Special Squad"
    assert loc["desc/squad/ager_special_squad(ager)"].french == "Groupe special"
    assert loc["mp/lobby/doctrine/mid_ager_allround"].english == "All-Round Doctrine"
    assert loc["mp/lobby/doctrine/mid_ager_allround"].french == "Doctrine polyvalente"
    loc_files = generate_localization_files(project)
    assert 'msgctxt "desc/squad/ager_special_squad(ager)"' in loc_files[
        "localizations/default/interface/text/desc/desc_faction_ager.pot"
    ]
    assert 'msgstr "Groupe special"' in loc_files["localizations/fr/interface/text/desc/desc_faction_ager.po"]
    issue_codes = {issue.code for issue in validate_project(project, catalog)}
    assert "missing_mp" not in issue_codes
    assert "missing_conquest" not in issue_codes
    assert "research_unplaced" not in issue_codes


def test_catalog_faction_import_is_idempotent(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    catalog = build_catalog(resolver, include_raw=False)
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.side = "ger"
    project.faction.periods = ["mid"]

    first = import_faction_from_catalog(project, catalog, "ger", periods=["mid"])
    second = import_faction_from_catalog(project, catalog, "ger", periods=["mid"])

    assert first.total_created > 0
    assert second.total_created == 0
    assert [breed.breed_id for breed in project.breeds].count("ager_rifleman_1") == 1


def test_catalog_faction_import_preserves_doctrine_blocks(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _write(
        vanilla / "set/multiplayer/units/mid/units_ger_doctrine.set",
        """
{"doctrine_squad_ger_signaller_mid(ger)"
    ("squad_with1types_doctrine" side(ger) period(mid) c1(rifleman_1:1))
    ("doctrine_t2" cool(300) d(mid_ger_allround) cost(60))
    {tags "signaller"}
}
""",
    )
    resolver = SourceResolver.from_roots(
        goh_root=str(vanilla),
        personal_mods=[ModSource("AGER", str(mod))],
        project_root=str(project_root),
    )
    catalog = build_catalog(resolver, include_raw=False)
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.side = "ager"
    project.faction.periods = ["mid"]

    import_faction_from_catalog(project, catalog, "ger", periods=["mid"])

    doctrine_entry = next(entry for entry in project.multiplayer if entry.category == "doctrine")
    doctrine_squad = next(squad for squad in project.squads if squad.squad_id == doctrine_entry.squad_id)
    generated = generate_squad_entry(project, doctrine_squad, conquest=False, multiplayer_entry=doctrine_entry)

    assert doctrine_entry.level == "doctrine_t2"
    assert doctrine_squad.category == "doctrine"
    assert not any(node.node_id == doctrine_squad.squad_id for node in project.research)
    assert 'side(ager)' in generated
    assert 'd(mid_ager_allround)' in generated
    assert 'c1(ager_rifleman_1:1)' in generated
    assert generated.startswith('{"ager_doctrine_squad_signaller_mid"')


def test_existing_mod_faction_import_preserves_original_ids_and_fills_weapon_pools(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _write(
        mod / "set/breed/mp/ager/mid/rifleman_1.set",
        """
{breed
    {behaviour soldier}
    {skin "ger_heer_43"}
    {portrait "ger_regular"}
    {icon "rifle"}
    {tags "soldier rifleman"}
    {nationality ager}
    {armors
        {head helmet_ger_heer}
    }
    {inventory
        {item "k98" filled}
        {item "ager_custom clip ammo" 60}
        {in_hands 0}
    }
}
""",
    )
    _write(
        mod / "set/multiplayer/units/mid/inf_ager.set",
        """
{"mp/ager/mid/rifleman_1" ("inf_tier2" side(ager) period(mid) cost(10))}
""",
    )
    _write(
        mod / "set/multiplayer/units/mid/units_ager.set",
        """
{"squad_ager_rifle"
    ("squad_with1types" side(ager) period(mid) name(squad_ager_rifle) category(inf1) lvl(lvl1) cost(80) c1(rifleman_1:8))
}
{"doctrine_squad_ager_guard"
    ("squad_with1types_doctrine" side(ager) period(mid) c1(rifleman_1:4))
    ("doctrine_t1" cool(180) d(mid_ager_guard) cost(10))
}
""",
    )
    _write(
        mod / "default/interface/text/desc/desc_doctrine_ager.pot",
        """
msgctxt "mp/lobby/doctrine/mid_ager_guard"
msgid "Guard"
msgstr ""
""",
    )
    resolver = SourceResolver.from_roots(
        goh_root=str(vanilla),
        personal_mods=[ModSource("AGER", str(mod))],
        project_root=str(project_root),
    )
    catalog = build_catalog(resolver, include_raw=False)
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.side = "ager"
    project.faction.nationality = "ager"
    project.faction.reference_faction = "ager"
    project.faction.periods = ["mid"]

    result = import_faction_from_catalog(project, catalog, "ager", periods=["mid"], preserve_ids=True)
    derive_weapon_pools_from_breeds(project, catalog, clear=True)

    assert catalog_factions_for_source(catalog, "AGER") == ["ager"]
    assert "ager" in catalog_factions(catalog)
    assert result.doctrines
    assert any(breed.breed_id == "rifleman_1" and breed.path == "mp/ager/mid/rifleman_1" for breed in project.breeds)
    assert any(squad.squad_id == "squad_ager_rifle" for squad in project.squads)
    assert project.doctrines[0].doctrine_id == "guard"
    assert "doctrine_squad_ager_guard" in project.doctrines[0].exclusive_squad_ids
    assert project.weapon_pools[0].rifles == ["k98"]


def test_existing_mod_import_accepts_legacy_side_inside_owned_unit_file(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _write(
        mod / "set/breed/mp/fun/mid/fun_rifleman.set",
        """
{breed
    {behaviour soldier}
    {skin "ger_heer_43"}
    {portrait "ger_regular"}
    {icon "rifle"}
    {tags "soldier rifleman"}
    {inventory
        {item "k98" filled}
        {in_hands 0}
    }
}
""",
    )
    _write(
        mod / "set/multiplayer/units/mid/inf_fun.set",
        """
{"mp/fun/mid/fun_rifleman" ("inf_tier2" side(usa) period(mid) cost(10))}
""",
    )
    _write(
        mod / "set/multiplayer/units/mid/units_fun.set",
        """
{"fun_rifle_squad(usa)"
    ("squad_with1types" side(usa) period(mid) name(fun_rifle_squad) category(inf1) lvl(lvl1) cost(80) c1(fun_rifleman:8))
}
""",
    )
    resolver = SourceResolver.from_roots(
        goh_root=str(vanilla),
        personal_mods=[ModSource("Pax_Ferrum", str(mod))],
        project_root=str(project_root),
    )
    catalog = build_catalog(resolver, include_raw=False)
    project = FactionProject()
    project.faction.faction_id = "fun"
    project.faction.side = "usa"
    project.faction.nationality = "usa"
    project.faction.reference_faction = "eng"
    project.faction.periods = ["mid"]

    result = import_faction_from_catalog(project, catalog, "fun", periods=["mid"], preserve_ids=True)

    assert result.breeds
    assert result.squads
    assert result.multiplayer
    assert "side(fun)" in project.multiplayer[0].raw_entry
    assert "side(fun)" in generate_inf_file(project, "mid", conquest=False)
    assert "side(usa)" not in generate_inf_file(project, "mid", conquest=False)


def test_cli_can_import_catalog_faction_and_save_project(tmp_path, mini_sources, capsys) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.side = "ger"
    project.faction.periods = ["mid"]
    project.sources.goh_root = str(vanilla)
    project.sources.project_resource_root = str(project_root)
    project.sources.personal_mods = [ModSource("AGER", str(mod))]
    source_path = tmp_path / "source.gohfaction.json"
    imported_path = tmp_path / "imported.gohfaction.json"
    save_project(project, source_path)

    result = cli_main(
        [
            "--project",
            str(source_path),
            "--import-faction",
            "ger",
            "--import-period",
            "mid",
            "--save-project",
            str(imported_path),
        ]
    )
    output = capsys.readouterr().out
    imported = load_project(imported_path)

    assert result == 0
    assert "Import catalogue:" in output
    assert any(breed.breed_id == "ager_rifleman_1" for breed in imported.breeds)
    assert imported.squads


def test_cli_can_create_project_from_existing_mod_source(tmp_path, mini_sources, capsys) -> None:
    vanilla, mod, _project_root, _resolver = mini_sources
    project_path = tmp_path / "continued.gohfaction.json"

    result = cli_main(
        [
            "--goh-root",
            str(vanilla),
            "--mod",
            str(mod),
            "--create-project",
            str(project_path),
            "--import-faction",
            "ger",
            "--import-period",
            "mid",
            "--faction-id",
            "fib",
            "--faction-name",
            "FIB",
            "--side",
            "ger",
            "--nationality",
            "ger",
            "--reference-faction",
            "ger",
        ]
    )
    output = capsys.readouterr().out
    imported = load_project(project_path)

    assert result == 0
    assert "Projet enregistre:" in output
    assert imported.faction.faction_id == "fib"
    assert imported.faction.display_name == "FIB"
    assert imported.sources.output_mode == "existing_mod"
    assert imported.sources.output_path == str(mod)
    assert imported.sources.personal_mods[0].path == str(mod)
    assert any(breed.path.startswith("mp/fib/mid/") for breed in imported.breeds)
    assert imported.squads


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
