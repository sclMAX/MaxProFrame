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
- T1 S1,S5,S6 architecture/ + operations/ (system-wide) - worker batch A - commit:
- T2 S3 features/profiles - worker batch A - commit:
- T3 S3 features/cuts - worker batch A - commit:
- T4 S3 features/libraries - worker batch A - commit:
- T5 S3 features/cutouts-and-holes - worker batch B - commit:
- T6 S3 features/joints - worker batch B - commit:
- T7 S3 features/folded-bars - worker batch B - commit:
- T8 S3 features/profile-pattern - worker batch B - commit:
- T9 S3 features/parametric-line - worker batch C - commit:
- T10 S3 features/output - worker batch C - commit:
- T11 S3 features/recompute-and-observers - worker batch C - commit:
- T12 S4,S6 security/threat-model + adr/ - worker batch C - commit:
- T13 S1,S2,S6 glossary.md + docs/README.md + docs-check clean - inline - commit:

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
