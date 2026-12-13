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
  Agreed (L5): "Recompute: leave it to the caller and add no flag." "One profile per edge only." "Unknown family,
  size or material, or a bad edge reference, raises ValueError, and the message lists the valid options (or the
  closest matches when there are many). [...] The same applies to find_profiles." "make_profile with dims=... should
  not require catalog family/size to exist. Choose a clear rule [...] and document it in the docstring."
- S2 (T2) "Audit every registered command so that each has a public factory with explicit inputs. No Gui.Selection
  inside the factory; selection only pre-fills the GUI layer. Check in particular Link (makeLink plus the attachment
  editor), FoldedBar, UnfoldBar, Interlock, ProfilePattern, PopulateIDs, CreateBalloons/RefreshBalloons and
  ParametricLine. Fill the gaps you find, with tests."
- S3 (T3) "Structured results. Public factories should return the created/modified objects (and warnings, when there
  are any) instead of only printing. Do not break existing callers." Adjustment (L3): existing return values stay;
  printed warnings get a keyword-only `warnings: list | None = None` collector.
- S4 (T4) "Type hints plus docstrings on all public factories: units (mm/deg) and the reference format (object name +
  sub-element such as "Edge3")." L5: "warnings: list | None as a keyword-only collector is fine. Plain strings are
  enough for now".
- S5 (T5) "A domain context function, describe(obj, subelement=None) -> dict. Pure data, headless, tested. For a
  Profile it should give: family, size, material, length; start/end points; end A/B treatments (miter, notch,
  extend-cut, cutouts, holes); for a sub-element, which end or side of the profile it is (e.g. "Face2 = end A
  face")." Adjustment (L3): JSON-safe primitives only. L5: "Every reference that describe() returns (object Name
  plus sub-element name) must be accepted unchanged by the make_* factories. [...] Include both Name and Label."
  "Coordinates in describe: global coordinates in mm (Placement resolved through parent Part/Body containers). State
  the frame explicitly in the output, e.g. "frame": "global"." L7: describe() emits sub-element references in the
  same form check_subelement accepts (including link paths such as "Box.Edge3").
- S6 (T6) "Headless catalog query. Confirm that library_manager.get_all_profiles() (library_manager.py:1513) works
  without the GUI. If useful, add a thin find_profiles(family=None, query=None) -> list[dict]."
- S7 (T7) "Headless guarantee. The factory, describe and catalog modules must import under freecadcmd without
  FreeCADGui. Add a test that proves it."
- S8 Not now: "Do not create agent_tools.py or JSON schemas yet." Factories keep opening no transactions ("the caller
  owns transactions").

## Tasks
- [x] T0 S0+S7: add_command guard + freecadcmd import test (inline) — commit: dc9f77b (RED: 5 modules AttributeError addCommand; GREEN test_headless_import, test_command_types, test_compat_regression on 1.1.4; assess medium, under_budget, not due)
- [x] T1 S1+S6: make_profile + catalog lookup (find_profiles), panel calls it; module freecad/maxproframe/profile_factory.py — commit: 37f891c (writer: test_profile_factory 24/24 RED->GREEN, 35 existing modules OK; independent verify mxl1ffwp: S1/S6/S7/S8 met, 112 tests, no blocking; parent added dims-not-a-number ValueError (RED->GREEN) + 6 pinning tests, 31/31)
- [x] T2 S2: per-command factory audit and gaps (Link, PopulateIDs, FoldedBar, ParametricLine, BOM doc param, Balloons) — commit: 75b6fc2 (writer: shared _utils helpers resolve_object/check_subelement/check_choice/name_and_label; Link lazy GUI imports + ProfilePattern headless recompute; reset_ids, make_line_between_vertices, make_bom_from_objects extracted; test_headless_factories 17/17, ~60 existing modules OK. Deferred per L5: Balloons, RefreshBalloons, PieceTable. Reported gaps: AddExtrudeCutout command logic (create_extruded_cutout_tool.py:755-790, ~25 lines), RecomputeFrameForgeObjects (utilities.py:56-76), ExtendCut/EndMiter/Notch/DrillHole/TabInterlock/MiterFingers factories not yet run headless)
- [x] T2b S2+S3+S4 (commit 6e2f82f): review/verify follow-ups (R3-001 parametric line sub forms, R2-pattern-doc-rebind, R3-002/L8 populate_ids messages and tests, R3-003..R3-005, suggestions) + AddExtrudeCutout and RecomputeFrameForgeObjects factories — commit: -
- [x] T3 S5: describe(obj, sub) — commit: 297c8f6 (19/19 tests; wall field per L9)
- [x] T3b S5: describe follow-ups from L11 (R3-001 cutout/slot faces as ends, R3-002 edge/vertex face refs in path form, R3-003 extra trim boundaries, R3-004 rotated container test) + T2b readability R2-001..R2-005 — commit: df07e88
- [x] FA follow-up A: PieceFollower headless (observers.py), only needed on FreeCAD 1.1.4 (L13) — commit: e5df571
- [x] T4 S3+S4: results, warnings collectors, type hints and docstrings on public factories — commit: 6eceab7
- [x] T4b S2/S3: review follow-ups L18 (headless follow ordering and stuck _followed, drill vertex on plane, end miter body predicate, normalized sub-elements) — commit: c2cce40
- [x] T6 S8/L15: agent_tools.py (AGENT_API = 1, TOOLS for make_profile, find_profiles, end miter / trim, make_bom_from_objects; describe; SKILL frame workflow with CI-run worked example) — commit: d4c1a4d
- [x] T6b S8/L15: review follow-ups L23 (adapter defaults from the factories, reserved names params/doc/warnings in tests, alignment/offset/end_miter keyword tests, follower users recomputed in the same pass, stuck mark, 26.3-safe follow test, docstrings) — commit: b4789b4
- [x] T5 docs: docs page for the scripting API, CHANGELOG — commit: 2085aa8
- [x] T4c S2/L28: Interlock panel traceback when a click is an edge (restore the panel refusal) — commit: f7a4a3e
- [x] T7c S2/S7/L40: GUI-saved documents of every kind reopen unchanged (int proxy); saved visibility only from the document's own file (merge/import safe); read failure falls back before attaching; Part pinning absolute — commit: 0becf7b
- [x] T7b S2/S7/L36: restore honours saved visibility; every VIEW_PROVIDERS entry resolved and opened headless in a test; tab/slot/finger pieces hide their base headless; plus Max's answers on colour / Part / sketch — commit: 8687fc3
- [x] T7 S2/S7/L33: documents built headless open in the GUI with MaxProFrame view providers (tree nesting, icons, hidden bases) — commit: 522d446
- [x] T4d S2/L32: pin vertex and pointless-edge refusals of make_tab_interlock / make_miter_fingers as InterlockError (fix if not); guard the BOM row read in test_scripting_doc — commit: 44fc2cb
- [x] T6c: L26 + L27 follow-ups (users of a follower that fails again must stay touched, not be recomputed; test_scripting_doc reads the BOM through the agent_tools column constants; RESERVED and docs = ADR set; decimal comma noted) — commit: 51bc3c2

Seam check (parent, 1.1.4): test_headless_import, test_profile_factory 31, test_headless_factories 17, test_create_profile_apply, test_create_profile_confirm_gui, test_task_panel_preview, test_profile_parent_guard, test_populate_ids_panel, test_cut_list all OK.
Slice boundary: dc9f77b + 75b6fc2 + T1 commit already exceed ~400 authored lines (~2000); delivery shape decided when publishing.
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
- L5 (MaxFCAgent reply, 2026-12-12): adjustments accepted; (a) recompute left to the caller, no flag; panel recomputes;
  make_line_from_vertex keeps its recompute parameter; (b) one profile per edge only; (c) profile_factory.py, no api
  module. Additions: round-trip references (Name + Label), global coordinates with "frame", actionable ValueError with
  valid options / closest matches, dims rule, Link lazy import OK if ProfilePattern recomputes headless, Balloons /
  RefreshBalloons / PieceTable optional or deferred, warnings as plain strings. Wants a note with SHAs when T0, T7 and
  T1 land (T7 is part of T0 here).
- L4 Survey evidence (FreeCADCmd 26.3, GuiUp 0): 14/19 modules import; the 5 failures all come from
  `Gui.addCommand`; a hand-built Profile without ViewProviderProfile recomputes Valid.
- L6 Native review (lineage review-0762a8b5821da5bd, range ad2e4b2..37f891c, escalated item 3, lenses risk/reliability/readability): approved and acknowledged (authority burned). 11 advisory findings, non-blocking: R2-duplicated-freecadcmd-runner, R2-families-arg, R2-hardcoded-profile-name, R2-pattern-doc-rebind (WARNING), R2-reset-ids-result-discarded, R2-task-log-missing-sha (fixed in this file), R3-001 parametric line command sub-element forms (WARNING), R3-002 populate_ids stricter for direct callers (WARNING), R3-003, R3-004, R3-005.
- L7 (MaxFCAgent, 2026-12-12): all T1 deviations accepted (size optional with dims; family required; make_fillet and
  pre_extend; Body parent falls back with a warning; Custom Profile raises ValueError for now). "check_subelement
  accepting link paths ("Box.Edge3") is useful; please make describe() emit the same form, so references round-trip."
  They will warn before their T5 holds freecad-agents.lock for several minutes per part.
- L8 Independent verify of T2 (mxl2hi0e, 34 modules OK): no regression for existing callers; S7/S8 met; S3/S4 met for
  T2 (rest is T4); S2 partly met: AddExtrudeCutout folded-bar pick + container placement only in the command
  (create_extruded_cutout_tool.py:756-772) and RecomputeFrameForgeObjects (utilities.py:66+) not extracted. Parent
  decision: fill both in T2b together with the native review warnings (R3-001, R2-pattern-doc-rebind, R3-002 pinning)
  and the suggestions; populate_ids bad start value message must list valid options (L5).
- L9 (MaxFCAgent, describe contract): "keep "A = the end MaxProFrame's own properties call A" (BevelACut,
  CuttingAngleA, the cut list) [...] Keep path.points as the explicit mapping, and state in the docstring that A is not
  necessarily the path's first vertex." "add "wall" next to the normal-based "side". Keep "side" as the outward normal
  and "layer" as outer/inner. [...] wall = the section wall the face belongs to (top/bottom/left/right, or null for
  round or open sections)." FoldedBar, UnfoldedBar, Interlock and ProfilePattern stay generic for now.
- L10 T2b writer (mxl34d45): all items done, 63 modules / 1051 tests OK. Finding: freecadcmd 1.1.4 never calls
  slotBeforeRecomputeDocument on Python document observers, so observers.PieceFollower (Folded Bar, Profile Pattern)
  does not follow new trims/cutouts/holes headless. Parent decision B: cutout docstrings tell headless callers to run
  folded_bar.follow_new_pieces(doc) before recompute; follow-up A (fix PieceFollower headless, check 26.3) recorded.
  Other follow-ups: check_subelement messages show mapped names (";g1;SKT.Edge1"); kept populate_ids start-value rule.
- L11 Native review (lineage review-ba0548a4f00284f4, range 37f891c..297c8f6, escalated item 3): approved and
  acknowledged. Advisory: R2-001 reset_ids result still unused, R2-002 start rule duplicated vs IdGenerator, R2-003
  pattern doc silently ignored, R2-004 double tube_face path, R2-005 sketch None undocumented, R2-006 T6 label clash
  (renamed FA), R2-007 T3 not logged (fixed); describe: R3-001 cutout/slot axial faces reported as ends, R3-002
  edge/vertex face refs not in path form, R3-003 extra trim boundaries dropped, R3-004 no rotated-container test.
- L12 Independent verify of T2b+T3 (mxl4hytb): no blocking; S2-S5, S7, S8 met. Probe: trapezoid frame of 4 mitered
  Square Hollow in a moved and rotated Part: describe lengths and A/B angles equal the cut list. Advisory: F1 on End
  Miters CuttingAngleA/B follow boundary order, not end order (trimmed_profile.py:781-790; pre-existing), so the
  describe docstring claim "A = CuttingAngleA" holds only for plain Profiles; F2 populate_ids accepts a bad start
  letter when no links are numbered (documented); F3 make_extruded_cutout moves the sketch for every direct caller;
  F4 profile_pattern Names looked up in the piece's document. Probe tests copied to tests/test_describe_frame_probe.py
  for T3b to clean up and commit.
- L13 (MaxFCAgent probe, FreeCADCmd 26.3.0 build bdfd04f headless): slotBeforeRecomputeDocument DOES fire on recompute
  (unlike 1.1.4); also slotRecomputedDocument, slotCreatedObject, slotDeletedObject, slotChangedObject,
  slotBeforeChangeObject, slotRecomputedObject, undo/redo, slotDeletedDocument, transaction slots; NOT
  slotRelabelObject nor slotActivateDocument. So FA (PieceFollower headless) only concerns 1.1.4 (CI stable target).
  Issue #221 opened by MaxFCAgent at Max's request: End Miter CuttingAngleA/B in boundary order (out of scope here).
- L14 T3b writer (mxl4u587): items 1-11 done; test_describe 23, probe 6, headless_factories 22, helpers 15 + 14 other
  modules OK. Parent decision on the open question: accept "end" = the face reaches the piece's A/B extreme (1e-4 mm);
  known limit recorded: stepped Notch faces that do not reach the extreme and the second face of a double miter read as
  role "cut" with end null (follow-up FB if an agent needs them).
- L15 (MaxFCAgent, AGENT_API v1 fixed): ADR MaxFCAgent repository: docs/adr/0001-agent-api-v1.md
  (feat/phase1-core 9343c81, local only). "freecad/maxproframe/agent_tools.py, with AGENT_API = 1 and TOOLS = [{id, doc,
  input (JSON-schema subset), fn: "module:function" relative to the package, mutating? (default true), example?}].
  Optional describe(obj, sub=None) and SKILL = "<markdown path>". Never import MaxFCAgent or init_gui; keep heavy imports
  inside the functions. The core calls fn(**params). It adds doc= only if fn accepts doc, and warnings=[] only if fn
  accepts warnings [...] params, doc and warnings are reserved names. No transactions and no recompute [...]
  ValueError -> invalid_params. Any other exception -> execution_error [...] Results must be JSON-safe.
  DocumentObject, Vector, Placement and Quantity are converted for you; anything else fails." Phase 2 tools:
  "make_profile, find_profiles, end miter / trim, make_bom_from_objects, describe, and a skill for the frame workflow."
  This lifts S8's "not now" for agent_tools.py (task T6).
- L16 FA writer (mxllt2ai): 1.1.4 headless fires only slotRecomputedObject (Recomputing True) and
  slotRecomputedDocument during a recompute. PieceFollower now also follows at the first slotRecomputedObject of a
  document recompute that had no slotBeforeRecomputeDocument (_followed set, Recomputing guard); GUI and 26.3 paths
  unchanged; relinked objects recompute in the same recompute. test_headless_follow 2/2 + 15 observer/bar/pattern
  modules OK. Parent removed the follow_new_pieces requirement from the cutout docstrings. T5 docs to update:
  docs/features/recompute-and-observers/{states.md:138-139, flows.md:116, README.md:93}.
- L17 T4 writer (mxllt2aa/mxlnd0o1): End Miter, Notch, Extend Cut/target joint, Drill Hole, Tab Interlock, Miter
  Fingers (also tuple form), Folded Corner: hints, doc=, Names, up-front ValueError; make_tabs/make_fingers hints only.
  test_headless_trims 7/7 RED->GREEN + 63 existing modules OK. First run stalled: a 64-module loop in one bash call
  exceeded the 30-min tool limit (no hang). Kept: a curved Drill Hole face is refused at recompute, not up front
  (pinned by test_drill_hole_geometry). Behaviour change: invalid bodies/joints/off-face vertices now raise ValueError
  and create nothing.
- L18 Native review (lineage review-36b9c09d25073972, range df07e88..6eceab7, escalated item 3, lenses
  risk/resilience/reliability): approved and acknowledged. Advisory: R1-001 absolute local paths in this log (fixed);
  WARNING R3-follow-first-object-may-be-follower + R4-headless-follow-mid-recompute (1.1.4 headless: a touched
  follower that sorts before the new piece computes against its stale link; not folded until a second recompute);
  WARNING R3-followed-set-sticks (a recompute that ends without slotRecomputedDocument leaves the doc in _followed and
  disables the headless follow); WARNING R3-drill-vertex-corner-only (make_drill_hole now refuses a coplanar vertex
  that is not a corner of the face); SUGGESTION R3-end-miter-body-predicate, R3-subelement-normalization-discarded
  (tab_interlock, drill_hole raw sub-elements; multi-name face tuple gives a bare unpacking error).
- L19 T6 writer (mxlppxlk): agent_tools.py (AGENT_API 1; TOOLS find_profiles, make_profile, end_miter, notch,
  extend_cut, make_bom, describe; module describe hook; SKILL agent/skill.md with a worked 600x400 frame example).
  test_agent_tools 10/10 (incl. optional discovery through the MaxFCAgent checkout), test_headless_import OK; one-off
  run of both skill blocks through MaxFCAgent's real registry: adapter loaded, 45/45 at every end, 640/440 lengths.
  Parent added "agent/*.md" to pyproject package-data (setuptools builds would drop the skill otherwise). Deviations
  and questions sent to MaxFCAgent: {name, sub} refs, Names only (ADR says Name or Label), describe param "obj",
  additionalProperties false, skill path; core skill test, sketch outside a Body, find_profiles size limit.
- L20 (MaxFCAgent answers on agent_tools): ids and {name, sub} OK. "Labels: please accept Labels too: resolve by Name
  first, then by Label, and on a miss raise ValueError that lists the closest matches. [...] If your resolve_object
  helper takes the change cheaply, put it there once." "Drop the maxproframe.describe TOOL and keep the module-level
  describe hook." additionalProperties false: yes. Skill examples run in our CI only. No sketch tool in the adapter
  (the core adds one). find_profiles: "cap it. Add limit (default 50), return {profiles, total, truncated}, and with no
  filter at all return the family list with counts instead of sizes." This supersedes the earlier "Label is not a
  reference" behaviour (S1/L5 tests).
- L21 T4b writer (mxlppxlh): all L18 items. Follow ordering bug reproduced (RED: touched bar computed before the new
  cutout -> gp_Dir zero norm); fix: after a first-object follow, slotRecomputedDocument recomputes each follower left
  touched once (obj.recompute + purgeTouched; nested doc.recompute is a no-op there), guarded by _COMPUTING_AGAIN;
  _followed is now a per-recompute mark that self-heals; drill accepts any on-plane vertex; end miter uses
  trimmed_body_problem; normalized sub-elements; multi-name drill face tuple refused. test_headless_follow 8,
  test_headless_trims 9 + 13 modules OK. Known: users of a re-computed follower stay touched until the next recompute.
- L22 T6 L20 follow-up (mxlq69ox, mxlqdpmy): describe TOOL dropped (core describe dispatches to the hook);
  find_profiles wrapper limit 50 with {profiles,total,truncated} / no-filter {families,total}; _utils.resolve_object
  resolves Name, then Label (shared Label refused listing "Name ('Label')"); the old "Label is not a reference" tests
  rewritten; test_headless_factories pattern refusal now uses a real miss. test_agent_tools 12, helpers 18,
  profile_factory 34, headless_factories 22 OK.
- L23 Native review (lineage review-f52a51b7b2e58b79, range dfa4094..d4c1a4d, escalated item 3, lenses
  risk/resilience/readability/reliability): approved and acknowledged. WARNING: R2-adapter-duplicated-defaults,
  R2-reserved-names-mismatch (tests reserve "document" instead of "params"), R3-agent-alignment-unproved,
  R3-touched-bar-test-version-bound (precondition fails on 26.3), R4-refollow-users-left-stale (users of a
  re-computed follower stay stale after one recompute; breaks the agent's one-recompute contract),
  R4-stuck-mark-immediate-retry (claim omitted by the 8 KiB limit). SUGGESTION: BOM column layout duplicated, end
  miter predicate call/comment, _followed state docstring, miss message wording after Labels, _rows docstring index,
  whole-reference sentinels, discovery test unpinned, end_miter positional args, find_profiles limit ignored in family
  mode, task-log SHAs (fixed).
- L24 T5 writer (mxlqouyp): docs/scripting.md (headless API, describe, worked frame example run by
  tests/test_scripting_doc.py 2/2, Agents section), recompute-and-observers docs for the 1.1.4 headless follow,
  output docs Reset IDs references, docs/README.md + README.md links, CHANGELOG Unreleased. README main-branch link
  test fails only until docs/scripting.md is tracked. To re-check after T6b: states.md "Follow at the first object"
  (users recomputed too), stuck-mark wording, scripting.md tool table/reserved names.
- L25 T6b writer (mxlqouyn): followers' users recomputed in dependency order in the same pass (Unfolded Bar holds
  the cut after one recompute); stuck mark analysed from FreeCAD 1.1.4 Document.cpp: only a non-Base C++ exception
  can strand it, never a double follow, healed within two recomputes (pinned, documented); 26.3-safe follow test;
  RESERVED = params, document, doc, warnings (ADR file says document, L15 said params: union kept, asked
  MaxFCAgent); adapter forwards only given params (defaults pinned against the factories); placement/miter option
  tests; BOM columns named once; miss message "No object named or labelled". 14 modules OK. Parent updated
  scripting.md and recompute-and-observers docs to match.
- L26 Native review (lineage review-27ffcc954394b56e, range 68293f7..2085aa8, escalated item 3, 4 lenses): approved and
  acknowledged. WARNING R3-users-of-refailing-follower-recomputed / R4-refollow-user-of-failed-follower
  (observers.py:277-282: a user already Touched by the main recompute is recomputed even when its follower failed
  again, and purged as valid against the failed shape; claim R4 truncated at 1 KiB); WARNING
  R2-scripting-doc-bom-layout-duplicated (tests/test_scripting_doc.py:31-41 hard-codes BOM columns and a 100-row
  bound); SUGGESTION test comment "returns", T6b SHA placeholder (fixed).
- L27 (MaxFCAgent): "The ADR is canonical: the reserved names are "document", "doc" and "warnings". [...] "params" in
  my earlier message was a slip; it is not reserved". Gate on FreeCAD 26.3 through their registry (against 68293f7):
  the skill's worked example passes unchanged (4 End Miters 45/45 at A and B, lengths 640/440/640/440, BOM and cut list
  match describe, one undo step). Note: BOM/cut-list text cells use the locale decimal comma ("45,0"); length cells
  are plain numbers. T6c adds: RESERVED and docs follow the ADR set; skill/tool doc mention the decimal comma.
- L28 (Max, user report): "Si intentu usar interlock y selecciono una cara y un edge sale este error por consola:
  [...] tab_interlock.py, line 806, in make_tab_interlock / rail_sub = check_subelement(rail_piece, rail_sub, "Face")
  [...] ValueError: 'Edge203' is not a face of FoldedBar. Valid: Face1..Face144". Regression of 6eceab7: the panel
  catches only InterlockError, the new up-front Face check raises a plain ValueError. Task T4c.
- L29 T4c writer (mxlrjh7x): reproduced the user's traceback at panel level. On a Folded Bar the panel's tab_order /
  miter_order map a clicked edge to the tube face under the point (segment_at) and accept the pair, then 6eceab7's
  up-front Face check raised a plain ValueError past `except InterlockError`. Fix: make_tab_interlock and
  make_miter_fingers check only that the sub-element exists; a non-face reaches _located (InterlockError on straight
  tubes, the face under the point on a Folded Bar, as before 6eceab7). Missing sub-elements stay ValueError. 8 modules
  OK.
- L30 Suite SIGSEGV investigation (mxlrwaf1): both full-suite crashes are the pre-existing PySide stale-object
  use-after-free (native QMetaObject::Connection::~Connection / PySide::getHiddenDataFromQObject). Main (ad2e4b2)
  crashed in both shards too; the same order on the same branch code crashed once and passed once; the crashing
  modules pass alone. The branch adds no Qt connect/disconnect; its new test modules shift the shard split and GC
  timing so the crash comes earlier locally. Verdict: pre-existing intermittent (same class as #62, #69, #220), not a
  branch regression. Main's order-sensitive crash near test_profile_edit_state.TestCustomProfileEditState is a lead.
- L31 (MaxFCAgent, Phase 2 eval on FreeCAD 26.3 headless against d4c1a4d + b4789b4): Claude Code (claude-opus-5-5),
  MCP tools only, prompt "Welded rectangular frame: 600 x 400 mm measured on the centreline of the tubes, made of
  40x40x3 square hollow tube, with all four corners mitered at 45°; then create its bill of materials and cut list."
  3/3 runs passed the strict checker (4 pieces 45/45, no unresolved treatments, 640/640/440/440, BOM and cut list
  match); 12 tool calls, 31-62 s, ~USD 0.57 per run; no errors from MaxProFrame tools. Phase 2 exit criterion met.
- L32 Native review (lineage review-8b87a412d4502424, range 2085aa8..51bc3c2, escalated item 3): approved and
  acknowledged. WARNING R3-interlock-vertex-unproved (a Vertex, or an edge on a Folded Bar without a point, now
  reaches _located in make_tab_interlock / make_miter_fingers; no test proves it ends in InterlockError, the refusal
  the panel catches); SUGGESTION R4 (same, pin one vertex per factory), R3-scripting-doc-bom-row-unguarded. Task T4d.
- L33 (MaxFCAgent, Max's visual check of the Phase 2 eval part): Max: "the frame got built, but not with
  MaxProFrame". A frame made headless (FreeCADCmd 26.3, through the adapter) opened in the 26.3 GUI has a flat tree
  (Profile_* and Profile_*_Mt side by side), generic Part icons, and base profiles still visible under the mitered
  pieces (double edges at every corner). Document.xml has the right App proxies; the base profiles keep
  Visibility=true. Cause: factories attach ViewProviderProfile / ViewProviderTrimmedProfile only when GuiUp;
  onDocumentRestored never attaches one later; hiding the trimmed body is done by ViewProviderTrimmedProfile.
  Suggested: (1) on restore in the GUI, attach the missing view providers (ViewObject exists, Proxy None);
  (2) headless trims hide their base at App level (TrimmedBody.Visibility = False). Reproducer (read-only, copy
  first): MaxFCAgent repository .eval/P4-20261213-105644/part.FCStd. Task T7.
- L34 T4d writer (mxlwyc1j): every L32 case already ends in InterlockError (pinning tests, no production change):
  Vertex1 on straight pieces (tabs NO_FLAT, fingers NOT_INNER), vertex on a Folded Bar with and without a point ("Click
  a straight part of the folded bar."), pointless edge on a bar (tabs ALONG, fingers NO_MITERS); panel vertex click
  test; test_scripting_doc guards short BOM rows. 7 modules OK. Commit waits for T7 (writer active in the checkout).
- L35 T7 writer (mxlx1syt): proxies' onDocumentRestored call view_restore.restore_view, which attaches the MaxProFrame
  view provider when ViewObject.Proxy is None (headless file) and replays hiding/claimChildren; GUI-saved documents are
  left alone (probed: 1.1.4 Python observers have no restore slot; a view provider set after the open never attaches).
  Headless factories save hidden what the GUI hides (_utils.hide, hide_trimmed_body). test_headless_gui_restore 7/7,
  91 regression modules OK (last ones in pairs), reproducer from MaxFCAgent opens nested and hidden. Open: profile
  colour, headless App::Part opens hidden (FreeCAD's own), cutout sketch visible headless, tab/slot/finger pieces hide
  their base only with the GUI (tab_interlock.py:438-441).
- L36 Native review (lineage review-94129aa4319dc49e, range 51bc3c2..522d446, escalated item 3): approved and
  acknowledged. WARNING R3/R4-restore-overrides-saved-visibility (restore_view ignores the Visibility saved headless:
  a piece a script hid opens shown, a replaced base a script showed opens hidden; permanent after a GUI save);
  WARNING R3-view-restore-mapping-unproved (9 of 13 VIEW_PROVIDERS entries never opened in a test; a wrong class
  name would raise AttributeError while such a document opens); SUGGESTION StopIteration in interlock_on_a_bar.
- L37 (Max's answers for T7b): profile colour: "Mismo gris que el panel (Recomendado)"; headless App::Part:
  "Mostrar la Part al abrir (Recomendado)" (only Parts holding MaxProFrame pieces, from a file without view
  providers); cutout sketch: "Ocultarlo también sin GUI (Recomendado)".
- L38 (MaxFCAgent, 26.3 GUI check of 522d446): a copy of the P4 part.FCStd (built headless before the fix) opened in
  the FreeCAD 26.3 GUI with MaxProFrame: Profile_000..003 ViewProviderProfile hidden; Profile_*_Mt
  ViewProviderTrimmedProfile visible, each claiming its profile (nested tree); nothing touched; every icon resolves.
  26.3 behaves the same as 1.1.4.
- L39 T7b writer (mxlzb2g4): FreeCAD 1.1.4 hides every object of a headless file before onDocumentRestored, so the
  saved Visibility is read from Document.xml (cached); shown = saved and not replaced. Restore guarded per object;
  int ViewObject.Proxy counts as missing (fixed the Folded Corner, a 522d446 bug found by the new kinds test).
  profile.PROFILE_COLOR shared by panel, make_profile (GUI) and restore; Parts/groups above restored pieces shown
  unless saved hidden; cutout sketch hidden headless; tab/slot/finger pieces hide their base headless.
  test_headless_gui_restore 24, test_profile_factory 35 + 82 modules OK (pairs). Not kept: a replaced base a script
  showed on purpose (the trim/cutout/hole view providers re-hide it, also for GUI-saved files; pre-existing).
  Open: non-MaxProFrame objects of headless files open hidden on 1.1.4; cutout/hole colour after restore.
- L40 Native review (lineage review-a94c47fdea736cf0, range a274af6..8687fc3, escalated item 3): approved and
  acknowledged. WARNING R3-int-proxy-gui-saved-unproved (an int proxy is treated as missing; no test proves a
  GUI-saved document, e.g. with a Folded Bar/Corner, never reaches that branch and keeps its saved view state);
  WARNING R3-saved-visibility-reads-target-file (on merge/import into a saved document the lookup reads the target
  file's Document.xml); SUGGESTION restore half-done when the file read fails (read first, fall back to True, no
  per-object reprint), weak Part pinning equality. Task T7c.
- L41 T7c writer (mxm0qxwv): probe on 1.1.4: GUI-saved files of every kind already have their MaxProFrame view
  provider at onDocumentRestored (never int/None); headless files give None (Folded Corner int). Pinned with a test that
  saves every kind in the GUI with hand-set view state and reopens it unchanged. Merged objects ("Importing" state) keep
  their own Visibility (FreeCAD gives Python no source path). Read errors of Document.xml fall back to shown with one
  warning per file, resolved before attaching. Part pinning absolute on 1.1.4. test_headless_gui_restore 29/29 + 4
  modules OK.
- L42 Native review (lineage review-4d97deb438bf0184, range f7f33c1..82ad833, escalated item 3): approved and
  acknowledged; SUGGESTIONs only (a failed read is cached silently for the same file stamp; GuiSavedKindsTest should
  register closeDocument cleanup; read-before-attach ordering unpinned).
  Closing state: all tasks done; follow-ups not started: non-MaxProFrame objects of headless files open hidden on
  1.1.4, cutout/hole colour after restore, the L42 suggestions, issue #220 (CI SIGSEGV), issue #221 (CuttingAngleA/B).
  Delivery: ~9.8k authored lines in 24 commits; strategy ask-on-risk, decided when Max asks to publish.
- L43 (Max): delivery "cadena de PRs" -> chain_strategy=stacked-to-main on the verified default branch main.
  Slices (consecutive commit ranges, one cohesive work unit each): 01 dc9f77b..75b6fc2 factories; 02 37f891c..31383fd
  make_profile; 03 6e2f82f review follow-ups; 04 297c8f6..df07e88 describe; 05 e5df571..c2cce40 headless follow +
  trims contract; 06 d4c1a4d..b4789b4 agent adapter; 07 2085aa8 docs; 08 f7a4a3e..44fc2cb interlock fix + agent
  follow-ups; 09 522d446..tip GUI restore + changelog. One slicing pass: slices exceed 400 lines because each is one
  behaviour with its tests; splitting further would separate code from its tests. CI runs only on PRs to main, so
  each child gets CI when retargeted after its parent merges. Slice 05 carries the 6eceab7 interlock regression that
  slice 08 fixes: merge 05..08 without a release in between.
- L44 Published (Max chose the chain): PRs #222 (01, base main) #223 #224 #225 #226 #227 #228 #229 #230 (09, head
  feat/headless-factories), each based on its parent branch with Chain Context and a dependency diagram. CI runs on
  #222 now; each child gets CI when retargeted to main after its parent merges.
- L45 PR #230 CI (run 49171751061) red. Fixed: test_opening_leaves_the_document_unmodified failed on CI timing:
  ~0.16 s after an open the tree calls ViewProviderDrillHole.claimChildren, which wrote Visibility=False to an
  already-hidden base and marked the document Modified (also for GUI-saved documents, pre-existing). _utils.hide now
  writes only when shown, and the drill/cutout/interlock-piece view providers use it. Not reproduced locally (many
  orders, cores, hash seeds): test_profile_pattern_resize face-lost case; in CI FreeCAD kept the mapped face name
  (toponaming nondeterminism), none of this slice's code runs there. Shard 2 timeout predates the slice (main push run
  49168581327); PR #231 moves stable to 5 shards.
- L46 Native review (lineage review-033770069fea07e5, f0b3c8b..0511961): approved. WARNING
  R3-claimchildren-hide-branch-unproved: no test shows a shown base hidden again when the tree lists it (parent
  checked: hide is imported at module level in drill_hole.py:18, extruded_cutout.py:17, tab_interlock.py:52, so no
  swallowed NameError); SUGGESTION settle_tree has no positive signal that claimChildren ran.
