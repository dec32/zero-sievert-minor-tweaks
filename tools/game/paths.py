"""Find ZERO Sievert through explicit overrides or Steam installation metadata."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

APP_ID = "1782120"


def _vdf(text: str) -> dict:
    """Read the small text KeyValues subset used by Steam's library/manifests."""
    tokens = re.findall(r'//[^\r\n]*|"(?:\\.|[^"\\])*"|[{}]|[^\s{}"]+', text)
    tokens = [token for token in tokens if not token.startswith("//")]
    position = 0

    def string(token: str) -> str:
        if token in ("{", "}"):
            raise ValueError("Unexpected KeyValues brace")
        if token.startswith('"'):
            return re.sub(r'\\([\\"])', lambda match: match[1], token[1:-1])
        return token

    def object_(nested: bool = False) -> dict:
        nonlocal position
        result = {}
        while position < len(tokens):
            token = tokens[position]
            position += 1
            if token == "}":
                if not nested:
                    raise ValueError("Unexpected KeyValues closing brace")
                return result
            key = string(token)
            if position == len(tokens):
                raise ValueError("Missing KeyValues value")
            value = tokens[position]
            position += 1
            result[key] = object_(True) if value == "{" else string(value)
        if nested:
            raise ValueError("Unclosed KeyValues object")
        return result

    return object_()


def _steam_roots() -> list[Path]:
    roots = []
    if sys.platform == "win32":
        import winreg

        for hive, key, value in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as registry:
                        path = winreg.QueryValueEx(registry, value)[0]
                        if isinstance(path, str) and path:
                            roots.append(Path(path))
                except OSError:
                    pass
        for name in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(name):
                roots.append(Path(os.environ[name]) / "Steam")
    elif sys.platform == "darwin":
        roots.append(Path.home() / "Library/Application Support/Steam")
    else:
        roots.extend([Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "Steam",
                      Path.home() / ".steam/steam", Path.home() / ".steam/root",
                      Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam"])
    return roots


def _steam_games(*, require_data: bool) -> list[Path]:
    libraries = set()
    for root in _steam_roots():
        root = root.expanduser().resolve()
        if not root.is_dir():
            continue
        libraries.add(root)
        for relative in ("steamapps/libraryfolders.vdf", "config/libraryfolders.vdf"):
            file = root / relative
            if not file.is_file():
                continue
            try:
                data = _vdf(file.read_text(encoding="utf-8-sig"))
                folders = next(value for key, value in data.items() if key.lower() == "libraryfolders")
                for key, value in folders.items():
                    if key.isdecimal():
                        path = value.get("path") if isinstance(value, dict) else value
                        if isinstance(path, str) and Path(path).is_absolute():
                            libraries.add(Path(path).resolve())
            except (OSError, ValueError, TypeError, AttributeError, StopIteration):
                continue
    games = set()
    for library in libraries:
        manifest = library / "steamapps" / f"appmanifest_{APP_ID}.acf"
        try:
            data = _vdf(manifest.read_text(encoding="utf-8-sig"))
            state = next(value for key, value in data.items() if key.lower() == "appstate")
            folder = state["installdir"]
            if (state.get("appid") != APP_ID or not isinstance(folder, str) or not folder
                    or folder in (".", "..") or any(char in folder for char in '/\\:')):
                continue
            common = (library / "steamapps/common").resolve()
            game = (common / folder).resolve()
            if (game.is_relative_to(common) and (game / "ZERO Sievert.exe").is_file()
                    and (not require_data or (game / "data.win").is_file())):
                games.add(game)
        except (OSError, ValueError, TypeError, KeyError, StopIteration):
            continue
    return sorted(games)


def game_directory(raw: str | None = None, *, require_data: bool = False) -> Path:
    """Use the CLI path or one verified Steam installation."""
    override = raw or ""
    if override.strip():
        game = Path(override.strip()).expanduser().resolve()
        if not game.is_dir() or require_data and not (game / "data.win").is_file():
            raise ValueError(f"Expected an existing game directory{' containing data.win' if require_data else ''}: {game}")
        return game
    games = _steam_games(require_data=require_data)
    if len(games) == 1:
        return games[0]
    if len(games) > 1:
        raise ValueError("Multiple ZERO Sievert installations found: " + "; ".join(map(str, games))
                         + ". Select one with --game-dir")
    raise ValueError("ZERO Sievert was not found in Steam libraries; use --game-dir")


if __name__ == "__main__":
    try:
        print(game_directory(require_data=True))
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
