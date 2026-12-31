---
title: MaxProFrame — documentation map
owner: sclMAX
sources:
  - freecad/maxproframe/**
  - package.xml
  - pyproject.toml
  - ci/**
  - tools/**
  - .github/workflows/**
verified: a65d5221
status: current
---

# MaxProFrame — documentation

MaxProFrame is a FreeCAD workbench (Python, `freecad/maxproframe/`) for structural frames, weldments and profile work: profiles placed on skeleton edges, mitered and trimmed joints, holes, folded tubes and a cut list with real cutting angles (`package.xml`, [README](../README.md)). It ships as a single add-on installed by FreeCAD's Addon Manager from the `release` branch; there is no server, database or HTTP API. Every command can also be called from Python scripts and by AI agents, with or without the FreeCAD window ([scripting](scripting.md)).

## Start here

- [Run it locally](operations/local-setup.md): install from a checkout, run the FreeCAD tests, compile translations.
- [Glossary](glossary.md): every domain term (profile, trim, PID, folded bar, section asset…) defined once.
- [System context and containers](architecture/c4-context.md): FreeCAD, the Addon Manager, libraries on disk, and the parts of the `freecad.maxproframe` package.

## Features

Each feature folder holds its components (`README.md`), its document objects and properties (`data.md`), its lifecycles (`states.md`) and its critical flows with failure paths (`flows.md`).

| Feature | What it does |
|---|---|
| [profiles](features/profiles/README.md) | Create Profiles / Edit Profile: catalog or custom sections along skeleton edges, straight or bent over lines and arcs. |
| [cuts](features/cuts/README.md) | End Miter, Extend / Cut and Notch, all producing Trimmed Profiles. |
| [cutouts-and-holes](features/cutouts-and-holes/README.md) | Cutout / Hole from a sketch on a face, Drill Hole from a reference marker, with patterns. |
| [joints](features/joints/README.md) | Interlock: fingers at folded or mitered corners, tabs and slots at T joints, joint highlight. |
| [folded-bars](features/folded-bars/README.md) | Folded Bar and Unfold Bar: one notched tube bent at its corners, and its flat development, also of a bent piece. |
| [profile-pattern](features/profile-pattern/README.md) | Linear copies of a piece as `App::Link`s: count and pitch, or spread between two faces. |
| [parametric-line](features/parametric-line/README.md) | Skeleton lines from vertices, direction and length, with drag handles. |
| [libraries](features/libraries/README.md) | Stock, user and portable folder libraries, section capture, DXF import, ZIP exchange. |
| [output](features/output/README.md) | Piece IDs, TechDraw balloons, Piece Table, BOM and Cut List with stock bars, Export TechDraw. |
| [recompute-and-observers](features/recompute-and-observers/README.md) | Cross-cutting runtime: the task-panel recompute gate, document observers, panel messages, views of documents made without the window, repair of projects saved without the workbench, Qt lifetime guards. |

## Decisions

All ADRs were recovered from the ODD task logs (`odd/tasks/`) and the code. The owner (sclMAX) confirmed 0001 to 0008 as accepted on 2026-12-11; 0009 records what they decided on 2026-12-26 and 0014 on 2026-12-30, and they confirmed 0010 to 0013 on 2026-12-30.

| ADR | Status | Decision |
|---|---|---|
| [0001](adr/0001-portable-folder-libraries-with-autonomous-sections.md) | accepted | Portable folder libraries with self-contained section sketches. |
| [0002](adr/0002-rename-workbench-to-maxproframe.md) | accepted | Rename the workbench, package and commands to MaxProFrame. |
| [0003](adr/0003-reproducible-ci-with-pinned-freecad.md) | accepted | CI on pinned FreeCAD builds, no retries, no automatic releases. |
| [0004](adr/0004-folder-only-custom-libraries-and-zip-exchange.md) | accepted | Custom libraries always live in their own folder and are shared as a validated ZIP. |
| [0005](adr/0005-no-frameforge-compatibility.md) | accepted | No FrameForge aliases or migration from 1.0.0. |
| [0006](adr/0006-piece-length-is-the-tape-length.md) | accepted | A piece's length is its tape length, the longest straight side along its axis. Straight pieces only: 0009 covers the bent ones. |
| [0007](adr/0007-recompute-gate-for-task-panels.md) | accepted | Task panels do no geometry while their own recompute runs. |
| [0008](adr/0008-release-branch-built-by-a-local-tool.md) | accepted | The `release` branch holds only the add-on and is built by a local tool. |
| [0009](adr/0009-bent-piece-length-is-its-developed-length.md) | accepted | A bent piece's length is that of the straight bar it is cut from: its developed length on the axis through the centroid. |
| [0014](adr/0014-the-k-factor-of-a-bent-piece-comes-from-the-shop.md) | accepted | The stretch of a bend is a K-factor the user measures, 0.5 by default; never worked out or suggested. |
| [0010](adr/0010-section-files-open-only-as-a-repacked-copy.md) | accepted | FreeCAD never opens a library section file, only a checked copy of it. |
| [0011](adr/0011-lengths-are-stored-in-mm.md) | accepted | Lengths are stored and calculated in mm; only what the user reads or types is in their unit. |
| [0012](adr/0012-factories-leave-transaction-and-recompute-to-the-caller.md) | accepted | Functions that create objects use no GUI, open no transaction and leave the recompute to the caller. |
| [0013](adr/0013-errors-show-where-the-user-is-looking.md) | accepted | Errors show in the open panel or by FreeCAD's notification; a window only for a decision. |

## Operations and security

[Deployment](architecture/deployment.md) · [Deploy and rollback](operations/deploy-and-rollback.md) · [Config](operations/config.md) · [Errors](operations/errors.md) · [Threat model](security/threat-model.md) · [NFRs](architecture/nfr.md)

There is no `auth.md` or data classification: the add-on has no users, roles or stored personal data. The threat model covers only files that come from other people (library ZIPs, shared folder libraries, `.FCStd` section assets, DXF files).

## User and developer guides

These guides predate the architecture docs and stay where they are; the documents above link to them instead of repeating them.

| Guide | Topic |
|---|---|
| [installation.md](installation.md) | Installing, updating, and coming from FrameForge. |
| [tutorial.md](tutorial.md) | A complete frame, step by step. |
| [commands.md](commands.md) | The Create Profiles task panel: library, placement, per-edge settings. |
| [scripting.md](scripting.md) | Scripting without the GUI: the factories, `describe()`, a worked example under `freecadcmd`, the MaxFCAgent adapter. |
| [custom-profiles.md](custom-profiles.md) | Custom sections from sketches. |
| [angle-fillet-validation.md](angle-fillet-validation.md) | Fillet checks for angle profiles. |
| [folder-libraries.md](folder-libraries.md) | Portable folder libraries. |
| [library-zip.md](library-zip.md) | Exchanging libraries as ZIP. |
| [section-capture.md](section-capture.md) · [sketch-section-capture.md](sketch-section-capture.md) | Capturing sketches as library sections. |
| [dxf-section-import.md](dxf-section-import.md) | Importing a DXF section. |
| [library-translations.md](library-translations.md) | Library manager UI language. |
| [ci.md](ci.md) | CI policy, runners and local reproduction. |
| [development.md](development.md) | Automatic Python formatting hook. |
| [local-freecad-testing.md](local-freecad-testing.md) | Testing against the FreeCAD 1.1.4, 26.3 and weekly AppImages. |

## Keeping this current

Every document lists the code it describes (`sources`) and the commit it was last checked at (`verified`). Run `/skill:architecture-docs check` to see what changed since, and `/skill:architecture-docs update` to bring it up to date. Findings where the code and a guide disagree are listed in each feature's `states.md` or `README.md` under **Findings**.
