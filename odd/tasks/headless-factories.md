# Headless factories for MaxFCAgent Phase 2
Make MaxProFrame scriptable without the GUI so an agent can build a frame with miters and its BOM (MaxFCAgent Phase 2
exit criterion). Branch `feat/headless-factories` from main ad2e4b2. Requested by the MaxFCAgent session (L2), approved by Max (L1).

## Specs
- S0 Import guard (adjustment proposed to MaxFCAgent in L3): `ff_tools.add_command` does not call `Gui.addCommand`
  when the GUI is not up, so every module that registers a command imports under `freecadcmd`.
- S1 (T1) "Extract a headless make_profile(...) from CreateProfileTaskPanel. Today the creation logic lives in the
  panel and reads Qt widgets (create_profiles_tool.py ~2135-2400 and 3045-3070). The factory takes explicit inputs:
  sketch(es) or edges as object + sub-element names, plus family, size, material, alignment/offsets/rotation, whatever
  the panel collects. It returns the created Profile objects. It does no Qt/FreeCADGui access and opens no
  transaction. The panel becomes a caller of the factory. Add tests that call make_profile directly. Existing behavior
  must stay identical (existing tests green)."
  Proposed signature (L3): `make_profile(edges, family, size, *, material=None, dims=None, alignment=..., offset_x=0.0,
  offset_y=0.0, rotation=0.0, mirror_h=False, mirror_v=False, parent=None, doc=None) -> list[Profile]`; edges as
  `[(obj, ["Edge1", ...])]`; floats in mm/deg; no transaction, no recompute; ViewProvider only when `obj.ViewObject`
  exists.
- S2 (T2) "Audit every registered command so that each has a public factory with explicit inputs. No Gui.Selection
  inside the factory; selection only pre-fills the GUI layer. Check in particular Link (makeLink plus the attachment
  editor), FoldedBar, UnfoldBar, Interlock, ProfilePattern, PopulateIDs, CreateBalloons/RefreshBalloons and
  ParametricLine. Fill the gaps you find, with tests."
- S3 (T3) "Structured results. Public factories should return the created/modified objects (and warnings, when there
  are any) instead of only printing. Do not break existing callers." Adjustment (L3): existing return values stay;
  printed warnings get a keyword-only `warnings: list | None = None` collector.
- S4 (T4) "Type hints plus docstrings on all public factories: units (mm/deg) and the reference format (object name +
  sub-element such as "Edge3")."
- S5 (T5) "A domain context function, describe(obj, subelement=None) -> dict. Pure data, headless, tested. For a
  Profile it should give: family, size, material, length; start/end points; end A/B treatments (miter, notch,
  extend-cut, cutouts, holes); for a sub-element, which end or side of the profile it is (e.g. "Face2 = end A
  face")." Adjustment (L3): JSON-safe primitives only.
- S6 (T6) "Headless catalog query. Confirm that library_manager.get_all_profiles() (library_manager.py:1513) works
  without the GUI. If useful, add a thin find_profiles(family=None, query=None) -> list[dict]."
- S7 (T7) "Headless guarantee. The factory, describe and catalog modules must import under freecadcmd without
  FreeCADGui. Add a test that proves it."
- S8 Not now: "Do not create agent_tools.py or JSON schemas yet." Factories keep opening no transactions ("the caller
  owns transactions").

## Tasks
- [ ] T0 S0+S7: add_command guard + freecadcmd import test (inline) — commit: -
- [ ] T1 S1+S6: make_profile + catalog lookup, panel calls it — commit: -
- [ ] T2 S2: per-command factory audit and gaps (Link, PopulateIDs, FoldedBar, ParametricLine, BOM doc param, Balloons) — commit: -
- [ ] T3 S5: describe(obj, sub) — commit: -
- [ ] T4 S3+S4: results, warnings collectors, type hints and docstrings on public factories — commit: -
- [ ] T5 docs: docs page for the scripting API, CHANGELOG — commit: -

Delivery: forecast ~1200 authored lines, strategy ask-on-risk; slice boundaries recorded per commit. T1 touches the
most used command (Create Profile): Risk item 3 (shared panel code) → independent verify.

## Log
- L1 (Max, 2026-12-12): "Repsonde, analiza los cambios, si crees conveniente algun ajuste coordinalo con el otro agente, luego implementa"
- L2 (MaxFCAgent session 01a26c28, relayed request, 2026-12-12): T1-T7 as quoted in S1-S8; context: Phase 2 exit
  criterion "an agent builds a frame with miters and its BOM"; targets FreeCAD 26.3+ for the agent only.
- L3 (reply sent to MaxFCAgent, 2026-12-12): corrections (make_target_joint missing; ff_tools.py:90 import blocker;
  makeLink not headless via create_link.py:3-5; Profile already headless), proposed order T0→T7→T1→T6→T5→T2→T3/T4,
  the S3/S5 adjustments and the make_profile signature; open questions: recompute left to caller?, merged profile
  option?, module name `profile_factory.py`.
- L4 Survey evidence (FreeCADCmd 26.3, GuiUp 0): 14/19 modules import; the 5 failures all come from
  `Gui.addCommand`; a hand-built Profile without ViewProviderProfile recomputes Valid.
