# Curved profiles: profiles on sketch arcs, bent in the factory
A profile on a curved edge is a straight extrusion today (profile.py:1217-1218), so an arc gives a wrong straight bar
without warning. This feature first refuses curved edges (phase 0), then builds bent profiles on circular arcs with
their cut list data. Branch feat/curved-profiles. Delivery: ask-on-risk; push, PR and merge stay the user's decisions.

## Specs
- S1 Guard (phase 0, L3 choice "Documento de la feature y fase 0"): until bent profiles exist, a profile is never
  built on a curved edge as a straight bar. `make_profile` rejects a curved edge with a ValueError naming the object
  and edge; the Create Profile panel leaves curved edges out of its selection and says so. Straight edges keep
  today's behavior.
- S2 Source (L2.6): "de cualquie sketch" -> a circular arc of any sketch, wire or path the panel accepts today gives a
  profile that follows the arc (section swept along it). Curves that are not circular arcs keep the S1 refusal.
- S3 Piece mode (L2.1): "Que sea una opcion, una sola pieza (se hagarra un tubo y se curba y quedan sus extremos
  rectos) o 3 piezas (las dos rectas y una curba que luego se suelda en fabrica)" -> a tangent chain of straight and
  arc edges is either one bent piece (straight ends included) or one piece per edge (the straights and the bend,
  welded later). Default (L3): "Una pieza (tubo curvado)".
- S4 Length (L2.2): "el desarrollado por el eje neutro y dependinedo del punto 1 incluye o no los resctos." -> the
  cut length of a bent piece is its developed length on the neutral axis, taken as the axis through the section's
  centroid (L4); in one-piece mode it includes the straight ends, in one-piece-per-edge mode each piece has its own.
  The cut list also shows the bend radius and angle.
- S5 Factory limits (L2.3): "en una primera version dejaremo fuera los limites de fabrica." -> no minimum bend radius
  or bending-machine checks.
- S6 Nominal geometry (L2.5): "Por ahora nominal (el springback que o manejen en fabrica)" -> no springback or
  elongation allowance.
- S7 End cuts (L3 choice "Ingletes y biseles en los extremos"): bevels and End Miter work at the ends of a bent
  profile.
- S8 Trims (L3 choice "Recortes, Extend Cut y Notch"): trims, Extend Cut and Notch work with a bent profile as target
  or as the trimmed piece.
- S9 Holes and cutouts (L3 choice "Agujeros y cutouts sobre el tramo curvo"): Drill Hole and Cutout are placed along
  the curved part, not along a straight axis.
- S10 Sharp corner in one-piece mode (L15): "Cortar ahí en piezas separadas": "Cada tramo tangente queda como una pieza
  y el panel avisa que se separó."
- S11 Closed chain in one-piece mode (L15): "Una pieza, junta en medio de un recto": "Un tubo curvado que se cierra con
  una sola soldadura en la mitad del tramo recto más largo."

## Tasks
- T1 [S1] phase 0 guard: `make_profile` and the Create Profile panel refuse curved edges; tests; CHANGELOG.
  route=inline (headless) + explore for the panel; commit=21c4311 [x] (full suite green on CI run 51957160897, PR #236)
- T2 [S2, S4] bent profile on one circular arc: swept solid, developed length on the centroid axis, reported Length,
  Bend radius/angle properties, A/B gizmo on the arc ends; S1 guard relaxed to circular arcs. route=worker (context
  backstop); commit=6c7c717, 393c441 [x] (verify passed, review approved, CI green 3ea0596)
- T2f [S2, S4] review follow-ups of T2 (advisory, lineage review-73b830667cb2f106): reversed / wire-reversed arcs
  and arcs on solid faces covered by tests (R3-arc-frame-coverage); gizmo coords shrink when an arc becomes straight
  (R3-gizmo-stale-coords, setNum); OffsetA+OffsetB that leave an angle <= 0 or > 360 deg refused
  (R3-offset-angle-unguarded); arc-to-line transition test (R3-stale-bend-length-on-path-change); the verifier's
  regression tests (L11: reversed/tilted arcs, arcs of a filleted solid, asymmetric section on its centroid, retarget
  to a line); OffsetA/OffsetB measured on the neutral axis (L12). route=worker; commit=f5247a6 (review and verify
  passed) + 5bf9db1 [x]
  (CI green)
- T3a [S3, S4, S10, S11] geometry and headless: one Profile over a tangent chain (several edges in Target), pure
  chain grouping, make_profile option, developed length, unsupported tools refuse a chain. route=worker (context
  backstop); commit=7f03b3e (review approved; verify: B1 and B2 open, see
  T3c)
- T3c [S4, S10, S11] review advisories of T3a (L18) and the verifier's findings. route=worker; commit=0be6350 (review approved; verify and CI pending)
- T3d [S3, S4, S10] advisories of L23, the verifier's findings on T3c, and L24. route=worker; commit=24e207e (review approved, CI green; verify: open findings, T3e)
- T3e [S3, S4, S10] findings of L32 and advisories of L31. route=worker; commit=d879214, aab3c65 (CI green), f3d41f4, 403f13f
- T3b [S3, S10, S11] Create Profile panel: mode option (default one piece), chains in previews, edge list and
  messages, edit panel, translations. route=worker after T3a; commit=9a5197a (CI green; review with T3c)
- T4 [S4] cut list, BOM and piece table: developed length, bend radius and angle columns; best-fit nesting groups.
  route=worker; commit=f4fc802, bb4250c, ea173cb, 051b406, ffd33c5, b5d26c9, b1702a7 (reviews
  approved)
- T4b [S7, S8, S9] before the merge of PR #236: a profile on ONE arc is refused by the tools that follow a straight axis,
  as a chain is (L41). route=worker; commit=c977121 (review approved, CI green)
- T5a [S7, S4] (branch feat/bent-end-cuts) shared base bent_axis; bevels cut at the straight ends of a bent piece; Length,
  cut angles, Ends mark, describe and the identity of the lists. route=worker; commit=840af56, 5475eac (review
  approved), and the fixes of L49
- T5b [S7] (same PR) End Miter with a bent piece as body and as boundary, at its straight ends. route=worker; commit=bf91e66, 6752fc1
  and the fixes of L52
- T6a [S8, S4] Extend / Cut with a bent piece as the body, at its straight ends: the plane is one more cut of the end bar (as
  the miters of T5b); its Length, angles, Ends mark, IDs and describe. route=worker; PR #249 (639fab8) [x]; the end a trim
  cuts is held since PR #264 (43a717a) [x]
- T6b [S8] a bent piece as the target of Extend / Cut (by a flat face) and of Notch. route=worker; PR #259: decided by
  the user on 2026-12-28 to go on, by a flat face only, and a Notch that knows which leg cut it [ ]
- T6c [S8, S4] a bent piece as the body of Notch, at its straight ends. route=worker; PR #275, DRAFT at 5ca2cd5, on top of
  #259 [ ]
- T7 [S9] (own PR) Drill Hole and Cutout on the flat faces of straight runs and of the sides of a bend, measured along the
  neutral axis; the curved inner and outer faces later. PR #246 (288ed39) and #253 (bfd5dbd) [x]
  T7 is done by its own session, for the Orquestador, on branch feat/bent-holes (worktree ../MaxProFrame-holes), in this order:
  - T7a shared base in bent_axis.py for T6 and T7: locate and carry (L41). Its own commit, first. commit=2d86e93 [x]
  - T7b Drill Hole, headless: straight runs, then the flat sides of a bend; reference follow. commit=2eecc86 [x]
  - T7c Drill Hole panel, with its own check instead of trimmed_body_problem of Extend / Cut. commit=f768e1c [x]
  - T7d Cutout on the flat faces of a chain, its patterns and its panel (L44, L46), in branch feat/bent-cutouts.
    commit=b51149d and the commits after it [x]
  - T7e describe, docs and translations after T6. commit=
    - Populate IDs time (L45), by the CI session on branch perf/populate-ids-bent: only step A of L-T7e.1. commit=c00d35a [x]
- T8 [S1-S9] docs, CHANGELOG and translations went in with each PR, the tutorial with #254; the full suite runs on main for
  1.1.4, 26.3, weekly and Windows. Left: those of T6b and T6c, if the user goes on with them, and a last general check [ ]
  Extend / Cut and cutouts (T6, T7) are in the tutorial and the README by docs/bent-pieces-tools; bent targets and notches
  (T6b, T6c) are left until they are in main.

Forecast: well above 400 authored lines; slice boundaries are recorded here as tasks land.

## Log
- L1 (2026-12-26, original request): "Analizar el caso de crear estructuras curvas, un sketch con curvas poder montar
  perfiles (en fabrica se crearian con curvadoras)"
- L2 (2026-12-26, answers to the feasibility questions): "1. Que sea una opcion, una sola pieza (se hagarra un tubo y
  se curba y quedan sus extremos rectos) o 3 piezas (las dos rectas y una curba que luego se suelda en fabrica)
  2. el desarrollado por el eje neutro y dependinedo del punto 1 incluye o no los resctos. 3. en una primera version
  dejaremo fuera los limites de fabrica. 4. No 5. Por ahora nominal (el springback que o manejen en fabrica) 6. de
  cualquie sketch"
- L3 (2026-12-26, scope form): in v1 on bent pieces: "Ingletes y biseles en los extremos", "Recortes, Extend Cut y
  Notch", "Agujeros y cutouts sobre el tramo curvo"; default mode "Una pieza (tubo curvado)"; next step "Documento de
  la feature y fase 0".
- L4 (decision, parent): neutral axis = axis through the section centroid, no K-factor (nominal, S6); the sketch edge
  is not always that axis (offsets and anchors move the section), so the developed radius is the sketch radius
  corrected by the centroid's distance in the bending plane. Phase 1 covers circular arcs only (feasibility
  analysis); other curves stay refused.
- L5 (evidence): feasibility analysis 2026-12-26: edges accepted untyped at profile_factory.py:319-332; straight
  extrude profile.py:1217-1218; chord length _utils.py:333-370; Folded Bar refuses curves folded_chain.py:96.
- L7 (T1 suite): one local run hit its 40 min limit at 2236/2686 OK, 0 failures. A 2-shard rerun: shard 1 SIGSEGV
  in test_extend_cut_folded_bar (PySide QMetaObject::Connection destructor; the module alone passes 16/16, matches
  the intermittent issue #69 lead), shard 2 reached 1227 OK, 0 failures before the parent stopped it by mistake.
  native assess of 21c4311: medium, reviewDue false (under_budget).
- L8 (T1 suite, baseline): the same 2-shard run on origin/main (ac2eeaf, without T1) also crashed with the same
  SIGSEGV (QMetaObject::Connection::~Connection in PySide) in test_profile_edit_state.TestCustomProfileEditState,
  the module where the T1 shard 2 crashed; main shard 1 passed 1361 tests. The crash predates T1 (local long runs).
  Full suite for T1 delegated to CI on draft PR #236 (user choice "Sí, push y PR en borrador").
- L6 (T1 evidence): RED observed: test_profile_factory 2 failures ("ValueError not raised"), panel test
  test_curved_sketch_edges_are_skipped_and_named failed with the panel change stashed. GREEN: test_profile_factory
  37 OK, test_path_selection_filter 8 OK, test_task_panel_edge_properties 42 OK (stable 1.1.4). `is_straight_edge`
  moved from profile_pattern.py to _utils.py (one rule, imported back by profile_pattern). Notice reuses
  label_ignored_selection; es and ru translations added and .qm rebuilt with tools/compile_translations.py.
- L9 (T2 evidence, worker): RED test_curved_profile 9/10 errors ("Path Edge1 is curved"), updated T1 tests failed on
  HEAD; GREEN stable 1.1.4: test_curved_profile 10 OK, test_profile_factory 39 OK, test_path_selection_filter 8 OK,
  test_task_panel_edge_properties 42 OK, test_profile_helper_vertices 2 OK, test_tape_length 12 OK. Design: sweep =
  revolution of the section about the arc axis (exact for a planar arc); OffsetA/B add offset/radius of angle;
  centroid = area-weighted CenterOfMass; BendRadius/BendAngle (group Bend, read-only) only on bent profiles, removed
  when the path is no longer an arc; length_along_normal returns BendRadius x BendAngle; factory message now "...
  is curved: profiles follow straight edges and circular arcs only." Open: offsets can drive the angle <= 0 or past
  360 deg (no guard yet); trimmed/cut-out pieces of a bent profile still measure the chord (T6); gizmo X/Y guide at
  end B stays on local axes.
- L10 (T2 native review): lineage review-73b830667cb2f106 over 21c4311..6c7c717 (tier high, escalated item 3,
  lenses reliability + risk). Correction R3-bevels-silently-ignored (CRITICAL): a bevel set on a bent profile was
  dropped silently -> 393c441 warns in the report view (RED/GREEN test_curved_profile 11 OK). Targeted validator
  approved; authority burned. Four advisory findings recorded as T2f.
- L11 (T2 verify, gentle-ai-verify on 6c7c717): S2, S4, S5, S6 and the T2 rules met; straight profiles identical to
  21c4311 in 9 setups (geometry, properties, shape hash). Runs: test_curved_profile 10 OK, test_profile_factory 39
  OK, test_length_restore 10 OK, test_headless_trims 10 OK, probe 11 OK. Length = Volume / area within 1e-6 for
  centred, offset_x +/-20, offset_y 20, mirrored, rotated and anchored sections; reversed, tilted and solid-face
  arcs stay between the arc ends. Follow-ups: offsets measured on the sketch radius (OffsetA=B=50 with offset_x=20
  adds 104, not 100) -> user decision; out-of-range offsets unguarded; trimmed pieces measure the chord (T6).
- L12 (user decision on the verifier's finding): OffsetA/OffsetB of a bent profile are measured "Sobre el eje neutro
  (recomendado)": +50 adds exactly 50 to the cut length, as on a straight profile (angle = offset / bend radius on
  the centroid axis, not the sketch radius).
- L13 (T2f evidence, worker): offsets are lengths on the neutral axis (offset_bend, shared by the solid and the
  gizmo): R=500, offset_x=20, A=B=50 gives 520*pi/2 + 100. Offsets that leave no bend or more than 360 degrees raise
  ValueError before anything is written; valid ones recover the profile. RED 12 failures (subtests) on the previous
  profile.py; GREEN stable 1.1.4: test_curved_profile 24, test_profile_factory 39, test_profile_helper_vertices 2,
  test_length_restore 10 OK. Straight profiles byte-identical to before (status, properties, BREP, gizmo). Did not
  hold: R3-gizmo-stale-coords (the coordinates are rebuilt each time) and R3-stale-bend-length-on-path-change; both
  have a transition test now. Arc frames were already right: tests added.
- L14 (T2f verify + review): native review review-f1906289c28ff22c approved, no findings. gentle-ai-verify on f5247a6:
  no blocking finding; 11 sections x 11 offset pairs change Length by exactly A+B and match volume / area; refused
  offsets change nothing and recover; straight, untargeted and custom profiles equal to 00d71d4. F1 (recomputing a
  selected bent profile hid its A/B markers) fixed by the parent, RED/GREEN, test_curved_profile 26 OK; it also keeps
  them for straight profiles when an offset changes. Open: F2 markers misplaced after a retarget to a straight edge
  with Target set before AttachmentSupport (line to line has it too, before this feature); F3 markers move to refused
  offsets; F4 BOM and cut list include Invalid profiles without a warning (0 mm or last valid length) -> look at it
  in T4.
- L15 (2026-12-26, user choices): sharp corner "Cortar ahí en piezas separadas (recomendado)"; closed chain "Una
  pieza, junta en medio de un recto (recomendado)".
- L16 (T3 design, parent, from a read-only exploration): one bent piece = ONE Profile whose Target lists the edges of
  the chain in order, not a container like Folded Bar: one length and one BOM row for free, offsets at the two ends.
  The section is carried edge by edge (moved along straights, turned about each arc axis), so it keeps its
  orientation in S-shaped chains. Total length = straights + sum(Ri * angle i) + OffsetA + OffsetB, Ri from the
  section centroid to each arc axis. Only a chain with at least one arc becomes one piece: chains of straight edges
  keep one profile per edge, as released. At a fork the tangent pair goes on and the branch is its own piece; an
  ambiguous fork (two tangent ways) ends the pieces there. A closed chain without a straight edge has its joint
  between two arcs. About 20 sites in 12 modules read only the first edge of Target: until T5-T7 the tools that
  cannot handle a chain refuse it with a message. A chain that is broken after a sketch edit is an error, never a
  straight bar.
- L17 (T3a evidence, worker, stable 1.1.4): new profile_chain.py (grouping, runs, refusal). NormalToEdge puts Z against
  the sense of the edge: a backwards first edge needs MapPathParameter 0 and MapReversed, a closed joint 0.5. A chain
  has BendRadii / BendAngles (lists, A to B); one arc keeps BendRadius / BendAngle. End A is the end with the greatest
  x, then y, then z. make_profile(one_piece=True). RED on HEAD plus the new module: 45 run, 4 failures and 48 errors;
  GREEN 45 OK, and 189, 156 and 252 OK in the modules of the touched tools. Single-edge profiles equal before and after
  over 45 setups. End Miter, Notch, Extend / Cut, Drill Hole, Cutout, Folded Bar and Pattern between faces refuse a
  chain. Open: the joint stays on the straight chosen at creation; an all-arc ring opened at its joint becomes a valid
  open piece; cut_ends on a chain (T4); describe omits a bevel set on a chain; agent_tools.make_profile has no
  one_piece argument (T8).
- L18 (T3a native review, lineage review-44c69a54c4dd6c7d over e0adac2..bc2a417, tier high, four lenses, approved).
  Advisories for T3c: R3-arc-ring-opened-silently (an all-arc ring opened at its joint stays valid);
  R3-cutout-refusal-at-creation-unproved (a cutout may be made before it is refused); R4-chain-refusal-lost-with-path
  (after the sketch is deleted the piece is no longer seen as a chain); R3-loop-corner-warning-wrong (a teardrop loop
  warns of separate pieces though it is one); R2-middle-run-blames-offset-b; R2-describe-reuses-refusal-text;
  R2-bent-path-none-contract (docstring).
- L19 (T3b evidence, worker): "Curved path" drop-down under the edge list, shown only for a chain with an arc,
  remembered on OK (Default One Piece). RED 13 of 13, GREEN 13 OK; the 40 modules that open either panel 456 OK. When
  the edges of a piece had different values it takes those of the row being edited, else of its first row. CI of T3a
  failed in the host suite only: the Spanish of its new message was missing; added here. Host suite 311 OK.
- L20 (T3a verify, gentle-ai-verify on bc2a417): S3 and S11 met, S10 met with follow-ups, S4 UNMET.
  B1: fuse of the runs of a 3D path can freeze FreeCAD for good (intermittent; an L 30x40x4 over five edges with two
  arcs in different planes: 3 of 6 recomputes). B2: a section entirely past the arc axis (R50, offset_x=-80) gives a
  Valid bar folded over itself: the sign of the radius is lost. F1: a bend too tight for the section fails with
  "BRep_API: command not done" after Length, weight, price and radii were overwritten (single arcs too). F2: radius
  exactly half the section: Valid with an invalid shape. F3: MapPathParameter edited by hand is not refused. F4:
  self-crossing paths are Valid with 1-3 % of the volume missing. F5: a joint gap over 1e-4 mm (3-4 decimal DXF)
  splits without a warning. F6: in tilted sketches the section is rolled against the sketch plane, so the tube bends
  on a skew (single arcs too). F7: the agent tool text still says one profile per edge. Tab Interlock has no refusal
  (unverified). BOM merges different bends into one row (T4); a bevel set on a chain shows in the cut list (T5).
  Unchanged from the baseline: 298 records of single-edge and straight profiles.
- L21 (2026-12-26, user decision on F6): "Alineado con el plano de la curva (recomendado)": "Una cara del tubo queda
  apoyada en el plano de curvado, como en la curvadora. La rotación se suma desde ahí. Los perfiles rectos no cambian."
  Part of T3c.
- L22 (T3c evidence, worker): B1: the solid is sewn from the swept side faces and the two ends, no boolean: 60
  recomputes of the frozen case, 0.03 s each; 8-edge frame 2.0 -> 0.11 s. B2, F1, F2: a section that reaches the axis
  of a bend is refused before anything is written, single arcs too. F3, F7, all of L18 and Tab Interlock fixed. F4: the
  path is checked against itself (agrees with OCC in 400 random paths, 201 crossing). F5: joins within 0.01 mm and
  0.05 degrees, names what is nearly joined up to 1 mm or 1 degree; 32 of 150 random paths rounded to 3 decimals still
  split, none at 4. F6 / L21: BendRoll, read-only, only when not zero. ClosedPath marks a closed piece. RED 59 failures
  and 15 errors on HEAD; GREEN 201, 160 and 93 OK, host 311 OK. Two older tests drew a tangent line and arc 0.0002
  degrees off and expected them apart: the parent made them ask for one piece per edge. A teardrop stays one valid
  piece: its ends overlap at the corner until T5. Open: with one piece per edge in a tilted sketch the straights keep
  the frame of today and do not match the bends (30 degrees in a sketch tilted 30); profile_pattern.offset_axes does
  not know BendRoll; a profile saved on a tilted arc changes when recomputed.
- L23 (native reviews, split by commit because the joint candidate exceeds the reviewer budget): 9a5197a..0be6350 (T3c)
  approved, lineage review-2d2ae19a8eb4c974; 5ded3d2..9a5197a (T3b) correction_required, lineage
  review-6acd65094c99ecbf: R3-default-one-piece-exposes-3d-freeze, the panel previews a 3D chain through the fuse of B1.
  Resolved in the shipped code by 0be6350 (no fuse; approved apart); that lineage stays open. Advisories for T3d:
  R4-overlap-check-unbounded-work (long thin hairpin: some 280000 checks per recompute); R3-multi-region-section-refused;
  R3-three-decimal-join-overclaimed (CHANGELOG and docs promise what 32 of 150 paths do not do);
  R3-bend-roll-pattern-axes; R3-inverted-tilt-section-unasserted; R3-closed-chain-by-picks-unproved;
  R2-any-list-hides-side-effect, R2-double-set-edges-unexplained, R2-guidance-refresh-regroups-state,
  R2-panel-overwrites-list-widget-captions, R2-translate-sources-not-literal. R3-loop-corner-notice-false: fixed in T3c.
- L24 (2026-12-26, user decision): one piece per edge in a tilted sketch: "Alinear también los rectos de esa cadena
  (recomendado)": "Los rectos tangentes a una curva toman la orientación de la curva, así las caras coinciden para
  soldar. Los demás perfiles rectos no cambian."
- L25 (gentle-ai-verify on c2588e4; CI green, run 51985634943): B1, B2, F1, F2 gone (300 recomputes of the frozen case,
  503 random 3D chains, 26 offsets around the axis), S4, S10, S11 met, 400 straight-profile records equal to
  origin/main. Blocking, for T3d: V1 profile_pattern.offset_axes ignores BendRoll, so Between faces moves a tilted arc
  sideways and changes its cut length (460.1 -> 538.6 mm) while Valid; V2 _set_roll replaces the user's own expressions
  on .AttachmentOffset without a word; V3 one piece per edge mismatches in tilted and upright sketches (L24).
  Follow-ups: edges of 0.01 mm or less split the chain with a false reason; the overlap check takes 13 s on a coil of
  24 half turns; exact contact of flat faces is refused as crossing; narrow teardrops overlap; Base.z on a chain is
  refused with no cause. Its tests: tests/test_curved_profile_t3c_verify.py.
- L26 (T4 evidence, worker): a last column Bends ("R100.0 90.0° / R200.0 45.0°") in the BOM, the cut list and the piece
  table, only with a bent piece. Rows and IDs are equal only for pieces that moving and turning superposes, end for end
  included, never by mirroring (parent's correction). Cutouts and drill holes over a bent profile are that bent piece;
  its trims stay for T6. Ends are 0.0 without slicing. A piece in error is named in the Report view. Nesting by the
  developed length needed no change. RED observed per rule; GREEN test_bent_cut_list 27, 21 list modules 240 OK, 14
  others 335 OK, host 311 OK. Not printed: straight lengths between bends and their planes. CHANGELOG entry: with T3d.
- L27 (T4 native review, lineage review-ee28f66940cf9abf over 13d9afc..f4fc802, approved, eight advisories; follow-up by
  the worker): a rewritten sheet loses its old bends and legend row whatever the language; the bends take the next free
  column instead of overwriting one of the user's; a piece whose path or custom section is gone is listed in error
  with its reason (a deleted custom section aborted the BOM); section area compared at 1e-6. RED observed; GREEN
  test_bent_cut_list 35, 22 list modules 263 OK, host 311 OK. For T3d: one arc whose path is gone recomputes as a valid
  straight bar (bent_path raises only with BendRadii). Before this feature too, not fixed: a BOM or cut list rewritten
  with fewer pieces keeps the old rows, legend and statistics below the new ones -> user decision.
- L28 (T3d evidence, worker): V1 offset_axes turned by BendRoll. V2 expressions of the user on AttachmentOffset are
  kept, with a warning when the section is then off the bending plane. V3 / L24: with one piece per edge a straight
  stores the nearest arc of its chain (BendEdge, read-only) and takes its roll at each recompute, also when drawn the
  other way (MapReversed). A one-arc piece whose path is gone is an error. The overlap check is analytic per lane: 24
  half turns 8.4 -> 0.04 s; 440 random paths and 220 near misses agree with OCC (the old one had 12 false refusals);
  legs that only touch are valid. 1512 records of other profiles identical to 13d9afc. RED on a copy of 13d9afc;
  GREEN 299, 260 and 240 OK, host 311 OK. Open: a random path took 2.3 s in the check; a straight between bends in
  different planes matches only one; a trim on a turned straight after a re-tilt is untested.
- L29 (gentle-ai-verify on bb4250c, T4; CI green, run 51991571408): totals, nesting, straight-only lists (13713 cells) and
  speed met. Blocking: B1 arcs of near angles and large radius merge though they differ by mm of bar; B2 a square or
  T-Slot section turned +30 / -30 merges with its mirror image; B5 a custom section Link without its source stops the
  lists; B3, B4 rewriting a sheet loses the format of the Bends column and takes a user's look-alike text. B1, B2, B5
  and F2 (one arc in two edges is one bend) by the T4 worker; B3, B4 and F1 by the sheet record of
  odd/tasks/rewritten-lists.md (own PR, user choice).
- L30 (T4 equality, worker, for L29): each bend and the piece are also compared by their developed length in mm; the
  section by its outline as it sits in the bend, within 0.05 mm; arcs of one circle are one bend; sections or bases that
  are gone, and pieces never recomputed, are listed in error. 631 random pairs agree with an independent superposition
  (116 of square tube, 121 of T-Slot). 400 pieces: IDs 0.9 to 1.2 s. RED per item; GREEN 21 list modules 262 OK, again
  by the parent 181 OK, host 311 OK. Limit: angles within 0.05 degrees are one (5 mm at the end of a 6 m straight).
  Pending: the sheet tests of L29 (B3, B4, F1), kept out until odd/tasks/rewritten-lists.md is merged here.
- L31 (T3d native review, lineage review-1fc3c3bc77dbc83f over bb4250c..24e207e, approved; CI green, run 52003051069).
  Advisories, to fix with the verifier's findings: BendEdge stale after a retarget or a joint that is no longer tangent;
  its loss is silent; ends A / B of a straight attached the other way unproved with miters, trims, holes, bevels and
  describe; a flipped single arc is refused with a message that does not name MapReversed; IndexError on a Target
  without an edge name; one more wall-clock assertion.
- L32 (gentle-ai-verify on 24e207e): the blockers of L25 are gone as reported; straight-only documents identical (162
  objects). Blocking: W1 the overlap check skips dips shorter than its stride (up to 1.9 mm into each other); W2 past
  vertical the section turns 180 degrees against its sketch, so a trim to a face of a turned straight goes through it;
  W3 a retargeted turned straight keeps its old BendEdge; W4 the two modes give other total lengths with asymmetric or
  offset sections (76 of 288 cases); W5 Between faces across the plane of an arc bends it again (628 -> 70 mm); W6 a
  straight whose named arc is deleted no longer matches its other bend. Follow-ups: warnings of other attachment
  expressions; a turned straight without its sketch loses its roll; 11 s on 8 half turns of R3000 with a 0.3 mm gap.
- L33 (parent decisions for T3e): W2: the section keeps its side with respect to its sketch at any tilt: the upward rule is
  applied in the coordinates of the source, not in those of the document. W4: with one piece per edge every piece takes
  the section the one-piece mode carries to it. W5: moving an arc in its own plane is refused with a message.
- L34 (T4 native review, lineage review-b28ef8a88ea20ab3 over 24e207e..ea173cb, approved; CI green, run 52005238574).
  Advisories for the T4 worker: _never_bent catches only ValueError, so a straight profile with a broken Target may stop
  the lists; Populate IDs does not name a cutout or trim without its base; an arc in several edges shows them again once
  in error; a rounded segment of no length; lost trim bases untested.
- L35 (T4 follow-up of L34, worker): a broken Target of any profile is listed in error and never stops the lists; every
  piece in error, also trims, cutouts and Folded Bars, is named and has its own ID and row; a split arc is one bend while
  its path can be read (the saved lists get one entry per bend in T3e); one warning per piece in the piece table. RED per
  item; GREEN 24 list modules on 4dfcf8e 316 OK. To enable after T3e: test_a_split_arc_without_its_path_is_one_bend.
- L36 (T3e evidence, worker): W1 the check moves only as far as it cannot go 0.025 mm deep unseen: 4142 random paths
  against OCC, no overlap over 0.05 mm missed; 8 half turns of R3000 11.6 -> 1.4 s, tight serpentines take twice as long
  (0.94 s). W2 "up" is read in the coordinates of the source. W3, W6 BendEdge lists the edges of the path; a piece no
  longer joined to a bend of it becomes a profile on its own, told once. W4 each piece has the section the one-piece bar
  has there. W5 refused with a message. One entry per bend in BendRadii / BendAngles. RED 18 and 121 failures; GREEN 234,
  393, 181 and 130 OK; by the parent 283 OK on stable 1.1.4 and on weekly 2026.12.23, host 311 OK. Open: end A is still
  chosen by the greatest x in the document, so one sketch placed elsewhere may start from its other end and mirror an
  asymmetric section; miters, trims and holes on pieces attached the other way are for T5-T7.
- L37 (T4 review, lineage review-a461dd6b29185d8d over 4dfcf8e..ffd33c5, approved after the correction ffd33c5: the piece
  table kept shapes by Name, unique only in a document). Left for the final pass of T4: a straight custom profile whose
  section is gone and not recomputed yet; a test of a Folded Bar in error.
- L38 (2026-12-26): PR #240 (odd/tasks/rewritten-lists.md) merged to main as c7dc372 and into this branch: the bends are
  cells of the list like any other, bends_column is gone, and the sheet findings of L29 (B3, B4, F1) hold with its rule:
  their tests are enabled. 164 list tests OK on stable 1.1.4.
- L39 (gentle-ai-verify on ba03d8f, T4; CI green, run 52023882165): 3519 random pairs, 0 disagreements with a superposition
  of the solids; counts and lengths exact; 336 rewrites and 12606 cells of straight-only lists right; 400 pieces about 1 s.
  Blocking: X1 the two hands of a long bent bar with a small hole share an ID (tolerance relative to the whole bar); X2 a
  link whose object is gone stops the lists (also on origin/main). Follow-ups taken in the final pass: Folded Bars in
  error, pieces never recomputed, trims and cutouts without their data, pattern copies named once each and lost copies,
  corner holes that split a face, an empty shape under a cutout; and those of L37 and of the review of the merge
  (lineage review-eb3f4e5f1bc56480, approved): a straight custom profile without its section, one sheet for both lists.
  Native review of T3e (lineage review-ae2509465a6b2ea0): open, its reviewers passed the 120 s first-output bound twice.
- L40 (gentle-ai-verify on ba03d8f, T3e): W1, W3 to W6 gone; both modes give the same pieces (93 random paths, 0.0 mm);
  overlaps deeper than 0.023 mm never accepted in 1463 placements at the limit; straight-only (726 records) and level arcs
  (190) unchanged; 249 of 252 tool and tilt cases right. Blocking, fixed by the parent: a bar cut to a face of a welded
  straight went through it after a re-tilt, because the trim remembers the face in FreeCAD's upright frame; _path_frame
  now has the BendRoll. Also fixed: a piece whose joint breaks keeps BendEdge and matches again once joined (it warns when
  its section turns, once). RED on ba03d8f; GREEN 207 curved and 338 trim, notch and miter tests. Left: 0.1 mm at a free
  end with sides flush within 0.001 mm; an attachment expression of the user warns at every recompute; a retargeted
  piece keeps MapReversed.
- L41 (design map for T5 to T7, read-only): only chains are refused today: a profile on one arc passes End Miter, Extend /
  Cut, Notch, Drill Hole and Tab Interlock, which take its chord or its tangent at end A as a straight axis. Shared base:
  bent_axis.py, None for straight profiles; end A's frame carried through the runs gives that of end B; an end cut is
  bounded to its end run; Length = developed length at the longest corner. Refused in the first version: a teardrop mitered
  with itself, fingers, tabs and folding; for good: cutting to a curved face.
- L42 (2026-12-26, user decisions): a bevel or miter on an end that finishes in a bend: "No por ahora: pedir un tramo recto
  (recomendado)". Holes: "Caras planas: rectos y costados (recomendado)". Distance of a hole along a bend: "El eje neutro
  (recomendado)". Delivery: "Mergear lo hecho y seguir en PRs aparte (recomendado)".
- L43 (native review of T3e, in two parts because the reviewers ran out of time on the whole; reliability lens). Part 1
  (paths and overlaps): approved after R3-001, a division by zero in the overlap check when a run starts at the center of
  another bend; RED "float division by zero", GREEN 152 tests. Part 2 (sections and trims): one finding, pieces per edge
  saved between 24e207e and d879214 lose their match when recomputed; never on main, and the user has no such documents
  ("No (recomendado: no agregar codigo)"), so nothing is read from that form. Its note on a test that skipped invalid
  trims: every trim is now asserted Valid before and after. Its lineage, that of the whole T3e and the old one of T3b
  abandoned with the user's authorization. Follow-up: overlap() needs at least one bend; its only caller asks for one before.
- L44 (T4b): on one arc End Miter gave a wrong length (444.1), Extend / Cut and Notch followed the chord, a hole asked
  100 mm along landed 16 mm off the axis and the copies of a cutout pattern fell off the bar, all of them Valid. Refused
  now by one rule (bent_problem / refuse_bent in profile_chain), also through a Link and when a straight profile is bent
  later. Kept and tested: a single cutout on a flat face, Count and pitch, Between faces along the axis of the bend, and
  every tool on the straight pieces of a welded path. The list tests make their holes with the refusal patched out until
  T7. RED 36 failures on the tree before; GREEN 195 + 322 tests. Left: a cutout whose sketch sits on a side that becomes
  curved keeps its old shape, Touched, while its sketch is in error.
- L45 (T4 final pass, after L39): X1 and X2 fixed. What the cuts of a bent piece take off is compared by itself (volume
  within 1e-3, place within 0.05 mm, second moments): the two hands of a long bar with a small hole are apart, and the
  same hole is one ID wherever the piece is; 58 cases from 0.8 to 12 m, 8 placements each. A link whose object or file is
  gone is listed and named. In error, named once and never grouped: pieces without a shape or never recomputed, a Folded
  Bar with a tube in error, a trim without boundary, a cutout without sketch, a custom section that is gone. One sheet for
  both lists is a ValueError. GREEN 83 bent list tests on stable and weekly, 185 list tests. Left: a Link to a face; Populate IDs takes 0.3 s per bent pipe with
  a hole (125 s for 400), to look at in T7, when Drill Hole takes bent pieces; straight pieces with a hole on a corner may
  get two IDs (2 of 7 placements), as before.
- L46 (native reviews of T4b and of the T4 final pass, reliability lens): T4b approved; its notes for T7: a cutout whose
  attached sketch loses its side is only Touched, the Cutout panel with a pattern on an arc and the "?" angle have no
  test. T4: R3-001, the tolerance on how the cuts sit came from all of them together, so two slots far apart, turned a
  quarter, shared an ID; each cut is compared by itself now, which also tells three holes turned over apart. RED
  ['1', '1', '1'], GREEN 84 stable and 48 weekly; approved. T1 to T4b are ready to merge as PR #236 (L42); T5 to T7 follow
  in their own PRs.
- L47 (2026-12-27): PR #236 merged to main (bacaad3) with the user's OK after a green CI on e466e6f. T5 goes on in
  feat/bent-end-cuts, in two slices.
- L48 (T5a, gentle-ai-worker): bent_axis.bent_ends gives each end as that of a straight bar along its last run; only that
  run is cut, as a bar, and sewn to the bends: no boolean touches another leg. A bevel that does not fit in the straight
  of its end, on a bend or on a closed piece is an error with both lengths. Length: longest side of the straight bar.
  Lists: angles and Ends of that bar; pieces that are the same turned end for end share a row, with the angles of the
  first. 22 of 25 new tests RED on the code before; GREEN on stable and weekly; 276 straight shapes and their lists as
  before. For T6 and T7: _utils.length_along_normal gives a chain its length without bevels.
- L49 (T5a, native review and gentle-ai-verify on 840af56). Review approved; R3-loop-split-end fixed (5475eac): the
  beveled ends of a loop may meet at its corner also when drawn as several edges. Verifier: 211 random pieces with the
  ends of straight profiles, 1800 pairs in the lists without an error, straight profiles and unbeveled pieces as before
  (0 differences). Fixed: B1, a bevel driven past 60 degrees by an expression was listed at an angle that is not cut
  (bevel_turns now limits it); F1, a bevel that takes all of the straight of a round section was refused. Left: F2, a
  piece whose path crosses itself only until its bevel is cut is refused; F3, files of this branch from before T5a list
  an old bevel until recomputed; a beveled round piece is measured tip to tip, a straight one along its seam.
- L50 (2026-12-27): PR #242 (errors in the Create Profile panel) merged with the user's OK (a5d62a0). T5b (worker, docs and
  translations by the parent): a bent piece enters End Miter as a pair of straight bars, one per end (BentMember); its
  solid is made again with those bars cut (Profile.mitered) and sewn to its bends; joints are found end by end, so a bar
  that closes a U gives two. 20 new tests, RED on the code before; GREEN on stable and weekly, with 930 tests of miters,
  trims, lists and chains. Decided: an extended end leaves out its bevel and its negative offset. Still refused: a loop
  with itself, fingers, tabs, folding, a single arc, an end in a bend.
- L51 (T5b, native review, reliability lens): R3-deleted-boundary-lists fixed (6752fc1): once the piece it was mitered
  against is deleted a bent piece keeps its cut, but the lists read it as square (0.0 for 32.5), and a miter over it undid
  the lower cut; it is now a piece in error with its last angles. Approved. CI on 7c390fb: stable shard 3/5 and weekly 1/4
  ran out of time with no failing test (455 and 514 s of tests); stable goes to 6 shards and weekly to 5.
- L52 (T5b, gentle-ai-verify on 7c390fb): 135 random miters as those of the welded pieces (3e-9 in volume), 736 pairs in the
  lists without an error, 36 straight documents as before. Two blocking findings, fixed: B1, the free end of a short post
  near the other tip of a U was cut too (post 90 -> 183.8 instead of 98.3): a second joint of two pieces needs ends as close
  as the first ones, or within half the diagonal of the smaller section; B2, each miter worked out again those of its
  boundaries, and theirs: End Miter keeps its planes in the hidden property BentMiters. 20 pieces one by one: 54 s to 11 s
  per recompute, 47 s to 7 s the lists. A miter over one whose boundary was deleted is Valid again, with the right solid;
  the lists still name the lower one. Left: a post whose free end nearly touches the other leg still gets two joints; a bar
  in line with a bent piece may get none in the panel when the path is rounded to 3 or 6 decimals.
- L53 (2026-12-27): work shared with other sessions, coordinated by the session Orquestador at the user's request: T7 in
  feat/bent-holes (its bent_axis, carry and locate, 2d86e93, are the shared base for T6), E2 in feat/error-popups. Every
  branch adds its own texts to the .ts files; the .qm files are built again on a rebase. T6 stays here: a trim of a bent
  piece must leave its own Length, which T7's cutouts read.
- L54 (2026-12-27): the user approved merging PR #241 and then PR #243, each with a green CI. T6 starts from 75c3468 plus
  2d86e93 (cherry-pick -x). Following L42 ("No por ahora: pedir un tramo recto"), a trim that would leave an end of a bent
  piece in a bend is refused with both lengths, as bevels and miters are.
- L55 (2026-12-27): PR #241 (a9457c8) and PR #243 (c425242) merged with a green CI. T6a (gentle-ai-worker): an Extend / Cut
  of a bent body is one more plane of its end bar, by the path of the miters (BentMiters holds both). The end nearest the
  plane along its own straight run moves; KeepEnd chooses while the plane crosses the lines of both ends, or when the other
  end can end on it too (both legs of a U on one beam). A trim that goes past the path end leaves out the bevel there; one
  that only cuts keeps it. A square cut that takes all of the straight run is refused. 22 new tests, RED on the code before
  (the refusal); GREEN on stable and weekly, with 961 tests of its neighbours.
- L56 (2026-12-27): the user confirmed here a general OK to merge the PRs of this work, on the merged commit: stable, weekly
  and format green, native review approved when due, nothing blocking open; no version published. One PR per finished part.
- L57 (T6b, gentle-ai-worker): BentTarget tells a face of a bent target by its run, its kind and its place there
  (bent_axis.locate_face), not by its FreeCAD name, which the weekly gives at random to the repeated faces of a bent piece.
  A whole target gives the face met first from the kept end; a curved face met first is an error. A bar from leg to leg
  keeps its middle when notched. The gap of a Notch is the grown section swept along the runs. A single arc is taken as a
  target too. Both legs of a U are cut to one beam without Flip (R3-001 of the review of T6a). 13 new tests, RED on the code
  before; GREEN on stable and weekly, with 1006 tests of its neighbours. Seen on straight pieces too, not touched: a Notch
  that does not reach its target loses its placement; its gap may be short on a pipe when larger than the wall.
- L58 (T6a, gentle-ai-verify on f39ad81; native review approved): 182 random trims right, 1632 planes always the nearest end,
  357 pairs of IDs without an error, 409 straight trims as before. Blocking, fixed: B1, an extension over an end already
  cut inside its path stayed short of its target and Valid; it is now an error that names the cut that stops it (parent's
  decision: never short without a word, never undoing the lower cut). Fixed too: "Null shape" with a second cut past an
  extension, Flip side when the end taken cannot be cut, three old tests that expected the refusal. Left: a loop extended
  past its corner crosses itself and is Valid (as OffsetA does); a cut stopped by a bevel of a piece whose path is outside
  its section is not told.
- L-T7.0 (2026-12-27, Orquestador and Curvas; L52 on this branch before the merge of #241): Curvas closes T5b and does
  T6; Orquestador does T7 and writes locate and carry,
  which T6 uses. Shared CI shards stay with Curvas. Readings of the parent for T7, not words of the user: a hole stays
  round in the bent piece (S6, nominal); positions, centering and patterns are measured on the picked face, within its
  run or bend, and a pattern does not go on past its end.
- L-T7.1 (T7a; the entries of T7 have their own numbers as main went on): bent_axis(profile) measures the piece
  as it is made, OffsetA and OffsetB included, from end A on its neutral axis. locate goes by the nearest section, so the
  legs of a U are told apart; where the ends of a loop meet, a face square to a leg there is an end. A trimmed piece may
  have one flat face over several runs (removeSplitter): the picked point tells the run. 13 tests on stable and weekly,
  RED before (nothing to import); positions by hand, every vertex there and back in 5 tilts and 4 sections.
- L-T7.2 (T7b): the run of the face is laid out as a straight bar (Stretch.lay) and Drill Hole works there as on one;
  straight profiles keep their own path. The hole remembers its run by its order from end A (ReferenceRun). Readings of
  the parent, not words of the user: a hole with its center past the end of its run is an error; Through All goes
  through its own run only. Found on the way: length_along_normal refuses a mitered bent piece and gives a beveled one
  its length without the bevel, so what cuts a bent piece takes the Length it has (extruded_cutout.cut_length). GREEN
  on stable and weekly: 354 tests of the worker, 288 of the parent. Left: a face cut in two by a slot counts as two, so a
  pattern across it is refused; Distance is not limited to the run; runs added or taken away before the hole may put it on
  another of the same kind. Docs (T7e): offsets go from the vertex picked, at a mitered end too, not from end A.
- L-T7.3 (native review of T7a and T7b, 828085c..76d0cc5, reliability lens; review-9123a99e29c730f6): approved, with three
  notes. R3-reference-run-index-drift: the limit of L-T7.2, runs added or taken away before the hole; a warning when the
  runs are not those of the pick is possible, open. R3-bend-pattern-middle-unproved: does not apply, cut_tools reads the
  middle only for Through All, which a bent piece turns into a Distance. R3-straight-reference-on-bent-hole: reference
  and centers have no caller but execute, which sends bent pieces to bent_centers.
- L-T7.4 (T7c, and the user's leave to push a draft PR, #246): the circles of a bent piece are those of the run of the
  face, laid out along the neutral axis; a pick clears the reference only on a piece that is or was bent. Straight pieces
  as before, Cancel with undo off included. 182 tests on stable and weekly after the last edit. The Orquestador lets T7
  add its own texts to the .ts files, one commit per batch (31bd807): CI refuses a text without a Spanish message. Left:
  one flat face over a bend and both its legs would hide the bend from the panel; none is made today, look again with T6.
- L-T7.5 (2026-12-27, the user's OK to merge the work on bent pieces, given to the Orquestador: "ok pare mergear todo"):
  PR #246 goes in with T7a to T7c, its docs and its CHANGELOG entry, once green; T7d follows in a branch and PR of its
  own. main merged twice (a9457c8 with #241, ee1a69b): 173 tests of miters and holes on stable and weekly on the first.
- L59 (T6b, gentle-ai-verify on 2ed1cc9; native review approved): 94 random bars, 318 flat faces, 160 clearances of a Notch
  and 59 saved objects without a difference. Blocking, fixed: B1, a bar drawn from one leg of a bent target to another was
  cut to a stub and Valid (17 mm for 280) when it starts at the joint of a closed piece, where a side is drawn as two edges,
  where a bend starts, or in the opening of a channel: the leg is now every run that holds the point, those in line with
  them included, within the outline of the section; B2, a Notch into both legs was listed with one notched end. Fixed too:
  the second Extend / Cut of a U to one beam takes the other leg also by script, says when both are cut, and the end chosen
  is kept in KeepEnd, so that it does not jump when the beam moves (an error when it meets it no more); a target put on
  other path edges is told by FreeCAD's own identity of the edge; a bevel added to the target later. Left: trims made
  before a recompute stay in Auto; the lower of two trims, edited, does not see the one above it; a target path in another
  file, edited while this document is closed.
- L60 (2026-12-27): found by the worker of T6c and merged on its own (PR #258, 74a5e17): a hole over an oblique cut of a bent
  piece was listed with the ends of its profile, 0.0 for 45.0, and could share an ID with another piece.
- L-T7.6 (T7a to T7c merged as 288ed39, PR #246). T7d: a cutout is cut straight in from the flat side its sketch is parallel
  to; its pattern goes along the run the sketch is in, by the length on the neutral axis, and turns with a bend; forward is
  toward end A, as on a straight profile. A copy with its middle past the end of the run is an error, as a hole is. The
  sketch the tool makes is attached by TangentPlane to the face and its corner toward end A (to the path since L-T7.9): FlatFace goes by end A of the
  piece and leaves a face of another run. Found on weekly: the repeated faces of a chain got random names at every
  recompute, so a sketch or cutout lost its face once the path changed; profile._by_order drops them, agreed with Curvas,
  and a file saved with those names keeps every cut in its place. 442 tests on stable and weekly, 32 of cutouts after the
  last edit. L44/L46: when the side becomes curved the sketch is in error and the cutout stays Touched until it is
  recomputed, then in error. Left: a sketch drawn while the profile was straight may end up off the piece once it is a
  chain, and cuts nothing, Valid.
- L-T7.7 (native review of T7d, 288ed39..11109a2, risk and reliability lenses, review-ebcdeb8b14b8b9d1): approved, with two
  notes, both fixed. R3-cutout-off-piece-silent: a sketch that cuts nothing of a bent piece is an error.
  R3-cutout-run-drift-unproved: the faces go by their order, so with edges added or taken away the same name may be on
  another run; the straights and bends of the path are kept with the hole or cutout (PathRuns) and it is in error once
  they are others, also when a straight profile becomes a chain; picking the face of the hole again, or OK in the panel of
  the cutout, places it. It closes R3-reference-run-index-drift of L-T7.3 too. Nothing is written on straight pieces.
  RED before; GREEN 379 tests on stable and weekly.
- L-T7.8 (gentle-ai-verify of T7d on 11109a2): straight pieces of documents saved with v1.17.4, 0 differences in names,
  links, shapes and lengths on stable and weekly; 54 random cutouts on bent pieces right to its own arithmetic. Blocking,
  fixed: a bevel set after a cutout moved the sides of that end to the last places of the face order, and 6 of 8 cutouts
  cut nothing: _swept_solid leaves them in their places, and a cutout whose face is another side now is in error
  (side_changed); a pattern of a sketch with shapes in two runs carried one of them wrong: refused. Also a Link to a bent
  piece is refused with its message again. Left, as on straight pieces: a path that becomes vertical turns the section and
  what is attached to it; a Profile Pattern along an edge of a bent piece may take a parallel edge after a path change.
- L-T7.9 (second pass of gentle-ai-verify, on 41841c8): one more blocking finding. The sketch the tool made was attached to
  a corner of the piece, which a bevel or a miter at end A moves or numbers again: some cutouts slid or went to another
  run, Valid. It is attached now to the path edge of the bend next to its face (FrenetTN, the bending plane whatever the
  tilt), so nothing cut at the ends moves it, and the cut starts at its face whatever the size of the section; the run and
  the way of the sketch are kept with the side of the face. A hole that would drill nothing of a bent piece is an error.
  Holes of main on weekly, asked by the Orquestador: with a bevel set or taken away they slid up to 110 mm along their
  leg, Valid; fixed apart by profile._by_order in PR #257 (74dbce6).
- L-T7.10 (2026-12-27): FreeCAD 26.3.0, the one the user runs, had the fault of L-T7.9 on 639fab8 (3 of 10 holes Valid 13 to
  67 mm away and 3 in error at each change of a bevel) and has none on 74dbce6; 46 tests of holes pass there. Notes of the
  native review of #257: R3-001, faces by their order with edges added or taken away, is what PathRuns of this branch
  answers; R3-002, the test of the bevels tells now which way each hole goes.
- L-T7.11 (user decision, through the Orquestador: "Que dé error"): a hole that cuts nothing of a straight piece is an error
  that says what to check, also in saved documents once recomputed. Its own PR after T7d, high risk, item 3: told hole by
  hole, also of a pattern, naming the one; a document of v1.17.4 whose holes cut must not go into error. To reproduce, on
  1.1.4: a square tube 40x40x3 with sharp corners, 400 long, a hole of 10 mm from each corner of its long flat faces, in
  and out (32), 60 along and 10 across; ProfileHeight 40 to 50 or to 30, or ProfileWidth 40 to 50: the 8 on the wall that
  moves away cut nothing (236 mm3 before), Valid, with only "The reference vertex changed: check the hole.".
- L-T7.12 (native review of what came after 11109a2, in a local chain on main 74dbce6, since the whole does not fit in one;
  review-9e35d6a084632506, risk and reliability): approved, four notes. R3-closed-path-attachment-unproved: right, tested
  now on a frame drawn wider. R3-cut-message-translation: not so, both languages have it. R3-legacy-bent-without-pathruns:
  a hole made on a piece of several edges with main between #246 and this branch asks to pick its face again once
  recomputed; no released version has them, no migration (Orquestador). R3-own-frenet-sketch-refused: a sketch of the
  user attached by FrenetTN to something else than the path is refused with a message; left.
- L-T7.13 (third pass of gentle-ai-verify, on 65a52e6): the four findings of L-T7.9 are right on both versions (624 cutouts
  and 483 holes in place, 0 wrong; straight pieces of v1.17.4 without a difference). Two more, fixed: the section moved on
  its path (offsets, anchor, rotation, mirror) left the cutouts behind, Valid: in error now (section_moved), as a sketch
  dimensioned to the outline of its face may be right as it is; a tilted path with coordinates of four decimals gave false
  "not parallel" errors and holes that found no wall: what is placed is laid on the face itself, within the 0.05 degrees
  the joints of a path may have. On the way: App.Rotation(a, b) of FreeCAD is not a number for some directions that are
  the same but for the rounding (turn_to); profile_chain.overlap uses it too, told to Curvas. Accepted, in the tutorial: a
  path changed in one step for another one with the same order of straights and bends moves holes and cutouts, Valid.
- L-T7.15 (fourth pass of gentle-ai-verify, on 61efa48): the section moved is right on both versions, straight pieces have
  no difference; on paths of 4 decimals 1 false error of 272 and of 3 decimals 17: the faces of the piece were still told
  with 1e-6. They go now by what the joints of a path may have, and the distances by how far its runs are from square
  (BentAxis.slack), 1e-3 mm on an exact path. App.Rotation(a, b) in main, measured by Curvas: never not a number with the
  directions profile_chain.overlap, the trims and the miters give it (0 of 100000 to 160000): nothing to change there.
- L-T7.16 (last pass of gentle-ai-verify, on 077dbf9): nothing blocking. Rounded paths of 4 and 3 decimals: 544 cutouts and
  544 holes right on stable and weekly, no false error; legs 2 and 4 mm apart never taken one for the other. 587 tests of
  the affected modules pass on 1.1.4, weekly and 26.3. Ready to merge as PR #253.
- L-T7.14 (user decision, through the Orquestador: "Válido, con aviso"; it replaces the part of L-T7.11 on patterns): when
  some holes of a pattern on a straight piece cut and others do not (past the end, off across, over a miter, a cut or
  another hole), the piece stays valid and a warning says which ones do not cut. When none cuts, or a single hole cuts
  nothing: error that says what to check. The warning goes the way of those Drill Hole has now ("check the hole") and in
  the panel while it is open; once per change, not at every recompute, and no pop-up. Holes half over an edge stay valid
  without a warning. On bent pieces a pattern past its straight or bend stays an error, as in T7d.
- L-T7.17 (the PR of L-T7.11 and L-T7.14, branch fix/holes-that-cut-nothing): each hole of a pattern is told apart with one
  boolean for all (extruded_cutout.idle_tools); the warning is a second line of ReferenceWarning. 2166 random holes against
  a boolean each, 0 misjudged, and the 331 valid objects as before. 200 holes take 1 to 1.5 s more per recompute. With One
  wall a hole that keeps less than about a tenth of its diameter on the piece drilled nothing before too: now it says so.
- L-T7.18 (gentle-ai-verify of L-T7.17, on f6046d7): a false warning, fixed: a blind hole (Distance) all inside the
  material is left whole by generalFuse, which then gives no parts of it, and it was told as cutting nothing. RED: 6 of 12
  named, 3 cut nothing; 72 patterns of blind holes on tubes and an angle told now as by a boolean each.
- L-T7.19 (the rest of that pass): on f6046d7, 617 holes of documents saved with v1.17.4 gave no false error and no
  difference in shape or length. Found by its arithmetic and fixed: what a small hole takes off was compared with the
  volume of the piece, so a hole of 1 mm in a solid bar of 12 m was an error; it is told on the hole itself now
  (IDLE_VOLUME, 1e-5 mm3). Two counts it doubted, One wall over older holes that overlap, are right: 7897 random holes on
  1.1.4 and 26.3, tubes, an angle and a UPE, mirrored too, over older holes and over each other, every cut type, each
  against a boolean of its own tool: 0 misjudged.
- L-T7.20 (last pass of gentle-ai-verify, on 177a878, FreeCAD 26.3): 2700 objects of documents saved with v1.17.4, 7607
  holes, and 588 on bent pieces, 1109 holes: no false error, no false warning, none missed, the right places named, no
  difference in shape or length with main. Two false warnings or errors of the same check were found and fixed before
  (L-T7.18, L-T7.19). 597 tests of the affected modules pass on 1.1.4, 26.3 and weekly.
- L-T7e.1 (Populate IDs time, on b69870c; seconds for 400 pieces in 26.3 / 1.1.4). One cause: cut_moments, a boolean per
  bent piece with cuts, over 80% of the time. Straight pieces and bent ones without cuts take 0.6 to 2.4 s, and comparing
  each piece with all the groups about 1 s: nothing to change there. Bent tube with a hole: 16.6 / 27.9 all different,
  18.3 / 27.2 all equal, 18.8 / 33.6 equal but for the place of the hole. Round pipe with a hole in its bend: 131 / 177
  and 49.7 / 59.8.
  - A, done: measure only what a piece of the same family, material, size and bends is compared by. All different: 1.2 / 1.0
    the tube and 1.0 / 0.9 the pipe; the rest as before. Real cutouts on bent tubes, all different: 19.4 to 1.3 in 26.3
    and 31.3 to 1.2 in 1.1.4. The rule does not change, so the IDs do not either.
  - B, discarded by the Orquestador: before the boolean, take as equal two finished pieces whose vertices and edges are
    within 0.0001 mm. All equal: 4.4 / 3.5 the tube and 17 / 19 the pipe; but 27.9 / 39.7 with the hole in another place, and
    a second rule to keep.
- L-T7e.2 (gentle-ai-verify on c00d35a): the same groups, order and warnings as main on 2840 lists in 26.3. One difference,
  accepted by the Orquestador: OCC gives no shape for the boolean of some sound pieces (1 of 52 holes at random: diameter 1
  at a vertex of the face), and that stopped Populate IDs with "Null shape", without a name or an ID. Now it only does when
  another piece matches that one. After it, on branch fix/populate-ids-unmeasured: the piece is named once on the
  console, with the reason, is of no group and has an ID of its own, and the others are grouped as if it was not there.
  The BOM and the cut list do not measure cuts.
- L-T7e.3 (gentle-ai-verify on b6e6688): OCC may also give a solid without volume (19 of 333 holes of 1 mm at a vertex, and
  12 without a shape), which stopped the numbering with "float division by zero"; it is one more piece that cannot be
  measured now. 1500 random lists right on 26.3 and 1.1.4. Left: for such holes OCC can also give an absurd solid (50014 mm3
  for a hole of 1 mm), as before.
- L63 (2026-12-27, PR #264, merged as 43a717a): an Extend / Cut of a bent piece moved to its other leg, Valid, when it was
  edited to another beam or its target was turned; found by the second verifier of T6b, confirmed in main (#249) by the
  session of E2. A first fix that took the other end by itself when its own could not reach was refused by a verifier with
  six wrong pieces. Rule now: a trim holds the end it cuts (KeepEnd) from the moment it is made, also those saved on Auto
  once opened, and only Flip side changes it; else an error. Last verifier: 774 moves of the target and 378 panel sessions
  right, 93 saved documents without a change. Known limits, accepted by the user, only in documents saved on Auto by main
  between #249 and #264 and wrong there too; no release has them, so no migration. F1: two trims on Auto of one leg of a U
  up to the same beam, saved and opened: the upper one stays on Auto, and with the beam leaned 6 degrees it cuts the other
  leg too, Valid (1714.2 mm for 1664.2). F2: the lower trim cuts B and the upper one, on Auto, cuts A; the target of the
  upper one goes out of reach (error), the gap of the lower one changes, saved and opened; with a target back in front of B
  it cuts B, Valid, and A loses its cut. Way out of both: delete the upper trim and make it again.
- L64 (T6b, second gentle-ai-verify on 72f33c9 and its fixes): a trim that cannot do what it was made for is an error
  (_check_end, _check_notch), told before its shape is set: the end finishes on the target at its gap, no other trim cuts
  it there already, and the part a Notch keeps is out of the target. A bar across more than two legs is refused by Notch.
  An end that is on its target already is taken. The face of a bent target goes by the source object of its path too:
  another sketch is an error, a line deleted beside the path is not. FreeCAD renaming a face while objects are recomputed
  one by one is no new choice of the user, for straight targets too. Native review approved, its four notes settled.
- L65 (T6b, third gentle-ai-verify, on ff08816; stopped by the brake rule and decided with the Orquestador): 512 changes of
  the target, 310 holes and cutouts over and under, 278 rounded paths and 345 records of straight pieces right, but two
  wrong pieces stay Valid. B1: a straight bar to a WHOLE bent target jumps to the other leg when the legs move apart
  (0 to 300 becomes 20 to 320), KeepEnd set or not; by a face it follows. B2: a trim in error because the run of its face is
  gone is Valid on another face after redo, or saved and opened: the face remembered is not in the document. Decision:
  Extend / Cut to a bent piece takes a flat face only, by panel and script; whole is refused with what to pick (main refuses
  every bent target today; it can be widened later). What picked a face or a leg of a whole target goes away. The run and
  place of the face are kept in a hidden property of the trim, as PathRuns: opened, undone or redone and not the same, it
  is an error. Notch keeps the whole piece; B1 and B2 are tried there too, and refused where they happen. One more
  verifier, on this only: if the family comes back, #259 stays a draft for the user.
- L66 (T6b after L65, gentle-ai-worker): whole_bent_problem refuses a whole bent target of Extend / Cut; what chose a face
  or a leg is gone and that code is main's again. TargetPlace, a hidden property of the trims to bent targets only, keeps the
  object of the path, the run and place of the face, and the end cut: saved, undone and copied with the trim. A straight bar
  to a leg's face could move to its other end too once the target passed its middle: it holds its end now. B1 and B2 did
  happen in Notch, Valid: an end it had cut and no longer cuts is an error, until the target is back or picked again. RED 11
  failures; GREEN 524 tests on stable and on 26.3. A Notch to a straight target that is bent later keeps no end until its
  first recompute.
- L68 (T6b, fourth and last gentle-ai-verify, on c8f2ef4): the family is back, so #259 stays a DRAFT for the user, with T6c
  behind it (rule of the Orquestador). Right: whole bent targets refused in 13 ways of asking; 21 changes of the target with
  undo, redo, copy, saved and opened; rungs, gaps, holes, cutouts and 4-decimal paths as the welded pieces; 820 records of
  straight pieces identical. Wrong and Valid:
  B1, Notch: a bar notched into the far leg (90 to 300) and then the near leg brought across it (y = 150): it keeps 90 to
  130, cut by the other leg. TargetPlace keeps the end cut, not the leg that cut it.
  B2, Extend / Cut: the line of a straight bar deleted and drawn again from its other end: the trim goes from 90..300 to
  300..400. KeepEnd is the start or the end of the path, and nothing tells that the path turned round.
  Only by hand or narrow: F1, the edges of the target put in Target in reverse; F2, a target that is a Drill Hole at the
  corner of an end, whose section changes. False errors: F3, a drilled target with a new size; F4, the end face of a target
  once that end gets a bevel. Already in main: F5, a bent piece in a Part taken by a path from a script.
  How it could be closed: the end held told by the vertex of the path it is at, not by its direction (B2, and the same for a
  bent body in main); TargetPlace of a Notch with the runs that cut it (B1); face_told with the side, not the direction (F1)
  and the normal of the face too (F2).
- L69 (in main since #264, found with T6c; PR #276, DRAFT): a trimmed bent piece left with one straight edge that runs the
  other way keeps a stub, Valid (30 mm for 170). Letting the trim choose its end again then was refused by gentle-ai-verify:
  bent again, a side chosen with Flip side, one of two trims and the hook of L63 go to the other leg, all right in main
  today. Way out: check the length after leaving a trimmed bent piece straight, or delete the trim and make it again.
- L70 (2026-12-28, end of the night): bent pieces are made, listed, beveled, mitered, trimmed, drilled and cut out in main.
  Open, each in a draft with its question for the user: #276 (L69); #259, bent targets, where a fourth verifier still found two wrong
  Valid pieces after later changes (a Notch when another leg comes across the bar; a trim when the line of its bar is drawn
  again from the other end); #275, Notch of a bent piece, on top of it; #272, the slot of an extended beveled end of a
  straight piece, whose fix moves holes of saved documents. The logs L64 to L68 are in the branch of #259. The root of
  what is left is one: KeepEnd names the start or the end of the path, and changes side when the path runs the other way. In
  main it moves, Valid: the trim of a U to its other leg with Reverse Wire of a Draft wire, and a straight trim with a side
  chosen when its line is drawn again from the other end (on Auto it stays right). Telling the end by its point on the path
  would close them; it changes saved documents with a side chosen, so the user decides.
- L-T7e.10 (2026-12-28, design of the describe part of T7e; branch feat/describe-bent, on main without T6b, which touches
  describe.py too: Curvas joins them). From the Orquestador: what is None today gets a value only where it is clear on a
  bent piece, else it stays None and is documented; no name or type of what describe returns changes, MaxFCAgent uses it.
  So, for a face, edge or vertex of a bent piece, told in the run it is in, laid out as a straight bar (bent_axis): "role",
  "end", "side", "layer", "wall" and "nearest_end" as on a straight piece; a curved face of a bend stays None with its
  reason, and so does what lies over several runs. New keys, on bent pieces only: "run" (its order from end A and whether
  it is "straight" or "bend") and "distance" (mm from end A on the neutral axis, bevels and miters not counted) on the
  subelement and on each hole and cutout of the piece. "axes", "start", "end" and "path" of the piece stay None.
- L-T7e.11 (describe on bent pieces, gentle-ai-worker): 26 tests, RED before; 336 of the affected modules on 1.1.4, 26.3 and
  weekly. Straight pieces, before and after: 18365 json outputs of 242 pieces, 0 differences. The curved inner and outer
  sides of a bend are clear and told as the side of the section they are swept from. None: an element over several runs,
  "run" where two meet, the ends of a closed piece, a piece in error. 0.06 s more per call with a subelement.
- L-T7e.12 (native review of b5deb0b, review-586d1c5f2c9f79e3, approved, with three notes): an element was told by a path
  changed since the last recompute, and a cutout by a sketch changed since. Both are None now, and the reason of an element
  names what changed. The changelog no longer says that a hole or cutout has a reason.
- L-T7e.13 (gentle-ai-verify of b5deb0b, 26.3 and a smaller pass on 1.1.4): 28554 calls on 665 straight pieces, 0
  differences; the new values right on every face, hole and cutout measured. One blocker, the piece not recomputed, fixed in
  L-T7e.12 and checked with its cases on both. Left: a face of a ring of two half circles has no run, with the reason of
  several runs, though it is in one. Measured, a call takes about 0.1 s more with a subelement on a piece with 5 holes.
- L-T7.21 (2026-12-28, found by the worker of describe, on main 6ca51f6, 1.1.4 and 26.3): a hole over a trim, a cutout or
  another hole, also on a STRAIGHT piece, moved or went into error once a bevel was set: what a boolean makes has names of
  FreeCAD, which gives the face the hole links to another one as it recomputes; the hole took that for a pick of the user,
  with a vertex number that was another corner by then. A bar of 400 cut at 380: one hole Valid 300 mm away, for good, the
  other in error; over another hole of a bent piece 7 of 10 in error. As #257, for what comes from a boolean. FreeCAD
  renames while the document recomputes and the user does not: DrillHole.onChanged then keeps the reference and writes the
  new name in ReferenceName. Branch fix/hole-keeps-its-face.
- L-T7.22 (native review of L-T7.21, review-45cc19484fd0937d, approved): of its three notes R3-003 was a real case: with the
  pieces recomputed one by one the document does not say it recomputes; the piece under the hole does. Tests added for it,
  for a cutout under the hole and for another length. Seen on the way, as before and not of holes: a cutout on a straight
  profile loses its own face when a bevel is set and taken away, and is in error with its last shape.
- L-T7.23 (independent verification of ca8d5c5, with origin/main right in B1 to B3). B1, a pick ignored: after a rename the
  hole kept the numbers it was made with, of another corner or face by then, and picking that one changed nothing. B4, a
  hole on a plain bar in error at 15 after bevels 20 and 0, saved and opened after each: the link had drifted. At bevel 20
  FreeCAD left it at Face3, by then the end of the bar, though the hole went by its plane; from there it followed the end,
  Face10, and on opening made it Face3 again without telling onChanged, which counted as a pick. One cause: what was stored
  was not where the hole was measured from. DrillHole._keep_names now writes the names the face and the vertex have when
  they are found, in baseObject, ReferenceVertex and ReferenceName, on straight and bent pieces; a property with an
  expression is left as it is, and so is a hole that warns. The panel takes the new names unless another one was picked
  since, and Cancel without undo puts back the reference with its names. Before, it did not open on a bar whose link had
  drifted. B2 (another face set by another object or an observer, the vertex keeping its name) was right since bf95cb8:
  the observer test fails on ca8d5c5 in 3 of 3 cases, on 1.1.4 and 26.3, and passes on fcf3bc4. After a recompute the hole
  is not Touched and a second one recomputes nothing; undo and redo of the bevel, with the recompute in the transaction
  or after it, leave it in place; its label and the hidden base stay.
  RED on fcf3bc4: 41 failed cases on 26.3 and 43 on 1.1.4, before the bent one, which fails too. GREEN: the 11 modules
  of drill holes, 273 tests each on 1.1.4, 26.3 and weekly.
  Correction of L-T7.21, measured on 6ca51f6, 1.1.4 and 26.3 (bar of 400 cut at 380, holes from (0,-20,20) and (0,20,20) at
  40/9, bevel 20, 0, 20, 0): not "for good". At 20 one hole is in error and the other Valid at 340; at 0 both are Valid
  at 40 again, and the same the second time. What is so: a document saved with the hole moved keeps it there from now on,
  also when the bevel is taken away (B3, left to the user); so does one saved in error on a plain bar, in most cases.
  Left: a face set by an observer of the Shape of the very piece the hole links, while that piece is being recomputed, is
  still taken for a rename of FreeCAD (origin/main takes it as a pick). A document of v1.17.4 opens with its old names until
  the hole is recomputed: a pick before that of the corner with the old number is not seen.
- L-T7.24 (373f4c9, main 388f0b3 merged: native review approved, review-ac7de3459591032e; 613 tests on each of 1.1.4, 26.3
  and weekly; second gentle-ai-verify on 1.1.4 and 26.3). B1, B2 and B4 fixed; no fresh straight piece, sound document of
  v1.17.4, bent piece, tube or tab that is right in main is wrong here, of what was run: 7 of 16 kinds of straight piece
  and 7 of 10 of document (not a hole under a trim, nor most changes over a plain trim). Right in main only, left for the
  user with the PR: a hole over a miter and another hole with an expression on ReferenceVertex that changes together with
  the bevel (both fail at 20 and 10; at 0 main recovers and this stays in error); a script that sets only
  ReferenceVertex in the very recompute that renames, to the number already stored; a hole in error for another reason (the
  height of the profile changed), which main brings back with a bevel set and taken away. PR #274 stays a draft: the user decides.
- L-T7.25 (26.3, main 388f0b3): holes and cutouts over the new straight Extend / Cut (#270) and over a trimmed bent piece,
  with the target, the gap, KeepEnd (straight), bevels and offsets changed: none in a wrong place. A cutout of a straight
  piece left outside it by the trim stays Valid and cuts nothing, without a warning, as before: for the user.
  T6b (#259) and T6c (#275) are drafts: not checked.
- L-T7.26 (2026-12-28, the user, through the Orquestador): PR #274 is approved. Accepted as a limit: a hole over a miter and
  another hole whose ReferenceVertex has an expression that changes together with the bevel stays in error. No migration:
  the user has no real project with a trim, holes and a bevel at once. The changelog says how to check a project.
- L-T7.27 (2026-12-28, the user, through the Orquestador: "Un cutout de una pieza recta que no corta nada: mismo criterio
  que los agujeros. Decidido por Max: 'que avise'. Aviso y pieza válida, no error; en patrones, cuáles no cortan.
  Documentos de v1.17.4: ningún aviso falso ni cambio de forma."). Design, branch feat/cutouts-that-cut-nothing: a Cutout /
  Hole of a straight piece whose sketch, or some copies of whose pattern, take nothing off it stays Valid with the shape it
  has today and warns, as a drill hole does with a pattern: a read-only text property, the report view once per change, and
  its panel, naming the piece and the copies that cut nothing by their distance from the sketch. No warning for an empty
  sketch or one with no closed outline, still being drawn, nor when only some outlines of one copy miss. Bent pieces keep
  their error. The warning goes away as soon as it cuts again.
- L-T7.28 (L-T7.27 built, not finished: see Open): ExtrudedCutout warns in CutoutWarning, a read-only text it gets when made or
  opened, and stays Valid; the panel shows it after the warning of the face. _warn, idle_tools and the text of the places
  (idle_text, IDLE_LISTED) are now one for cutouts and drill holes. Drill holes and Interlock pieces do not get the property. An
  error takes the warning away. Tests: RED on 1.1.4, 21 tests, 27 failures and 3 errors counting subtests (a few of them of
  the tests themselves, corrected); GREEN 395 tests of 31 modules on 1.1.4 and 26.3, 446 with test_bent_cutouts on weekly,
  and its 51 on 1.1.4. Not run: test_bent_cutouts on 26.3, and test_describe, test_tape_length, test_extend_cut_side,
  test_profile_chain and test_drill_hole_panel on any. Four assertions of test_cutout_pattern_panel changed: what they said
  nothing of cuts nothing. Cost of a pattern of 50 on 1.1.4: One wall 2.16 to 2.64 s, Through All 0.38 to 0.86 s; a plain
  cutout that cuts takes no boolean more. 300 random cutouts before and after, on 1.1.4 and 26.3: 0 differences in shape,
  length or state.
  Open: against a boolean of its own for each copy, 5 of the 264 checked differ, the same on both versions: three are sketches
  that cross themselves, and two are ordinary patterns with Distance over an older cutout, one of circles, told as idle where
  their own boolean cuts. They look like false warnings, cause not found; idle_tools is shared, so drill holes may have them.
  Limit, as before: a trim that shortens a straight piece by more may lose the name of the face (seen at 240 of 300 mm, not at
  270), and the cutout is then in error, "no longer has the face", not warned.
- L-T7.29 (the false warnings of L-T7.28, found and fixed): idle_tools fuses all the tools with the piece in one boolean; with
  copies that overlap or touch, OCC may leave one whole that cuts (2630 random patterns on a plate: 1; over cutouts of real
  profiles: 2 in 264). Drill holes use it too, in main since #269: two holes of a pattern could be named, or in error,
  wrongly. Now a tool is named only when its own boolean says so too, or when it is out of the box of the piece, which needs
  none. Nothing is said over a piece or of a tool that is not a valid solid (a sketch that crosses itself).
- L-T7.30 (native review of 7735490, review-d805cfaef40e41e9, approved with two notes, and 728 tests on 26.3 and weekly with
  one failure): the check of the warning runs once the shape is set, and one that fails leaves the cut as it is, without a
  warning; a sketch swept along its own plane, whose tool is flat, is told again: from how it lies, and only when the cut
  took nothing, since the booleans of OCC on a flat solid give any volume.
- L-T7.31 (gentle-ai-verify of 7735490, before L-T7.30: nothing blocks). By points sampled in each copy and a boolean of its
  own, 738 cutouts with 2575 copies on 1.1.4 and 26.3: 0 false, 0 missing. The same shape, length, angles and state as
  main in 594; 4 documents of v1.17.4 with 68 cutouts right on both. Drill holes: one change against main, where main was
  wrong ("none of the 14 holes drills", and 4 did). Pattern of 50: One wall 2.11 to 2.30 s, Through All 0.87 to 1.36 s.
- L71 (2026-12-28, the Orquestador, for L69): do not look for the tip any more, ask. Three tries that followed or told it, PRs #276,
  #282 and #288, each left some piece cut wrong that main cuts right, and were closed. "El recorte de una curvada recuerda solo
  cuantos tramos tenia su recorrido; si pasa a ser recta (o de recta a curvada), queda en ERROR, conserva la forma y pide confirmar
  el lado. Confirmar es Flip side, abrir el panel y OK, o elegir KeepEnd. Si el recorrido vuelve a como era, se recupera solo. Nunca
  elige una punta ni toca KeepEnd." An error too many in a rare sequence is accepted; a Valid piece of 30 for 170 is not. One try.
- L72 (L71 done, PR fix/bent-straight-asks): CutPath, "Bent" or "Straight", written by the first recompute of a bent piece and from
  then on only by the user, in the undo step of the panel or of KeepEnd. RED on main, GREEN on 1.1.4 and 26.3. Limits: a line drawn
  again from its other end, a reversed wire, a piece straight since its first cut and bent later.
- L73 (2026-12-28, the Orquestador): a piece cut while straight and bent later asks too. Measured on main, 120 cases a version: on Auto
  and Start it keeps the tip; with End an L is an error and a U is cut at its other leg, Valid, 20 of 20, of the same length when
  the legs are equal, so no list tells. "Los recortes hechos con main sobre piezas que ya eran curvadas tampoco tienen la
  anotacion; esos no pueden dar error". They are told for certain: every recompute of an Extend / Cut on a bent piece keeps
  BentMiters, since the first version that made one (639fab8); one cut while straight has none. One already bent and recomputed by
  main, cut at the other leg, has it, and is not told.
- L74 (native review and gentle-ai-verify on L73, before its verdict; one rule for all, chosen_path): without CutPath, a cut with
  BentMiters had its side chosen on a bent path and one without it on a straight one, so a cut of main left straight at once asks
  too. A cut always on Auto has no side chosen and never asks, bent or put back. The kind is written before the error, so a
  confirmation cancelled or undone asks again. What a trim kept while bent no longer sets KeepEnd on opening once its piece is
  straight (30 for 170, in main too). The panel opens with the piece OK leaves, not with the last shape.
- L75 (gentle-ai-verify on 84d658c, the one pass on the whole): cuts of main on bent pieces never ask nor change (17 kinds of document,
  and 76 saved cuts recomputed), born straight and bent later asks 480 of 480 times and can always be confirmed, straight pieces as in
  main; 670 random steps without a difference. One case left, a wrong part that is Valid in main too,
  accepted as a limit by the Orquestador (2026-12-28). The exact sequence, with Undo on and the recompute after each step out of it:
  1. a straight piece is cut with KeepEnd End; 2. KeepEnd is set to Auto, or Flip side pressed twice; 3. its path is made a U: Valid,
  on Auto; 4. two Undo: it is straight, with End, and asks although it is as it was; 5. it is made a U again: Valid, cut at its other
  leg, of the right length when the legs are equal. Cause: the recompute of step 3 writes BentMiters out of the undo step, and it
  stays. Way out: look at the piece, and Flip side. A third value of CutPath for Auto would close it; not tried.
- L76 (T6b, 2026-12-28; the plan of a Notch that remembers its leg, tried in local branch wip/259-notch-record, is replaced by this).
  Design of #259 and #275, approved by the Orquestador, for 1.19.0 and in draft until told. The 28 faults of L59, L64, L65, L68 and L63
  read against the code: 7 are worked out again at each recompute; 10 had a record, obeyed, told by something that changes (number
  of a face, order of the edges, a line drawn again, a new section); 2 had none saved; 9 are a wrong first answer or a result nobody
  checked. And a recompute rewrites the record at every success (_keep_target_face). So:
  1. What is cut, and where, is kept when the user chooses it; a recompute only checks it, never chooses nor rewrites it. Not the same:
     error, last shape kept, asks to check; back as it was, it recovers. Only the user changes the record, in the undo step.
  2. It is told by what plain edits do not change. No number, point nor distance.
  3. The checks of the result stay; each of the 9 needs its own, and without one that combination is refused.
  Conditions: one record and one check, extending CutPath of L72 to L74; only when the piece or the target is bent, straight to
  straight keeps and changes nothing (0 differences in the documents of v1.17.4); trims already saved on bent pieces go on as in L73,
  without false errors; the errors too many are measured (target moved a little, gap, section, length must not ask) and given with the
  number of Valid pieces cut wrong, which has to be 0; the 28 as tests, RED first, with their group; one pass of the verifier; a
  fault of a new class stops the work.
- L77 (measured on 1.1.4 and 26.3, the same in both): the name of a sketch line (getElementMappedName up to the first ";", g2) holds
  when another line is deleted, added or split, its end moved, a dimension set, its corner rounded, undone, redone, saved and opened;
  the edge number does not. Two traps: a line deleted and drawn again in one step keeps its name also when it runs the other way; and
  the last line deleted, saved and opened gives its name to the next one drawn (the last leg and its arc both, in 4 of 24 orders of
  drawing). Draft wires, Part lines, Part features and the edges of a solid have no names. So a leg is told by its line and the arc
  it is joined to, its tip by being the free end, a side by the inside or the outside of the bend; at a 180 degree bend the side
  it is cut from counts too. A path without names is the same while it is moved as a whole; any change of its lines asks.
- L78 (tests/test_bent_record.py, 80 tests, 18 RED, the same on 1.1.4 and 26.3): of the 28 faults 7 are RED today (8, 22, 24, 25, 26,
  27 and the class of 22 in two more shapes), 2 are limits, the rest held by a test. Both cases of the Orquestador: a rounded corner
  holds; the last leg and its arc drawn again with both names is Valid on the new leg. 252 plain edits: 232 right, 4 Valid and wrong
  (a hole at a corner of the target, another height), 16 in error, 12 of them one edit (a drilled target made narrower, 12 of 34).
- L79 (a Valid piece cut wrong that no class explains; told to the Orquestador, work stopped until the answer): a trim whose target is a
  piece in error stays Valid with its old length. It is in main with every piece straight, Extend / Cut and Notch, 1.1.4 and 26.3:
  FreeCAD does not recompute what depends on an object in error, and leaves it Up-to-date. The piece in error is shown as such.
- L80 (the Orquestador on L78 and L79: write the fix; both questions yes). L79 goes apart, for the user and 1.19.0, nothing of it here.
  Its shortest sequence, on 1.1.4 and 26.3, in main 74d4937, every piece straight: 1. a tube 40x40x3 along Y; a Drill Hole of 6 mm on
  its top face, 17 mm across from a corner; 2. a tube 30x30x3 along X cut with Extend / Cut to the near face of the drilled one, or
  notched to it: it ends at -20; 3. the first tube set to 20x20 (or the hole moved off it): the Drill Hole is in error, "there is
  nothing of ... to drill there", Touched and Invalid; 4. the trim is Valid, Up-to-date, still ends at -20, for -10. FreeCAD skips
  what depends on an object in error and does not mark it.
- L81 (KeepEnd on Auto on a bent piece, measured). The panel never leaves it: 0 of 1004 trims of a bent piece it accepted (new, Apply,
  edit, gap, another target, Cancel, up to three Flip side, undo on and off). Set by hand it goes on choosing: a limit, to be said in the
  help of KeepEnd. But there is a way without a hand: a trim made on a STRAIGHT piece is on Auto, and stays so when the piece is
  bent. Bent, it cuts the right leg (160 of 160); then the target leaned by 2 or 6 degrees moves the cut to the other leg, Valid, in
  64 of 128, on 1.1.4 and 26.3, in main too. Saved and opened it is held again (keep_saved_end).
- L82 (feat/extend-cut-ignores-openings of E2, read at b911806): it changes where a trim to a WHOLE target ends (_crossed_face, the profile
  without its openings). A bent target takes a picked face only, so the 4 wrong pieces and the 12 errors of L78 are not of that code. Its
  idea serves here: the face told on the profile of the target without its openings, whose faces no hole reorders nor adds to.
