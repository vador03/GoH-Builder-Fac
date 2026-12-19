from __future__ import annotations

from .models import FactionProject


def period_from_breed_path(path: str) -> str:
    parts = path.replace("\\", "/").strip("/").split("/")
    for period in ("early", "mid", "late"):
        if period in parts:
            return period
    return ""


def set_breed_path_period(path: str, period: str, faction_id: str, breed_id: str) -> str:
    clean = path.replace("\\", "/").strip("/")
    parts = clean.split("/") if clean else []
    if not period:
        return clean
    if len(parts) >= 4 and parts[0] == "mp":
        parts[2] = period
        return "/".join(parts)
    return f"mp/{faction_id}/{period}/{breed_id}"


def apply_period_to_project(project: FactionProject, period: str) -> None:
    if not period:
        return
    if period not in project.faction.periods:
        project.faction.periods = [period]
    else:
        project.faction.periods = [period, *[p for p in project.faction.periods if p != period]]
    for breed in project.breeds:
        breed.path = set_breed_path_period(breed.path, period, project.faction.faction_id, breed.breed_id)
    for vehicle in project.vehicles:
        vehicle.period = period
    for squad in project.squads:
        squad.period = period
    for entry in project.multiplayer:
        entry.period = period
    for entry in project.conquest:
        entry.period = period
