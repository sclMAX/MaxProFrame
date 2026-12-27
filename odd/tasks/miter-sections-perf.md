# Faster miters: compute a profile section once while its inputs do not change
Every miter recompute slices the profile solid again to get its section (miter_geometry._slice), several times for the
same body. Branch perf/miter-sections (worktree ../MaxProFrame-miter-cache), apart from the test tooling of PR #237.
Delivery: its own PR; push, PR and merge stay the user's decisions.

## Specs
- S1 (L2): the section of a profile is computed once while its inputs do not change: "Guarda la sección mientras el
  perfil no cambie."
- S2 (L2): never a stale section: "una sección vieja daría un corte mal, así que va con tests de invalidación". A
  changed size, length, offset, rotation, path or placement gives the same planes, cuts, angles and errors as a
  computation from scratch.
- S3 (L2): "medición antes y después": seconds and number of slices, on the same tests, before and after.

## Tasks
- P1 [S1, S2, S3] measure, remove the repeated slices, invalidation tests, CHANGELOG. route=worker (context
  backstop); commit=31e4dfb [x] (review, verify and CI passed)
- P2 [S1, S2] keep only the current version of each live profile and release it when the profile or its document goes
  away; tests of L5 and L6. route=worker; commit=000bc26 [x] (review approved, CI green, merged in PR #238)

## Log
- L1 (2026-12-26): "Me gustaria analizar puntos de mejora con respecto a rendimiento."
- L2 (2026-12-26, user choice): "Sí, en una rama y PR aparte (recomendado)": "Guarda la sección mientras el perfil no
  cambie. Riesgo: una sección vieja daría un corte mal, así que va con tests de invalidación, medición antes y
  después, y revisión."
- L3 (evidence, F4b profile of ci/faster-tests, local cProfile): Part.Shape.slice under TrimmedProfile.miter_planes
  takes 45.7 of 87 s in test_miter_finger_interlock, 40.8 of 65 s in test_extend_cut_lost_face_probes, 23.4 of 36.5 s
  in test_interlock_face_links, 21 of 51 s in test_miter_finger_panel; 429 calls of miter_planes in one module.
  Callers: trimmed_profile.py:523 (execute), describe.py:294, miter_finger_interlock.py:357. Each call builds new
  Member objects (_stretch_member); _section_parameter slices once only to test that the section is not empty.
- L4 (P1 evidence, worker, local stable 1.1.4, one run each): test_miter_finger_interlock 89.0 -> 44.1 s (1722 -> 63
  slices), test_extend_cut_lost_face_probes 63.6 -> 28.2 s (2932 -> 219), test_interlock_face_links 38.8 -> 15.2 s
  (858 -> 15): 191.4 -> 87.5 s. A cache of 128 entries in miter_geometry._section_wires, keyed by shape hash, path
  point and tangent, confirmed with isEqual against a shape it keeps alive; callers get copies. RED slice counts, then
  16 new tests OK; mutants of the key, the copies and the bound are caught. Also OK: test_end_miter_geometry 7,
  test_miter_followups_geometry 8, test_miter_after_extend_cut 12, test_miter_finger_panel 21, test_end_miter_preview
  26. Limits: up to 128 profile shapes stay in memory; other FreeCAD versions only through CI.
- L5 (native review of 31e4dfb, lineage review-cddf010b86ea1375, approved): R3-001 no test exercises the isEqual guard;
  R4-001 the comment says closed documents are let go, but closing frees nothing. CI green (run 51966236217).
- L6 (gentle-ai-verify on 31e4dfb): S1, S2, S3 met, same results as ac2eeaf over 21 families, 17 edits, 17 undo and
  redo steps, reopen and twin documents. Medium finding: 128 kept versions of one profile hold 54 MB (400x16 tube) to
  about 850 MB (V-Slot 20x80), also after its document closes. Not accepted by the parent: P2.
- L7 (P2 evidence, worker + parent, local stable 1.1.4): SECTIONS keeps the current shape of each profile with at most
  8 path positions, reused only when isEqual, released by TrimPlacementObserver on a Shape change, a delete or a
  closed document. V-Slot 20x80, 128 resizes: +900 MB -> +18 MB held; after closing, 916 -> 15 MB over empty and no
  shape kept. Slices and times as in P1 (63, 219, 15; 45.2, 27.7, 15.2 s). The End Miter panel builds members too: it
  passes its profiles and installs the observer (parent, RED 4 != 0 slices, GREEN). RED 9 failures and 1 error on P1;
  GREEN test_miter_section_reuse 26, test_end_miter_preview 27, test_observer_lifetime 11, and the miter, notch and
  interlock modules. L5 and L6 closed.
