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

## Tasks
- T1 [S1] phase 0 guard: `make_profile` and the Create Profile panel refuse curved edges; tests; CHANGELOG.
  route=inline (headless) + explore for the panel; commit= (pending full suite: a single local run hit its 40 min
  limit at 2236/2686 tests, 0 failures; rerun as 2 shards)
- T2 [S2, S4] bent profile on one circular arc: swept solid, developed length on the centroid axis, reported Length,
  Bend radius/angle properties, A/B gizmo on the arc ends; S1 guard relaxed to circular arcs. route=tbd; commit=
- T3 [S3, S4] tangent chain as one bent piece (default) or one piece per edge; design after exploring the Folded Bar
  model (folded_bar.py, folded_chain.py). route=tbd; commit=
- T4 [S4] cut list, BOM and piece table: developed length, bend radius and angle columns; best-fit nesting groups.
  route=tbd; commit=
- T5 [S7] bevels and End Miter at the ends of a bent profile. route=tbd; commit=
- T6 [S8] trims, Extend Cut and Notch with bent profiles. route=tbd; commit=
- T7 [S9] Drill Hole and Cutout along the curved part. route=tbd; commit=
- T8 [S1-S9] docs (tutorial, README, CHANGELOG), translations, full suite, verify. route=tbd; commit=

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
- L6 (T1 evidence): RED observed: test_profile_factory 2 failures ("ValueError not raised"), panel test
  test_curved_sketch_edges_are_skipped_and_named failed with the panel change stashed. GREEN: test_profile_factory
  37 OK, test_path_selection_filter 8 OK, test_task_panel_edge_properties 42 OK (stable 1.1.4). `is_straight_edge`
  moved from profile_pattern.py to _utils.py (one rule, imported back by profile_pattern). Notice reuses
  label_ignored_selection; es and ru translations added and .qm rebuilt with tools/compile_translations.py.
