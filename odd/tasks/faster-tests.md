# Faster test runs: measure, select by change, run the full suite on CI
A local full native suite takes ~45 min in 2 shards (CI: ~10 min in 5+4 shards). This feature measures per-test time,
runs only the test modules a change reaches, documents the local/CI split and speeds up the slowest tests.
Branch ci/faster-tests (worktree ../MaxProFrame-fast-tests). Delivery: ask-on-risk; push, PR and merge stay the
user's decisions.

## Specs
- S1 Local/CI split (L1, measure 1 of L2): "En local, correr solo los módulos afectados mientras trabajo ... La suite
  completa se corre en CI, con un push de la rama y un PR en borrador." -> docs/local-freecad-testing.md says how.
- S2 Durations (L2 measure 2): "Medir qué tests son los lentos. Hoy `ci/run_tests.py` no muestra cuánto tarda cada
  test." -> every native run writes each test's duration to its reports directory and lists the slowest tests and
  modules in its output; CI keeps them as an artifact.
- S3 Selection by change (L2 measure 3): "Seleccionar los tests según el cambio: a partir de los archivos tocados,
  sacar qué módulos de test los importan y correr solo esos." -> a documented run_tests.py option runs only the test
  modules whose imports reach a changed file (relative to a base ref), with a safe fallback to the full suite when a
  change cannot be mapped (runner, macro, resources, helpers outside the graph).
- S4 Shared setup (L2 measure 4): "Ahorrar preparación repetida: los tests que arman el mismo documento en cada
  `setUp` lo podrían armar una vez por clase, en `setUpClass`. Esto conviene hacerlo recién después del punto 2" ->
  after S2 data, speed up the slowest tests or modules without weakening what they assert.

## Tasks
- F1 [S2] per-test durations in run-tests.FCMacro / run_tests.py, report + output summary, CI artifact, host tests.
  route=worker (parallel with F2); commit=267b704 [x]
- F2 [S3] change-based module selection (static import graph of tests/ and freecad/), run_tests.py option, multiple
  modules per run, fallback, host tests. route=worker (parallel with F1); commit=11cd0d3 [x]
- F3 [S1, S2, S3] docs: docs/local-freecad-testing.md and docs/ci.md. route=parent; commit=(F3 commit) [x]
- F5 [S2, S3] native review advisories (lineage review-e83fd4470567acf8, approved): `__init__.py` nodes named with
  their `__init__` segment make --affected under-select through package imports (R3-init-package-edges); durations
  lost when a run is killed or crashes: append per test, aggregate at the end (R4-001); host test wall-clock upper
  bound can flake (R3-durations-wallclock-upper-bound); verifier blocker B1 (L5); a repeated selector runs twice
  (FU1). route=worker; commit=6b5998b [x]
- F6 [S2, S3] advisories of the F5 review (lineage review-6434eb4d83f991a8, approved): R3-named-module-no-parent-
  expansion fixed by the parent (a 'pkg.module.Class' string reaches pkg.module; RED/GREEN host 307 OK). Then:
  R3-dedupe-by-test-id (instances sharing an id collapse), R3-readers-glob-literal-gap ('docs/*.md' in one
  literal), R3-real-tree-assertions-pass-on-fallback, R4-jsonl-wiped-by-rerun (crash rerun may reuse the reports
  dir). route=worker; commit=77e01aa, (this commit) [x]
- F4 [S4] speed up the top offenders from the CI durations (L6), without weakening assertions or isolation.
  F4a test_folded_bar_panel + test_drill_hole_panel; F4b interlock / miter-finger / lost-face-probe modules.
  route=2 workers in parallel (disjoint test files); commit=F4a (this commit), F4b 1d207f7
  [x] (CI green, L11)

## Log
- L1 (2026-12-26): "PRegunta, hay manera de hacer mas eficiente la corrida de test, para que no tarde tanto?"
- L2 (2026-12-26): the parent proposed 4 measures (local affected modules + full suite on CI via draft PR; measure
  slow tests; select tests by change; setUpClass after measuring); the user chose "Sí, push y PR en borrador" and then
  wrote: "implementa todas las medidas para mejorar el tiempo".
- L3 (evidence): single local process hit 40 min at 2236/2686 tests; 2 local shards ~16-45 min; CI ~9-10 min.
  Existing: ci/tests/test_shards.py, ci/tests/test_test_selection.py, ci/changed_files.py (CI change planning).
- L4 (F1+F2 evidence): host suite `python3 -m unittest discover -s ci/tests` 295 OK after integration; the parent
  kept the macro's stdout and stderr contracts (summary JSON alone on stdout, stderr empty): the slowest lists go to
  tests.log only. test_policy pin counts updated for the new upload step (3 upload-artifact pins, 10 uses lines).
  Native smoke: `--test test_profile_factory --test test_path_selection_filter` ran 42 tests, durations.json with 2
  modules, stdout.log empty. `--paths freecad/maxproframe/profile_factory.py` selects 150 of 210 modules (static
  coupling profile -> view_restore -> profile_factory): the gain is largest for test, helper and docs changes.
- L5 (F1-F3 verify, gentle-ai-verify on c88e09a): S1 met with a caveat, S2 met (native 2-module run: 30 tests,
  durations.json, stdout.log empty; host suite 295 OK), S3 UNMET - blocker B1: the import graph misses tests that
  reach code or docs without an import statement: test_headless_import (HEADLESS_MODULES imported in a child
  process via "freecad.maxproframe." + name), test_headless_trims (child script imports), test_scripting_doc (runs
  docs/scripting.md; a docs-only change to it selects nothing), test_library_translations (parses module sources by
  path), test_section_asset_guard_callers (an FCStd fixture names freecad.maxproframe.parametric_line). Follow-ups:
  FU1 repeated selectors run twice; FU2 quoted non-ASCII paths fall back (safe); FU3 untracked files force the full
  suite (safe); FU4 addSubTest issubclass outside _guard.
- L6 (CI durations, run 51957963158 on c88e09a, PR #237, all green): stable 1674 s of test time over 2721 tests
  and 210 modules (5 shards 286-441 s); weekly shards 337-532 s. 440 tests over 1 s hold 1034 s (62 %); median
  0.17 s. Top stable modules: test_folded_bar_panel 163 s (116 tests, 1.4 s each), test_drill_hole_panel 103 s (99),
  test_headless_gui_restore 67 s (42 s class fixtures), test_miter_finger_interlock 66 s (19, 3.5 s each),
  test_folded_bar 53 s, test_interlock_panel 52 s (14; one test 16 s), test_extend_cut_lost_face_probes 50 s (10),
  test_folded_geometry 42 s, test_miter_finger_panel 40 s, test_drill_hole_folded_bar 39 s, test_end_miter_folded_bar
  35 s, test_headless_trims 33 s (all fixture). Shards are balanced by test count; the slowest shard varies by
  runner, so duration-weighted sharding is not taken up.
- L7 (F5 evidence, worker): RED 8 failures in test_affected_tests (rules a/c/d, __init__ naming, 4 real-tree
  cases), 2F+1E in test_durations (killed run, no jsonl), 2 in test_test_selection (duplicates, stale jsonl); GREEN
  host suite 306 OK. Real-tree scan: 71 paths, 635 test/path pairs, 0 gaps. Native smoke: --test test_profile_factory
  twice + test_scripting_doc ran 37 distinct tests, durations.json + durations.jsonl (37 lines), stdout.log empty.
  describe.py now selects 157 modules, docs/scripting.md 1, docs/ci.md 0, version.py 208. Parent: CI upload step
  also keeps durations.jsonl.
- L8 (F4b, worker): the six interlock / miter-finger / lost-face modules are slow in runtime geometry, not in test
  setup (at most ~15 %). cProfile, local: Part.Shape.slice under trimmed_profile.miter_planes takes 45.7 of 87 s in
  test_miter_finger_interlock, 40.8 of 65 s in test_extend_cut_lost_face_probes, 23.4 of 36.5 s in
  test_interlock_face_links, 21 of 51 s in test_miter_finger_panel; 429 uncached calls in one module, from
  TrimmedProfile.execute, miter_finger_interlock and describe._trim_treatments. Sharing setup through a reopened
  FCStd was measured (0.12 s against 1.5-2 s) and rejected: it drops the coverage of objects made in the session
  and of their shape naming history. Only change: one fixed 1 s wait now waits for its event (1.58 -> 0.79 s).
  Six modules 330 s before, 340 s and 327 s after: no measurable gain (noise about 5 %). 81 tests OK, also with
  --shuffle-seed 1234. A miter_planes cache is a change to freecad/, outside S4: user decision.
- L9 (F4a, worker, local stable): test_drill_hole_panel 116.1 -> 47.9 s (99 tests OK; shuffle seed 1234 53.5 s OK).
  60 of 119 s was a fixed sleep: self.wait() now fires the panel's pending timers and returns once they are done; the
  debounce test still lets the timer run out by itself. A duplicated language switch per test is gone. Limit: only the
  debounce test still checks the real preview delay. test_folded_bar_panel unchanged (191 s): folded_bar.execute takes
  126 of 196 s, runtime geometry; reopened or merged copies of the bar are not the same state and were rejected.
- L10 (F6 evidence, worker): host suite 310 OK, RED observed for the three fixes. R3-dedupe-by-test-id: only a test
  an earlier selector already produced (same id and attributes) is dropped. R3-readers-glob-literal-gap: a docs glob
  in one literal selects its test. R3-real-tree-assertions-pass-on-fallback: a fallback now fails those tests.
  R4-jsonl-wiped-by-rerun does not hold: the crash rerun writes to its own scratch reports directory
  (crash_diagnosis.py:108-120; checked with a real SIGSEGV and a fake gdb). No change.
- L11 (F4 on CI, run 51964706752 on 3cdfbff, green; against L6): test_drill_hole_panel 103 -> 35 s (stable) and
  103 -> 34 s (weekly). Total test time 1674 -> 1558 s and 1602 -> 1524 s with the same 2721 tests; about 68 s of
  each is this module, the rest is runner noise. Slowest shard 441 -> 331 s and 532 -> 428 s, mostly runner variance.
- L12 (native review of ead88d2..c66e9d2, lineage review-8656fecf9a354fef, approved): one suggestion,
  R3-miter-close-wait-unasserted, applied: the test asserts that the retry ran and drains events before its checks
  (test_miter_finger_panel 21 OK).
