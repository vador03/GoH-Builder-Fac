from __future__ import annotations

import argparse
import collections
import re
import zipfile
from pathlib import Path


SKIN_RE = re.compile(r'\{skin\s+"([^"]+)"')


def iter_breed_files(root: Path):
    if root.is_file() and root.suffix.lower() == ".pak":
        with zipfile.ZipFile(root) as archive:
            for name in archive.namelist():
                lower = name.lower()
                if lower.startswith("set/breed/mp/") and lower.endswith(".set"):
                    yield name, archive.read(name).decode("utf-8", "ignore")
        return
    for path in root.rglob("*.set"):
        normalized = path.as_posix().lower()
        if "/set/breed/mp/" in normalized or "\\set\\breed\\mp\\" in str(path).lower():
            yield str(path), path.read_text(encoding="utf-8", errors="ignore")


def main() -> int:
    parser = argparse.ArgumentParser(description="List skin ids used by GoH breed files.")
    parser.add_argument("source", type=Path)
    parser.add_argument("--side", default="", help="Optional side folder under set/breed/mp, e.g. ger.")
    parser.add_argument("--limit", type=int, default=80)
    args = parser.parse_args()

    side_prefix = f"set/breed/mp/{args.side.lower()}/" if args.side else ""
    counts: collections.Counter[str] = collections.Counter()
    samples: dict[str, str] = {}
    for name, text in iter_breed_files(args.source):
        normalized = name.replace("\\", "/").lower()
        if side_prefix and not normalized.startswith(side_prefix):
            continue
        match = SKIN_RE.search(text)
        if not match:
            continue
        skin = match.group(1)
        counts[skin] += 1
        samples.setdefault(skin, name)

    for skin, count in counts.most_common(args.limit):
        print(f"{skin}\t{count}\t{samples[skin]}")
    print(f"total_unique={len(counts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
