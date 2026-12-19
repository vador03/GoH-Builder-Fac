from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable

from .models import ModSource, OriginKind


TEXT_SUFFIXES = {
    ".set",
    ".def",
    ".inc",
    ".mdl",
    ".pot",
    ".po",
    ".ammo",
    ".weapon",
    ".pattern",
    ".reg",
    ".txt",
    "",
}

ASSET_SUFFIXES = {
    ".ply",
    ".mtl",
    ".dds",
    ".tga",
    ".png",
    ".wav",
    ".ogg",
}

VANILLA_RELEVANT_PAKS = {
    "gamelogic.pak",
    "inventory.pak",
    "-vehicle.pak",
    "properties.pak",
    "default.pak",
    "fr.pak",
}


@dataclass(frozen=True)
class SourceFile:
    virtual_path: str
    origin_kind: OriginKind
    origin_name: str
    priority: int
    disk_path: str = ""
    archive_path: str = ""
    inner_path: str = ""

    def display_source(self) -> str:
        if self.archive_path:
            return f"{self.archive_path}!{self.inner_path}"
        return self.disk_path


class SourceResolver:
    def __init__(self, files: list[SourceFile]) -> None:
        self.files = files
        self._zip_cache: dict[str, zipfile.ZipFile] = {}
        self._by_virtual: dict[str, list[SourceFile]] = {}
        for file in files:
            self._by_virtual.setdefault(file.virtual_path.lower(), []).append(file)
        for candidates in self._by_virtual.values():
            candidates.sort(key=lambda f: f.priority, reverse=True)

    @classmethod
    def from_roots(
        cls,
        goh_root: str = "",
        personal_mods: list[ModSource] | None = None,
        project_root: str = "",
        vanilla_extracted_root: str = "",
        progress: Callable[[str], None] | None = None,
    ) -> "SourceResolver":
        files: list[SourceFile] = []
        if goh_root:
            root = Path(goh_root)
            if vanilla_extracted_root:
                files.extend(_scan_directory(Path(vanilla_extracted_root), "Vanilla", "Vanilla extraite", 10, progress))
            files.extend(_scan_game_root(root, progress))
        for index, mod in enumerate(personal_mods or []):
            if mod.enabled and mod.path:
                priority = 100 + index
                files.extend(_scan_directory(Path(mod.path), "Mod personnel", mod.name or Path(mod.path).name, priority, progress))
        if project_root:
            files.extend(_scan_directory(Path(project_root), "Cree dans le projet", "Projet actuel", 300, progress))
        return cls(files)

    @classmethod
    def from_directories(cls, roots: list[tuple[str, OriginKind, str, int]]) -> "SourceResolver":
        files: list[SourceFile] = []
        for root, kind, name, priority in roots:
            files.extend(_scan_directory(Path(root), kind, name, priority, None))
        return cls(files)

    def candidates(self, virtual_path: str) -> list[SourceFile]:
        return list(self._by_virtual.get(_norm(virtual_path).lower(), []))

    def selected(self, virtual_path: str) -> SourceFile | None:
        candidates = self.candidates(virtual_path)
        return candidates[0] if candidates else None

    def exists(self, virtual_path: str) -> bool:
        return self.selected(virtual_path) is not None

    def iter_files(self, suffixes: Iterable[str] | None = None) -> Iterable[SourceFile]:
        suffix_set = set(suffixes) if suffixes is not None else None
        for file in self.files:
            if suffix_set is None or PurePosixPath(file.virtual_path).suffix.lower() in suffix_set or _special_suffix(file.virtual_path) in suffix_set:
                yield file

    def read_bytes(self, file: SourceFile) -> bytes:
        if file.archive_path:
            archive = self._zip_cache.get(file.archive_path)
            if archive is None:
                archive = zipfile.ZipFile(file.archive_path)
                self._zip_cache[file.archive_path] = archive
            return archive.read(file.inner_path)
        return Path(file.disk_path).read_bytes()

    def read_text(self, file: SourceFile) -> str:
        data = self.read_bytes(file)
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", errors="replace")


def _scan_game_root(root: Path, progress: Callable[[str], None] | None) -> list[SourceFile]:
    files: list[SourceFile] = []
    resource = root / "resource"
    localizations = root / "localizations"
    if resource.exists() or localizations.exists():
        for child in (resource, localizations):
            files.extend(_scan_directory(child, "Vanilla", "Vanilla", 10, progress, VANILLA_RELEVANT_PAKS))
    else:
        files.extend(_scan_directory(root, "Vanilla", "Vanilla", 10, progress))
    return files


def _scan_directory(
    root: Path,
    origin_kind: OriginKind,
    origin_name: str,
    priority: int,
    progress: Callable[[str], None] | None,
    allowed_paks: set[str] | None = None,
) -> list[SourceFile]:
    files: list[SourceFile] = []
    if not root.exists():
        return files
    if progress:
        progress(f"Analyse de {root}")
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() == ".pak":
            if allowed_paks is not None and path.name.lower() not in allowed_paks:
                continue
            files.extend(_scan_archive(path, root, origin_kind, origin_name, priority))
            continue
        virtual = _strip_roots(_norm(path.relative_to(root).as_posix()))
        if _include_virtual(virtual, origin_kind):
            files.append(SourceFile(virtual, origin_kind, origin_name, priority, disk_path=str(path)))
    return files


def _scan_archive(
    archive_path: Path,
    root: Path,
    origin_kind: OriginKind,
    origin_name: str,
    priority: int,
) -> list[SourceFile]:
    files: list[SourceFile] = []
    try:
        with zipfile.ZipFile(archive_path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                virtual = _strip_roots(_norm(info.filename))
                if _include_virtual(virtual, origin_kind):
                    files.append(
                        SourceFile(
                            virtual,
                            origin_kind,
                            origin_name,
                            priority,
                            archive_path=str(archive_path),
                            inner_path=info.filename,
                        )
                    )
    except zipfile.BadZipFile:
        return files
    return files


def _norm(path: str) -> str:
    return path.replace("\\", "/").lstrip("/")


def _strip_roots(path: str) -> str:
    for prefix in ("resource/", "localizations/"):
        if path.startswith(prefix):
            return path[len(prefix) :]
    return path


def _special_suffix(path: str) -> str:
    name = PurePosixPath(path).name.lower()
    if name.endswith(".ammo"):
        return ".ammo"
    if name.endswith(".weapon"):
        return ".weapon"
    if name.endswith(".pattern"):
        return ".pattern"
    return PurePosixPath(path).suffix.lower()


def _include_virtual(virtual: str, origin_kind: OriginKind) -> bool:
    suffix = _special_suffix(virtual)
    path = virtual.lower()
    if suffix in TEXT_SUFFIXES:
        return path.startswith(
            (
                "set/",
                "inventory/",
                "-vehicle/",
                "entity/inventory/",
                "entity/-vehicle/",
                "properties/",
                "interface/",
                "default/interface/text/",
                "fr/interface/text/",
            )
        )
    if origin_kind != "Vanilla" and suffix in ASSET_SUFFIXES:
        return path.startswith(
            (
                "inventory/",
                "-vehicle/",
                "entity/",
                "texture/",
                "sound/",
                "interface/",
            )
        )
    return False
