# BitoRomMES

**English** | [Español](README.es.md)

## Overview

BitoRomMES is a desktop app for Mac (for now) that connects to your own [RomM](https://github.com/rommapp/romm) server and lets you browse you r library, download games, BIOS files, artwork and game details straight into the folders [ES-DE](https://es-de.org) uses.

It's for people who keep their full library in RomM but only want a handful of games on the computers they play on.

I built it because I use RomM and love it, but I also have a few Macs and a Linux machine that I use for emulation with ES-DE as my frontend, and I don't want my entire library in those machines. I just want a few games for the family to play. I add one or two games from my RomM library every few weeks, so it's not overwhelming for the kids.

Getting those games onto each machine was a pain. I either had to download from RomM into my Downloads folder and then move the file into the right roms folder by hand, or connect to my server and copy files through Finder. So I built this to browse and download easily, with no messing around.

It's not a front end and it doesn't include any emulators.

It just lets you browse your RomM library and click a button to download a game, a collection of games, or bios into the correct folders ES-DE uses.

![BitoRomMES showing the Game Boy Advance platform](assets/screenshots/EN-01-bitorommes-platforms.png)

## Features

- Browse your RomM platforms and collections with cover art.
- Search your whole library (⌘K).
- Filter each platform or collection by all, downloaded, or not downloaded games.
- Download one game, or every missing game in a platform or collection.
- Games go straight into the right ES-DE folder (for example `roms/gba`). Multi-file games are unzipped for you.
- Covers, screenshots, marquees and other artwork, plus game details from RomM, are saved for ES-DE. You choose which kinds of artwork to download.
- Update artwork and details for games you've already downloaded, without downloading them again.
- See which BIOS files you have and download the missing ones to where RetroArch, PCSX2, ARMSX2 and Dolphin expect them.
- Each RomM platform uses the ES-DE folder name by default. You can pick one of your own folders instead.
- Finds your ES-DE, RetroArch, PCSX2, ARMSX2 and Dolphin folders and fills them in for you to confirm.
- A download queue that you can cancel or retry.
- Download to an SD card or external drive to set up a handheld, without changing your Mac's folders. Each card is remembered with its own name, folders and platform folder names, and **Clean & Eject** removes the hidden files macOS leaves behind (`.DS_Store`, `._` files, `.fseventsd`, …) before ejecting it.
- Light and dark themes.
- English and Spanish.
- **macOS only for now.** Linux and Windows versions are planned.

## Installation

You can either download the dmg or build it from source.

### The easiest way is to download the dmg from [Releases](https://github.com/retrobito/Bito-RomM-ES/releases).

1. Download the dmg and double-click it.
2. Drag `BitoRomMES` into your Applications folder (optional) or anywhere else.
3. Open it. macOS will likely block it the first time, because this app isn't signed or notarised by Apple.
4. Go to **System Settings > Privacy & Security**, scroll down to the message about BitoRomMES being blocked, and click **Open Anyway**. Confirm when asked. This might be slightly different depending on which macOS you're on.

You only need to do this once. If you'd rather not run an unsigned app, you can build it yourself from the source code (below).

### Run from source

```sh
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python main.py
```

Needs Python 3.9 or newer.

To build the app yourself, run `./build.sh`. The app ends up in `dist/BitoRomMES.app`.

## Screenshots

| | | |
|:---:|:---:|:---:|
| ![Platform view](assets/screenshots/EN-01-bitorommes-platforms.png)<br>Platform view | ![Game detail](assets/screenshots/EN-02-bitorommes-platforms-detail.png)<br>Game detail | ![BIOS download](assets/screenshots/EN-03-bitorommes-bios.png)<br>BIOS download |
| ![Connect to RomM](assets/screenshots/EN-04-bitorommes-config.png)<br>Connect to RomM | ![Define your local folders](assets/screenshots/EN-05-bitorommes-config.png)<br>Define your local folders | ![Map local folders](assets/screenshots/EN-06-bitorommes-config.png)<br>Map local folders |

## How to use BitoRomMES

- The first time you open it, a short setup walks you through everything below.
- **Connect:** enter your RomM server's address and an API key from your RomM profile, then click **Test Connection**.
- **Folders:** choose your ROMs and BIOS folders, and ES-DE's media and gamelists folders. Anything the app detects is already filled in.
- **Platform folders:** check which folder each RomM platform downloads into. The ES-DE name is used by default.
- **Browse:** pick a platform or collection in the sidebar, or search with ⌘K. Click a game to see its details.
- **Download:** click the download button on a game's cover, or **Download Game** in its details. Use **Download All** to get every game you don't have yet.
- **BIOS:** open **BIOS** at the top, click **Select Missing**, then **Download Selected** to download all missing BIOS. Or select the ones you want to download and click **Download Selected** to download just those.
- **Downloads:** open **Downloads** at the top to follow progress, cancel, or retry failed downloads.
- **SD cards and drives:** under **Download To** at the top of the sidebar, choose **Add SD Card or Drive…**, give the card a name and choose its ROMs and BIOS folders. The sidebar always shows where downloads go; switch back to **This Mac** at any time. To change which folder each platform downloads into on the card, choose **Manage SD Cards & Drives…**, then **Platform Folders…** next to the card. When you're done, click **Clean & Eject**.
- **Restart ES-DE** (or update its game lists) to see the new games.
- You can change any of this later in **Settings**.

## Disclaimer

- BitoRomMES is just a companion app between RomM and ES-DE. It does not include, distribute, or link to ROMs, BIOS, firmware, or decryption keys.
- Only use games, BIOS files and firmware you legally own. You are responsible for following the copyright laws where you live.
- BitoRomMES is not affiliated with, endorsed by, or sponsored by RomM, ES-DE, RetroArch, PCSX2, ARMSX2, Dolphin, or any console maker or game publisher.
- All trademarks, game titles and cover art belong to their respective owners and are used only to describe or show functionality.
- BitoRomMES only talks to the RomM server you set up. It doesn't collect or send any data anywhere else.
- BitoRomMES writes files into your ROMs, BIOS and ES-DE folders, including ES-DE's gamelists. Back up those folders before you start, especially if you've edited your gamelists by hand.
- This was made with a ton of help from Claude Code. It's a fairly simple app, but full disclosure.
- This software is provided "as is", without warranty of any kind. See the [license](LICENSE) for details.

## License

BitoRomMES is licensed under the [GNU Affero General Public License v3.0](LICENSE).
