# Architecture documentation (architecture-docs init)
Create the architecture documentation as code under `docs/` with the `architecture-docs` skill (`init`): map, glossary,
system architecture, operations, threat model for imports, one folder per feature, ADRs. Branch `docs/architecture-init`.

## Specs
- S1 Skill command: "init" -> "Map the repository and create the structure, the index and every document it can ground in code."
  Skill: `/home/max/.gentle-shell/agent/git/github.com/ismaelosuna7824/gentle-architecture-docs/skills/architecture-docs/SKILL.md`
  (rules 1-8, front matter, `references/structure.md`, `references/templates/*.md`).
- S2 Existing docs: "Keep in place, link from the map (Recommended)" -> the 13 flat guides in `docs/*.md` are not moved
  or rewritten; new documents link to them.
- S3 Scope: "All 10 listed features (Recommended)" -> `docs/features/` gets `profiles`, `cuts`, `cutouts-and-holes`,
  `joints`, `folded-bars`, `profile-pattern`, `parametric-line`, `libraries`, `output`, `recompute-and-observers`.
- S4 Security: "Yes, imports only (Recommended)" -> `docs/security/threat-model.md` covers only the untrusted inputs
  (library ZIP, DXF, `.FCStd` sections); no `auth.md`, no `data-classification.md`.
- S5 Owner: "sclMAX" -> every front matter has `owner: sclMAX`.
- S6 Agreed plan (L2): English; `docs/architecture/c4-context.md` (containers folded in, single deployable),
  `deployment.md`, `nfr.md`; `docs/operations/local-setup.md`, `deploy-and-rollback.md`, `config.md`, `errors.md`;
  ADRs only for decisions the code/CHANGELOG/odd show, status `proposed`; no `api/`; property tables hand-built from
  `addProperty` calls; `docs/README.md` and `docs/glossary.md` last; `docs-check.mjs` clean.

## Tasks
- T1 S1,S5,S6 architecture/ + operations/ (system-wide) - worker batch A - commit: 2a7ccaa
- T2 S3 features/profiles - worker batch A - commit: 2a7ccaa
- T3 S3 features/cuts - worker batch A - commit: 2a7ccaa
- T4 S3 features/libraries - worker batch A - commit: 2a7ccaa
- T5 S3 features/cutouts-and-holes - worker batch B - commit: 405a720
- T6 S3 features/joints - worker batch B - commit: 405a720
- T7 S3 features/folded-bars - worker batch B - commit: 405a720
- T8 S3 features/profile-pattern - worker batch B - commit: 405a720
- T9 S3 features/parametric-line - worker batch C - commit: b291e6a
- T10 S3 features/output - worker batch C - commit: b291e6a
- T11 S3 features/recompute-and-observers - worker batch C - commit: b291e6a
- T12 S4,S6 security/threat-model + adr/ - worker batch C - commit: b291e6a
- T13 S1,S2,S6 glossary.md + docs/README.md + docs-check clean - inline - commit: 6def1ba

## Log
- L1 User request: "/skill:architecture-docs init"
- L2 Plan proposed (documents table above) and answered: existing docs "Keep in place, link from the map (Recommended)";
  features "All 10 listed features (Recommended)"; threat model "Yes, imports only (Recommended)"; owner "sclMAX".
- L3 Base commit 0e7f30c on main; branch docs/architecture-init. Docs-only: no code, no tests; verification is
  `node <skill>/scripts/docs-check.mjs` plus spot checks of cited `path:symbol` references.
- L4 User: "Hablemos en español, pero la doc en ingles" -> conversation in Spanish, docs stay English (S6 unchanged).
- L5 T2 profiles done (557 lines, 4 files); spot-checked `Profile.on_changed` unused (profile.py:442). Glossary terms for
  T13: Profile, Path/path edge, Preview, Anchor, Pre-extend, Catalog family vs Family, Custom profile, Fixed-section
  families, Tape length (`Length`, _utils.py:length_along_normal). Findings live in docs/features/profiles/states.md.
- L6 T3 cuts done (709 lines, 4 files); spot-checked Notch accel `M, N` (create_notch_tool.py:64) vs docs/tutorial.md:244
  `M, C` (existing doc wrong; S2 forbids rewriting it -> report to user). Glossary terms for T13: Trim (TrimmedProfile),
  End Miter, Extend / Cut, Notch, Target/TrimmingBoundary, KeepEnd/Flip side, Miter gap/Trim gap, Skipped point, Real
  stretch, Lost face (?FaceN), Apply and continue.
- L7 T4 libraries done (824 lines, 4 files); spot-checked ZIP limits (library_archive.py:15-17 MAX_MEMBERS 4096,
  64 MiB/member, 256 MiB total) and safe_xml.fromstring. Untrusted-input validation table for T12 is in
  docs/features/libraries/README.md (cite it, do not copy). Glossary terms for T13: Stock library [System], Legacy user
  library [User], Folder library [Folder], Library registry (.registry/folders.json), Manifest/catalog (_metadata),
  Family/canonical family, Size (code), Section asset (sections/sec_<hex>.FCStd), Custom Profile, Staged asset, Library
  ZIP, Section edit session, Asset provenance (FF_* props). Open questions: export for [User] libs, size limits on DXF /
  library.json / thumbnails, retire [User] libs.
- L8 T1 system/operations done (918 lines, 7 files); spot-checked FrameForgeException(BaseException)
  (frameforge_exceptions.py:1) and get_param_group ignoring `writable` (ff_tools.py:38). Batch A committed 2a7ccaa
  (3064 lines, 20 files); assess: passive, reviewDue false (non_executable_only). Slice boundary: batch A = 2a7ccaa;
  delivery shape chosen only when the user publishes. Glossary additions from T1: Cutout/Hole, Drill Hole, Interlock,
  Folded Bar/Corner/Unfolded, Profile Pattern, Parametric Line, PID, BOM/Cut List/Piece Table, Stock length/Kerf, Auto
  Preview, Recompute gate, Release branch, pinned/blocking target, shard. Open questions in docs/architecture/nfr.md,
  deployment.md, operations/config.md, errors.md.
- L9 T8 profile-pattern done (638 lines, 4 files); spot-checked MAX_COUNT/GAP_DELAY_MS and that the pattern panel does
  not use RecomputeGate. Glossary for T13: Profile Pattern, Piece (pattern), Pattern copy, Newest piece, Count and pitch,
  Between faces, Gap/Spacing, Remembered element, NewestPieceObserver. Pattern error messages live in
  docs/features/profile-pattern/flows.md#error-messages (errors.md lacks them; link from errors.md is a T13 follow-up?).
- L10 T6 joints done (778 lines, 4 files); spot-checked TabSettings/FingerSettings in interlock_geometry.py and fixed
  the wrong `tab_interlock.py:TabSettings()` citation in docs/operations/config.md. Glossary for T13: Interlock, Kind,
  Fingers at a folded corner, Fingers at an End Miter corner, Tabs/T joint, Crossbar/Rail, Inner wall/inner vertex,
  Interlock piece (_Tb/_Sl/_Fg), Finger depth (Automatic), Tab length (Automatic), Clearance, Tip/Tip size, Flip, Face
  snapshot, Give back, Interlock highlight.
- L11 T7 folded-bars done (735 lines, 4 files); spot-checked cuts_at_folds callers. Glossary for T13: Folded Bar,
  Unfolded Bar, Folded Corner, Open corner, Chain/segment, Tip/base tube, Developed length, Bend allowance, K-factor,
  Outer/inside radius, V notch/key/relief, Joint (Miter/Stepped), Step depth/flip, Tangent hinge, Free-end tubes, Cut at
  a fold, Extend folded bar. Folded bar panel uses its own _busy/_wait instead of RecomputeGate (like profile pattern).
- L12 T9 parametric-line done (475 lines) and T5 cutouts-and-holes done (822 lines). Verified and fixed two errors.md
  rows: parametric line `broken !` keeps the old shape (parametric_line.py:170-171); cutout face errors fail the
  recompute because cut_face runs before the try (extruded_cutout.py:432). Tutorial shortcut mismatch: Cutout `E, C`
  in docs/tutorial.md vs `M, H` in code (S2: report, do not rewrite). Glossary for T13: Parametric line, Direction,
  Global link, Plane squares/drag, Edge-on plane, Drag anchor; Cutout (_Ex), Drill Hole (_Dh), Base piece, Cut type,
  One wall, Cutout pattern, Hole pattern, Reference marker, Offset along/across, Reference snapshot/warning, Guided
  cutout, Measured piece.
- L13 Batch B committed 405a720 (T5-T8 + errors.md/config.md fixes); T9 waits for the batch C commit.
- L14 T10 output done (788 lines); spot-checked best_fit `Can't fit` and the Export folder dialog. Messages missing in
  errors.md (Can't fit, Piece Table, Balloon, Reset, Profile Pattern) live in output/flows.md#messages and
  profile-pattern/flows.md#error-messages: T13 adds links from errors.md. Tutorial says "ID" property / "FrameForge
  Links" (code: PID / Attached Link). Glossary for T13: PID, Count suffix, Numbering type/scheme, Source (of a piece),
  Identical pieces, MaxProFrame balloon, Piece Table, BOM/Cut List, Stock bar/kerf/best fit decreasing, Bar plan, Legend
  marks, Attached Link.
- L15 T11 recompute-and-observers done (571 lines, 3 files, data.md skipped: memory-only state); spot-checked no
  Activated/Deactivated in init_gui.py and observers.ensure/Teardown/PieceFollower. Glossary for T13: Recompute gate,
  Deferred button, Observer key, Teardown observer, PieceFollower, Document mark, Panel-scoped observer, Pinned widget.
- L16 T12 done: docs/security/threat-model.md (B1-B5, Q1-Q7) and 8 ADRs (0001 portable folder libraries, 0002 rename to
  MaxProFrame, 0003 reproducible CI on pinned FreeCAD, 0004 folder-only custom libraries + ZIP, 0005 no FrameForge
  compatibility, 0006 piece length is tape length, 0007 recompute gate for task panels, 0008 release branch built by a
  local tool), all `proposed`. Spot-checked list_libraries order (user, registered folders, then stock: a folder library
  shadows a stock one by name) and unguarded _load_registry (library_manager.py:448). Glossary for T13: Trust boundary,
  STRIDE, Staging directory, Asset path confinement, Safe XML parse, ADR.
- L17 Batch C committed b291e6a (T9-T12).
- L18 Batch C (b291e6a) assess: medium/native high (threat-model hot path), reviewDue true -> native review lenses risk +
  readability, untracked docs/README.md excluded; APPROVED, lineage review-cbc4fe7dacc1b6e7 acknowledged (burned).
  Advisory R2-001/002/003/006 fixed inline (parametric-line README/states, ADR 0007 names Folded Bar _recomputing +
  _busy/_wait, recompute states finding 1 wording); R2-004 (line-number citations) and R2-005 (sources list gaps) left
  as follow-ups. errors.md now links output/flows.md#messages and profile-pattern/flows.md#error-messages.
  docs/README.md written (map, features, ADR table, existing guides).
- L19 T13 committed 6def1ba: glossary (146 entries, corrected Identical pieces / Reference marker / Clearance against code),
  docs/README.md, errors.md links, folded-bars README grouping line fixed. docs-check: only the 13 pre-existing flat
  guides lack front matter (kept as-is by S2); anchors checked by script (2 false positives from linked headings).
- L20 User: "acepto todas" -> ADRs 0001-0008 set to `accepted (confirmed by sclMAX, 2026-12-11)`; docs/README.md ADR
  table and note updated. 0002 and 0005 both stay in force (no supersede); 0007 accepted as written (gate used by
  End Miter, Extend Cut, Notch, Drill Hole; other panels keep their own guards).
