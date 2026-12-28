# MaxProFrame

![MaxProFrame Banner](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/maxproframe-banner.png)

[![CI](https://github.com/sclMAX/MaxProFrame/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/sclMAX/MaxProFrame/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/sclMAX/MaxProFrame)](https://github.com/sclMAX/MaxProFrame/releases)
[![FreeCAD](https://img.shields.io/badge/FreeCAD-%E2%89%A5%201.1.4-blue)](https://www.freecad.org)
[![Addon Manager](https://img.shields.io/badge/Addon%20Manager-available-orange)](#installation)
[![License: LGPL-3.0](https://img.shields.io/badge/license-LGPL--3.0-green)](LICENSE-Code)

**Structural frames, weldments and tube-laser parts in FreeCAD.** Draw a skeleton, put standard or custom profiles on its edges, fit every joint, and get a cut list your workshop can cut from.

Made for metal workshops, makers and engineers who build in steel tube, aluminium extrusion or wood.

![Armchair frame built from rectangular tubes with mitered corners](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/hero-frame.png)

![Demo: a table frame from a sketch skeleton, square tube profiles, mitered corners, holes with Cutout / Hole and the cut list](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/video/maxproframe-demo.gif)

*From skeleton to cut list in under a minute. [Watch it in full HD (MP4)](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/video/maxproframe-demo.mp4).*

## Why MaxProFrame

- **A cut list you can cut from**: real cutting angles, tape-measure lengths, stock bars and blade kerf, plus TechDraw balloons and a Piece Table on the drawing.
- **Ready for the tube laser**: fold a frame into one notched tube, unfold it and export it as STEP, with mitered or straight-cut joints and interlocking fingers and tabs.
- **Your own sections, anywhere**: capture a sketch or import a DXF into a portable folder library; your models keep working without it.
- **Fully parametric**: change the skeleton and the profiles, cuts, holes and patterns follow it. Any panel field can be linked to a spreadsheet, a VarSet or a formula.

## Features

### Profiles

- **Catalogs**: HEA, HEB, HEM, IPE, IPN, UPN, UPE, channels, lipped C, angles, square, rectangular and round tubes, bars and flats, T-Slot and V-Slot aluminium extrusions, and wood sections.
- **Custom sections**: capture any closed Sketcher section or import a DXF, with the weight calculated from its area and the material density.
- **Profile Library Manager**: create, duplicate, share (ZIP or shared folder) and edit libraries, with section cards and a built-in English and Spanish guide.
- **Bent pieces**: a profile follows the arcs of the sketch. Lines and arcs become one tube to bend, or one piece per edge to weld, with miters, bevels and Extend / Cut at the straight ends, holes and cutouts on the flat faces, and the cut length and bends in the cut list. See the [bent pieces tutorial](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#bent-pieces).
- **Placement**: nine alignment anchors, rotation, mirrors and X/Y offsets per edge, with a live preview.

### Joints and machining

- **End Miter**: miter the corners where profiles meet, with live preview, extension and gap.
- **Notch**: fit profiles against the shape of another one, for example an I beam ending on another I beam.
- **Extend / Cut**: bring several profiles up to a face, with an optional gap.
- **Cutout / Hole** and **Drill Hole**: holes and clearances drawn on a face, or round holes placed with one click from a corner, the middle of an edge or the center of a face, one or a pattern of them.
- **Profile Pattern**: repeat a piece along an edge by count and pitch, or spread it between two faces. The copies are Links that follow the piece and the frame.

### Folded tubes

- **Folded Bar**: join square or rectangular tubes at corners of any angle by folding them: a laser-cut V notch with a key and a relief, and the outer wall bent with its real radius. The whole frame is one piece of its developed length in the cut list.
- **Folded Corner**: per corner, a **Miter** for a bevel-head laser or a **Stepped** joint of straight cuts for any tube laser, with outer radius, clearance, K-factor (automatic from DIN 6935 or your own) and hinge at tangent for thin-walled tube.
- **Interlock**: laser-cut fingers at a folded or mitered corner, and tabs through slots at a T joint, so the tubes locate each other.
- **Unfold Bar**: one straight solid with every cut, ready for File > Export (STEP, IGES, BREP) to a CNC tube laser.

See the [folded miters tutorial](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md#folded-miters) for every option.

### Fabrication output

- **BOM and cut list** in a spreadsheet: cutting angles, stock length and blade kerf. Lengths are the longest side of each piece along its axis, the one a tape measures to cut it.
- **Part IDs, TechDraw balloons and Piece Table**: ID, piece, quantity, length and cut angles on the drawing page, matching the balloons.
- **Export all TechDraw pages as PDF** in one click.

## Screenshots

**Bent piece**: the same path as one tube to bend, and as one piece per edge to weld.

![A U-shaped square tube with two rounded corners, as one bent piece and as three straight tubes and two bends](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/bent-piece.png)

**Folded Bar**: a whole frame from one tube, folded at its corners, and the straight bar it unfolds to for the tube laser.

![A rectangular frame of 40x40 tube folded at three corners, and below it the unfolded straight bar with its V notches](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/folded-bar.png)

**Folded corner**: the V notch with its key, closed and bent, and the same corner as it is cut.

![A folded corner seen folded, with the bent outer wall and the key, and unfolded, with the open V notch, key and relief](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/folded-corner.png)

**Interlock fingers at a folded corner**

![Interlock fingers at the inner vertex of a folded corner, folded and unfolded](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/interlock-fingers.png)

**Interlock tabs and slots at a T joint**

![A crossbar with two tabs on its wall pulled back from a rail with the matching slots](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/interlock-tabs.png)

**Cut list and drawing**: Create BOM writes the cut list with lengths, cut angles and stock bars; on a TechDraw page the balloons and the Piece Table use the same IDs.

![Cut list spreadsheet of a table frame: piece IDs, lengths, cut angles, ends, quantities and stock statistics](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/bom-cutlist.png)

![TechDraw page with an isometric view of a table frame, numbered balloons and the Piece Table](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/techdraw-pieces.png)

**Live placement preview**: edit the rotation, mirrors and offsets of each edge and see the profile move in the 3D view before you press OK.

![Create Profiles on three sketch edges with the live preview of an aluminium extrusion offset by 50 mm](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/placement-preview.png)

**Miter Ends with live preview**

![Miter Ends task panel previewing two joints between three aluminium extrusions](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/end-miter.png)

**Mitered corners**

![Three aluminium extrusions joined with mitered corners](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/end-miter-result.png)

**Create Profiles**

![Create Profiles task panel with the alignment preview](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/create-profiles-panel.png)

**Profile Library Manager**

![Profile Library Manager with custom profile cards](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/library-manager-cards.png)

**Add a family**

![Add Family dialog with preview](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/add-family.png)

**Built-in help**

![Library manager guide open at Families](https://raw.githubusercontent.com/sclMAX/MaxProFrame/main/docs/images/readme/library-manager-help.png)

## Installation

MaxProFrame needs **FreeCAD 1.1.4 or newer**.

### With the Addon Manager (recommended)

MaxProFrame is listed in FreeCAD's Addon Index:

1. Open **Tools → Addon Manager**.
2. Search for **MaxProFrame** and click **Install**.
3. Restart FreeCAD and select **MaxProFrame** in the workbench selector.

If you added MaxProFrame earlier as a custom repository, you can remove that entry in **Edit → Preferences → Addon Manager**.

### Manual installation

Clone the `release` branch into your FreeCAD `Mod` folder and restart FreeCAD:

```bash
git clone --branch release https://github.com/sclMAX/MaxProFrame.git
```

The `Mod` folder is inside FreeCAD's user data folder, for example `~/.local/share/FreeCAD/v1-1/Mod` on Linux, `%APPDATA%\FreeCAD\v1-1\Mod` on Windows or `~/Library/Application Support/FreeCAD/v1-1/Mod` on macOS. Type `App.getUserAppDataDir()` in FreeCAD's Python console to see yours.

### Updating

The Addon Manager shows an update when a new version is published. Each version is listed in the [releases](https://github.com/sclMAX/MaxProFrame/releases) and the [changelog](CHANGELOG.md). For a manual installation, run `git pull` in the `MaxProFrame` folder and restart FreeCAD.

## Quick start

1. **Draw the skeleton.** Switch to the **MaxProFrame** workbench, create a sketch and draw the frame lines. Each edge becomes one profile.
2. **Create profiles.** Click **Create Profiles**, choose the library, family and size, and select the sketch edges in the 3D view. Adjust the alignment, rotation or offset per edge in the live preview and click **OK**.
3. **Miter the corners.** Click **End Miter** and click the profiles that meet (Ctrl+click removes one). **Extend** closes short ends and **Gap** leaves room between the cut faces.
4. **Fit the other joints.**
   - **Notch** fits profiles against a target profile, copying its shape.
   - **Extend / Cut** brings profiles up to a face; **Flip side** keeps the other piece when the target crosses a profile.
   - **Cutout / Hole** opens a sketch on the face you click; **Drill Hole** places round holes from a corner, an edge or the center.
   - **Profile Pattern** repeats a piece, for example the cross members of a table.
5. **Get the cut list.** Click **Create BOM**, select the frame, choose grouping, stock length and kerf. On a TechDraw page, **Create Balloons** numbers the pieces of a view and **Piece Table** lists them.

The [tutorial](https://github.com/sclMAX/MaxProFrame/blob/main/docs/tutorial.md) walks through a complete frame step by step, and the [profile task panel reference](https://github.com/sclMAX/MaxProFrame/blob/main/docs/commands.md) explains alignment, offsets and per-edge settings.

To build frames from a Python script or an AI agent, without the GUI, see the [scripting guide](https://github.com/sclMAX/MaxProFrame/blob/main/docs/scripting.md).

### Keyboard shortcuts

Every shortcut is **M** followed by one letter: press M, release it, then press the letter.

| Command | Shortcut | Command | Shortcut |
|---|---|---|---|
| Create Profiles | `M, P` | Attached Link | `M, K` |
| Create a Parametric Line | `M, L` | Populate IDs | `M, U` |
| End Miter | `M, M` | Create Balloons | `M, O` |
| Extend / Cut | `M, E` | Create BOM | `M, B` |
| Notch | `M, N` | Recompute all profiles | `M, R` |
| Cutout / Hole | `M, H` | Export all TechDraw Pages as PDF | `M, T` |
| Drill Hole | `M, D` | | |

None of them is used by a command of another workbench shipped with FreeCAD. Change them in **Tools → Customize → Keyboard**, category MaxProFrame.

## Profile libraries

Open **Manage Profile Libraries** to work with your catalogs. System libraries (Metal, Wood, Aluminium Extrusion) are read-only; duplicate one to change it. Folder libraries live in a folder you choose, together with their custom sections, so you can copy or sync them to another computer or exchange them as ZIP files.

To add your own section, select a **Custom Profile** family, then **Capture Section** from a closed sketch or **Import DXF**, and click **Save Changes**. Custom sections are copied into each document that uses them, so models keep working without the library.

Libraries from other people are checked before use: a shared library cannot take the place of a stock or user library, and a section file is opened only when it holds a single sketch and nothing else.

Click **?** or press **F1** in the manager to open its guide at the section for what you are doing ([English](freecad/maxproframe/resources/help/library-manager.md), [Spanish](freecad/maxproframe/resources/help/library-manager.es.md)). More details: [folder libraries](https://github.com/sclMAX/MaxProFrame/blob/main/docs/folder-libraries.md), [ZIP exchange](https://github.com/sclMAX/MaxProFrame/blob/main/docs/library-zip.md), [DXF import](https://github.com/sclMAX/MaxProFrame/blob/main/docs/dxf-section-import.md), [custom profiles](https://github.com/sclMAX/MaxProFrame/blob/main/docs/custom-profiles.md).

## Languages

The workbench is available in English, Spanish and Russian and follows the language selected in **Edit → Preferences → General**. The Russian translation is contributed by [@c0n5t](https://github.com/c0n5t).

To translate, open the catalog of your language in `freecad/maxproframe/resources/translations/` (or start from `maxproframe_es.ts`, which always holds every current text) with Qt Linguist, and send it in a pull request or an issue.

## Compatibility and testing

| Platform | Status |
|---|---|
| Linux | Every change runs the full native test suite on the official FreeCAD 1.1.4 and 26.3 AppImages and on a pinned FreeCAD weekly build. |
| Windows | Every commit on `main` runs the suite on the official FreeCAD 1.1.4 build; the results are informative while the remaining Windows issues are fixed. |
| macOS | Expected to work, not tested automatically yet. |

Please [report any problem](https://github.com/sclMAX/MaxProFrame/issues).

## Contributing

Bug reports and ideas are welcome in the [issue tracker](https://github.com/sclMAX/MaxProFrame/issues). To work on the code, see the [development setup](https://github.com/sclMAX/MaxProFrame/blob/main/docs/development.md), [local FreeCAD testing](https://github.com/sclMAX/MaxProFrame/blob/main/docs/local-freecad-testing.md) and [CI](https://github.com/sclMAX/MaxProFrame/blob/main/docs/ci.md) guides.

## Coming from FrameForge

MaxProFrame started as a fork of [FrameForge](https://github.com/lukh/frameforge) and has since changed how profiles, joints and libraries work. Since version 1.0.0 it is an independent workbench:

- MaxProFrame and FrameForge can be installed side by side; neither replaces the other's modules, commands or settings.
- Documents created with FrameForge open with FrameForge. In MaxProFrame their profiles keep their shape but do not recompute.
- Personal libraries are read from `<FreeCAD user data>/MaxProFrame/profiles`. Move any libraries kept in `<FreeCAD user data>/FrameForge/profiles` to that folder.

## Support

If MaxProFrame helps your work, you can support its development:

- International: [Ko-fi](https://ko-fi.com/sclmax)
- Argentina: [Cafecito](https://cafecito.app/sclmax)

## Credits

Maintained by [sclMAX](https://github.com/sclMAX) (Maximiliano Basso).

MaxProFrame builds on **FrameForge**, originally written by Vivien Henry ([lukh/frameforge](https://github.com/lukh/frameforge)), and on **MetalWB**. Thanks to Vincent B, Quentin Plisson, rockn, Jonathan Wiedemann and the FreeCAD community.

## License

MaxProFrame is licensed under the [GNU Lesser General Public License v3.0](LICENSE-Code); its icons, images and other resources under the same license ([LICENSE-Assets](LICENSE-Assets)).
