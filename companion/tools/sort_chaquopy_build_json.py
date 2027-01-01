#!/usr/bin/env python3
"""Sort Chaquopy's assets/chaquopy/build.json keys deterministically.

Chaquopy writes build.json in filesystem-walk order, which differs between
build machines (GitHub Actions vs F-Droid) and breaks reproducible builds:
the APKs differ in exactly this one entry. Rewriting with sorted keys
(indent=4, no trailing newline, matching Chaquopy's own formatting) makes
the file byte-identical everywhere. Idempotent; only rewrites on change.
"""

import json
import sys
from pathlib import Path


def sort_build_json(path: Path) -> bool:
    data = path.read_bytes()
    obj = json.loads(data)
    sorted_data = json.dumps(obj, sort_keys=True, indent=4).encode()
    if sorted_data != data:
        path.write_bytes(sorted_data)
        return True
    return False


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: sort_chaquopy_build_json.py <build.json>...", file=sys.stderr)
        return 2
    for arg in argv:
        path = Path(arg)
        if sort_build_json(path):
            print(f"sorted {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
