from __future__ import annotations

import re
import shutil
import sys
from datetime import datetime
from pathlib import Path


DOCTRINES = ("allround", "defensive", "offensive", "irregular", "support")
PERIODS = ("early", "mid", "late")
FACTION = "den"


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: repair_denmark_skirmish.py <mod-root>")
        return 2
    mod_root = Path(sys.argv[1])
    units_root = mod_root / "resource/set/multiplayer/units"
    early_inf = units_root / "early/inf_den.set"
    if not early_inf.exists():
        print(f"missing {early_inf}")
        return 1

    backup_dir = mod_root / "_gohfb_backups" / datetime.now().strftime("%Y%m%d_%H%M%S_den_skirmish")
    targets = [
        units_root / f"{period}/inf_den.set" for period in PERIODS
    ] + [
        units_root / f"{period}/units_den.set" for period in PERIODS
    ] + [
        units_root / f"roster_{period}.set" for period in PERIODS
    ] + [
        mod_root / "resource/set/multiplayer/games/presets/alliances_generic.inc",
        mod_root / "localizations/default/interface/text/desc/desc_faction_den.pot",
        mod_root / "localizations/fr/interface/text/desc/desc_faction_den.po",
    ]

    for target in targets:
        if target.exists():
            backup = backup_dir / target.relative_to(mod_root)
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup)

    early_text = _normalize_denmark_inf_defines(early_inf.read_text(encoding="utf-8", errors="ignore"))
    breeds = set(re.findall(r'\{"(?:[^"]*/)?([^"/]+)"\s+\(', early_text))
    required = {"squadleader", "rifleman", "smg_m20", "mg", "mg_asst", "antitank_rifle", "medic"}
    missing = sorted(required - breeds)
    if missing:
        print("missing breeds: " + ", ".join(missing))
        return 1

    for period in PERIODS:
        period_dir = units_root / period
        period_dir.mkdir(parents=True, exist_ok=True)
        inf_text = re.sub(r"period\((early|mid|late)\)", f"period({period})", early_text)
        (period_dir / "inf_den.set").write_text(inf_text.rstrip() + "\n", encoding="utf-8", newline="\n")
        (period_dir / "units_den.set").write_text(_units_file(period), encoding="utf-8", newline="\n")
        _append_roster_include(units_root / f"roster_{period}.set", period)

    _append_den_to_alliances(mod_root / "resource/set/multiplayer/games/presets/alliances_generic.inc")
    _write_localization(mod_root)

    print(f"backup {backup_dir}")
    print("den skirmish repaired")
    return 0


def _units_file(period: str) -> str:
    body = [
        ";SDL",
        "",
        "; Generated Denmark skirmish squads and doctrines.",
        "",
        *_doctrine_entries(period),
        *_regular_squads(period),
        "",
    ]
    return "\n".join(body)


def _doctrine_entries(period: str) -> list[str]:
    squads = [
        ("squad_with3types_doctrine", "c1(squadleader:1) c2(rifleman:7) c3(smg_m20:1)", "infsquad", 10),
        ("squad_with4types_doctrine", "c1(squadleader:1) c2(rifleman:5) c3(mg:1) c4(mg_asst:1)", "infsquad", 15),
        ("squad_with3types_doctrine", "c1(squadleader:1) c2(smg_m20:4) c3(rifleman:3)", "infsquad", 20),
        ("squad_with2types_doctrine", "c1(antitank_rifle:2) c2(rifleman:3)", "infsquad", 25),
        ("squad_with2types_doctrine", "c1(medic:1) c2(rifleman:4)", "infsquad", 30),
    ]
    lines: list[str] = []
    for doctrine, (preset, members, tag, cost) in zip(DOCTRINES, squads):
        lines.extend(
            [
                f'{{"doctrine_{period}_den_{doctrine}"',
                f'\t("{preset}" side(den) t( {tag} ) period({period}) {members} cw(1) cp(5))',
                f'\t("doctrine_t1" cool(90) d({period}_den_{doctrine}) cost({cost}))',
                '\t{tags "limit10"}',
                "}",
                "",
            ]
        )
    return lines


def _regular_squads(period: str) -> list[str]:
    return [
        f'("squad_with3types" side(den) period({period}) cd(0) ci(180) g(den_rifle_squad) b(inf1) t(infantry) lvl(lvl1) cost(120) name(den_rifle_squad) c1(squadleader:1) c2(rifleman:7) c3(smg_m20:1))',
        f'("squad_with4types" side(den) period({period}) cd(0) ci(180) g(den_lmg_squad) b(inf1) t(infantry) lvl(lvl1) cost(130) name(den_lmg_squad) c1(squadleader:1) c2(rifleman:5) c3(mg:1) c4(mg_asst:1))',
        f'("squad_with2types" side(den) period({period}) cd(0) ci(180) g(den_at_team) b(inf2) t(infantry) lvl(lvl2) cost(90) name(den_at_team) c1(antitank_rifle:2) c2(rifleman:3))',
        f'("squad_with2types" side(den) period({period}) cd(0) ci(180) g(den_medic_team) b(inf2) t(infantry) lvl(lvl1) cost(70) name(den_medic_team) c1(medic:1) c2(rifleman:3))',
    ]


def _append_roster_include(path: Path, period: str) -> None:
    text = path.read_text(encoding="utf-8", errors="ignore") if path.exists() else ";SDL\n"
    additions = [f'\t(include "{period}/inf_den.set")', f'\t(include "{period}/units_den.set")']
    for line in additions:
        if line.strip() not in text:
            text = text.rstrip() + "\n" + line + "\n"
    path.write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")


def _normalize_denmark_inf_defines(text: str) -> str:
    replacements = {
        '"inf_tier1_den"': '"inf_tier1_fin"',
        '"inf_tier2_den"': '"inf_tier2_fin"',
        '"inf_tier3_den"': '"inf_tier3_fin"',
        '"inf_tier4_den"': '"inf_tier4_fin"',
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def _append_den_to_alliances(path: Path) -> None:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if '{armies "den"}' in text:
        return
    marker = '{armies "fin"}'
    if marker in text:
        text = text.replace(marker, marker + '\n\t{armies "den"}', 1)
    else:
        text = text.rstrip() + '\n{"Axis"\n\t{title "mp/alliance/axis"}\n\t{armies "den"}\n\t{icon "/interface/pages/multi/flag_axis"}\n}\n'
    path.write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")


def _write_localization(mod_root: Path) -> None:
    entries = [("mp/army/den", "Denmark")]
    for period in PERIODS:
        for doctrine in DOCTRINES:
            entries.append((f"mp/lobby/doctrine/{period}_den_{doctrine}", doctrine.title()))
    for squad, label in [
        ("den_rifle_squad", "Denmark Rifle Squad"),
        ("den_lmg_squad", "Denmark LMG Squad"),
        ("den_at_team", "Denmark AT Team"),
        ("den_medic_team", "Denmark Medic Team"),
    ]:
        entries.append((f"desc/squad/{squad}(den)", label))

    default = mod_root / "localizations/default/interface/text/desc/desc_faction_den.pot"
    french = mod_root / "localizations/fr/interface/text/desc/desc_faction_den.po"
    default.parent.mkdir(parents=True, exist_ok=True)
    french.parent.mkdir(parents=True, exist_ok=True)
    default.write_text(_po(entries, french=False), encoding="utf-8", newline="\n")
    french.write_text(_po(entries, french=True), encoding="utf-8", newline="\n")


def _po(entries: list[tuple[str, str]], french: bool) -> str:
    lines = [
        'msgid ""',
        'msgstr ""',
        '"Content-Type: text/plain; charset=UTF-8\\n"',
        "",
    ]
    for context, text in entries:
        lines.extend(
            [
                f'msgctxt "{context}"',
                f'msgid "{text}"',
                f'msgstr "{text if french else ""}"',
                "",
            ]
        )
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
