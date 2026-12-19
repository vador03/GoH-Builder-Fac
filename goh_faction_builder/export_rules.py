from __future__ import annotations

from .models import FactionProject


def export_side(project: FactionProject) -> str:
    """Side identifier used by multiplayer unit filters for the exported army."""
    override = project.quick_multiplayer_templates.get("export_side_override")
    if isinstance(override, str) and override.strip():
        return override.strip().lower()
    return (project.faction.faction_id or project.faction.side or "ger").lower()
