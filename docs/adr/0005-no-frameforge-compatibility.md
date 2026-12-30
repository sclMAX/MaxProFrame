---
title: 0005 — No FrameForge compatibility from 1.0.0
owner: sclMAX
sources:
  - freecad/maxproframe/ff_tools.py
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/init_gui.py
  - odd/tasks/release-1.0.md
  - odd/tasks/addons-220-review.md
  - CHANGELOG.md
verified: 95c3a0d0
status: current
---

# 0005. No FrameForge compatibility from 1.0.0

- **Status:** accepted (confirmed by sclMAX, 2026-12-11)
- **Date:** 2026-10-31 (commit `c07de9aa`, "stop aliasing FrameForge modules, commands and preferences")
- **Deciders:** the user, in `odd/tasks/release-1.0.md` L2-L3
- **Affects:** every feature (documents, commands, preferences, [libraries](../features/libraries/README.md));
  [config](../operations/config.md)

## Context

The rename ([0002](0002-rename-workbench-to-maxproframe.md)) shipped a bridge: `freecad.frameforge` redirected to
`freecad.maxproframe`, every command was also registered as `FrameForge_*`, and preferences fell back to the
`Frameforge` group. Preparing 1.0.0 for the Addon Index showed that `add_command` registering `FrameForge_*`
"overwrites the FrameForge addon's commands" (`odd/tasks/release-1.0.md` L5). The user: "Es un desarrollo que cambia
mucho la forma de trabajo de frameforge, propongo v1.0.0, no podemos prometer compatibilidad con frameforge" (L2),
then "Sin migracion por ahora" (L3).

## Decision

We will not alias, replace or register anything under FrameForge's names: no `freecad.frameforge` module redirect or
package, no `FrameForge_*` command aliases, no reading of the `Frameforge` preference group, and no migration command
(S1). Personal libraries are read only from `MAXPROFRAME_USER_PROFILES_DIR` or `<UserAppData>/MaxProFrame/profiles`
(L10; `library_manager.py:get_default_user_profiles_dir`).

## Alternatives considered

| Option | Why not |
|---|---|
| Keep the compatibility bridge of 0002 | "no podemos prometer compatibilidad con frameforge" (L2); the command aliases overwrote the FrameForge addon's commands (L5) |
| Migrate FrameForge documents or libraries | "Sin migracion por ahora" (L3) |
| Keep the `<UserAppData>/FrameForge/profiles` fallback | Raised in L9 (removing it hides libraries kept only there); no separate reason recorded beyond S1. L10 removed it and required release notes telling users to move the folder |

## Consequences

- **Good:** MaxProFrame and FrameForge install side by side; "neither replaces the other's modules, commands or
  settings" (CHANGELOG v1.0.0).
- **Bad:** "Documents created with FrameForge store their objects under `freecad.frameforge`: they open with
  FrameForge, and in MaxProFrame their profiles keep their shape but do not recompute. There is no migration."
  (CHANGELOG v1.0.0). FrameForge-era migrations of profiles, cutouts, trims and miters were removed too.
- **Bad:** users move `<FreeCAD user data>/FrameForge/profiles` by hand (CHANGELOG v1.0.0, "Coming from FrameForge").
- **Follow-ups:** in 1.17.1 the preferences moved from `Preferences/MaxProFrame` (used up to 1.16.1) to
  `Preferences/Mod/MaxProFrame` with a one-time copy of missing keys, the old group left in place
  (`odd/tasks/addons-220-review.md` S10, user choice "Cambiar con migración" in L3; `ff_tools.py:get_param_group`,
  `_migrate_legacy_preferences`). That migration is between MaxProFrame paths only; it does not read FrameForge
  preferences.
