from __future__ import annotations

import json
from pathlib import Path

from .models import FactionProject, project_from_dict, project_to_dict


def load_project(path: str | Path) -> FactionProject:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return project_from_dict(data)


def save_project(project: FactionProject, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(project_to_dict(project), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
