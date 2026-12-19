from __future__ import annotations

import argparse
import re
from pathlib import Path


DEFINE_RE = re.compile(r'\(define\s+"([^"]+)"')
REF_RE = re.compile(r'\(\s*"([^"]+)"')
CHECK_PREFIXES = (
    "inf_",
    "squad_",
    "vehicle",
    "towed_",
    "generic_",
    "single_",
    "emplacement",
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check common GoH multiplayer define references.")
    parser.add_argument("root")
    args = parser.parse_args()

    root = Path(args.root)
    units = root / "resource/set/multiplayer/units"
    definitions: set[str] = set()
    references: list[tuple[Path, str]] = []

    for path in units.rglob("*.set"):
        if "_gohfb_backups" in path.relative_to(root).parts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        definitions.update(DEFINE_RE.findall(text))
        if path.name.startswith(("inf_", "units_")):
            references.extend((path, match.group(1)) for match in REF_RE.finditer(text))

    missing: dict[str, list[Path]] = {}
    for path, name in references:
        if name.startswith(CHECK_PREFIXES) and name not in definitions:
            missing.setdefault(name, []).append(path)

    print(f"missing_defines={len(missing)}")
    for name, paths in sorted(missing.items())[:100]:
        owners = ", ".join(path.relative_to(root).as_posix() for path in paths[:3])
        print(f"{name}: {owners}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
