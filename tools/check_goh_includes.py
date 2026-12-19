from __future__ import annotations

import argparse
import posixpath
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from goh_faction_builder.models import ModSource
from goh_faction_builder.source_reader import SourceResolver


INCLUDE_RE = re.compile(r'\(include\s+"([^"]+)"')


def main() -> int:
    parser = argparse.ArgumentParser(description="Check relative SDL includes against a mod plus optional GoH root.")
    parser.add_argument("root")
    parser.add_argument("--goh-root", default="")
    args = parser.parse_args()

    root = Path(args.root)
    resolver = SourceResolver.from_roots(
        goh_root=args.goh_root,
        personal_mods=[ModSource(root.name, str(root))],
    )
    missing: list[tuple[Path, str]] = []
    for path in root.rglob("*"):
        if "_gohfb_backups" in path.relative_to(root).parts:
            continue
        if not path.is_file() or path.suffix.lower() not in {".set", ".inc"}:
            continue
        owner = _virtual_path(root, path)
        text = path.read_text(encoding="utf-8", errors="ignore")
        for line in text.splitlines():
            if line.lstrip().startswith(";"):
                continue
            for match in INCLUDE_RE.finditer(line):
                ref = match.group(1)
                if ref.startswith("/"):
                    if not resolver.exists(ref):
                        missing.append((path.relative_to(root), ref))
                    continue
                candidate = posixpath.normpath((owner.parent / ref).as_posix())
                if not resolver.exists(candidate):
                    missing.append((path.relative_to(root), ref))
    print(f"missing={len(missing)}")
    for owner, ref in missing[:100]:
        print(f"{owner.as_posix()} -> {ref}")
    return 1 if missing else 0


def _virtual_path(root: Path, path: Path) -> Path:
    rel = path.relative_to(root).as_posix()
    for prefix in ("resource/", "localizations/"):
        if rel.startswith(prefix):
            rel = rel[len(prefix) :]
            break
    return Path(rel.replace("\\", "/"))


if __name__ == "__main__":
    raise SystemExit(main())
