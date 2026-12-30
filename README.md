# MaxProFrame

![MaxProFrame Banner](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/maxproframe-banner.png)

[![CI](https://github.com/sclMAX/MaxProFrame/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/sclMAX/MaxProFrame/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/sclMAX/MaxProFrame)](https://github.com/sclMAX/MaxProFrame/releases)
[![FreeCAD](https://img.shields.io/badge/FreeCAD-%E2%89%A5%201.1.4-blue)](https://www.freecad.org)
[![Addon Manager](https://img.shields.io/badge/Addon%20Manager-available-orange)](https://github.com/sclMAX/MaxProFrame/blob/main/docs/installation.md)
[![License: LGPL-3.0](https://img.shields.io/badge/license-LGPL--3.0-green)](LICENSE-Code)

**Draw lines. Get a frame, and the list to cut it.**

MaxProFrame is a FreeCAD workbench for structural frames, weldments and tube-laser parts, made for metal workshops, makers and engineers who build in steel tube, aluminium extrusion or wood.

![An armchair of rectangular steel tubes, assembled and taken apart in its seat, its back and its two sides](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/hero.png)

*A flat-pack armchair modeled with MaxProFrame: mitered sides and back, and a drilled seat with two slats of a custom section.*

**[Install](#install)** · **[Your first frame](#your-first-frame)** · **[Tutorial](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md)** · **[AI agents](#ask-an-ai-agent-for-it)** · **[What's new](https://github.com/sclMAX/MaxProFrame/releases)**

## From a sketch to the saw

![Four steps of a table: its skeleton of lines, the tubes on them, a mitered corner, and the cut list](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/workflow.png)

- **A list you can cut from**: tape-measure lengths, real cutting angles, stock bars and blade kerf.
- **It follows you**: change a line of the skeleton and the tubes, cuts, holes and lists of the frame follow. When you edit a piece, its fields take a [formula, a spreadsheet cell or a VarSet](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#expressions-in-panel-fields).
- **Your own sections**: draw one or import a DXF. Your models keep working on a computer without your library.

[Watch a table made in under a minute (MP4)](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/video/maxproframe-demo.mp4).

## Install

You need **FreeCAD 1.1.4 or newer**.

1. In FreeCAD, open **Tools → Addon Manager**, search for **MaxProFrame** and click **Install**.
2. Restart FreeCAD and choose **MaxProFrame** in the workbench selector.

Manual installation, updates and problems: [installation guide](https://github.com/sclMAX/MaxProFrame/blob/main/docs/installation.md).

## Your first frame

1. **Draw the skeleton.** Create a sketch with the lines of the frame.
2. **Create Profile.** Choose library, family and size, and click the sketch lines: each one becomes a tube.
3. **Create Miter Ends.** Click the tubes that meet at the corners.
4. **Create BOM.** Select the frame, turn on the cut list, and give your bar length and saw kerf.

![Demo: a table frame from a sketch, square tubes, mitered corners, holes and the cut list](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/video/maxproframe-demo.gif)

The [tutorial](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md) goes through a whole frame step by step. There are also [keyboard shortcuts](https://github.com/sclMAX/MaxProFrame/blob/main/docs/commands.md#keyboard-shortcuts).

## What you can do

### Join, cut and drill

![Six tools: End Miter, Notch, Extend / Cut, Drill Hole, Profile Pattern and Interlock](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/joints.png)

| Tool | What it does |
|---|---|
| **End Miter** (*Create Miter Ends* in the menu) | Miters the corners where profiles meet, and closes short ends. |
| **Notch** | Copes a profile to the shape of another: a pipe saddle, an I beam on an I beam. |
| **Extend / Cut** | Takes profiles up to a face, or to a whole profile, with a gap if you want one. |
| **Drill Hole**, **Cutout / Hole** | Round holes placed with a click, or any shape you sketch on a face. One, or a pattern. |
| **Profile Pattern** | Repeats a piece: rungs, slats, cross members. |
| **Interlock** | Laser-cut fingers and tabs, so that the tubes locate each other before welding. |

### Bend tubes

![A chair of two bent tubes and a table with mitered corners, both with wooden slats](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/bent-chair.png)

Draw lines joined by arcs and get **one tube to bend**: the cut list gives its length before bending, corrected for your bender with a K-factor, and the radius and angle of each bend. Or make one piece per line and arc, to weld them. [Bent pieces tutorial](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#bent-pieces).

### Fold a frame from one tube

![A rectangular frame folded from one square tube, and the straight bar with V notches it is cut from](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/folded-bar.png)

**Folded Bar** turns a square or rectangular tube frame into a single notched tube, and **Unfold Bar** gives the straight solid to export as STEP for your tube laser, also for a bent tube. Corners for bevel-head or straight-cut lasers, with a real bend radius and K-factor. [Folded miters tutorial](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#folded-miters).

### Document it

![A TechDraw page of a table with numbered balloons and its Piece Table](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/techdraw-pieces.png)

**Populate IDs** numbers the pieces, and equal ones can share an ID. **Create Balloons** and **Piece Table** use those IDs on the drawing, and **Create BOM** writes them in the lists.

### Use your own profiles

![The Profile Library Manager with cards of custom sections](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/library-manager-cards.png)

- **Included**: HEA, HEB, HEM, IPE, IPN, UPN and UPE beams, angles, square, rectangular and round tubes, bars, flats, T-Slot and V-Slot extrusions, and wood.
- **Yours**: duplicate a library, add your sizes, capture a section from a sketch or [import a DXF](https://github.com/sclMAX/MaxProFrame/blob/main/docs/dxf-section-import.md), and share it all as a [folder](https://github.com/sclMAX/MaxProFrame/blob/main/docs/folder-libraries.md) or a [ZIP](https://github.com/sclMAX/MaxProFrame/blob/main/docs/library-zip.md).
- **Inches**: the library [Metal US](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#profiles-of-the-usa) has the tubes, pipe, angles, S beams and C channels sold in the USA (`2x2x1/8`, `C4x5.4`). Choose an imperial unit system in FreeCAD to see them, and add yours, in inches and lb/ft.

Press **F1** in **Manage Profile Libraries** for its guide, in English and Spanish.

### Ask an AI agent for it

MaxProFrame works with **[MaxFCAgent](https://github.com/sclMAX/MaxFCAgent)**, an add-on that puts an AI agent (Claude, Codex, Gemini and others) in a panel inside FreeCAD. Say what you need:

> Make a 600 x 400 mm frame of 40x3 square tube with mitered corners, and its cut list.

The agent picks profiles from your libraries, makes miters, notches and Extend / Cut joints, checks the lengths and writes the BOM and the cut list. What you get are normal MaxProFrame pieces that you can edit. MaxFCAgent is in beta and needs FreeCAD 26.3 or newer.

### Automate it with Python

Every modeling and list command is also a Python function, with or without the FreeCAD window. This makes a mitered 600 × 400 frame and its cut list:

```python
import FreeCAD as App
import Part

from freecad.maxproframe.create_bom import make_bom_from_objects
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.profile_factory import make_profile

doc = App.newDocument("Frame")
path = doc.addObject("Part::Feature", "Path")
corners = ((0, 0), (600, 0), (600, 400), (0, 400), (0, 0))
path.Shape = Part.makePolygon([App.Vector(*corner) for corner in corners])

tubes = make_profile([(path, [])], "Square Hollow", "40x3.0")
doc.recompute()
miters = []
for i, tube in enumerate(tubes):
    neighbours = [tubes[i - 1], tubes[(i + 1) % 4]]
    miters.append(make_end_miter_profile(tube, neighbours))
doc.recompute()
make_bom_from_objects(miters, cut_list=True)
doc.recompute()
```

See the [scripting guide](https://github.com/sclMAX/MaxProFrame/blob/main/docs/scripting.md).

## Good to know

- **Units**: the panels, the BOM, the cut list and the libraries use the units you chose in FreeCAD: millimeters, inches, feet, centimeters or meters. Your model does not change when you change them. Error messages are in millimeters. [More about units](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#units).
- **Bent pieces**: Notch and Interlock do not work on them yet, and say so, but for the fingers of a Folded Bar. In a closed Folded Bar with one, the open corner cannot be Stepped. Extend / Cut *up to* one ends on a flat face of a straight run, not on a bend.
- **Updating with projects in progress**: read what changes in the [release notes](https://github.com/sclMAX/MaxProFrame/releases), and keep a copy. The lists you already made are not updated: make them again.
- **Platforms**: each version is tested on Linux with FreeCAD 1.1.4, 26.3 and a weekly build, and on Windows with 1.1.4. macOS should work, but is not tested.
- **Languages**: English, Spanish and Russian, as set in FreeCAD. The Russian translation is by [@c0n5t](https://github.com/c0n5t). [Add yours](https://github.com/sclMAX/MaxProFrame/blob/main/docs/library-translations.md#translation-maintenance).

## Help and contributing

Found a problem, missing a size or have an idea? [Open an issue](https://github.com/sclMAX/MaxProFrame/issues). To work on the code, start with the [development setup](https://github.com/sclMAX/MaxProFrame/blob/main/docs/development.md) and the [documentation map](https://github.com/sclMAX/MaxProFrame/blob/main/docs/README.md).

If MaxProFrame helps your work, you can support it on [Ko-fi](https://ko-fi.com/sclmax) or, from Argentina, on [Cafecito](https://cafecito.app/sclmax).

## Credits and license

Maintained by [sclMAX](https://github.com/sclMAX) (Maximiliano Basso).

MaxProFrame started as a fork of [FrameForge](https://github.com/lukh/frameforge), by Vivien Henry, and also builds on **MetalWB**. Thanks to Vincent B, Quentin Plisson, rockn, Jonathan Wiedemann and the FreeCAD community. It is now an independent workbench: see [coming from FrameForge](https://github.com/sclMAX/MaxProFrame/blob/main/docs/installation.md#coming-from-frameforge).

Licensed under the [GNU LGPL v3.0](LICENSE-Code); its icons, images and other resources under the same license ([LICENSE-Assets](LICENSE-Assets)).
