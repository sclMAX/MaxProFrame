---
title: 0013 — Errors show where the user is looking
owner: sclMAX
sources:
  - freecad/maxproframe/error_messages.py
  - odd/tasks/error-messages.md
verified: cf3546cf
status: current
---

# 0013. Errors show where the user is looking

- **Status:** accepted (confirmed by sclMAX, 2026-12-30)
- **Date:** 2026-12-27 (commit `4323d03b`; released in 1.18.0)
- **Deciders:** the user, accepting the proposal in `odd/tasks/error-messages.md` L2
- **Affects:** every panel, [recompute and observers](../features/recompute-and-observers/README.md),
  [error catalog](../operations/errors.md)

## Context

Create Profile told why a profile failed only in the Report view, and each tool had its own way to show errors. The user
asked whether to centralize them and whether a toast would do (L1).

## Decision

We will show an error in the place the user is looking at, and interrupt only when they must decide.

- **With a panel open:** in the panel, until it is corrected (S1).
- **Without a panel:** by FreeCAD's own notification (S3).
- **A window:** "solo si hay que decidir algo o se pueden perder datos" (S4).
- **The Report view** always gets the detail (S4).
- **The text** says which piece, what happened and how to correct it. `error_messages.py` holds the shared helpers:
  `show_failures` for pieces in error, `tell` for what stops an action (S5).

## Alternatives considered

| Option | Why not |
|---|---|
| A toast of our own | FreeCAD already notifies the pieces in error, in one box with a row for each: it would repeat the row (L4) |
| Moving every tool at once | The user accepted moving them one by one (S5) |

## Consequences

- **Good:** the user corrects the value without leaving the panel.
- **Bad:** each panel needs a label for its errors, kept in sight when the panel scrolls.
- **Follow-ups:** the tools not moved yet; [output flows](../features/output/flows.md#messages) lists those of the Output
  commands.
