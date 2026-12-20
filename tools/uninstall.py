#!/usr/bin/env python3
"""Remove this mod's owned files; rebuild data.win separately with GMLoader."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.deployment import MANIFEST, installation_paths, previous_files, uninstall
from tools.game.paths import game_directory
from tools.game.gmloader import (
    LoaderNotFoundError, installation_game_directory, locate_loader, mod_installation_paths,
)


def installation_directories(game: Path) -> list[Path]:
    """Find manifests even if the loader executable was removed."""
    game = game.resolve()
    root = game.parent if game.name.casefold() == "vm" else game
    locations = {game, root, root / "VM"}
    for parent in (game, root):
        locations.update(path for path in parent.iterdir() if path.is_dir())
    result = []
    for base in sorted(locations):
        if not base.is_dir() or base.is_symlink() or base.is_junction():
            continue
        if (base / MANIFEST).exists():
            previous_files(base)
            result.append(base)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-dir", help="Override Steam game discovery")
    parser.add_argument("--loader-dir", help="Select a loader explicitly when multiple installations exist")
    args = parser.parse_args()
    try:
        try:
            selected_game, loader = locate_loader(args.game_dir, args.loader_dir, require_executable=False)
        except LoaderNotFoundError:
            game = game_directory(args.game_dir)
            locations = installation_directories(game)
        else:
            game = installation_game_directory(selected_game, loader, require_data=False)
            locations = [mod_installation_paths(game, loader)]
        # Validate every destination before deleting any owned files.
        for base in locations:
            previous_files(base)
        count = 0
        for base in locations:
            removed = uninstall(base)
            count += removed
            print(f"Removed {removed} mod files from {installation_paths(base).entry.parent}")
        print(f"Removed {count} Zero Sievert Minor Tweaks files.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Uninstall failed: {error}\n")
    print("Run GMLoader manually to rebuild data.win without the mod.")


if __name__ == "__main__":
    main()
