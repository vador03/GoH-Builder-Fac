from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from goh_faction_builder.catalog import build_catalog
from goh_faction_builder.gui.quick_multiplayer_dialog import QuickMultiplayerDialog
from goh_faction_builder.generation import build_export_plan
from goh_faction_builder.models import FactionProject, ModSource, project_from_dict, project_to_dict
from goh_faction_builder.quick_multiplayer import (
    QuickMultiplayerSettings,
    build_quick_multiplayer_plan,
    estimate_vehicle_cost,
    filter_quick_unit_candidates,
    install_quick_multiplayer,
    list_quick_unit_candidates,
)
from goh_faction_builder.source_reader import SourceResolver


def test_quick_multiplayer_filters_units_by_period_search_and_excludes_destroyed(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _add_quick_vehicle_sources(vanilla, mod)
    project = _quick_project(vanilla, mod, project_root)
    catalog = build_catalog(_resolver_for(vanilla, mod, project_root), project)
    settings = QuickMultiplayerSettings(period="mid", period_filter="exact", include_unknown_period=False)

    candidates = list_quick_unit_candidates(project, catalog, settings)
    ids = {candidate.unit_id for candidate in candidates}
    searched = filter_quick_unit_candidates(candidates, search="medium")

    assert "ager_medium_tank" in ids
    assert "ager_early_truck" not in ids
    assert "ager_tank_x" not in ids
    assert [candidate.unit_id for candidate in searched] == ["ager_medium_tank"]


def test_quick_multiplayer_generates_distinct_infantry_support_vehicles_and_crews(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _add_quick_vehicle_sources(vanilla, mod)
    project = _quick_project(vanilla, mod, project_root)
    catalog = build_catalog(_resolver_for(vanilla, mod, project_root), project)
    settings = QuickMultiplayerSettings(
        faction_id="ager",
        period="mid",
        period_filter="all",
        selected_unit_ids=["ager_tank", "ager_medium_tank", "ager_supply_truck", "ager_at_gun"],
    )

    result = install_quick_multiplayer(project, catalog, settings)
    infantry = [squad for squad in project.squads if squad.squad_id in {f"ager_{suffix}" for suffix in ("rifle_squad", "assault_squad", "support_squad", "anti_tank_squad", "recon_squad")}]
    signatures = {tuple((member.breed_id, member.count) for member in squad.members) for squad in infantry}
    tank_squad = next(squad for squad in project.squads if squad.squad_id == "ager_ager_tank")
    at_gun_squad = next(squad for squad in project.squads if squad.squad_id == "ager_ager_at_gun")
    mp_ids = {entry.squad_id for entry in project.multiplayer}

    assert not result.plan.errors
    assert len(infantry) == 5
    assert len(signatures) == 5
    assert any(squad.squad_id == "ager_medic_team" for squad in project.squads)
    assert any(squad.squad_id == "ager_engineer_team" for squad in project.squads)
    assert tank_squad.vehicles == ["ager_tank"]
    assert sum(member.count for member in tank_squad.members) == 3
    assert at_gun_squad.vehicles == ["ager_at_gun"]
    assert sum(member.count for member in at_gun_squad.members) == 5
    assert "ager_rifle_squad" in mp_ids
    assert "ager_ager_supply_truck" in mp_ids
    assert "ager_mid" in project.quick_multiplayer_templates
    units_text = build_export_plan(project, catalog).files["resource/set/multiplayer/units/mid/units_ager.set"]
    assert '%cd' not in units_text
    assert '{"ager_ager_tank(ager)"' in units_text
    assert "side(ager)" in units_text
    assert '("squad_vehicle2"' in units_text


def test_quick_multiplayer_costs_exact_estimated_and_manual_locked(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _add_quick_vehicle_sources(vanilla, mod)
    project = _quick_project(vanilla, mod, project_root)
    catalog = build_catalog(_resolver_for(vanilla, mod, project_root), project)
    candidates = {candidate.unit_id: candidate for candidate in list_quick_unit_candidates(project, catalog, QuickMultiplayerSettings(period_filter="all"))}

    exact = estimate_vehicle_cost(candidates["ager_tank"], catalog, QuickMultiplayerSettings())
    estimated = estimate_vehicle_cost(candidates["ager_medium_tank"], catalog, QuickMultiplayerSettings())
    locked = estimate_vehicle_cost(
        candidates["ager_tank"],
        catalog,
        QuickMultiplayerSettings(manual_costs={"ager_tank": 333}, locked_costs=["ager_tank"]),
    )

    assert exact.cost == 220
    assert exact.confidence == "exact"
    assert estimated.cost > 0
    assert estimated.references
    assert estimated.confidence == "medium"
    assert locked.cost == 333
    assert locked.locked is True


def test_quick_multiplayer_project_serializes_template(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _add_quick_vehicle_sources(vanilla, mod)
    project = _quick_project(vanilla, mod, project_root)
    catalog = build_catalog(_resolver_for(vanilla, mod, project_root), project)

    install_quick_multiplayer(project, catalog, QuickMultiplayerSettings(period_filter="all", selected_unit_ids=["ager_tank"]))
    reloaded = project_from_dict(project_to_dict(project))

    assert "ager_mid" in reloaded.quick_multiplayer_templates
    assert reloaded.quick_multiplayer_templates["ager_mid"]["last_units"] == ["ager_tank"]


def test_quick_multiplayer_dialog_opens_and_previews(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _add_quick_vehicle_sources(vanilla, mod)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    project = _quick_project(vanilla, mod, project_root)
    catalog = build_catalog(_resolver_for(vanilla, mod, project_root), project)
    dialog = QuickMultiplayerDialog(project, catalog)

    dialog.selected_unit_ids.add("ager_tank")
    dialog.preview_plan()

    assert dialog.windowTitle() == "Creer un Multiplayer rapide"
    assert "ager_rifle_squad" in dialog.preview_text.toPlainText()


def test_quick_multiplayer_dialog_reads_manual_locked_cost(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _add_quick_vehicle_sources(vanilla, mod)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    project = _quick_project(vanilla, mod, project_root)
    catalog = build_catalog(_resolver_for(vanilla, mod, project_root), project)
    dialog = QuickMultiplayerDialog(project, catalog)
    dialog.selected_unit_ids.add("ager_tank")
    dialog.preview_plan()
    row = next(row for row in range(dialog.cost_table.rowCount()) if dialog.cost_table.item(row, 0).text() == "ager_tank")
    dialog.cost_table.item(row, 1).setText("333")
    dialog.cost_table.item(row, 2).setCheckState(Qt.Checked)

    settings = dialog._read_settings()
    result = install_quick_multiplayer(project, catalog, settings)
    tank_entry = next(entry for entry in project.multiplayer if entry.squad_id == "ager_ager_tank")

    assert settings.manual_costs["ager_tank"] == 333
    assert "ager_tank" in settings.locked_costs
    assert tank_entry.cost == 333
    assert result.plan.cost_estimates["ager_tank"].locked is True


def test_quick_multiplayer_plan_reports_estimated_crew_warning(mini_sources) -> None:
    vanilla, mod, project_root, _resolver = mini_sources
    _add_quick_vehicle_sources(vanilla, mod)
    project = _quick_project(vanilla, mod, project_root)
    catalog = build_catalog(_resolver_for(vanilla, mod, project_root), project)
    settings = QuickMultiplayerSettings(period_filter="all", selected_unit_ids=["ager_unknown_gun"])

    result = install_quick_multiplayer(project, catalog, settings)

    assert not result.plan.errors
    assert any("equipage non declare" in warning for warning in result.plan.warnings)


def _quick_project(vanilla: Path, mod: Path, project_root: Path) -> FactionProject:
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.display_name = "AGER"
    project.faction.side = "ger"
    project.faction.nationality = "ger"
    project.faction.reference_faction = "ger"
    project.faction.periods = ["mid"]
    project.sources.goh_root = str(vanilla)
    project.sources.project_resource_root = str(project_root)
    project.sources.personal_mods = [ModSource("AGER", str(mod))]
    return project


def _resolver_for(vanilla: Path, mod: Path, project_root: Path) -> SourceResolver:
    return SourceResolver.from_roots(
        goh_root=str(vanilla),
        personal_mods=[ModSource("AGER", str(mod))],
        project_root=str(project_root),
    )


def _add_quick_vehicle_sources(vanilla: Path, mod: Path) -> None:
    _write(
        vanilla / "set/multiplayer/units/mid/units_ger_tanks.set",
        """
{"ger_ager_tank"
    ("squad_vehicle" side(ger) period(mid) name(ger_ager_tank) category(medium_tank) lvl(lvl2) cost(220) vehicle(ager_tank) c1(tankman:3))
}
{"ger_medium_reference"
    ("squad_vehicle" side(ger) period(mid) name(ger_medium_reference) category(medium_tank) lvl(lvl2) cost(260) vehicle(ger_medium_reference) c1(tankman:4))
}
{"ger_medium_reference_2"
    ("squad_vehicle" side(ger) period(mid) name(ger_medium_reference_2) category(medium_tank) lvl(lvl2) cost(280) vehicle(ger_medium_reference_2) c1(tankman:5))
}
""",
    )
    _write_vehicle(mod, "entity/-vehicle/ager/tank/mid/ager_medium_tank/ager_medium_tank.def", "{crew 4}")
    _write_vehicle(mod, "entity/-vehicle/ager/supply/ager_supply_truck/ager_supply_truck.def", "{crew 2}\n{passengers 2}")
    _write_vehicle(mod, "entity/-vehicle/ager/transport/early/ager_early_truck/ager_early_truck.def", "{crew 2}\n{passengers 8}")
    _write_vehicle(mod, "entity/-vehicle/ager/at_gun/ager_at_gun/ager_at_gun.def", "{crew 5}")
    _write_vehicle(mod, "entity/-vehicle/ager/at_gun/ager_unknown_gun/ager_unknown_gun.def", "{actor}")


def _write_vehicle(root: Path, rel: str, body: str) -> None:
    _write(root / rel, "{actor\n" + body + "\n}\n")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
