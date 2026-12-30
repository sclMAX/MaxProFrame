---
title: Installing MaxProFrame
owner: sclMAX
sources:
  - package.xml
verified: 95c3a0d0
status: current
---

# Installing MaxProFrame

MaxProFrame needs **FreeCAD 1.1.4 or newer**. To see yours, open **Help → About FreeCAD**.

## With the Addon Manager (recommended)

1. Open **Tools → Addon Manager**.
2. Search for **MaxProFrame** and click **Install**.
3. Restart FreeCAD and choose **MaxProFrame** in the workbench selector.

If you once added MaxProFrame as a custom repository, you can remove that entry in **Edit → Preferences → Addon Manager**.

## By hand

Use this when the computer has no access to the Addon Manager, or to keep the workbench in Git.

1. Find the `Mod` folder of your FreeCAD:

   | System | FreeCAD 1.1 | FreeCAD 26.3 |
   |---|---|---|
   | Linux | `~/.local/share/FreeCAD/v1-1/Mod` | `~/.local/share/FreeCAD/v26-3/Mod` |
   | Windows | `%APPDATA%\FreeCAD\v1-1\Mod` | `%APPDATA%\FreeCAD\v26-3\Mod` |
   | macOS | `~/Library/Application Support/FreeCAD/v1-1/Mod` | `~/Library/Application Support/FreeCAD/v26-3/Mod` |

   To be sure, type `App.getUserAppDataDir()` in FreeCAD's Python console: `Mod` is inside that folder. Create it if it is not there.

2. In that folder, clone the `release` branch, which holds only what FreeCAD needs:

   ```bash
   git clone --branch release https://github.com/sclMAX/MaxProFrame.git
   ```

3. Restart FreeCAD.

Each version of FreeCAD has its own `Mod` folder: after moving to a new one, install MaxProFrame again.

## Update

- **Addon Manager**: it shows an update when a new version is published.
- **By hand**: run `git pull` in the `MaxProFrame` folder.

Restart FreeCAD afterwards.

Before updating with projects in progress:

1. Read the notes of the new version in the [releases](https://github.com/sclMAX/MaxProFrame/releases): they say what changes in saved projects.
2. Keep a copy of the projects that matter.
3. After updating, recompute them and make their BOM and cut list again.

## If something goes wrong

| What you see | What to do |
|---|---|
| MaxProFrame is not in the workbench selector | Restart FreeCAD, and check that it is 1.1.4 or newer. By hand, check that `package.xml` is in `Mod/MaxProFrame`, not one folder deeper. |
| It was there before you updated FreeCAD | The new FreeCAD has another `Mod` folder. Install MaxProFrame again. |
| Something fails | [Open an issue](https://github.com/sclMAX/MaxProFrame/issues) with the text of the Report view and of **Help → About FreeCAD → Copy to clipboard**. |

## Coming from FrameForge

MaxProFrame started as a fork of [FrameForge](https://github.com/lukh/frameforge). Since version 1.0.0 it is an independent workbench:

- Both can be installed side by side: neither replaces the modules, commands or settings of the other.
- Documents made with FrameForge open with FrameForge. In MaxProFrame their profiles keep their shape but do not recompute.
- Personal libraries are read from `<FreeCAD user data>/MaxProFrame/profiles`. Move there the ones you have in `<FreeCAD user data>/FrameForge/profiles`.
