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
- T5 [S7] Untranslated prefixed toolbar/menu identifiers; one translation context; .ts/.qm updated. route=gentle-ai-worker,
  after T1-T4 and T8 are merged (touches most modules); f90292c + 209132e [x]
- T6 [S10] Preferences path Mod/MaxProFrame with one-time migration. Risk item 1. route=gentle-ai-worker (worktree ../MaxProFrame-prefs); 02ebff9 + 8567883 [x]
- T7 [S11] CmdType on the 21 commands (AlterDoc / ForEdit). route=gentle-ai-worker (worktree ../MaxProFrame-prefs); 784309b [x]
- T8 [S2] Observer lifetime: no import-time install, owner-tied removal, Folded Bar folding not a cross-document
  side effect of recompute. Risk item 4. route=gentle-ai-worker (worktree); e5de79a, 7b729df, b7cb8c1 + PR4 follow-ups 27e59d7, ccaf0fc [x]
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
- L18 2026-12-10 Coordination with session 01a2618e (feat/folded-tangent-hinge, release 1.17.0): they merge and release
  1.17.0 first (their feature only, manual release); we then merge origin/main, move their 3 new .ts messages into
  the unified MaxProFrame context and regenerate every .qm. Our publishing stays the user's decision.
- L19 2026-12-10 Session 01a2618e merged #201 (cf50db0) and released 1.17.0 (#202, 9f1bbb7, tag v1.17.0, origin/release
  fast-forwarded to it). Main is ours: merge origin/main after T5, add a CHANGELOG '* Unreleased' section, regenerate
  .qm. Our fixes ship in the next release (1.17.1 or 1.18.0, user decides).
- L20 2026-12-10 T5 f90292c (worker: 78 native modules, 75 first-run OK, 2 updated to new names, folded_bar_panel OK
  with --timeout 900; ci/tests 256 OK; .qm checked against lrelease6, 0 mismatches). T8 merged; observer modules
  renamed to MaxProFrame and temporary frameforge catalog copies removed (209132e). origin/main (1.17.0) merged as
  e4e066e: README hinge text kept with main link, hinge messages added to MaxProFrame/App::Property, .qm recompiled;
  ci/tests OK, ruff and bandit clean. CHANGELOG '* Unreleased' written (T9).
- L21 2026-12-10 Native review of T5 unavailable: lens_context_budget_exceeded both on bae7ef5..HEAD and on T5 alone
  (f90292c, 66 files, +1683/-1203 incl. .ts/.qm); terminal per the contract (smaller candidates or disable). Rely on
  the independent verifier (mxi418tf) for item 3. Full native suite running (job-2, /tmp/mpf-full).
- L22 2026-12-10 T5 verifier (mxi418tf): S7 met (ids English in en/es/ru/es-AR, titles translated, hidden toolbar
  survives a language switch, same pattern as CAM); no translation lost (es/ru, .qm vs base); compiler matches
  lrelease6 (889 entries, 0 differences). Defect: our Workbench/"Utilities" ru "Утилиты" retitles FEM's "Utilities"
  toolbar (FEM: "Вспомогательные"); fix after the running suite: match FEM's translation + verifier's 2 tests.
  Full suite run 1: SIGSEGV in GC at test 614 (test_end_miter_preview), not reproduced alone; run 2 (job-3) running.
- L23 2026-12-10 79449dc: Workbench/"Utilities" ru -> "Вспомогательные" (FEM's), test compares every shared Workbench
  name with FreeCAD's Fem catalogs (RED 'Утилиты' != 'Вспомогательные'; GREEN toolbar_translations 7,
  russian_translation 7, workbench_translation_loading 3). Assessed medium, not due. Full suite run 2: SIGSEGV in GC
  at test 799 (test_extend_cut_target_frame), again a different test, not reproduced alone; base origin/main full
  suite running (job-4) to compare.
- L24 2026-12-10 Base comparison: the local base full run (job-4) was lost with a session restart. GitHub evidence:
  the base nightly "Native flakiness" job crashed the same way (SIGSEGV, a different test each time, not reproduced
  under gdb) on 2026-12-06/07/08 (e.g. run 48095870698, test_folded_bar_panel); main CI green. Our 2 full single-process
  runs crashed likewise (613 and 798 ok, 0 failures). Now running the branch in 4 shards as CI does.
- L25 2026-12-10 User: delivery "Cadena directa a main (Recomendado)" (chain_strategy=stacked-to-main); publishing
  "Push y abrir PRs cuando pase la suite". Chain built by cherry-pick in ../MaxProFrame-chain from origin/main 9f1bbb7:
  addons-220/1-security-lint-packaging, /2-release-branch-tool, /3-preferences-cmdtype, /4-observer-lifetime,
  /5-i18n-changelog (tip tree == fix/addons-220-review before the follow-ups). Native review per PR: PR1 approved
  (review-2b0672d51fc61671; follow-up 1bdd4fc: malformed XML -> ValueError, discriminating test, RED shown), PR2
  approved (review-9fb19bdeb79440f1; 22f30aa + 84b297b: @{-1} refused, README files must be tracked, RED shown), PR3
  approved (review-dc9e3eaa874761c8; 14242e2: slot invoke asserted, docstring), PR4 approved
  (review-72c2255240f50c7d) with baseline regressions (own-link changes and paste/duplicate do not mark, headless
  teardown self-removal, untested redo/pattern/interlock paths, global-state tests) -> worker mxi5o5wa. PR5 next.
- L26 2026-12-10 Native suite in 4 shards as CI (fix/addons-220-review tree == PR chain tip before the review
  follow-ups): 601 + 600 + 600 + 600 = 2401 tests, 0 failures, 0 errors, no crash; 2319 s. The single-process crashes
  match main's nightly flakiness. Waiting on the PR4 worker; then rebase PR5, re-review PR4, push and open the chain.
- L27 2026-12-10 PR4 follow-ups 27e59d7 (worker mxi5o5wa: own links Segments/BaseTubes/Piece and pieces restored by
  paste/duplicate/import mark the document; headless teardown stays idle instead of removing itself during dispatch;
  tests for redo, pattern arming, Interlock highlight after reopen, registry restored; RED observed for the fixes,
  13 modules green) and ccaf0fc (ensure() removes the document observer if the selection one fails, RED/GREEN;
  trims' observer checked on reopen). PR4 re-review approved (review-126bcfb290e6ade2). PR5 rebased; PR5 tip: ci/tests
  OK, ruff clean, native observer_lifetime 11, folded_bar_tools 29, profile_pattern_observers 9, toolbar_translations
  7, interlock_highlight 20. fix/addons-220-review is frozen as an archive (its whole-branch review exceeds the budget
  and every new commit re-triggered it); this document now lives on the PR chain.
- L28 2026-12-10 User: PR5 "Partirlo en commits revisables". PR5 rebuilt from ccaf0fc as catalogs (46e0163, review
  approved review-09c5b447f5d1bb09), toolbar ids + tests/docs (cc406e1, approved review-92f7459a2d48bc70), command
  tools rename, remaining modules rename, CHANGELOG, and test fixups 364de79 (FEM check skips without FEM and must
  compare Utilities; English titles activate the workbench; non-literal translate contexts fail, RED shown);
  cc406e1..tip assessed medium, not due. PRs #203-#206 opened (1-4); PR5 pushed next. Native suite 4 shards green
  (L26). Publishing done per the user's choice; merge, release and the Addons#220 reply stay the user's.
