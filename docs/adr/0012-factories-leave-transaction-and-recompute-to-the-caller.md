---
title: 0012 — Factories leave the transaction and the recompute to the caller
owner: sclMAX
sources:
  - freecad/maxproframe/profile_factory.py
  - freecad/maxproframe/agent_tools.py
  - freecad/maxproframe/create_bom.py
  - freecad/maxproframe/describe.py
  - docs/scripting.md
  - odd/tasks/headless-factories.md
verified: b6263bd7
status: current
---

# 0012. Factories leave the transaction and the recompute to the caller

- **Status:** accepted (confirmed by sclMAX, 2026-12-30)
- **Date:** 2026-12-12 (commits `dc9f77bd`, `37f891c9` and `d4c1a4d7`; released in 1.18.0)
- **Deciders:** the development sessions of MaxProFrame and MaxFCAgent, by delegation of the user
  (`odd/tasks/headless-factories.md` L1, L5, L15)
- **Affects:** [scripting](../scripting.md), every command that creates objects,
  [C4 context](../architecture/c4-context.md)

## Context

The creation code lived in the panels and read Qt widgets, so neither a script nor an agent could build a frame (S1).
MaxFCAgent, a separate project, needed to build one with its miters and its BOM without a window.

## Decision

We will give each command that creates something a public function with explicit inputs, and make the panel one more caller
of it.

- **No GUI:** no Qt, no `Gui.Selection`; the modules import under `freecadcmd` (S2, S7).
- **No transaction:** "the caller owns transactions" (S8).
- **No recompute:** left to the caller, with no option to ask for it (S1, L5). The few that do recompute say so in
  [scripting](../scripting.md#transactions-and-recompute).
- **Errors:** a wrong reference, name or option raises `ValueError` with the valid options (S1).
- **References:** what `describe()` returns is accepted unchanged by the factories (S5).
- **Agents:** `agent_tools.py` only adapts these functions to `AGENT_API` 1 and adds no behavior. That contract is defined
  in [MaxFCAgent's ADR 0001](https://github.com/sclMAX/MaxFCAgent/blob/main/docs/adr/0001-agent-api-v1.md); MaxProFrame
  neither imports nor requires MaxFCAgent.

## Alternatives considered

| Option | Why not |
|---|---|
| An option to recompute inside the factory | Both sessions agreed "leave it to the caller and add no flag" (S1). The reason was not recorded |

## Consequences

- **Good:** panels, scripts and agents make the same objects with the same code.
- **Good:** the caller can put several pieces in one Undo step and one recompute.
- **Bad:** the caller must recompute before the next factory reads a face or an edge of a new piece.
- **Bad:** without a transaction, an error after the object was made leaves it in the document; scripting.md lists those
  cases.
- **Bad:** the signatures are public: changing one breaks scripts and agents.
