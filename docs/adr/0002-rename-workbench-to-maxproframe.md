---
title: 0002 — Rename the workbench to MaxProFrame
owner: sclMAX
sources:
  - freecad/maxproframe/init_gui.py
  - freecad/maxproframe/ff_tools.py
  - package.xml
  - pyproject.toml
  - odd/tasks/rename-to-maxproframe.md
  - CHANGELOG.md
verified: 95c3a0d0
status: current
---

# 0002. Rename the workbench to MaxProFrame

- **Status:** accepted (confirmed by sclMAX, 2026-12-11)
- **Date:** 2026-10-17 (commit `bb2ce5c`, "migrate workbench identity from FrameForge to MaxProFrame")
- **Deciders:** the user, in `odd/tasks/rename-to-maxproframe.md` L1-L4
- **Affects:** every feature (package, command and preference names); see
  [context](../architecture/c4-context.md) and [deployment](../architecture/deployment.md)

## Context

The workbench was developed from upstream FrameForge (task objective: "Rebrand and independentize the workbench from
upstream FrameForge"; CHANGELOG entries v0.1.0 to v0.2.1 predate the rename). The user wanted the repository
independent of upstream: "Tenemos que pensar un nombre nuestro para el baco de trabajo para poder independizar nuestro
repo del upstream" (S1).

## Decision

We will use **MaxProFrame** as the workbench name, Python package (`freecad.maxproframe`), command prefix
(`MaxProFrame_*`) and identity in all code and metadata (S2; `package.xml` `<name>`, `init_gui.py`).

As first implemented, the rename kept a bridge to the old name: a `sys.modules` alias from `freecad.frameforge`,
`FrameForge_*` command aliases and a per-key fallback to the FrameForge preferences (S6, S7, T1-T3). That bridge was
removed before 1.0.0 by [0005](0005-no-frameforge-compatibility.md); the name decision stands.

## Alternatives considered

| Option | Why not |
|---|---|
| Combine "MAX" with *perfil* and *marco* (L2) | Not recorded; the user then picked "MaxProFrame" (L4) |
| "MaxProfileFrame" (L3) | Not recorded; the user picked "MaxProFrame" (L4) |

## Consequences

- **Good:** an identity of its own, which later allowed installing it side by side with FrameForge (CHANGELOG
  v1.0.0).
- **Bad:** objects created under the old package name depend on how compatibility is handled (see 0005).
- **Follow-ups:** the FrameForge-era translation copies were retired later (CHANGELOG v1.14.0, "Spanish translation …
  ships once, as `maxproframe_es*.qm`"); a command name in code still carries the old name
  (`init_gui.py`: `MaxProFrame_RecomputeFrameForgeObjects`).
