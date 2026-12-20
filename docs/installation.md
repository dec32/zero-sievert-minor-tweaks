# Installation and removal

You need Python 3.12 or later, `just`, and a copy of ZERO Sievert with a compatible version of GMLoader. The Python tools use only the standard library. Run the commands below from the project root.

## Install

Run `just install` to build the ZIP archive and install all three scripts. The installer detects the Steam game directory and looks for `GMLoader.ini`. It uses `GameData`, `ModsDirectory`, and `ImportPostCSX` to locate the game data, installation manifest, and script directory, respectively.

The installer then runs GMLoader to recompile the game. It temporarily disables automatic game launch during compilation and restores the original settings afterward.

## Uninstall

Run `just uninstall` to remove the files listed in `minor-tweaks.install-manifest.json`. You can skip the build step when uninstalling.

**After uninstalling, run GMLoader manually to recompile `data.win`.**

## Choose a GMLoader directory

If you have multiple copies of GMLoader, specify the directory with `--loader-dir`. To install, build the archive first.

~~~powershell
just build
python tools/install.py --loader-dir "D:/Games/ZERO Sievert/VM"
~~~

To uninstall from the same directory, run the following command, then recompile `data.win` with GMLoader.

~~~powershell
python tools/uninstall.py --loader-dir "D:/Games/ZERO Sievert/VM"
~~~

## Run tests

Run `just test` to run the regression tests in a temporary directory.
