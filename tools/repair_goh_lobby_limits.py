from __future__ import annotations

import argparse
import re
import shutil
from datetime import datetime
from pathlib import Path


ARMY_IDS = {
    "fib.set": 90,
    "den.set": 91,
    "rom.set": 92,
}
DENMARK_DEFINE_REPLACEMENTS = {
    '"inf_tier1_den"': '"inf_tier1_fin"',
    '"inf_tier2_den"': '"inf_tier2_fin"',
    '"inf_tier3_den"': '"inf_tier3_fin"',
    '"inf_tier4_den"': '"inf_tier4_fin"',
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair GoH lobby-safe army ids and known Denmark inf defines.")
    parser.add_argument("mod_root", nargs="+")
    args = parser.parse_args()

    for raw_root in args.mod_root:
        root = Path(raw_root)
        changed = repair_mod(root)
        print(f"{root.name}: {len(changed)} fichier(s) corriges")
        for path in changed:
            print(f"  {path}")
    return 0


def repair_mod(root: Path) -> list[str]:
    backup_dir = root / "_gohfb_backups" / f"{datetime.now():%Y%m%d_%H%M%S}_lobby_limits"
    changed: list[str] = []

    for name, army_id in ARMY_IDS.items():
        path = root / "resource/set/multiplayer/armies" / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        new_text = re.sub(r"\{id\s+-?\d+\}", f"{{id {army_id}}}", text, count=1)
        if _write_if_changed(root, backup_dir, path, text, new_text):
            changed.append(path.relative_to(root).as_posix())

    units = root / "resource/set/multiplayer/units"
    denmark_inf_files = list(units.glob("*/inf_den.set"))
    conquest_denmark = units / "conquest/inf_den.set"
    if conquest_denmark.exists():
        denmark_inf_files.append(conquest_denmark)
    for path in denmark_inf_files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        new_text = text
        for old, new in DENMARK_DEFINE_REPLACEMENTS.items():
            new_text = new_text.replace(old, new)
        if _write_if_changed(root, backup_dir, path, text, new_text):
            changed.append(path.relative_to(root).as_posix())

    settings_conquest = units / "conquest/settings.set"
    units_conquest_den = units / "conquest/units_den.set"
    if settings_conquest.exists() and units_conquest_den.exists():
        units_text = units_conquest_den.read_text(encoding="utf-8", errors="ignore")
        settings_text = settings_conquest.read_text(encoding="utf-8", errors="ignore")
        new_settings = _ensure_velo_conquest_define(settings_text) if "squad_vehicle_velo_conquest" in units_text else settings_text
        if _write_if_changed(root, backup_dir, settings_conquest, settings_text, new_settings):
            changed.append(settings_conquest.relative_to(root).as_posix())

    return changed


def _ensure_velo_conquest_define(text: str) -> str:
    if '(define "squad_vehicle_velo_conquest"' in text:
        return text
    block = """

(define "squad_vehicle_velo_conquest"
\t{"%name(%side)"
\t\t{charge {delay 0}{interval 0}}
\t\t{content "%vehicle1 ( mp/%side/%period/%c1 ) %vehicle2 ( mp/%side/%period/%c1 ) %vehicle3 ( mp/%side/%period/%c1 ) %vehicle4 ( mp/%side/%period/%c1 ) %vehicle5 ( mp/%side/%period/%c1 ) %vehicle6 ( mp/%side/%period/%c1 ) %vehicle7 ( mp/%side/%period/%c1 ) %vehicle8 ( mp/%side/%period/%c1 ) %vehicle9 ( mp/%side/%period/%c1 ) %vehicle10 ( mp/%side/%period/%c1 )"}
\t\t{tags "conquest conquestonly %side %period %tag"}
\t}
)
""".rstrip()
    return text.rstrip() + "\n" + block + "\n"


def _write_if_changed(root: Path, backup_dir: Path, path: Path, old_text: str, new_text: str) -> bool:
    if new_text == old_text:
        return False
    backup = backup_dir / path.relative_to(root)
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup)
    path.write_text(new_text.rstrip() + "\n", encoding="utf-8", newline="\n")
    return True


if __name__ == "__main__":
    raise SystemExit(main())
