---
title: 0007 — Task panels do no geometry while their own recompute runs
owner: sclMAX
sources:
  - freecad/maxproframe/recompute_gate.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_drill_hole_tool.py
  - freecad/maxproframe/create_folded_bar_tool.py
  - freecad/maxproframe/create_profile_pattern_tool.py
  - freecad/maxproframe/create_interlock_tool.py
  - freecad/maxproframe/parametric_line_panel.py
  - odd/tasks/panel-recompute-deadlock.md
verified: dc999722
status: current
---

# 0007. Task panels do no geometry while their own recompute runs

- **Status:** accepted (confirmed by sclMAX, 2026-12-11)
- **Date:** 2026-11-15 (commit `ad59336`; the rule comes from the Folded Bar fix `9b9d537`)
- **Deciders:** the user, in `odd/tasks/panel-recompute-deadlock.md` L3
- **Affects:** [cuts](../features/cuts/README.md) (Extend / Cut, Notch, End Miter),
  [cutouts and holes](../features/cutouts-and-holes/README.md) (Drill Hole),
  [recompute and observers](../features/recompute-and-observers/README.md)

## Context

FreeCAD froze while the user changed the Gap of an Extend / Cut panel (L1). The diagnosis with gdb (L2): the
panel's preview timer runs `doc.recompute()`; a FeaturePython boolean reports progress; `Gui::SequencerBar::setProgress`
pumps Qt events; a second panel timer fires and runs `Shape.cut()`, which waits forever on the OpenCascade thread
pool held by the paused outer boolean. The Folded Bar panel had already been fixed for the same pattern (S3).

## Decision

We will apply one rule to task panels that preview through a recompute: "while a panel's recompute runs
(`_recomputing`), its handlers and timers do no geometry (no booleans, no shape queries that compute, no nested
recompute); the change is recorded and the timer is rescheduled (not dropped), so the preview catches up with the
last value once the recompute ends" (S3).

It is implemented once, in `recompute_gate.py:RecomputeGate` (`hold`, `wait`, `defer`, `clear`): work asked for
while the gate is held is queued and runs in order when the outermost hold ends; an OK, Cancel or Apply pressed
meanwhile runs after all of it (L4, L8). The Extend / Cut (and Notch, which inherits it), End Miter and Drill Hole
panels create a gate (`create_extend_cut_tool.py`, `create_end_miter_tool.py`, `create_drill_hole_tool.py`).

## Alternatives considered

| Option | Why not |
|---|---|
| Fix only the Extend / Cut panel | The user chose "Extender/Cortar + End Miter + Drill Hole (Recomendado)" (L3): the other two had the same timer and recompute pattern (S2) |

## Consequences

- **Good:** typing or clicking during a preview recompute no longer freezes FreeCAD in those panels; the preview
  ends at the last value typed.
- **Bad:** offscreen tests cannot reproduce FreeCAD's real progress event pump (L7, risk item 4).
- **Bad:** the rule is not applied uniformly. Panels found with the same pattern and not changed (L6): Interlock
  guards its recompute but drops OK / Cancel / Apply instead of deferring them; Cutout / Hole and Profile Pattern
  defer OK / Cancel but still read shapes or pick elements inside a recompute; the Parametric Line panel recomputes on every
  field change with no guard (`parametric_line_panel.py`). Folded Bar and Profile Pattern keep their own guards
  instead of `RecomputeGate`: Folded Bar sets `_recomputing` and queues work through `_busy` / `_wait`
  (`create_folded_bar_tool.py`); Profile Pattern has its own `_recomputing` / `_pending` / `_deferred`
  (`create_profile_pattern_tool.py`).
- **Follow-ups:** advisories left open by the independent verification (L9): a value typed during a deferred OK's
  own recompute is dropped; Cancel pressed during a direct OK's recompute wins; a work that re-queues itself every
  time would loop (not reachable from the panels).
