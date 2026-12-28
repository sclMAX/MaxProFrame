# Architecture documentation update to v1.18.0 (architecture-docs update)
Bring the grounded documents under `docs/` in line with the code at `8c47f7fd` (v1.18.0); they were last checked at
`0e7f30c` (`docs/scripting.md` at `68293f7`). Branch `docs/architecture-update-1.18.0`. Docs only: no code, no tests.

## Specs
- S1 Skill command `update`: "Bring the docs in line with what changed in the code." "For each: re-read the changed
  code, update the document, set `verified` to the current commit and `status: current`. If a change contradicts an
  accepted ADR, do not edit the ADR: tell the user a new ADR is needed." "New feature folders, endpoints, entities or
  env vars without docs: create or extend the matching document." "Report what changed and what still needs a human."
  Skill: `/home/max/.gentle-shell/agent/git/github.com/ismaelosuna7824/gentle-architecture-docs/skills/architecture-docs/SKILL.md`
- S2 How to update one document: read it whole; read `git diff 0e7f30c..8c47f7fd -- <its sources>` and the current code
  it cites; check every claim, table row, constant, message and diagram transition; correct the wrong ones and add the
  new behavior; leave correct text as it is (no rewording). Then `verified: 8c47f7fd`, `status: current`. Never bump
  `verified` on a document that was not checked this way.
- S3 `sources` must list every file the document describes: add new modules (`bent_axis.py`, `profile_chain.py`,
  `profile_factory.py`, `error_messages.py`, `view_restore.py`, `section_asset_guard.py`, `file_limits.py`,
  `describe.py`, `agent_tools.py`) where they belong.
- S4 Rules kept from the init run: English; `owner: sclMAX`; cite `path:symbol`, line numbers only if checked at
  `8c47f7fd`; `> Inferred:` for deductions; unknown values are `TBD (owner: sclMAX)` plus an Open question; answered
  open questions are removed or marked answered with the evidence; one fact in one place (link to the owning
  document); Mermaid only in the allowed kinds, under ~25 nodes, no emoji.
- S5 The guides without front matter (`docs/*.md` except README, glossary, scripting) are not edited; report where they
  contradict the code. `CHANGELOG.md` is a lead, never the evidence: the code is.
- S6 Human-written sections are never deleted: mark them stale instead.

## Tasks
- T1 S1-S6 features/profiles (bent pieces, chains, factory) - batch A - commit: batch A
- T2 S1-S6 features/cuts - batch A - commit: batch A
- T3 S1-S6 features/cutouts-and-holes - batch A - commit: batch A
- T4 S1-S6 features/output - batch A - commit: batch A
- T5 S1-S6 features/libraries + security/threat-model - batch B - commit: batch B (T5)
- T6 S1-S6 features/joints + features/folded-bars - batch B - commit: batch B (T6-T8)
- T7 S1-S6 features/recompute-and-observers + profile-pattern + parametric-line - batch B - commit: batch B (T6-T8)
- T8 S1-S6 architecture/ + operations/ (except errors.md) + adr/ - batch B - commit: batch B (T6-T8)
- T9 S1-S6 operations/errors.md + scripting.md - batch C - commit: batch C (T9)
- T10 S1-S6 glossary.md + docs/README.md + docs-check clean - inline - commit: batch C (T10)

## Log
- L1 User request: "/skill:architecture-docs update"
- L2 docs-check: 57 grounded documents stale since 0e7f30c, scripting.md since 68293f7; 13 guides have no front matter
  (kept in place by S2 of `architecture-docs.md`). 315 commits, 70 code files, +11410/-1625.
- L3 T4 output done (213+/63-); spot-checked in the code: the two-sheet swap and `all([])` in `CreateBOMTaskPanel.accept`,
  `is_balloon_piece` without Folded Bars, `add_link_properties` with `hasattr`. Glossary for T10: new Written list, Bends
  column, Lost link, Piece in error; fix Identical pieces, BOM, Piece Table, Legend marks (`R`), Source, Kerf. For T9:
  `Wrong numbering_scheme` is now `Unknown numbering scheme '…'`. Code findings to report: the three above, `Can't fit`
  raised after the BOM is written, cut list keys joined with `_`, deleted-profile trims do not reserve their ID.
- L4 T1 profiles done. Glossary for T10: new Bent piece, Tangent chain, End A / End B, Neutral axis (profiles), Developed
  length (profiles), Bending plane / BendRoll, One piece per edge; fix Profile, Path/path edge, Tape length, Pre-extend.
  For T9: errors.md lacks the bent piece errors. ADR: 0006 defines Length as the longest straight edge; bent pieces use
  the developed length -> report that a new ADR is needed. Code findings: profiles/states.md 11-13 (read, not run).
- L5 T2 cuts done. Glossary for T10: new Bent end (BentMember), Side asked again (CutPath), Side not clear, Whole end
  (WholeEnds), BentMiters; fix Flip side, KeepEnd, Cut angle, Tape length, Target. Guides: tutorial says Notch `M, C`
  (code `M, N`) and that a new target always resets to Auto (not for an edited trim of a bent piece). Code findings (read,
  not run): two cuts on one end give CuttingAngleA/B one each; a trim whose body is gone stays valid; make_* do not
  refuse a piece cut against itself; a lost target face is reported as "is not planar".
- L6 T3 cutouts-and-holes done. Glossary for T10: new Run, Neutral axis, Flat side, Place on a bent piece (PathRuns); fix
  Reference snapshot, Offset along / across, Hole pattern. For T9: rows "no face to cut" (no panel warning on a straight
  piece) and "pattern makes <n> cutouts" (object in error, not a printed Error). Guides: tutorial Cutout `E, C` (code
  `M, H`); Cancel after Edit sketch also restores the pattern. Code findings: cutouts-and-holes/README.md#findings.
- L7 Batch A committed 9c38b5f0; assess: passive, reviewDue false (non_executable_only), no review started.
- L8 T6 joints + folded-bars done. Glossary for T10: new Follow at the first object; fix Path/path edge, Cut at a fold,
  PieceFollower, Document mark, NewestPieceObserver, Chain/segment (vs a bent chain). For T9: row "{} is a bent piece:
  this tool does not follow its bends yet."; "follows a curved path" only for a single arc; the make_* ValueErrors;
  sources tab_interlock.py, tab_geometry.py, interlock_geometry.py, profile_chain.py; `_failures` is now
  `error_messages.py:failures`; scripting.md on make_interlock ("raises before anything is created", "adds fingers or
  tabs") contradicts the code. Code findings: folded-bars/states.md, joints/states.md, both flows.md.
- L9 Batch B in progress: assess of the workspace says high risk (docs/security/threat-model.md, signal security), review
  due. Plan: T5 (libraries + threat model) gets its own commit and review once settled; T6-T8 go in another commit.
- L10 T7 recompute-and-observers + profile-pattern + parametric-line done. Glossary for T10: new View restore, Replaced
  piece, Message helpers; fix NewestPieceObserver, PieceFollower, Document mark ("at the first object computed" on 1.1.4
  headless), Document restore, Recompute MaxProFrame objects. For T9: the two view_restore.py messages, the bent piece
  row, the argument errors of `_utils.py` (resolve_object, check_subelement, check_choice); scripting.md on `count` of
  make_profile_pattern in Between faces. ADR 0007 holds.
- L11 T8 architecture + operations + adr done; ADRs 0001-0005, 0007, 0008 hold. ADR 0006 contradicted for bent pieces:
  left untouched (stale), a new ADR is needed. Glossary for T10: new Factory, AGENT_API / agent adapter, Affected tests,
  Draft run, Hotfix branch; fix Gate job. Guides to report: docs/ci.md (`--timeout 180`, nightly.yml also reads timeout
  and shards, "No automated commits"), README.md ("every change runs on ..."). CI finding: a PR that only edits
  docs/scripting.md skips tests/test_scripting_doc.py; a hotfix branch gets no CI by itself.
- L12 T6-T8 committed fe4a13f9; assess: passive, reviewDue false.
- L13 T5 libraries + threat model done. Glossary for T10: new Qualified name, Name key, Section asset guard, Repacked
  copy, Refused / unreadable asset; fix Asset provenance (sha256 of the root), Library registry. For T9: classes
  SectionAssetRefused, SectionAssetUnreadable, FileTooLarge, NotARegularFile with their messages, the two notices under
  the library list, "Cannot recalculate weights for…", the safe_xml row. Guides to report: folder-libraries.md
  ("Fail-Closed Registry" holds for writes only; no qualified names), library-zip.md (section validation),
  dxf-section-import.md (size limit). Code findings: libraries/states.md 7-12, threat-model.md.
- L14 T5 committed 8575fe54; native review (risk, readability) approved, lineage review-5f9ec39c9d5684f0, with three non-blocking notes (R2-001..003), applied in the next commit.
- L15 Notes of the T5 review applied in eab1a46a; its own review (readability) approved, lineage review-515b247365c6ef17.
- L16 T9 errors.md + scripting.md done; the worked example is unchanged. joints/README.md finding on scripting.md updated.
  Code findings (read, not run): make_cutout_sketch / make_extruded_cutout take no Name; make_cutout_sketch leaves its
  sketch when the face name is wrong; make_bom_from_objects raises `Can't fit` after writing the BOM; docstring of
  make_profile_pattern on `count`.
- L17 Commits: batch A 9c38b5f0; batch B fe4a13f9 (T6-T8), 8575fe54 + eab1a46a (T5); T9 2744ca80; T10 in the commit that
  adds this line. T10: 33 terms added, 32 corrected, 115 checked and unchanged; docs map updated. docs-check: only ADR
  0006 (left stale on purpose: bent pieces need a new ADR) and the 13 guides without front matter. Mermaid not rendered.
