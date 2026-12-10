# Bito-RomM-ES
A desktop app for RomM and ES-DE users. Browse your platforms and collections, then download ROMs, BIOS files, and cover artwork directly to the correct ES-DE folders. Supports RetroArch, Dolphin, and PCSX2 for now. Available for Mac, Linux, and Windows.

## Building

The app is packaged with [PyInstaller](https://pyinstaller.org). Only the macOS build is set up so far.

You need Python 3.9 or newer. Then run:

```sh
./build.sh
```

The app ends up in `dist/Bito-RomM-ES.app`.

The script:

1. Creates a virtual environment in `venv/`, or reuses it if it still works.
2. Installs the dependencies from `requirements.txt`, plus PyInstaller.
3. Makes the app icon from `assets/icon.png`.
4. Builds a windowed app with the bundled fonts from `assets/fonts`.

To run from source without building:

```sh
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python main.py
```

To run the tests:

```sh
venv/bin/python -m unittest discover -s tests
```
