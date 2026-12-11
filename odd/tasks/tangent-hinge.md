# Tangent hinge: Folded Bar notches that keep the tube's rounded edges in the bend
A per-corner option of Folded Bars: start the V notch and the relief where the tube's rounded section edges end (the
tangent of the side wall), so those rounded edges bend with the outer wall and every notch cut crosses flat faces only.
Branch feat/folded-tangent-hinge (worktree ../MaxProFrame-tangent-hinge). Delivery: one PR, commits per task; push, PR
and merge stay the user's decisions.

## Specs
Notation (corner frame of unfolded_geometry.py): u along the bar, v across the bent wall from its outside face, w along
the bend axis; t = wall thickness, r = inside bend radius (outer radius less t), d = tube depth across the bent wall,
g = clearance, BA = bend allowance. Rs_out = the tube section's outer corner radius (Profile `RadiusLarge`),
Rs_in = its inner corner radius (Profile `RadiusSmall`), both only when the profile has `MakeFillet` on (0 otherwise).
Hinge height h = the v where the notch and the relief start.

- S1 Problem (L2, forum report, verbatim): "When dealing with thin-walled tubing, the laser beam hits the radius of the
  profile, forcing the machine head to angle toward the center of the circular cross-section. This results in a gap at
  the seam after bending, and the excess material is difficult to remove after cutting—which is far from ideal. I
  believe it would be beneficial to add an option that allows the cut path to be adjusted based on the radius of the
  tube's curvature." Today h = t: the plane v = t crosses the rounded edge whenever Rs_out > t (known limit,
  stepped-corners.md L7).
- S2 Option, off by default (L3, L4: option "B · Bisagra en la tangente", default "Desactivado (como hoy)"): each Folded
  Corner gets `TangentHinge` (bool, default False; `CornerSettings.tangent_hinge`). Off: h = t, every shape exactly as
  today; documents saved before get it off on restore and recompute to the same shapes.
- S3 Hinge height: on, h = max(t, Rs_out, t + Rs_in), from the profile of the segment before the corner (all the tubes
  of a chain are alike). A profile without rounded edges (MakeFillet off, or no radii) gives h = t: same as off.
- S4 Unfolded geometry, on: the V notch (and its apex test), the relief rectangle u in [0, BA], v in [h, t + r], the
  key's lower limit and the stepped band checks use h where they used t; the side wall band v in [t, h] stays through
  the whole bend zone. The relief discs keep radius r + t - h - g around each bend axis point (today r - g), so folded
  they keep the gap g to the inside of the hinged band. Every notch and relief cut of the side walls is a plane
  containing w at v >= h: it crosses the flat part of the side wall only (outer and inner faces).
- S5 Folded geometry, on: the bend strip is v <= h (not v <= t): its section at the bend start, rounded edges and the
  side wall band up to h included, is revolved by the bend angle around the bend axis. The folded bar is one sound solid
  with no overlap between the hinged band and the relief discs; the outer corners stay round with the bend radius.
- S6 Limit: on, the outer radius must be at least h + t (the hinged band keeps an inside radius of at least t, as the
  wall does today, S6 of folded-corners.md). Below it the corner is refused with today's radius message, whose range
  starts at h + t: "The outer radius of the corner between {} and {} must be between {min:g} and {max:g} mm."
- S7 Object and panel: the Folded Corner shows `TangentHinge` in group "Bend"; the Folded Bar panel shows it per corner
  (check box) with the same multi-select, Mixed, expression-less and remembered-value rules as the other bool corner
  field (`Key`); it is disabled while the open corner is selected (it does not fold). Spanish translations, tutorial, README and
  CHANGELOG describe it.

## Tasks
- T0 [S2] `CornerSettings.tangent_hinge` field (default False), so T1 and T2 share it. route=inline (parent);
  commit=2a064de [x]
- T1 [S1, S3-S6] unfolded_geometry + folded_geometry: hinge height from the profile, notch/relief/key/step checks at
  h, discs r + t - h - g, strip v <= h, radius limit h + t; tests with a rounded-edge tube (off unchanged, on: cut
  planes on flat faces, folded sound solid, refusal). route=gentle-ai-worker; commit=2a064de [x]
  (test_unfolded_geometry 74 OK, test_folded_geometry 23 OK)
- T2 [S2, S7] FoldedCorner `TangentHinge` + restore, folded_bar settings flow, Folded Bar panel check box, Spanish
  translation entries; tests. route=gentle-ai-worker; commit=43ccdc2 [x]
- T3 [S7] docs (tutorial, README, CHANGELOG), .qm regeneration, verify, full native run of the touched modules.
  route=parent / gentle-ai-verify; commit=(docs commit) [x] docs; native runs [x] (L7)
- Slices: 2a064de (geometry, 377 lines) and 43ccdc2 (object/panel/i18n) are separate review slices; one PR, or two
  chained PRs if the reviewer prefers (user's call at publishing).

## Log
- L1 User (2026-12-10): "listo ahora, que opciones tenemos para manejar este caso?" (after reading the forum report,
  https://forum.freecad.org/viewtopic.php?p=917026#p917026).
- L2 Forum report (verbatim, translated by its author with Google Translate): "I've had the chance to test the
  workbench in a real-world scenario—it's really impressive. I have a small suggestion regarding the bending of
  workpieces. When dealing with thin-walled tubing, the laser beam hits the radius of the profile, forcing the machine
  head to angle toward the center of the circular cross-section. This results in a gap at the seam after bending, and
  the excess material is difficult to remove after cutting—which is far from ideal. I believe it would be beneficial
  to add an option that allows the cut path to be adjusted based on the radius of the tube's curvature." Attachments:
  1.png (bent tube, red box on the outer corner next to the bent wall), 2.png (section detail: gap at the rounded edge;
  red dashed line on the flat side wall just inside the tangent line of the rounded edge).
- L3 Decision: the user selected option "B · Bisagra en la tangente (recomendada)" in the options table (A: corner
  relief removing the arc, C: model the radial cut, D: only document, were not chosen).
- L4 Decision: default behavior "Desactivado (como hoy)".
- L6 T2 evidence: test_russian_translation requires every current text finished in maxproframe_ru.ts; the parent added
  the 3 Russian entries ("Сгиб от касательной" + tooltip, to be confirmed by the Russian translator) and regenerated
  maxproframe_ru.qm (871 finished). The panel disables (not hides) the check box for the open corner, like Key.
- L7 Evidence: native FreeCAD 1.1.4, 32 modules matching fold/unfold/translation (test_unfolded_geometry 74,
  test_folded_geometry 23, test_folded_bar 56, test_folded_bar_panel 116, test_russian_translation 7, ...): all exit 0,
  0 failures, 0 errors (reports /tmp/gpF3TpqG/tmp.ju41lYg1XX). Full suite not run locally (hangs on GL test, CI).
- L8 Verify (gentle-ai-verify, Risk: item 3): S1-S7 met; differential base d59f47c vs feature with the option off,
  8 cases (sharp/rounded, key, clearance, Stepped, flipped, open corner): identical volumes, lengths, faces, boolean
  diff 0. Its two regression tests added in ceb0c1c.
- L9 Native review review-93542dc686286fef (lenses risk, reliability; escalated item 3): approved, acknowledged.
  Advisories: R3-001 (fixture cannot tell the hinge terms apart) fixed in 96a403f; R3-002 (tangent hinge with
  Interlock fingers not tested) left as a follow-up.
- L5 Design (parent): S6 limit chosen as h + t by analogy with S6 of folded-corners.md (inside radius >= t); S3 takes
  t + Rs_in too so the cut also lands on the flat inner face when the inner arc is not concentric.
