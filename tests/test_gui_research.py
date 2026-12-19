from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox, QTableWidgetItem

from goh_faction_builder.catalog import build_catalog
from goh_faction_builder.default_breeds import create_default_role_breeds
from goh_faction_builder.gui.main_window import MainWindow
from goh_faction_builder.models import InventoryItem, ModSource, MultiplayerEntry, ResearchNode, Squad, SquadMember, VehicleSelection
from goh_faction_builder.source_reader import SourceResolver


def test_research_tab_is_not_visible_for_skirmish_builder() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    assert "Arbre de recherche" not in [window.tabs.tabText(index) for index in range(window.tabs.count())]
    assert not hasattr(window, "research_table")
    assert "Escarmouche" in [window.tabs.tabText(index) for index in range(window.tabs.count())]


def test_vehicle_can_be_added_to_squad_from_gui() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.project.vehicles = [VehicleSelection("ager_tank", source="AGER", category="tank")]
    window.project.squads = [Squad("squad_tank")]
    window._refresh_all()
    window.squad_list.setCurrentRow(0)
    window.squad_vehicle_combo.setCurrentIndex(0)

    window.add_vehicle_to_squad()
    window.save_current_squad(silent=True)

    assert window.project.squads[0].vehicles == ["ager_tank"]
    assert "vehicle(ager_tank)" in window.squad_preview.toPlainText()


def test_inventory_table_edits_and_removal_are_saved() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.add_breed()
    window.project.breeds[0].inventory = [InventoryItem("k98", "weapon", filled=True), InventoryItem("rifle_ger clip ammo", "ammo", 60)]
    window.breed_list.setCurrentRow(0)
    window._refresh_inventory_table()

    window.inventory_table.setItem(1, 2, QTableWidgetItem("90"))
    window.save_current_breed(silent=True)
    assert window.project.breeds[0].inventory[1].quantity == 90

    window.inventory_table.selectRow(0)
    window.remove_inventory_row()
    assert [item.item_id for item in window.project.breeds[0].inventory] == ["rifle_ger clip ammo"]


def test_catalog_resource_can_be_added_to_current_breed(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver)
    window.add_breed()
    window._refresh_catalog_table()
    target_row = next(
        row
        for row, item in enumerate(window._catalog_table_items)
        if item.resource_type == "weapon" and item.resource_id == "k98"
    )
    window.catalog_table.selectRow(target_row)

    window.add_catalog_resource_to_breed()

    assert window.project.breeds[0].inventory[-1].item_id == "k98"
    assert window.project.breeds[0].inventory[-1].item_type == "weapon"
    assert window.project.breeds[0].inventory[-1].filled is True


def test_catalog_breed_duplication_imports_inventory(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver, include_raw=False)
    window.project.faction.faction_id = "ager"
    window._refresh_catalog_table()
    target_row = next(
        row
        for row, item in enumerate(window._catalog_table_items)
        if item.resource_type == "breed" and item.resource_id == "mp/ger/mid/rifleman_1"
    )
    window.catalog_table.selectRow(target_row)

    window.duplicate_catalog_breed()

    assert window.project.breeds[0].breed_id == "rifleman_1_copy"
    assert [item.item_id for item in window.project.breeds[0].inventory] == ["k98", "rifle_ger clip ammo"]
    assert window.project.breeds[0].helmet == "helmet_ger_heer"


def test_breed_advanced_fields_are_editable_from_gui() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.add_breed()
    window.breed_list.setCurrentRow(0)

    window.breed_icon_priority.setValue(7)
    window.breed_tags_edit.setText("soldier elite")
    window.breed_perks_edit.setText("grenadier scout")
    window.breed_veterancy_edit.setText("veterancy_lvl_1")
    window.breed_in_hands.setValue(2)
    window.save_current_breed(silent=True)

    breed = window.project.breeds[0]
    assert breed.icon_priority == 7
    assert breed.tags == ["soldier", "elite"]
    assert breed.perks == ["grenadier", "scout"]
    assert breed.veterancy == ["veterancy_lvl_1"]
    assert breed.in_hands == 2


def test_catalog_selection_can_fill_breed_fields(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver)
    window.add_breed()
    window._refresh_catalog_table()

    target_row = next(
        row
        for row, item in enumerate(window._catalog_table_items)
        if item.resource_type == "perk" and item.resource_id == "grenadier"
    )
    window.catalog_table.selectRow(target_row)
    window.apply_catalog_resource_to_breed_fields()

    assert window.project.breeds[0].perks == ["grenadier"]


def test_helmet_combo_applies_catalog_helmet(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver)
    window.add_breed()
    window._refresh_resource_combos()
    index = next(
        row
        for row in range(window.helmet_combo.count())
        if window.helmet_combo.itemData(row) == "helmet_ger_heer"
    )
    window.helmet_combo.setCurrentIndex(index)

    window.apply_selected_helmet()

    assert window.project.breeds[0].helmet == "helmet_ger_heer"


def test_weapon_combo_only_lists_infantry_weapons_and_filters_categories(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver)
    window._refresh_resource_combos()

    weapon_ids = {window.weapon_combo.itemData(row) for row in range(window.weapon_combo.count())}
    assert "k98" in weapon_ids
    assert "kwk40" not in weapon_ids

    window.weapon_category_combo.setCurrentText("Flamethrower")
    window._refresh_resource_combos()
    flame_ids = {window.weapon_combo.itemData(row) for row in range(window.weapon_combo.count())}
    assert "fmw_35_flame_thrower" in flame_ids
    assert "k98" not in flame_ids


def test_helmet_combo_does_not_list_weapons(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver)
    window._refresh_resource_combos()

    helmet_ids = {window.helmet_combo.itemData(row) for row in range(window.helmet_combo.count())}
    assert "helmet_ger_heer" in helmet_ids
    assert "k98" not in helmet_ids


def test_catalog_category_override_from_gui_is_saved_in_project(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver, window.project)
    window._refresh_catalog_table()
    target_row = next(
        row
        for row, item in enumerate(window._catalog_table_items)
        if item.resource_type == "weapon" and item.resource_id == "k98"
    )
    window.catalog_table.selectRow(target_row)
    window.catalog_category_override_combo.setCurrentText("Sniper/Marksman rifle")

    window.apply_catalog_category_override()

    assert window.project.resource_category_overrides["weapon/k98"] == "Sniper/Marksman rifle"


def test_destroyed_vehicle_variants_are_hidden_unless_technical_filter_is_enabled(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver)
    window._refresh_vehicle_tables()
    visible_ids = {window.vehicle_catalog_table.item(row, 0).text() for row in range(window.vehicle_catalog_table.rowCount())}
    assert "ager_tank" in visible_ids
    assert "ager_tank_x" not in visible_ids

    window.vehicle_show_technical.setChecked(True)
    window._refresh_vehicle_tables()
    visible_ids = {window.vehicle_catalog_table.item(row, 0).text() for row in range(window.vehicle_catalog_table.rowCount())}
    assert "ager_tank_x" in visible_ids


def test_vehicle_addition_can_propose_commander_and_two_tankmen(mini_sources) -> None:
    _vanilla, _mod, _project_root, resolver = mini_sources
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(resolver)
    window.project.faction.faction_id = "ager"
    window.project.faction.side = "ger"
    window.project.faction.nationality = "ger"
    window.project.faction.reference_faction = "ger"
    create_default_role_breeds(window.project, window.catalog)
    window.project.vehicles = [VehicleSelection("ager_tank", source="AGER", category="tank", crew_count=3, commander_count=1)]
    window.project.squads = [Squad("tank_squad")]
    window._refresh_all()
    window.squad_list.setCurrentRow(0)
    window.squad_vehicle_combo.setCurrentIndex(0)

    window.add_vehicle_to_squad()

    members = [(member.breed_id, member.count) for member in window.project.squads[0].members]
    assert ("ager_leader", 1) in members
    assert ("ager_tankman", 2) in members


def test_gui_undo_and_autosave_after_project_change(tmp_path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.project_path = tmp_path / "ager.gohfaction.json"

    window.add_breed()
    assert len(window.project.breeds) == 1
    assert window.is_dirty is True
    assert (tmp_path / "ager.gohfaction.autosave.gohfaction.json").exists()

    window.undo_last_change()

    assert window.project.breeds == []
    assert window.is_dirty is True


def test_mp_table_sync_and_remove_rows() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.project.squads = [Squad("squad_a")]
    window.project.multiplayer = [MultiplayerEntry("squad_a", cost=10)]
    window._refresh_all()

    assert not hasattr(window, "cq_table")
    window.mp_table.setItem(0, 3, QTableWidgetItem("35"))
    window.sync_mp_table()
    assert window.project.multiplayer[0].cost == 35
    window.mp_table.selectRow(0)
    window.remove_mp_entry()
    assert window.project.multiplayer == []


def test_squad_member_and_squad_removal_update_rosters() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.project.breeds = []
    window.project.squads = [Squad("squad_a", members=[SquadMember("breed_a", 2)])]
    window.project.multiplayer = [MultiplayerEntry("squad_a", raw_options="cooldown(45)")]
    window.project.research = [ResearchNode("squad_a", "squad_a(ger)", 1, [], 0, 0)]
    window._refresh_all()
    window.squad_list.setCurrentRow(0)

    window.squad_members_table.selectRow(0)
    window.remove_member_from_squad()
    assert window.project.squads[0].members == []

    window.remove_current_squad()
    assert window.project.squads == []
    assert window.project.multiplayer == []
    assert window.project.research == []


def test_mp_table_sync_preserves_imported_raw_options() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.project.squads = [Squad("squad_a")]
    window.project.multiplayer = [MultiplayerEntry("squad_a", period="mid", raw_options="cooldown(45)")]
    window._refresh_all()

    window.mp_table.setItem(0, 3, QTableWidgetItem("35"))
    window.sync_mp_table()

    assert window.project.multiplayer[0].raw_options == "cooldown(45)"


def test_squad_preview_prefers_preserved_multiplayer_raw_entry() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.project.squads = [Squad("doctrine_entry")]
    window.project.multiplayer = [
        MultiplayerEntry(
            "doctrine_entry",
            category="doctrine",
            raw_entry='{"doctrine_entry" ("squad_with1types_doctrine" side(ager) period(mid) c1(ager_rifleman:1))}',
        )
    ]
    window._refresh_all()
    window.squad_list.setCurrentRow(0)

    assert "squad_with1types_doctrine" in window.squad_preview.toPlainText()


def test_existing_mod_faction_can_be_opened_from_faction_tab(mini_sources, monkeypatch) -> None:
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
    {inventory
        {item "k98" filled}
        {item "ager_custom clip ammo" 60}
        {in_hands 0}
    }
}
""",
    )
    _write(
        mod / "set/multiplayer/units/mid/units_ager.set",
        """
{"squad_ager_rifle"
    ("squad_with1types" side(ager) period(mid) name(squad_ager_rifle) category(inf1) lvl(lvl1) cost(80) c1(rifleman_1:8))
}
""",
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: QMessageBox.Ok)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.catalog = build_catalog(
        SourceResolver.from_roots(
            goh_root=str(vanilla),
            personal_mods=[ModSource("AGER", str(mod))],
            project_root=str(project_root),
        ),
        include_raw=False,
    )
    window.project.sources.goh_root = str(vanilla)
    window.project.sources.output_path = str(mod)
    window.project.sources.output_mode = "existing_mod"
    window.project.sources.personal_mods = [ModSource("AGER", str(mod))]
    window.open_mod_origin_name = "AGER"
    window._refresh_all()
    window.mod_faction_combo.setCurrentText("ager")

    window.open_selected_mod_faction(confirm=False)

    assert window.project.faction.faction_id == "ager"
    assert window.project.sources.output_path == str(mod)
    assert any(breed.breed_id == "rifleman_1" and breed.path == "mp/ager/mid/rifleman_1" for breed in window.project.breeds)
    assert any(squad.squad_id == "squad_ager_rifle" for squad in window.project.squads)
    assert window.project.weapon_pools[0].rifles == ["k98"]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
