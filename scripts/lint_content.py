"""Lint the content libraries in app/writing/content/ (rules: app/writing/content_lint.py).

Prints each library's counts and every problem with the item's id, and exits 1 if
anything is wrong, so a bad item is caught before it merges. Code puzzles run in
parallel, so a full check takes a second or two.

Usage: python scripts/lint_content.py [folder]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.writing.content_lint import KINDS, lint_file  # noqa: E402

CONTENT_DIR = ROOT / "app" / "writing" / "content"


def main(argv: list[str]) -> int:
    folder = Path(argv[0]) if argv else CONTENT_DIR
    if not folder.is_dir():
        print(f"{folder} is not a folder.")
        return 1
    errors = 0
    others = sorted(path for path in folder.glob("*.json") if path.stem not in KINDS)
    for path in [folder / f"{kind}.json" for kind in KINDS] + others:
        if not path.exists():
            print(f"{path.name}: no file yet")
            continue
        report = lint_file(path)
        print(f"{path.name}: {report['live']} live, {report['retired']} retired, {report['invalid']} invalid")
        for label, error in report["errors"]:
            print(f"  {label}: {error}")
        errors += len(report["errors"])
    print("OK: no problems." if not errors else f"{errors} problem{'' if errors == 1 else 's'}; see above.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
