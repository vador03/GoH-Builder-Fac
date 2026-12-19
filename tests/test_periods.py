from __future__ import annotations

from goh_faction_builder.models import Breed, FactionProject, MultiplayerEntry, Squad, VehicleSelection
from goh_faction_builder.periods import apply_period_to_project, period_from_breed_path, set_breed_path_period


def test_breed_path_period_helpers() -> None:
    assert period_from_breed_path("mp/ager/mid/ager_rifleman") == "mid"
    assert set_breed_path_period("mp/ager/mid/ager_rifleman", "late", "ager", "ager_rifleman") == "mp/ager/late/ager_rifleman"
    assert set_breed_path_period("", "early", "ager", "ager_rifleman") == "mp/ager/early/ager_rifleman"


def test_apply_period_to_entire_project() -> None:
    project = FactionProject()
    project.faction.faction_id = "ager"
    project.faction.periods = ["mid"]
    project.breeds = [Breed("ager_rifleman", "mp/ager/mid/ager_rifleman")]
    project.vehicles = [VehicleSelection("ager_tank", period="mid")]
    project.squads = [Squad("ager_squad", period="mid")]
    project.multiplayer = [MultiplayerEntry("ager_squad", period="mid")]

    apply_period_to_project(project, "late")

    assert project.faction.periods[0] == "late"
    assert project.breeds[0].path == "mp/ager/late/ager_rifleman"
    assert project.vehicles[0].period == "late"
    assert project.squads[0].period == "late"
    assert project.multiplayer[0].period == "late"
