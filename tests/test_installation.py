"""Deployment must follow loader configuration and preserve other mods."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.deployment import ENTRY, HOLD, TORCH, MANIFEST, InstallationPaths, install, uninstall
from tools.game.gmloader import (
    installation_game_directory, loader_directory, locate_loader, mod_installation_paths,
    preflight_gmloader, run_gmloader, validate_log,
)
from tools.install import main as install_main
from tools.uninstall import installation_directories, main as uninstall_main

PAYLOAD = "// [ScrollToSwitchWeapons] gml_GlobalScript_scr_player_state_move\n"
SUCCESS = "\n".join((
    "Attempting to execute '10_scroll_to_switch_weapons.csx'",
    "[ScrollToSwitchWeapons] Patched movement state; native interaction scrolling preserved.",
    "Finished executing '10_scroll_to_switch_weapons.csx'",
    "Attempting to execute '20_hold_to_switch_ammo.csx'",
    "[HoldToSwitchAmmo] Installed tap reload / hold to open, scroll to select.",
    "Finished executing '20_hold_to_switch_ammo.csx'",
    "Attempting to execute '30_hold_to_toggle_flashlight.csx'",
    "[HoldToToggleFlashlight] Installed",
    "Finished executing '30_hold_to_toggle_flashlight.csx'",
    "Game Data has been recompiled",
))


class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="minor-tweaks-install-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.game = self.root / "game"
        self.vm = self.game / "VM"
        self.loader = self.game / "mod-tools"
        self.vm.mkdir(parents=True)
        self.loader.mkdir()
        (self.game / "data.win").write_bytes(b"native data")
        (self.vm / "data.win").write_bytes(b"VM data")
        (self.loader / "GMLoader.exe").write_bytes(b"fixture")
        self.config = (
            "AutoGameStart=true\nGameData=../VM/data.win\n"
            "ModsDirectory=mods\nImportPostCSX=mods/csx/post\nCompilePostCSX=true\n"
        )
        self.ini = self.loader / "GMLoader.ini"
        self.ini.write_text(self.config)
        self.package = self.root / "package"
        self.source = self.package / ENTRY
        self.source.parent.mkdir(parents=True)
        self.source.write_text(PAYLOAD)
        (self.package / TORCH).write_text(PAYLOAD.replace("[ScrollToSwitchWeapons]", "[HoldToToggleFlashlight]"))
        (self.package / HOLD).write_text(PAYLOAD.replace("[ScrollToSwitchWeapons]", "[HoldToSwitchAmmo]"))

    def test_cli_follows_vm_and_loader_inputs_then_recompiles(self):
        original = self.ini.read_bytes()

        def execute(*args, **kwargs):
            self.assertIn("AutoGameStart=false", self.ini.read_text())
            self.assertEqual(args[0], [str(self.loader / "GMLoader.exe")])
            self.assertEqual(kwargs["cwd"], self.loader)
            self.assertEqual((self.loader / ENTRY).read_text(), PAYLOAD)
            return SimpleNamespace(stdout=SUCCESS, stderr="", returncode=0)

        with patch("sys.argv", ["install.py", "--game-dir", str(self.game)]), \
                patch("tools.install.PACKAGE", self.package), \
                patch("tools.game.gmloader.subprocess.run", side_effect=execute):
            install_main()
        self.assertEqual(self.ini.read_bytes(), original)
        self.assertFalse((self.vm / ENTRY).exists())
        self.assertFalse((self.game / ENTRY).exists())

    def test_config_can_select_mods_beside_target_data(self):
        self.ini.write_text(self.config.replace("=mods", "=../VM/mods"))
        self.assertEqual(installation_game_directory(self.game), self.vm)
        self.assertEqual(mod_installation_paths(self.vm).mods, self.vm / "mods")
        install(mod_installation_paths(self.vm), self.package)
        self.assertTrue((self.vm / ENTRY).is_file())
        self.assertFalse((self.loader / ENTRY).exists())

    def test_empty_or_disabled_input_paths_are_rejected(self):
        for config in (
            self.config.replace("ImportPostCSX=mods/csx/post", "ImportPostCSX="),
            self.config.replace("CompilePostCSX=true", "CompilePostCSX=false"),
            self.config + "ModsDirectory=other\n",
        ):
            with self.subTest(config=config):
                self.ini.write_text(config)
                with self.assertRaises(ValueError):
                    preflight_gmloader(self.vm)
        self.assertFalse((self.loader / ENTRY).exists())

    def test_standalone_loader_and_independent_absolute_inputs_install_and_uninstall(self):
        standalone = self.root / "standalone loader"
        self.loader.rename(standalone)
        mods, post = self.root / "shared assets", self.root / "scripts/post"
        ini = standalone / "GMLoader.ini"
        ini.write_text("\n".join((
            "AutoGameStart=true", "GameData=" + (self.vm / "data.win").as_posix(),
            "ModsDirectory=" + mods.as_posix(), "ImportPostCSX=" + post.as_posix(),
        )))
        paths = InstallationPaths(mods, post)
        other = post / "better_fonts.csx"
        other.parent.mkdir(parents=True)
        other.write_text("other mod")
        original = ini.read_bytes()

        def execute(*args, **kwargs):
            self.assertEqual(kwargs["cwd"], standalone)
            self.assertEqual(args[0], [str(standalone / "GMLoader.exe")])
            self.assertEqual(paths.entry.read_text(), PAYLOAD)
            self.assertIn("AutoGameStart=false", ini.read_text())
            return SimpleNamespace(stdout=SUCCESS, stderr="", returncode=0)

        with patch("sys.argv", ["install.py", "--loader-dir", str(standalone)]), \
                patch("tools.install.PACKAGE", self.package), \
                patch("tools.game.gmloader.game_directory", side_effect=AssertionError("Steam must not be needed")), \
                patch("tools.game.gmloader.subprocess.run", side_effect=execute):
            install_main()
        self.assertEqual(ini.read_bytes(), original)
        hold = post / "20_hold_to_switch_ammo.csx"
        self.assertEqual(hold.read_bytes(), (self.package / HOLD).read_bytes())
        self.assertEqual(json.loads(paths.manifest.read_text())["files"],
                         [paths.entry.as_posix(), hold.as_posix(), (post / Path(TORCH).name).as_posix()])
        self.assertFalse((self.vm / ENTRY).exists())
        (standalone / "GMLoader.exe").unlink()
        # Uninstall needs only the selected loader's INI, not Steam, EXE or game data.
        (self.vm / "data.win").unlink()
        with patch("sys.argv", ["uninstall.py", "--loader-dir", str(standalone)]):
            uninstall_main()
            uninstall_main()
        self.assertFalse(paths.entry.exists())
        self.assertFalse(hold.exists())
        self.assertFalse(paths.manifest.exists())
        self.assertEqual(other.read_text(), "other mod")

    def test_standalone_loader_relative_paths(self):
        standalone = self.root / "standalone"
        self.loader.rename(standalone)
        (standalone / "GMLoader.ini").write_text(
            "AutoGameStart=false\nGameData=../game/VM/data.win\n"
            "ModsDirectory=../assets\nImportPostCSX=../scripts/custom-post\n"
        )
        selected, loader = locate_loader(loader_raw=str(standalone))
        self.assertIsNone(selected)
        self.assertEqual(loader, standalone)
        game = installation_game_directory(selected, loader)
        paths = mod_installation_paths(game, loader)
        install(paths, self.package)
        self.assertEqual(paths.entry, self.root / "scripts/custom-post/10_scroll_to_switch_weapons.csx")
        self.assertTrue((self.root / "assets/minor-tweaks.install-manifest.json").is_file())
        with self.assertRaisesRegex(ValueError, "selected game"):
            installation_game_directory(self.root / "other-game", standalone)

    def test_recursive_ini_search_finds_nested_loader_from_game_root_and_vm(self):
        nested = self.game / "tools/modding/custom-loader"
        nested.parent.mkdir(parents=True)
        self.loader.rename(nested)
        (nested / "GMLoader.ini").write_text(
            "AutoGameStart=false\nGameData=../../../VM/data.win\n"
            "ModsDirectory=assets\nImportPostCSX=scripts/post\n"
        )
        # A loose INI without an executable is not an installable loader.
        (self.game / "GMLoader.ini").write_text("GameData=data.win\n")
        for selected in (self.game, self.vm):
            self.assertEqual(loader_directory(selected), nested)
            self.assertEqual(installation_game_directory(selected), self.vm)
        selected, loader = locate_loader(str(self.game))
        paths = mod_installation_paths(installation_game_directory(selected, loader), loader)
        install(paths, self.package)
        self.assertTrue((nested / "scripts/post/10_scroll_to_switch_weapons.csx").is_file())

    def test_ambiguous_loader_or_external_data_target_is_rejected(self):
        self.ini.write_text(self.config.replace("../VM/data.win", "../../outside/data.win"))
        with self.assertRaises(ValueError):
            installation_game_directory(self.game)
        (self.vm / "GMLoader.exe").write_bytes(b"another loader")
        (self.vm / "GMLoader.ini").write_text("GameData=data.win\n")
        with self.assertRaisesRegex(ValueError, "Multiple GMLoader"):
            loader_directory(self.game)

    def test_upgrade_uninstall_preserves_other_mods_and_game_data(self):
        other = self.loader / "mods/csx/post/better_fonts.csx"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"other mod")
        install(self.loader, self.package)
        self.source.write_text(PAYLOAD + "// updated\n")
        install(self.loader, self.package)
        self.assertEqual((self.loader / ENTRY).read_text(), self.source.read_text())
        (self.loader / "GMLoader.exe").unlink()
        self.assertEqual(installation_directories(self.game), [self.loader])
        self.assertEqual(uninstall(self.loader), 3)
        self.assertEqual(uninstall(self.loader), 0)
        self.assertEqual(other.read_bytes(), b"other mod")
        self.assertEqual((self.vm / "data.win").read_bytes(), b"VM data")
        self.assertEqual((self.game / "data.win").read_bytes(), b"native data")
        self.assertFalse((self.loader / MANIFEST).exists())
        self.assertTrue((self.loader / "mods").is_dir())

    def test_untracked_script_is_protected(self):
        target = self.loader / ENTRY
        target.parent.mkdir(parents=True)
        target.write_text("// someone else's file")
        with self.assertRaisesRegex(ValueError, "untracked"):
            install(self.loader, self.package)
        self.assertEqual(uninstall(self.loader), 0)
        self.assertEqual(target.read_text(), "// someone else's file")

    def test_invalid_manifest_cannot_remove_other_files(self):
        install(self.loader, self.package)
        manifest = self.loader / MANIFEST
        record = json.loads(manifest.read_text())
        for files in ([ENTRY, "mods/csx/post/better_fonts.csx"], ["../../data.win"], []):
            with self.subTest(files=files):
                record["files"] = files
                manifest.write_text(json.dumps(record))
                with self.assertRaisesRegex(ValueError, "Invalid"):
                    uninstall(self.loader)
                self.assertEqual((self.loader / ENTRY).read_text(), PAYLOAD)

    def test_missing_hold_script_does_not_replace_old_install(self):
        install(self.loader, self.package)
        (self.package / HOLD).unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            install(self.loader, self.package)
        self.assertEqual(uninstall(self.loader), 3)

    def test_copy_failure_remains_retryable(self):
        with patch("tools.deployment.shutil.copy2", side_effect=OSError("copy failed")):
            with self.assertRaisesRegex(OSError, "copy failed"):
                install(self.loader, self.package)
        self.assertFalse((self.loader / MANIFEST).exists())
        install(self.loader, self.package)
        self.assertEqual(uninstall(self.loader), 3)

    def test_linked_mod_directory_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        mods = self.loader / "mods"
        try:
            mods.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"Symlink creation unavailable: {error}")
        with self.assertRaisesRegex(ValueError, "link"):
            install(self.loader, self.package)
        self.assertEqual(list(outside.iterdir()), [])

    def test_loader_failure_and_timeout_restore_ini(self):
        for failure in (RuntimeError("loader failed"), subprocess.TimeoutExpired("loader", 60)):
            with self.subTest(failure=failure), \
                    patch("tools.game.gmloader.subprocess.run", side_effect=failure):
                original = self.ini.read_bytes()
                with self.assertRaises(type(failure)):
                    run_gmloader(self.vm)
                self.assertEqual(self.ini.read_bytes(), original)

    def test_log_requires_mod_success_and_allows_only_final_readkey_error(self):
        validate_log(SUCCESS, 0)
        validate_log(SUCCESS.replace("recompiled", "written"), 0)
        validate_log(SUCCESS + "\nPress any key to close\n"
                     "[ERR] Cannot read keys when either input or output is redirected\n"
                     "at System.ConsolePal.ReadKey", 1)
        for log, code in (
            (SUCCESS.replace("[HoldToSwitchAmmo] Installed", "skipped"), 0),
            (SUCCESS.replace("Finished executing", "Failed executing"), 0),
            (SUCCESS + "\n[ERR] patch failed", 0),
            (SUCCESS + "\n[17:12:34 ERR] patch failed", 0),
            (SUCCESS + "\n[17:12:34 WRN] patch warning", 0),
            (SUCCESS + SUCCESS, 0),
            (SUCCESS, 1),
            (SUCCESS + "\nPress any key to close\n[ERR] unrelated failure", 0),
            (SUCCESS + "\nPress any key to close\n[17:12:34 ERR] unrelated failure", 0),
        ):
            with self.subTest(log=log, code=code), self.assertRaises(RuntimeError):
                validate_log(log, code)


if __name__ == "__main__":
    unittest.main()
