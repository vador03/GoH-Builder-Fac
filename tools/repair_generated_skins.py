from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


SKIN_RE = re.compile(r'(\{skin\s+")([^"]+)("\})')
DEFAULT_REPLACEMENTS = {
    "ger_regular": "ger_heer_43_rfl_2",
    "rus_regular": "sov_43_rfl_1",
    "sov_regular": "sov_43_rfl_1",
    "usa_regular": "us_m41_hs2_rfl",
    "us_regular": "us_m41_hs2_rfl",
    "eng_regular": "uk_inf_ms_gen",
    "uk_regular": "uk_inf_ms_gen",
    "fin_regular": "fin_m36s_inf_ws_s_rfl",
}


def repair_set_file(path: Path, replacements: dict[str, str], backup_root: Path | None, base_root: Path) -> int:
    text = path.read_text(encoding="utf-8", errors="ignore")
    changes = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal changes
        skin = match.group(2)
        replacement = replacements.get(skin)
        if not replacement:
            return match.group(0)
        changes += 1
        return f"{match.group(1)}{replacement}{match.group(3)}"

    repaired = SKIN_RE.sub(replace, text)
    if changes:
        backup_file(path, backup_root, base_root)
        path.write_text(repaired, encoding="utf-8", newline="\n")
    return changes


def repair_project_json(path: Path, replacements: dict[str, str], backup_root: Path | None, base_root: Path) -> int:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    changes = 0
    for breed in data.get("breeds", []):
        if not isinstance(breed, dict):
            continue
        skin = breed.get("skin")
        replacement = replacements.get(skin)
        if replacement:
            breed["skin"] = replacement
            changes += 1
    if changes:
        backup_file(path, backup_root, base_root)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return changes


def backup_file(path: Path, backup_root: Path | None, base_root: Path) -> None:
    if backup_root is None:
        return
    try:
        relative = path.relative_to(base_root)
    except ValueError:
        relative = Path(path.name)
    backup_path = backup_root / relative
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    backup_path.write_bytes(path.read_bytes())


def iter_targets(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    breed_root = path / "resource" / "set" / "breed"
    if breed_root.exists():
        return sorted(breed_root.rglob("*.set"))
    return sorted(path.rglob("*.set"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair generated GoH breed skins that point to portrait ids.")
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--no-backup", action="store_true")
    args = parser.parse_args()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    total_files = 0
    total_changes = 0
    for root in args.paths:
        root = root.resolve()
        backup_root = None if args.no_backup else (root if root.is_dir() else root.parent) / "_gohfb_backups" / f"skin_repair_{stamp}"
        for target in iter_targets(root):
            suffix = target.suffix.lower()
            if suffix == ".json" and target.name.endswith(".gohfaction.json"):
                changes = repair_project_json(target, DEFAULT_REPLACEMENTS, backup_root, root if root.is_dir() else root.parent)
            elif suffix == ".set":
                changes = repair_set_file(target, DEFAULT_REPLACEMENTS, backup_root, root if root.is_dir() else root.parent)
            else:
                changes = 0
            if changes:
                total_files += 1
                total_changes += changes
                print(f"fixed {changes}: {target}")
    print(f"files_fixed={total_files} changes={total_changes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
