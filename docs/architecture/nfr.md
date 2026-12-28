---
title: Non-functional requirements
owner: sclMAX
sources:
  - package.xml
  - pyproject.toml
  - ci/targets.json
  - ci/run_tests.py
  - ci/crash_diagnosis.py
  - .github/workflows/**
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/library_archive.py
  - freecad/maxproframe/file_limits.py
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/parametric_line_panel.py
  - freecad/maxproframe/agent_tools.py
  - tests/test_headless_import.py
  - freecad/maxproframe/create_*_tool.py
verified: 8c47f7fd
status: current
---

# Non-functional requirements

Only what the code and configuration state. MaxProFrame runs inside the user's FreeCAD, so service metrics (SLO,
latency, throughput) do not apply; the open targets are listed as `TBD (owner: sclMAX)`.

## Compatibility

| Area | Target | Measured by | Source |
|---|---|---|---|
| Minimum FreeCAD | 1.1.4 | Blocking CI target `stable` (FreeCAD 1.1.4, Python 3.11, Linux AppImage) | `package.xml` `<freecadmin>`, `ci/targets.json` `stable` |
| Minimum Python | 3.11 | `ci/tests/test_package_metadata.py` (`test_python_minimum_is_3_11`, `test_requires_python_is_3_11`) | `package.xml` `<pythonmin>`, `pyproject.toml` `requires-python`, `[tool.black] target-version` |
| FreeCAD 26.3 | Final release 26.3 (Python 3.13, Linux AppImage), on ready pull requests and `main` | Blocking CI target `26.3` | `ci/targets.json` `26.3` |
| FreeCAD development builds | Informative only: a pinned weekly | CI target `weekly`, `"blocking": false` | `ci/targets.json` `weekly` |
| Windows | Informative only: FreeCAD 1.1.4 portable, push to `main` and dispatch only | CI target `windows`, `"blocking": false`, `"pull_request": false` | `ci/targets.json` `windows` |
| macOS | Not tested automatically | — | `README.md` "Compatibility and testing" |
| Use without the GUI | The scripting modules import and run under `freecadcmd` | `tests/test_headless_import.py` (every module of `HEADLESS_MODULES`), in the native suite of each target | `ff_tools.py:add_command`, [scripting](../scripting.md) |
| Linux | Blocking targets | `ubuntu-24.04` runners | `ci.yml` |
| Languages | English, Spanish, Russian | `.qm` catalogs | `freecad/maxproframe/resources/translations/`, `README.md` "Languages" |
| Document compatibility across add-on versions | TBD (owner: sclMAX) | — | — |

The compatibility policy (pinning, never `latest`, strict version validation) is in
[docs/ci.md: Policy summary](../ci.md#policy-summary).

## Time budgets in CI

These are test-harness budgets, not product targets.

| Budget | Value | Source |
|---|---|---|
| Native suite per shard, stable | 720 s, 6 shards | `ci/targets.json` `stable.timeout`, `stable.shards` |
| Native suite per shard, 26.3 | 900 s, 5 shards | `ci/targets.json` `26.3` |
| Native suite per shard, weekly | 720 s, 5 shards | `ci/targets.json` `weekly` |
| Native suite per shard, Windows | 900 s, 5 shards | `ci/targets.json` `windows` |
| `ci/run_tests.py --timeout` default | 180 s | `ci/run_tests.py:main` |
| Shard job (Linux / Windows) | 20 / 30 min | `ci.yml` job `test` `timeout-minutes` |
| CI policy tests job | 10 min | `ci.yml` job `policy` |
| Format job | 20 min | `ci.yml` job `format` |
| `targets` and `native` gate jobs | 5 min each | `ci.yml` |
| Nightly flakiness job | 355 min | `nightly.yml` job `flakiness` |
| Weekly bump `detect` / `open-pr` | 20 / 10 min | `weekly-bump.yml` |
| Diagnostic gdb rerun of a crashed test | 120 s; a seeded replay 1.5 times the run's timeout, at most 1800 s | `ci/crash_diagnosis.py:RERUN_TIMEOUT`, `seeded_timeout` |
| Failure report and test duration artifacts | kept 7 days | `ci.yml`, `nightly.yml` `retention-days: 7` |

## Limits stated in code

| Limit | Value | Where |
|---|---|---|
| Holes of one Drill Hole pattern | at most 1000 (`MAX_HOLES`); count per side at most 1000 (`MAX_COUNT`) | `drill_hole.py`, raised in `pattern_positions` |
| Cutouts of one Cutout / Hole pattern | at most 1000 (`MAX_CUTOUTS`, `MAX_COUNT`) | `extruded_cutout.py:pattern_offsets` |
| Copies of one Profile Pattern | count at most 10000 (`MAX_COUNT`) | `profile_pattern.py` |
| Interlock count | at most 99 (`MAX_COUNT`); sizes at most 1000 mm (`MAX_SIZE`) | `create_interlock_tool.py` |
| Folded corner radius, clearance, key | at most 1000 mm (`MAX_SIZE`) | `create_folded_bar_tool.py` |
| Library ZIP | at most 4096 members, 64 MiB per member, 256 MiB expanded | `library_archive.py` `MAX_MEMBERS`, `MAX_MEMBER_BYTES`, `MAX_EXPANDED_BYTES` |
| One library JSON file (`library.json`, registry, catalogs) or DXF file | at most 64 MiB (`MAX_FILE_BYTES`, the ZIP member limit), and only a regular file | `file_limits.py:read_bounded_bytes` |
| Section asset `.FCStd` | the member, size and expansion limits of the library ZIP | `section_asset_guard.py:read_section_asset` |
| Sizes one agent call of `find_profiles` returns | 50 unless `limit` says otherwise; `truncated` tells | `agent_tools.py:find_profiles` |
| Field ranges in panels | offsets, depths and pitches at most 1e6 mm | `create_drill_hole_tool.py:MAX_OFFSET`, `create_extruded_cutout_tool.py:MAX_DEPTH`, `create_profile_pattern_tool.py:MAX_PITCH`, `parametric_line_panel.py:VECTOR_LIMIT` |

The reasons for the ZIP, file and section asset limits are in the [threat model](../security/threat-model.md).

## Targets without a source

| Area | Target | Measured by | Source |
|---|---|---|---|
| Recompute time of a typical frame | TBD (owner: sclMAX) | — | — |
| Largest supported model (profiles per document) | TBD (owner: sclMAX) | — | — |
| Workbench activation time | TBD (owner: sclMAX) | — | — |
| Support window for older FreeCAD releases | TBD (owner: sclMAX) | — | — |
| Backups of user libraries | TBD (owner: sclMAX); libraries are user folders | — | — |

## Open questions

- Is there a performance target for recompute of a frame (number of profiles, time), or a model size the add-on
  should handle? (owner: sclMAX)
- How long is FreeCAD 1.1.4 supported, now that it is not the only release CI requires? FreeCAD 26.3 became a second
  blocking target and the minimum stayed at 1.1.4 (`ci/targets.json`, `package.xml` `<freecadmin>`), but nothing says
  when it moves. (owner: sclMAX)
- Must a document saved with a newer MaxProFrame open in an older one, or only the reverse? (owner: sclMAX)
- Is macOS a supported platform or best effort? (owner: sclMAX)
