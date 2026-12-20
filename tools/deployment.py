"""Track only Zero Sievert Minor Tweaks's scripts; never remove shared mod directories."""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

ENTRY = "mods/csx/post/10_scroll_to_switch_weapons.csx"
HOLD = "mods/csx/post/20_hold_to_switch_ammo.csx"
TORCH = "mods/csx/post/30_hold_to_toggle_flashlight.csx"
SCRIPTS = {ENTRY: "[ScrollToSwitchWeapons]", HOLD: "[HoldToSwitchAmmo]",
           TORCH: "[HoldToToggleFlashlight]"}
MANIFEST = "mods/minor-tweaks.install-manifest.json"
PENDING = MANIFEST + ".tmp"


@dataclass(frozen=True)
class InstallationPaths:
    mods: Path
    post: Path

    def __post_init__(self):
        for name in ("mods", "post"):
            object.__setattr__(self, name, Path(os.path.abspath(getattr(self, name))))

    @property
    def entry(self) -> Path:
        return self.post / "10_scroll_to_switch_weapons.csx"

    @property
    def manifest(self) -> Path:
        return self.mods / Path(MANIFEST).name


def installation_paths(base: Path | InstallationPaths) -> InstallationPaths:
    if isinstance(base, InstallationPaths):
        return base
    return InstallationPaths(base.absolute() / "mods", base.absolute() / "mods/csx/post")


def checked_path(base: Path | InstallationPaths, relative: str) -> Path:
    paths = installation_paths(base)
    if relative in SCRIPTS:
        target = paths.post / Path(relative).name
    elif relative in (MANIFEST, PENDING):
        target = paths.mods / Path(relative).relative_to("mods")
    else:
        raise ValueError(f"Path is not owned by Zero Sievert Minor Tweaks: {relative}")
    current = Path(target.anchor)
    for part in target.parts[1:]:
        current = current / part
        if current.is_symlink() or current.is_junction():
            raise ValueError(f"Installation path traverses a link: {current}")
        if current.exists() and current != target and not current.is_dir():
            raise ValueError(f"Installation parent is not a directory: {current}")
    if current.exists() and not current.is_file():
        raise ValueError(f"Expected a file: {current}")
    return current


def previous_files(base: Path | InstallationPaths) -> list[str]:
    paths = installation_paths(base)
    checked_path(paths, PENDING)
    manifest = checked_path(paths, MANIFEST)
    targets = [checked_path(paths, name) for name in SCRIPTS]
    if not manifest.is_file():
        return []
    record = json.loads(manifest.read_text(encoding="utf-8"))
    if (not isinstance(record, dict) or record.get("schema_version") != 2
            or record.get("state") not in ("installing", "complete")
            or record.get("files") != [path.as_posix() for path in targets]):
        raise ValueError(f"Invalid installation manifest: {manifest}")
    return list(SCRIPTS)


def write_manifest(base: Path | InstallationPaths, state: str, files: list[str]) -> None:
    manifest = checked_path(base, MANIFEST)
    temporary = checked_path(base, PENDING)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    record = {"schema_version": 2, "state": state,
              "files": [checked_path(base, name).as_posix() for name in files]}
    try:
        temporary.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, manifest)
    finally:
        temporary.unlink(missing_ok=True)


def install(base: Path | InstallationPaths, package: Path) -> None:
    base = installation_paths(base)
    owned = previous_files(base)
    # Validate scripts and destinations before taking ownership.
    for name, marker in SCRIPTS.items():
        source = package / name
        if not source.is_file():
            raise ValueError(f"Missing {name}, run just build first")
        target = checked_path(base, name)
        if name not in owned and target.exists():
            raise ValueError(f"Refusing to overwrite an untracked file: {target}")
        payload = source.read_text(encoding="utf-8-sig")
        if marker not in payload or "gml_GlobalScript_scr_player_state_move" not in payload:
            raise ValueError(f"Refusing to install an unrecognized file: {source}")
    files = list(SCRIPTS)
    write_manifest(base, "installing", files)
    try:
        base.post.mkdir(parents=True, exist_ok=True)
        for name in files:
            shutil.copy2(package / name, checked_path(base, name))
        write_manifest(base, "complete", files)
    except BaseException as error:
        try:
            for name in files:
                checked_path(base, name).unlink(missing_ok=True)
            base.manifest.unlink(missing_ok=True)
        except (OSError, ValueError) as cleanup_error:
            error.add_note(f"Cleanup incomplete; retry uninstall: {cleanup_error}")
        raise


def uninstall(base: Path | InstallationPaths) -> int:
    base = installation_paths(base)
    files = previous_files(base)
    removed = 0
    for relative in files:
        target = checked_path(base, relative)
        if target.is_file():
            target.unlink()
            removed += 1
    for relative in (PENDING, MANIFEST):
        checked_path(base, relative).unlink(missing_ok=True)
    return removed
