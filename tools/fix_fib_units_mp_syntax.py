from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path


OPT_RE = re.compile(r"(\w+)\(([^()]*)\)")


def patch_units_tree(root: Path) -> list[tuple[Path, Path]]:
    changed: list[tuple[Path, Path]] = []
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    for path in sorted(root.rglob("units_fib.set")):
        text = path.read_text(encoding="utf-8", errors="replace")
        conquest = "/conquest/" in path.as_posix().lower().replace("\\", "/")
        new_lines: list[str] = []
        for line in text.splitlines():
            new_lines.extend(_patch_line(line, conquest))
        new_text = "\n".join(new_lines).rstrip() + "\n"
        if new_text == text:
            continue
        backup = path.with_suffix(path.suffix + f".codexfix_{stamp}.bak")
        shutil.copy2(path, backup)
        path.write_text(new_text, encoding="utf-8", newline="\n")
        changed.append((path, backup))
    return changed


def _opts(line: str) -> dict[str, str]:
    return {match.group(1): match.group(2) for match in OPT_RE.finditer(line)}


def _patch_line(line: str, conquest: bool) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith('("squad_with'):
        return [line]
    data = _opts(stripped)
    name = data.get("name", "unit")
    side = data.get("side", "fib")
    period = data.get("period", "early")
    vehicle = data.get("vehicle", "")
    crews = [(key, value) for key, value in sorted(data.items()) if re.fullmatch(r"c\d+", key)]
    if vehicle:
        return _vehicle_block(data, name, side, period, vehicle, crews, conquest)
    if conquest or (" cd(" in f" {line}" and " ci(" in f" {line}"):
        return [line]
    c_index = stripped.find(" c1(")
    if c_index < 0:
        return [line]
    insert = [
        "cd(0)",
        "ci(180)",
        f"g({name})",
        f"b({_button_for(name)})",
        f"t({_tag_for(name)})",
    ]
    return [stripped[:c_index] + " " + " ".join(insert) + stripped[c_index:]]


def _vehicle_block(
    data: dict[str, str],
    name: str,
    side: str,
    period: str,
    vehicle: str,
    crews: list[tuple[str, str]],
    conquest: bool,
) -> list[str]:
    preset = "squad_vehicle" if len(crews) <= 1 else f"squad_vehicle{len(crews)}"
    crew_parts: list[str] = []
    for index, (_key, value) in enumerate(crews, start=1):
        crew_key = "crew" if len(crews) <= 1 else f"crew{index}"
        crew_parts.append(f"{crew_key}({value})")
    if not crew_parts:
        crew_parts.append("crew(fib_crew:1)")
    if conquest:
        min_stage = data.get("min_stage", "1")
        max_stage = data.get("max_stage", "99")
        inner = (
            f'("{preset}" side({side}) period({period}) min_stage({min_stage}) max_stage({max_stage}) '
            f"cw(1) cp(0) vehicle({vehicle}) {' '.join(crew_parts)})"
        )
    else:
        button = _button_for(name, vehicle)
        tag = _tag_for(name, vehicle)
        inner = (
            f'("{preset}" side({side}) period({period}) cd(0) ci(180) t({tag}) '
            f"g({name}) b({button}) cw(1) cp(0) vehicle({vehicle}) {' '.join(crew_parts)})"
        )
    return [f'{{"{name}({side})"', f"\t{inner}", "}"]


def _button_for(name: str, vehicle: str = "") -> str:
    text = f"{name} {vehicle}".lower()
    if not vehicle:
        if any(token in text for token in ("medic", "sniper", "crew", "team", "single", "anti_tank", "at_")):
            return "inf2"
        return "inf1"
    if any(token in text for token in ("at_gun", "pak", "flak", "mortar", "art", "howitzer", "gun")) and "spr_" not in text:
        return "empl"
    if any(token in text for token in ("tank", "spr_", "m11", "bbk")):
        return "tanks"
    if any(token in text for token in ("truck", "ammo", "bedford", "qg", "transport")):
        return "vehicles"
    return "vehicles"


def _tag_for(name: str, vehicle: str = "") -> str:
    return {"tanks": "tank", "vehicles": "vehicle", "empl": "cannon"}.get(_button_for(name, vehicle), "")


if __name__ == "__main__":
    target = Path(
        r"E:/SteamLibrary/steamapps/common/Call to Arms - Gates of Hell/mods/Pax_Ferrum/resource/set/multiplayer/units"
    )
    changed_files = patch_units_tree(target)
    print(f"changed {len(changed_files)}")
    for path, backup in changed_files:
        print(path)
        print(f"backup {backup}")
