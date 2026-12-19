from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_goh_mod_info.py <mod.info>")
        return 2
    path = Path(sys.argv[1])
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = path.parent / "_gohfb_backups" / stamp / "mod.info"
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_bytes(path.read_bytes())
    text = path.read_text(encoding="utf-8", errors="ignore")
    text = text.replace('{minGameVersion "1.500"}', '{minGameVersion "1.000"}')
    text = text.replace('{maxGameVersion "1.510"}', '{maxGameVersion "9.999"}')
    path.write_text(text, encoding="utf-8", newline="\n")
    print(path)
    print(f"backup_stamp={stamp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
