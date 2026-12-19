from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: inspect_goh_armies.py <goh-resource-root>")
        return 2
    root = Path(sys.argv[1])
    for pak in sorted(root.glob("*.pak")):
        try:
            archive = zipfile.ZipFile(pak)
        except zipfile.BadZipFile:
            continue
        with archive:
            names = [
                name
                for name in archive.namelist()
                if name.lower().startswith("set/multiplayer/armies/") and name.lower().endswith(".set")
            ]
            if not names:
                continue
            print(f"## {pak.name}")
            for name in sorted(names):
                text = archive.read(name).decode("utf-8-sig", "replace")
                army_id = re.search(r"\{id\s+(-?\d+)\}", text)
                title = re.search(r'\{title\s+"([^"]+)"\}', text)
                print(f"{name} id={army_id.group(1) if army_id else '?'} title={title.group(1) if title else '?'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
