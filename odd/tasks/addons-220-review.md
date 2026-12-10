# Address the FreeCAD/Addons#220 review (mnesarco, release 1.16.1)
Fix every finding of the Addons#220 review (M1-M4, L1-L8) on main, then reply on the issue. Branch
fix/addons-220-review (from main d59f47c); work-unit commits; delivery ask-on-risk (chained PRs expected).
Runner: native suite `ci/run_tests.py --freecad-bin <AppRun>` (FreeCAD 1.1.4 AppImage) + Black/isort.

## Specs
Review quotes are verbatim from the comment (L2); user decisions from L3.
- S1 M1: "`eval()` on sub-element names read from the document" in `_utils.py` getShape. "Delete the function, or
  parse with int(sub[len(shape_type):]) / use obj.getSubObject(sub)".
- S2 M2: "Global observers installed at module import, never removed" (folded_bar, trimmed_profile, profile_pattern,
  interlock_highlight). "Install the observers from Initialize() (GUI) or on first use of the relevant object type,
  and remove them on teardown. Do the folding inside the Folded Bar's own execute(), or in an explicit command run
  inside a transaction." Existing user behavior (new pieces followed by Folded Bars) must keep working.
- S3 M3: "custom_profile_cards.py:211-220 parses Document.xml from a user-chosen .FCStd ... with
  xml.etree.ElementTree.fromstring". User decision (L3): "Import opcional + guard" — use defusedxml when installed;
  otherwise reject DOCTYPE/ENTITY before parsing with the stdlib (FreeCAD does not ship defusedxml).
- S4 M4: "The release branch ships development material ... Prune the release branch, for example with a release
  workflow that commits only package.xml, freecad/, README.md, CHANGELOG.md and LICENSE. Host videos as GitHub
  release assets or link them from the README." and "freecad/maxproframe/compile_translations.py is a build tool
  inside the runtime package: move it to tools/."
- S5 L1: "Keep only pyproject.toml with one backend, and delete setup.py, CMakeLists.txt and MANIFEST.in unless the
  CMake path is really used." and "requires-python = ">=3.9" ... Set >=3.11."
- S6 L2: package.xml: raw README url, `<author>`, `<pythonmin>`, `<depend type="internal">` for Sketcher, Part,
  PartDesign, TechDraw; "separate LICENSE-Code / LICENSE-Assets".
- S7 L3: "Pass the untranslated QT_TRANSLATE_NOOP("Workbench", "…") string; FreeCAD translates it for display."
  Prefix the toolbars "Drawing Primitives", "Profiles Group", "Part Primitives". "Settle on one context." User
  decision (L3): "Cambiar con migración" (a one-time toolbar customization reset is accepted).
- S8 L4: remove the Report-view prints on workbench switch (or PrintLog) and the in-class duplicate imports.
- S9 L5: remove the `except ImportError: from PySide2` fallbacks (rule 7).
- S10 L6: preferences path `.../Preferences/Mod/MaxProFrame` with "a one-time migration of existing values" (L3:
  "Cambiar con migración").
- S11 L7: "Document-changing commands should declare AlterDoc, and the panels' helper commands should use ForEdit".
- S12 L8: fix F821 `FreeCADGui` (extruded_cutout.py:614, profile.py:1691), the 3 bare `except:`, B904; "Add ruff and
  bandit -ll to ci.yml so findings like M1 and M3 fail the build."
- S13 Reply on FreeCAD/Addons#220 with what was fixed and released (user publishes / approves).

## Tasks
- T1 [S1,S3,S8,S9,S12 F821/E722] Delete dead getShape/getSubShape; Document.xml guard (defusedxml optional, reject
  DOCTYPE/ENTITY); init_gui prints/imports; PySide2 fallbacks; FreeCADGui NameError; bare except. route=inline; RED NameError x2 + missing safe_xml, GREEN test_untrusted_xml 4,
  test_view_provider_edit 2, custom_profile_cards 9, windows_asset_path_probes 6, extend_cut_panel 46, library_help 9 [x]
- T2 [S12] Remaining ruff findings (B904, B007, B023, B020, B018) + ruff and `bandit -ll` in CI. route=gentle-ai-worker (main worktree, after T3); af78ed1, see L10 [x]
- T3 [S5,S6] Packaging: drop setup.py, MANIFEST.in, poetry.lock, [tool.poetry], CMakeLists.txt (+2 tests);
  requires-python >=3.11; package.xml readme raw url, author, pythonmin, internal depends; LICENSE-Code +
  LICENSE-Assets. route=gentle-ai-worker (main worktree); see L8 [x]
- T4 [S4] Release-branch build tool (local, no push, no workflow: ci-policy S6), compile_translations.py to tools/,
  README links that work on the pruned branch, docs. Risk item 5. route=gentle-ai-worker (worktree); 2f4fdf1 + a35cb6b on
  fix/addons-220-release-branch, see L7-L9 [x]
- T5 [S7] Untranslated prefixed toolbar/menu identifiers; one translation context; .ts/.qm updated. route=inline,
  after T1-T4 and T8 are merged (touches most modules) [ ]
- T6 [S10] Preferences path Mod/MaxProFrame with one-time migration. Risk item 1. route=gentle-ai-worker (worktree ../MaxProFrame-prefs); 02ebff9 + 8567883 [x]
- T7 [S11] CmdType on the 21 commands (AlterDoc / ForEdit). route=gentle-ai-worker (worktree ../MaxProFrame-prefs); 784309b [x]
- T8 [S2] Observer lifetime: no import-time install, owner-tied removal, Folded Bar folding not a cross-document
  side effect of recompute. Risk item 4. route=gentle-ai-worker (worktree) [ ]
- T10 [S4] Review advisory follow-ups of the merge (L11, L12): R2-001 tool module load visible, R2-002/R3-001 scope
  regex documented + compile_translations reference check, R3-002 README main URLs map to existing files, R3-003
  subprocess test of `python3 tools/compile_translations.py`. route=gentle-ai-worker (main worktree); 2cf4396 [x]
- T9 [S13] CHANGELOG, full suite, PRs, reply draft for Addons#220 (publishing is the user's call). route=inline [ ]

## Log
- L1 2026-12-10 user: forwarded the Addons#220 review email by mnesarco (full text in the issue
  https://github.com/FreeCAD/Addons/issues/220, "Review: MaxProFrame (release branch)").
- L2 2026-12-10 review source: FreeCAD/Addons#220 comment by mnesarco, reviewed release at 4373bca (1.16.1).
- L3 2026-12-10 user decisions: scope "Todo el review"; M3 "Import opcional + guard"; L3/L6 "Cambiar con migración".
- L4 2026-12-10 user decisions: asset license "LGPL-3.0-only también (Recomendado)" (separate LICENSE-Code and
  LICENSE-Assets, both LGPL-3.0-only; inherited FrameForge icons cannot be relicensed); author "Solo vos".
- L5 Exploration (explorer task mxhzc5w7): all findings confirmed. No workflow touches `release`; it is updated by
  hand and odd/tasks/ci-policy.md S6 forbids automatic releases, so S4 is a local tool the user runs, not a workflow.
  Observers: documents restore proxies without Initialize(), so only interlock_highlight (GUI) can move there.
  ruff F821,E722,B,S307: 39 (B904 17, B007 12, E722 3, S307 2, F821 2, B023/B020/B018 1). bandit -ll: 5 Medium.
  docs/video: gif 2.1 MB, mp4 2.2 MB. Suite: 185 native test files.
- L6 2026-12-10 T1 dc0eef4 + a66e2f1. Native review (risk, reliability) approved, lineage review-4d79f88fa8b76987;
  advisory UTF-16/32 bypass of the byte-regex guard fixed in a66e2f1 (expat declaration handlers), RED observed
  (ValueError not raised for utf-16). Context backstop reached: T2/T3/T6/T7 delegated.
- L7 2026-12-10 T4 2f4fdf1 on fix/addons-220-release-branch (worker; workers cannot commit, parent commits).
  ci/tests 226 OK; native test_compile_translations 4 OK. Native review (risk, readability, reliability) approved,
  lineage review-8daed818164a9159; advisory to fold in: listing printed before refusals, diverged-branch and other
  refusal tests missing, flaky index-bytes snapshot, full sha in tag hint, nosec note on package.xml parse.
  Slice boundary: this branch alone is 607 authored lines (past ~400) -> its own PR when publishing.
- L8 2026-12-10 T4 verifier (mxhzvkpb): all 6 checks pass (pruned tree loads as an addon from Mod/, parent 4373bca
  fast-forward, refusals keep refs, no workflow). T3 worker edits + parent `git rm` of setup.py, MANIFEST.in,
  poetry.lock, CMakeLists.txt, LICENSE; README license links -> LICENSE-Code/LICENSE-Assets. ci/tests OK (RED 11 fails
  before), native cutout/drill resources + version_property OK, wheel builds with 42 icons + 5 .qm, FreeCAD
  App.Metadata reads pythonmin 3.11, 4 depends, 2 licenses, author, raw readme url.
- L9 2026-12-10 T4 follow-ups a35cb6b (list after refusals, identity pre-check, full-sha tag hint, logical index
  test, refusal tests, ci/tests/test_runtime_package_scope.py written by parent). ci/tests 232 OK. Native review
  (resilience, reliability) approved, lineage review-9cfcce7981adf16e; kept by decision: --dry-run also refuses
  without a git identity (it predicts the real run). T3 61db740 assessed medium, not due (under_budget, pending slice).
- L10 2026-12-10 T2 af78ed1 (worker): 32 ruff findings fixed behavior-neutral; ruff config (B905 ignored: zip strict=
  would change runtime behavior); ruff + bandit -ll steps in the CI format job. Parent re-ran: `ruff check freecad` All
  checks passed; bandit -ll no issues; ci/tests OK; worker native focused: 14 modules green. Native review of
  dc0eef4..af78ed1 (T1 follow-ups + T3 + T2; risk, readability, reliability) approved, lineage
  review-0285c7540d74a3c4. Advisory kept: Unit Price except stays broad like the bare except it replaced (comment).
- L11 2026-12-10 Merge bae7ef5 (T4 into the feature branch, bandit exclusion dropped) reviewed af78ed1..bae7ef5
  (readability, reliability): approved, lineage review-19e5365a4c06a4b0. Advisory follow-ups for T9: test that the
  README main-branch URLs map to existing files; subprocess test for `python3 tools/compile_translations.py`.
- L12 2026-12-10 user: "agrega todas" (add all five advisory findings of review-19e5365a4c06a4b0) -> T10.
- L13 2026-12-10 T10 2cf4396: RED shown per finding (scratch copies), ci/tests 253 OK, native compile_translations 4.
- L14 2026-12-10 T6 02ebff9 on fix/addons-220-prefs: migration 7/7 (RED AttributeError), pinned path tests updated with
  user-scope approval, 21 caller modules green; test_folded_bar_panel times out on base too under load. Native review
  (risk, resilience, reliability) approved, lineage review-eb3d77404cb014cb. R3-001 checked: only ff_tools.py names the
  path, no .ui prefPath. R3-002 (compat test not hermetic) sent to the T7 worker. Independent verifier running.
- L15 2026-12-10 T6 verifier (mxi0oexr): all checks met on 02ebff9 (isolated user.cfg; every type + nested groups,
  no overwrite, legacy untouched, once per session, failure warns and retries next session). Advisories: mixed-type
  duplicate key kept as dead data; retry after a failed migration can restore a key deleted that session (none read
  today). Its 3 suggested regression tests sent to the T7 worker.
- L16 2026-12-10 T7 784309b: FreeCAD 1.1.4 treats a Python command without CmdType as AlterDoc|Alter3DView|
  AlterSelection; 19 commands declare AlterDoc, ManageProfileLibraries and ExportTechDraw declare ForEdit (usable in a
  task dialog). RED 20 missing CmdType + library manager disabled in a dialog; GREEN test_command_types 3. 8567883:
  compat test hermetic + 3 migration edge tests (10/10). Merged prefs branch as 915e80d: ruff/bandit clean, ci/tests
  OK, native command_types 3, preferences_migration 10, compat_regression 9, native_strings 2, library_manager_dialog
  16, create_profile_confirm_gui 8. Assess bae7ef5..915e80d: medium, not due (under_budget, pending slice).
  test_folded_bar_panel times out at 120 s on base and branch under machine load: full suite in T9 decides.
- L17 2026-12-10 T8 e5de79a on fix/addons-220-observers (worker timed out in the full suite at 1188 ok/0 fail, then a
  120 s watchdog under another session's load; resumed: interlock_panel 14 OK, cutout_flow 19 OK; 32 related modules
  OK). Design: observers.ensure on first use/restore, last-document teardown, PieceFollower gates follow_* to
  documents whose pieces changed. In-transaction relink for scripts dropped: it needs changing an existing test whose
  assertion pins the out-of-transaction relink (test_folded_bar_base_tubes pending()); GUI tools recompute inside
  their transaction, so one Undo reverts both. Native review (4 lenses) approved, lineage review-228401be348a7390, with
  reliability/resilience warnings to fix before merge: bar/pattern not armed on creation (R3-001), undo/redo/create not
  arming (R4-001), waiting mark dropped when follow raises (R4-002), untested visibility/deletion/undo paths (R3-002),
  self-removal inside slotDeletedDocument (R1-001), readability R2-001..003.
