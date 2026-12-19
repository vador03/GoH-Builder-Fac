from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .models import SourceConfig


APP_DIR_NAME = "GoH Faction Builder"


@dataclass
class AppSettings:
    goh_root: str = ""
    vanilla_extracted_root: str = ""
    mods_root: str = ""
    project_resource_root: str = ""
    output_path: str = ""
    last_project_path: str = ""
    personal_mod_paths: list[str] = field(default_factory=list)


def settings_path() -> Path:
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home() / "AppData" / "Roaming"
    return root / APP_DIR_NAME / "settings.json"


def load_settings(path: Path | None = None) -> AppSettings:
    target = path or settings_path()
    if not target.exists():
        return AppSettings()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return AppSettings()
    return AppSettings(**{**asdict(AppSettings()), **data})


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")


def settings_from_sources(sources: SourceConfig, last_project_path: str = "") -> AppSettings:
    return AppSettings(
        goh_root=sources.goh_root,
        vanilla_extracted_root=sources.vanilla_extracted_root,
        mods_root=sources.mods_root,
        project_resource_root=sources.project_resource_root,
        output_path=sources.output_path,
        last_project_path=last_project_path,
        personal_mod_paths=[mod.path for mod in sources.personal_mods if mod.path],
    )


def apply_settings_to_sources(settings: AppSettings, sources: SourceConfig) -> None:
    if settings.goh_root and not sources.goh_root:
        sources.goh_root = settings.goh_root
    if settings.vanilla_extracted_root and not sources.vanilla_extracted_root:
        sources.vanilla_extracted_root = settings.vanilla_extracted_root
    if settings.mods_root and not sources.mods_root:
        sources.mods_root = settings.mods_root
    if settings.project_resource_root and not sources.project_resource_root:
        sources.project_resource_root = settings.project_resource_root
    if settings.output_path and not sources.output_path:
        sources.output_path = settings.output_path


def detect_steam_goh_roots() -> list[Path]:
    candidates: list[Path] = []
    for drive in ("C", "D", "E", "F", "G"):
        candidates.extend(
            [
                Path(f"{drive}:/Program Files (x86)/Steam/steamapps/common/Call to Arms - Gates of Hell"),
                Path(f"{drive}:/Program Files/Steam/steamapps/common/Call to Arms - Gates of Hell"),
                Path(f"{drive}:/SteamLibrary/steamapps/common/Call to Arms - Gates of Hell"),
                Path(f"{drive}:/Steam/steamapps/common/Call to Arms - Gates of Hell"),
            ]
        )
    seen: set[str] = set()
    roots: list[Path] = []
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        if candidate.exists():
            roots.append(candidate)
    return roots
