#!/usr/bin/env python3
"""Install into GMLoader's configured input directory, then recompile data.win."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.deployment import SCRIPTS, checked_path, install
from tools.game.gmloader import (
    installation_game_directory, locate_loader, mod_installation_paths,
    preflight_gmloader, run_gmloader,
)

PACKAGE = ROOT / "dist/zero-sievert-minor-tweaks"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-dir", help="Override Steam game discovery")
    parser.add_argument("--loader-dir", help="Select a loader explicitly when multiple installations exist")
    args = parser.parse_args()
    try:
        selected_game, loader = locate_loader(args.game_dir, args.loader_dir)
        game = installation_game_directory(selected_game, loader)
        preflight_gmloader(game, loader)
        paths = mod_installation_paths(game, loader)
        print(f"GMLoader: {loader / 'GMLoader.exe'}", flush=True)
        print(f"Target data: {game / 'data.win'}", flush=True)
        install(paths, PACKAGE)
        for name in SCRIPTS:
            print(f"Installed: {checked_path(paths, name)}", flush=True)
        print("Running GMLoader to recompile data.win...", flush=True)
        run_gmloader(game, loader)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Install failed: {error}\n")
    print("GMLoader completed successfully. The game has not been started.")


if __name__ == "__main__":
    main()
