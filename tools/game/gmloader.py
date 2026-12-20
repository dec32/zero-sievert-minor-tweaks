"""Run GMLoader without launching the game, and require actual patch success."""
import os
import re
import subprocess
from pathlib import Path

from tools.deployment import InstallationPaths
from tools.game.paths import game_directory


class LoaderNotFoundError(ValueError):
    pass


def validate_log(log: str, returncode: int) -> None:
    before, prompt, tail = log.partition("Press any key to close")
    if re.search(r"\b(?:ERR|WRN)\]|\bexception\b", before, re.IGNORECASE):
        raise RuntimeError("GMLoader reported a patch error/warning before the exit prompt")
    position = 0
    for marker in ("Attempting to execute '10_scroll_to_switch_weapons.csx'",
                   "[ScrollToSwitchWeapons] Patched movement state; native interaction scrolling preserved.",
                   "Finished executing '10_scroll_to_switch_weapons.csx'",
                   "Attempting to execute '20_hold_to_switch_ammo.csx'",
                   "[HoldToSwitchAmmo] Installed",
                   "Finished executing '20_hold_to_switch_ammo.csx'",
                   "Attempting to execute '30_hold_to_toggle_flashlight.csx'",
                   "[HoldToToggleFlashlight] Installed",
                   "Finished executing '30_hold_to_toggle_flashlight.csx'"):
        if before.count(marker) != 1 or before.find(marker) < position:
            raise RuntimeError(f"Missing, duplicate or out-of-order GMLoader success stage: {marker}")
        position = before.index(marker) + len(marker)
    if not re.search(r"Game Data has been (?:recompiled|written)\b", before[position:]):
        raise RuntimeError("Missing GMLoader data write confirmation")
    # A redirected final ReadKey may fail after successful data serialization.
    readkey = (bool(prompt) and "Cannot read keys when either" in tail
               and "System.ConsolePal.ReadKey" in tail)
    errors = re.findall(r"\bERR\]\s*([^\r\n]*)", tail)
    if any("Cannot read keys when either" not in error for error in errors) or re.search(r"\bWRN\]", tail):
        raise RuntimeError("Unexpected error/warning after GMLoader's exit prompt")
    if (returncode != 0 or errors) and not readkey:
        raise RuntimeError(f"Unexpected GMLoader exit: {returncode}")


def without_autostart(config: bytes) -> bytes:
    key = rb"(?im)^((?:\xef\xbb\xbf)?[ \t]*AutoGameStart[ \t]*=[ \t]*)"
    if len(re.findall(key, config)) != 1:
        raise ValueError("GMLoader.ini must contain exactly one AutoGameStart setting")
    result, count = re.subn(key + rb"(true|false)(?=[ \t]*(?:;[^\r\n]*)?\r?$)",
                            lambda match: match[1] + b"false", config)
    if count != 1:
        raise ValueError("GMLoader.ini AutoGameStart must be true or false")
    return result


def loader_directory(game: Path | None = None, raw: str | Path | None = None, *,
                     require_executable: bool = True) -> Path:
    """Find GMLoader.ini recursively below the game directory."""
    override = str(raw or "").strip()
    if override:
        loader = Path(override).expanduser().resolve()
        if not (loader / "GMLoader.ini").is_file():
            raise ValueError(f"Expected GMLoader.ini in --loader-dir: {loader}")
        if require_executable and not (loader / "GMLoader.exe").is_file():
            raise ValueError(f"Expected GMLoader.exe in --loader-dir: {loader}")
        return loader
    locations = set()
    if game is not None:
        game = game.resolve()
        root = game.parent if game.name.casefold() == "vm" else game
        for directory, children, files in os.walk(root, followlinks=False):
            parent = Path(directory)
            children[:] = [name for name in children
                           if not (parent / name).is_symlink() and not (parent / name).is_junction()]
            if any(name.casefold() == "gmloader.ini" for name in files):
                locations.add(parent)
    candidates = [path for path in sorted(locations)
                  if not require_executable or (path / "GMLoader.exe").is_file()]
    if len(candidates) > 1:
        raise ValueError("Multiple GMLoader installations found: " + "; ".join(map(str, candidates))
                         + ". Select one with --loader-dir")
    if not candidates:
        raise LoaderNotFoundError("GMLoader.ini was not found below the game directory")
    return candidates[0]


def locate_loader(game_raw: str | None = None, loader_raw: str | None = None, *,
                  require_executable: bool = True) -> tuple[Path | None, Path]:
    """A selected standalone loader can provide GameData without Steam discovery."""
    game_override = (game_raw or "").strip()
    loader_override = (loader_raw or "").strip()
    game = None
    if game_override:
        game = game_directory(game_override)
    elif not loader_override:
        game = game_directory()
    return game, loader_directory(game, loader_override, require_executable=require_executable)


def loader_settings(loader: Path) -> dict[str, str]:
    settings = {}
    for key, value in re.findall(r"(?m)^[ \t]*([A-Za-z][A-Za-z_0-9]*)[ \t]*=[ \t]*([^;\r\n]*)",
                                 (loader / "GMLoader.ini").read_text(encoding="utf-8-sig")):
        key = key.casefold()
        if key in settings:
            raise ValueError(f"GMLoader.ini contains duplicate {key} settings")
        settings[key] = value.strip()
    return settings


def installation_game_directory(game: Path | None, loader: Path | None = None, *,
                                require_data: bool = True) -> Path:
    """Follow the selected loader's GameData; validate an explicit game selection."""
    game = game.resolve() if game is not None else None
    loader = loader.resolve() if loader is not None else loader_directory(game)
    target = (loader / loader_settings(loader).get("gamedata", "data.win")).resolve()
    allowed = None if game is None else ({game} if game.name.casefold() == "vm" else {game, game / "VM"})
    if (target.name.casefold() != "data.win" or allowed is not None and target.parent not in allowed
            or require_data and not target.is_file()):
        raise ValueError(f"GMLoader GameData is not a data.win in the selected game or its VM directory: {target}")
    return target.parent


def mod_installation_paths(game: Path, loader: Path | None = None) -> InstallationPaths:
    """Resolve both independent input settings relative to the loader executable."""
    loader = loader.resolve() if loader is not None else loader_directory(game)
    settings = loader_settings(loader)
    for key in ("modsdirectory", "importpostcsx"):
        if key in settings and not settings[key]:
            raise ValueError(f"GMLoader {key} cannot be empty")
    # Keep unresolved components so deployment can reject linked destination paths.
    mods = Path(os.path.abspath(loader / settings.get("modsdirectory", "mods")))
    post = Path(os.path.abspath(loader / settings.get("importpostcsx", "mods/csx/post")))
    return InstallationPaths(mods, post)


def preflight_gmloader(game: Path, loader: Path | None = None) -> None:
    loader = loader.resolve() if loader is not None else loader_directory(game)
    config = (loader / "GMLoader.ini").read_bytes()
    without_autostart(config)
    target_value = loader_settings(loader).get("gamedata")
    if target_value is not None:
        target = (loader / target_value).resolve()
        if target != (game / "data.win").resolve():
            raise ValueError(f"GMLoader targets {target}; use --game-dir '{target.parent}'")
    if loader_settings(loader).get("compilepostcsx", "true").casefold() != "true":
        raise ValueError("GMLoader CompilePostCSX must be true to load Zero Sievert Minor Tweaks")
    mod_installation_paths(game, loader)


def run_gmloader(game: Path, loader: Path | None = None) -> str:
    game = game.resolve()
    loader = loader.resolve() if loader is not None else loader_directory(game)
    preflight_gmloader(game, loader)
    ini = loader / "GMLoader.ini"
    original = ini.read_bytes()
    temporary = without_autostart(original)
    try:
        if temporary != original:
            ini.write_bytes(temporary)
        result = subprocess.run([str(loader / "GMLoader.exe")], cwd=loader,
                                stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=60)
    finally:
        if temporary != original:
            ini.write_bytes(original)
    log = result.stdout + "\n" + result.stderr
    try:
        validate_log(log, result.returncode)
    except RuntimeError as error:
        raise RuntimeError(f"{error}; see {loader / 'GMLoader.log'}\n{log[-4000:]}") from error
    return log
