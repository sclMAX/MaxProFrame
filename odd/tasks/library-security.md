# Library security hardening
Fix the five security gaps of docs/security/threat-model.md (files that come from other people: shared folder libraries,
`.FCStd` section assets, DXF, the folder-library registry). Branch `fix/library-security` from main 02cc9f7.

## Specs
- S1 Scope: "ok ataquemos todas" -> fix all five gaps listed in L1 (S2-S6), each with tests, docs and its own commit.
- S2 Name shadowing (gap 1): answer "Mostrar las dos con nombre calificado" -> when a registered folder library has the
  same name (case-insensitive) as a stock library, a legacy user library, or an earlier folder library, both are
  listed: the earlier one keeps its plain name and the later folder library is listed under a qualified name, the
  name followed by its folder name in parentheses, e.g. "Metal" and "Metal (Taller)" (L3). Precedence for the plain
  name: legacy user libraries, then stock, then registered folders in registry order; a folder library never takes
  the name of a stock or user library. `list_libraries`, `get_library`, `_get_registered_folder`, `get_all_profiles`
  and every lookup by name agree on that precedence and resolve the qualified name to the same folder library. The
  qualified name is never written into the folder's `library.json`. The Library Manager tells the user which library
  was renamed and why.
- S3 Corrupt registry (gap 2), parent decision (L3): an unreadable or corrupt `.registry/folders.json` no longer hides
  every library: listing and lookups return the stock and legacy user libraries, report the registry problem (Report
  view and the Library Manager), and leave the registry file unchanged. Writes that need the registry (create,
  register, unregister, save folder library) keep refusing as today.
- S4 Section assets (gap 3), parent decision (L3): before any `App.openDocument` of a library section asset (the four
  call sites in `section_library.py` and `custom_profile_cards.py`), MaxProFrame checks the `.FCStd` without FreeCAD:
  bounded ZIP members, `Document.xml` (and `GuiDocument.xml` when present) parsed with `safe_xml`; every object must
  be a `Sketcher::SketchObject`, and no Python object (`<Python>` element, `App::PropertyPythonObject`, Python
  feature or view-provider proxy) is allowed. A refused asset is not opened; the user sees which asset was refused and
  why. Assets captured by MaxProFrame (one native sketch) keep working.
- S5 Size limits (gap 4): answer "Los mismos del ZIP: 64 MiB por archivo (Recomendado)" -> a DXF file, every JSON file
  of a library (library.json, user catalogs, the registry) and every member read from a section `.FCStd` larger than
  64 MiB (`library_archive.MAX_MEMBER_BYTES`) is refused before it is read whole; `.FCStd` archives also keep the ZIP
  member-count and total limits (`MAX_MEMBERS`, `MAX_EXPANDED_BYTES`).
- S6 Provenance (gap 5): answer "Reemplazar al usar el sketch (Recomendado)" -> `FF_Provenance` stores a hash of the
  canonical library root instead of the absolute path, and still identifies the library for reuse; a sketch whose
  `FF_Provenance` still holds the old absolute path is still recognised, and its value is replaced by the hash when
  MaxProFrame reuses or imports a section in that document. Documents MaxProFrame does not touch are not modified.

## Tasks
- T1 S3 corrupt registry - worker A (with T2) - commit: 2b8aa91 (+ 1b42ec3 review follow-up)
- T2 S2 qualified names - worker A - commit: 2b8aa91 (+ 1b42ec3)
- T3 S4,S5(.FCStd part) section asset guard - worker B - commit: 14ea841
- T4 S5 DXF and JSON size limits - worker C - commit: 6dc0b50 (+ 3bd27b0 review follow-up)
- T5 S6 provenance hash - worker D - commit: a4a03b4
- T6 docs (threat model, libraries docs, errors.md) and CHANGELOG with each unit; full native suite at closure - parent - commit: each unit; closing suite green (L30)
- T7 S4,S6 closing follow-up: unreadable-asset messages at every caller, thumbnail notice, OSError after open = refusal; legacy provenance of every root rewritten, only after a full import - worker - commit: af7c5c5 (+ legacy-hash follow-up)

## Log
- L1 User: "Cuales son las brechas de seguridad?" -> five gaps explained: (1) a folder library shadows a stock one by
  name, (2) unguarded `_load_registry`, (3) `.FCStd` sections opened by `App.openDocument` without content checks,
  (4) DXF, library.json and `.FCStd` members read without size limit, (5) `FF_Provenance` stores the absolute path.
  User: "ok ataquemos todas".
- L2 Exploration (gentle-ai-explore): libraries are keyed by display name everywhere (`create_profiles_tool.py`
  902,1316,1384,2202,2700 `_get_registered_folder(name)`; `get_all_profiles` dict by name); `get_library` checks folders
  first while `list_libraries` lists user, folders, stock (inconsistent). `_load_registry` raises ValueError on corrupt
  JSON/schema, OSError/UnicodeDecodeError as is; R9 test `tests/test_folder_library_dialog.py:555-574` relies on it.
  CVE-2026-34789 (FreeCAD <= 1.1.1, fixed 1.1.2): `<Python module=… class=…>` in Document.xml imported any module;
  after the fix `PropertyPythonObject::Restore` still instantiates classes from installed workbenches/addons/macros
  and runs their `loads` / `onDocumentRestored`. MaxProFrame requires FreeCAD 1.1.4. A captured asset holds one
  `Sketcher::SketchObject` (`section_capture.py:329-334`). `FF_Provenance` writer `section_library.py:595-613`, readers
  `section_library.py:484-494` and `create_profiles_tool.py:2217-2228`. Library tests run with
  `python3 ci/run_tests.py --freecad-bin <AppRun> --reports <dir> --test test_module`; extracted AppImages exist under
  `.freecad-test/*/squashfs-root/AppRun` (1.1.4).
- L3 Decisions asked (form): gap 1 "Mostrar las dos con nombre calificado"; gap 4 "Los mismos del ZIP: 64 MiB por
  archivo (Recomendado)"; gap 5 "Reemplazar al usar el sketch (Recomendado)". Parent owns gap 2 (list stock and user
  libraries with a warning, keep the file) and gap 3 (allowlist of one native sketch, no Python objects).
- L4 Risk: every task is item 2 (security) -> one commit per task, native review per commit when due.
- L5 T3 (worker B) done, uncommitted: section_asset_guard.py + 4 call sites + bounded direct reads; 19 host + 6 native
  tests, 25 related modules green. Accepted refinement of S4: FreeCAD 1.1.4 writes into every captured asset's
  GuiDocument.xml `<Property name="TempoVis" type="App::PropertyPythonObject"><Python value="bnVsbA==" encoded="yes"
  json="yes"/>` (JSON null, no module/class: nothing to instantiate); only that exact shape passes, any other Python
  is refused. 11 new strings (context MaxProFrame) still to add to the .ts catalogs after worker A (translation tests
  red until then). Not covered: App::PropertyXLink / expressions to other documents (open question).
- L6 T1+T2 (worker A) done, uncommitted: `_library_listing()` builds the listing once (user, stock, folders in registry
  order; later colliding folder -> "<name> (<folder>)", then "(<folder> 2)"...); every lookup goes through
  `_find_listed_library`; `_read_registry()` + public `get_registry_error()` for listing; writes keep `_load_registry()`.
  Dialog `lbl_library_notice` (plain text) + tooltip. R9 adapted (refresh now succeeds with stock listed and the
  corrupt-registry notice). 15 new tests; 54 library-related native modules green except translations (stale .qm).
  Parent rebuilt .qm with tools/compile_translations.py (option B); T3 strings + recompile come with the T3 commit.
  Independent verify launched for T1+T2 and for T3. T4/T5 wait until both are committed (same files).
- L7 T3 independent verify (gentle-ai-verify): S4 FAIL, S5 met. Bypasses reproduced on FreeCAD 1.1.4: B1 FreeCAD reads
  the FIRST zip entry as the document whatever its name (and data prepended before the archive is invisible to
  zipfile) -> App::FeaturePython with ParametricLine proxy ran onDocumentRestored; B2 local-header name differing from
  the central-directory name hides GuiDocument.xml from the guard; B3 namespaced <n:Object type="Part::Box"> invisible
  to ElementTree but restored by FreeCAD; B4 App::PropertyXLink auto-opens a sibling .FCStd unchecked. Advisory TOCTOU
  check-then-open of the shared path. Parent decision: FreeCAD only opens a repacked copy MaxProFrame writes from the
  validated members (Document.xml first, private temp dir), plus refuse namespaces, XLink types and ambiguous archives.
  Worker B continued with that design.
- L8 T1+T2 independent verify: S3 met (9 corruption kinds; file hash unchanged; writes refuse); S2 PARTIAL, blocker:
  whitespace variants of a stock name ("Metal ", "Metal "...) are not qualified (listing compares lower() without
  strip, lookups strip) and a dialog save rewrites the folder manifest with stock families (data loss; baseline refused).
  Parent decision: one name key `NFC(name).strip().casefold()` everywhere (also closes the NFD advisory); also
  RecursionError in `_read_registry` = corrupt registry; Report-view warning translatable. Worker A continued.
- L9 T1+T2 blocker fixed by worker A: `library_name_key` used by listing, lookups, collision checks, save/delete;
  save_folder_library "same name" shortcut only for the exact manifest text; RecursionError = corrupt registry; Report
  warning translated (reuses the catalog string). 22 shadowing tests, 12 modules green. Parent extended the key to
  NFKC + drop Cf (zero-width, BOM) after RED on "Metal​", "﻿Metal", fullwidth "Ｍetal" (3 subtests failed);
  rerunning the modules.
- L10 Name key widened to NFKC + drop Cf; qualified display name drops Cf too ("Metal​" -> "Metal (Taller)",
  fullwidth keeps its glyphs "Ｍetal (Taller)"). test_library_shadowing 22/22 GREEN. Other library modules hit import
  errors only from worker B's in-progress section_asset_guard edits; rerun them and re-verify T1+T2 after B returns.
- L11 T3 bypasses fixed by worker B: FreeCAD only opens a repacked copy (private mkdtemp, validated members only,
  Document.xml first, removed after use); archives with case-duplicate names, local/central name mismatch, data before
  the first member, or Document.xml not first are refused; any namespace (":" in names / xmlns) refused; any XLink type
  or XLink/XLinks/DocMap element refused. Edit sessions still publish a NEW asset via save_section_asset (original never
  written). host 26 OK, native callers 8 OK, 15 related native modules OK. 16 strings to add to catalogs.
- L12 T1+T2 re-verify: data loss fixed, S3 met, 133 tests green; one S2 blocker left: invisible code points outside Cf
  (U+034F, variation selectors, Hangul fillers, U+17B4, U+2800...) still listed a folder as plain "Metal". Parent fix:
  `visible_library_name` drops Cf + default-ignorable ranges + U+2800, used by `library_name_key` (NFKC first) and the
  qualified display name. RED 8/8 subtests -> GREEN, test_library_shadowing 23/23.
- L13 T3 re-verify: S4 met, S5 met. B1-B4 refused at all four call sites, openDocument never sees a library path, temp
  dirs cleaned; new probes (file= traversal, cross-document expression without XLinks, written-vs-parsed bytes) not
  exploitable on 1.1.4. Advisories (open questions, not blockers): non-UTF-8 XML encodings could decode differently in
  expat vs Xerces; GuiDocument.xml Camera settings are parsed by Coin3D; expressions run at recompute. Suggested
  regression test N2 (expression to evil_target# with XLinks stripped: no evil_target opened).
- L14 T1+T2 committed 2b8aa91; native review (escalate item 2, lenses risk/resilience/reliability) APPROVED,
  lineage review-3c0a4b1256a574a1. Advisories applied: R3-name-key-outside-guard (a non-text manifest name raised
  TypeError and broke the listing of every library: RED 4/4 subtests, fix in _extract_library_metadata) and R1-001
  (threat model overstated homoglyph coverage; new Q8). Left as follow-ups: R1-002 delete_user_library key ambiguity,
  R3-qualified-name-save-unguarded, R3-path-lookup-untested, R3/R4 lookup cost (listing rebuilt per lookup).
- L15 T3 docs: threat model B3 (S, D, E rows), finding 2 fixed, Q5 answered, new Q9 (non-UTF-8 encodings, camera
  settings); libraries README validation row; CHANGELOG entry. N2 regression test added (passes: characterization of
  safe behaviour). Catalog strings and .qm committed with T3.
- L16 T3 committed 14ea841; native review (escalate item 2, risk/resilience/reliability) APPROVED, lineage
  review-1fc7a31c615f8339. Advisories taken as a follow-up by worker B: drop GuiDocument.xml from the repacked copy
  (removes TempoVis allowlist and Coin3D camera surface), refuse non-UTF-8 Document.xml, ParseError/SyntaxError ->
  refusal, OSError is "cannot be read" (not a refusal, not cached), three tests that did not prove their claim.
  T4 (worker C) launched in parallel (file_limits.py, library_manager.py, dxf_section_import.py); T5 after B.
- L17 T4 (worker C) written: file_limits.py (MAX_FILE_BYTES = library_archive.MAX_MEMBER_BYTES, read_bounded_bytes
  stat-then-read limit+1, load_bounded_json, FileTooLarge(ValueError)); 12 library_manager JSON reads, export manifest
  and DXF `_records` bounded. Worker question q1: an unreadable manifest is LISTED under its fallback name today (not
  skipped); parent answered A: oversize behaves like any unreadable manifest. 34 new tests green; 
  test_arc_true_bounds_and_area fails on base too (Draft textfont preference, environmental). Follow-up: native
  Import.readDXF must read a private copy of the checked bytes (TOCTOU / parser differential).
- L18 T3 review follow-up (worker B): GuiDocument.xml never read nor copied (TempoVis allowlist removed); Document.xml
  must be UTF-8 (declaration, BOM, content, NUL); any parse failure is a refusal; OSError -> SectionAssetUnreadable
  ("cannot be read", thumbnail placeholder not cached); stream-size, cleanup and importer-cleanup tests made real.
  RED host 7F/8E of 29, native 2/11; GREEN host 29, native callers 11 + 8 modules. 2 strings added to catalogs.
- L19 T3 follow-up committed 81cb4e1; native review (escalate item 2) APPROVED, lineage review-400bd787e515c275.
  Advisories kept for a closing follow-up: SectionAssetUnreadable (OSError) now reaches import/edit/weight with no test
  proving a clear user message; thumbnail drops the unreadable notice entirely (no Report view line); OSError raised
  after the archive opened should be a refusal; broad `except Exception` maps guard bugs to refusals; chmod-based test
  skips as root.
- L20 T4 DXF re-read closed (worker C): import_dxf_section reads once, preflights those bytes, writes them to a private
  mkdtemp copy for Import.readDXF, removes it in finally. RED 3F+1E of 19, GREEN 19 with only the base-failing
  test_arc_true_bounds_and_area. Independent verify of T4 launched.
- L21 T5 (worker D) written: FF_Provenance = "sha256:" + sha256(realpath(abspath(root))); shared helpers in
  section_library.py (provenance_of, provenance_matches, _replace_legacy_provenance, find_imported_section_sketch);
  create_profiles_tool duplicate match replaced. Legacy absolute values matched; rewritten only after a successful
  reuse/import in get_or_import_section_sketch; preview path stays read-only (parent agrees: S6 "documents MaxProFrame
  does not touch are not modified"). RED 4F+4E of 8 -> GREEN 8; 11 related native modules green. Only
  test_create_profile_confirm_gui expectation changed (contract changed by S6). Residual to document: unsalted hash
  lets someone confirm a guessed path. Independent verify launched.
- L22 Session killed by the kernel (memory) while two verifiers ran native FreeCAD suites in parallel. Working tree
  intact (T4 + T5 uncommitted, docs for T4 written). Both verifications lost; resume them one at a time.
- L23 T4 independent verify (after the crash, sequential FreeCAD): S5 DXF/JSON MET, no blockers; no unbounded read left;
  oversize registry now refused where baseline wrote it. Advisories fixed inline by parent: A1 a FIFO library.json hung
  `get_library(<path>)` (pre-existing) -> os.open with O_NONBLOCK + fstat S_ISREG, NotARegularFile(ValueError);
  A2 `read(limit+1)` allocated 64 MiB per read -> 64 KiB chunks. RED: FIFO test hung (timeout 124), /dev/zero link not
  refused, tracemalloc peak 67,240,690 B for "{}"; GREEN host 20/20. Added the verifier's real-64-MiB sparse DXF test
  and "oversize manifest name never used" test.
- L24 T4 committed 6dc0b50; native review (escalate item 2) APPROVED, lineage review-4bfca8b09985aec7. Advisories done
  inline (uncommitted, host-green, native run pending while T5 verify uses FreeCAD): special files refused by os.stat
  before os.open (a device is never opened); O_NONBLOCK cleared with fcntl after the regular-file check (no early stop
  on shared mounts); the "never opened" test spies os.open (was vacuous on builtins.open); a non-regular registry is
  wrapped as "Corrupt registry at <path>". RED 2F+1E -> GREEN.
- L25 T5 independent verify (one FreeCAD): S6 MET in all 6 clauses, no blockers. Real GUI flow + saveAs + unzip: no
  part of the root in the project (FileName saved empty). Symlink/trailing-slash/relative roots match; prefix-sharing
  root not reused; failed imports leave legacy values; GUI Cancel restores the legacy value via abortTransaction.
  Advisories documented (threat model B3/I, Q3): unsalted hash (guessable path confirmable), library display name in
  Profile.Material (pre-existing), no normcase on Windows (unverified). Verifier's 3 regression tests added.
- L26 T4 review follow-up committed 3bd27b0 (native green). T5 committed a4a03b4 (85 native tests green); native
  review (escalate item 2, risk/reliability) APPROVED, lineage review-b92da0b4e0944e59. R3-001 is an S6 gap (a legacy
  value of another library root stays in a document MaxProFrame touched); R3-002 rewrite runs before the import ends.
  Both go to T7 with the 81cb4e1 advisories (L19). R1-001 unsalted hash stays as Q3.
- L27 T7 (worker): A1 unreadable asset message reaches import, edit, weight and duplicate (weight no longer wraps it
  with the full path; duplicate lists each refused/unreadable size with the guard's reason); A2 thumbnail reports an
  unreadable asset once per path; A3 one open shared by ZipFile and the local-header check, OSError after opening =
  refusal; A4 chmod skips replaced by patched OSErrors. B1 every legacy absolute FF_Provenance in a touched document is
  hashed (any root); B2 rewrite only after the import fully ends. RED shown per item; 21 native modules green.
  Open follow-up (pre-existing, also for refused/missing assets): the Create Profile live preview shows a raw
  traceback for a bad section.
- L28 T7 committed af7c5c5; native review (escalate item 2) APPROVED, lineage review-3e3f95b88acbadd1. All three
  lenses flagged that hashing foreign legacy values through provenance_of resolved document-supplied paths (realpath:
  SMB contact on Windows, hang on a stale mount). Parent fix: hash the stored canonical text as is (_provenance_hash);
  RED (realpath called on /mnt/offline-share/Lib) -> GREEN, 57 native tests. Follow-ups left: Create Profile preview
  traceback on a bad section (pre-existing), once-per-session unreadable notice never cleared, member EIO reported as
  invalid archive, fixture tearDownClass and unasserted preview errors in test_unreadable_section_assets.
- L29 72384e6 native review APPROVED (lineage review-3d4936dc3f4394bf). Advisory: hashing legacy text assumes it was
  canonical; the pre-S6 writer stored canonical_root (realpath), so it holds for MaxProFrame-written values; a library
  moved since would not have matched before either. Full native suite (stable, unsharded, one FreeCAD) launched.
- L30 Closing checks: full native suite (stable, unsharded, one FreeCAD) 2527 tests OK in 2945 s;
  test_arc_true_bounds_and_area passes in the full run (fails only when run alone in this environment). Host CI tests
  258 OK. Branch: 10 commits on 02cc9f7, 32 files, +3734 / -421. Every commit has an approved native review.
  Delivery shape decided by the user when publishing.
