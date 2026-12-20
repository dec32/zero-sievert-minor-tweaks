#!/usr/bin/env python3
"""Package the independent scripts for manual installation or tools/install.py."""
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
from tools.deployment import SCRIPTS

PACKAGE = ROOT / "dist/zero-sievert-minor-tweaks"


def main() -> None:
    for entry in SCRIPTS:
        target = PACKAGE / entry
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / entry, target)
    archive = PACKAGE.with_suffix(".zip")
    with ZipFile(archive, "w", ZIP_DEFLATED) as output:
        for entry in SCRIPTS:
            output.write(PACKAGE / entry, entry)
    print(f"Built {archive}")


if __name__ == "__main__":
    main()
