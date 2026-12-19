from __future__ import annotations

import sys
import zipfile
from pathlib import Path


TEXT_SUFFIXES = {".set", ".inc", ".def", ".txt", ".lng", ".po", ".pot", ".xml", ".gui"}


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: search_goh_paks.py <goh-root> <term> [term...]")
        return 2
    root = Path(sys.argv[1])
    terms = [term.lower() for term in sys.argv[2:]]
    for folder in [root / "resource", root / "localizations"]:
        if not folder.exists():
            continue
        for pak in sorted(folder.glob("*.pak")):
            try:
                archive = zipfile.ZipFile(pak)
            except Exception:
                continue
            printed_header = False
            for name in archive.namelist():
                if Path(name).suffix.lower() not in TEXT_SUFFIXES:
                    continue
                try:
                    text = archive.read(name).decode("utf-8", errors="ignore")
                except Exception:
                    continue
                lower = text.lower()
                if not any(term in lower for term in terms):
                    continue
                if not printed_header:
                    print(f"=== {pak}")
                    printed_header = True
                print(f"--- {name}")
                lines = text.splitlines()
                for index, line in enumerate(lines):
                    if any(term in line.lower() for term in terms):
                        start = max(0, index - 2)
                        end = min(len(lines), index + 3)
                        for pos in range(start, end):
                            print(f"{pos + 1}: {lines[pos]}")
                        print()
                        break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
