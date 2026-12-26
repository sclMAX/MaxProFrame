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
  route=worker (parallel with F2); commit=
- F2 [S3] change-based module selection (static import graph of tests/ and freecad/), run_tests.py option, multiple
  modules per run, fallback, host tests. route=worker (parallel with F1); commit=
- F3 [S1, S2, S3] docs: docs/local-freecad-testing.md and docs/ci.md. route=parent; commit=
- F4 [S4] measure a full local run with F1, then speed up the top offenders (shared setup, cheaper language switch).
  route=tbd after data; commit=

## Log
- L1 (2026-12-26): "PRegunta, hay manera de hacer mas eficiente la corrida de test, para que no tarde tanto?"
- L2 (2026-12-26): the parent proposed 4 measures (local affected modules + full suite on CI via draft PR; measure
  slow tests; select tests by change; setUpClass after measuring); the user chose "Sí, push y PR en borrador" and then
  wrote: "implementa todas las medidas para mejorar el tiempo".
- L3 (evidence): single local process hit 40 min at 2236/2686 tests; 2 local shards ~16-45 min; CI ~9-10 min.
  Existing: ci/tests/test_shards.py, ci/tests/test_test_selection.py, ci/changed_files.py (CI change planning).
