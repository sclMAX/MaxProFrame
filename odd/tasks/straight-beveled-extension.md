# Extending a beveled end of a straight profile leaves a slot

Status: fixed, PR #272; the user chose option 1 of the question below (2026-12-28).
Not a fault of the curved profiles: v1.17.4 does the same.

## Case (measured on FreeCAD 1.1.4, main b69870c and v1.17.4, same numbers)

- Profile: square tube 50x50x2, centered on its path, straight, 0 to 400 mm along X. Area 384 mm2.
- Bevel at the end at X = 0: `BevelBCutY` = 30 degrees. It turns about the axis: one side of the tube goes to -14.43 mm, the
  other one is cut back to +14.43 mm.
- Extend / Cut, by face, up to the face at X = -75 of a square beam across it.

| | Expected | Got |
|---|---|---|
| Length | 475.0 | 475.0 |
| Volume | 182400.0 mm3 | 180403.5 mm3 (1996.5 less) |
| Shape | whole tube, square end | whole at both ends, with a triangular slot from X = 0 to 14.43, in half of the section |
| Side Y+ (middle of its wall) | 475.0 mm of metal | 461.43 mm |
| Sides Y-, Z-, Z+ (middle of the wall) | 475.0 | 475.0 |
| Status | Valid | Valid, one solid |
| Piece table, `cut_ends` | 475.0, 0.0 / 0.0 | 475.0, 0.0 / 0.0 |

At 45 degrees: 178942.0 for 182400.0 mm3, slot up to X = 25. `BevelBCutX`, -30 degrees and a target 5 mm past the end behave the
same. Without a bevel, or when the other end is extended, the piece is right.

## Effect

The list asks for a plain 475 mm bar with square cuts, which is what the user wants to make. The model shows a slot nobody asked
for, and its volume is short by about 1 to 2 %; the weight goes by the length of the profile and is not touched.

## Cause (read, not tried)

`MiterPlane.extension` adds a prism from the end of the path outwards; the bevel cut into the piece past that point is left.
An End Miter that extends uses the same prism: not measured. A bent piece leaves the bevel out when it is extended
(`EndCuts.extended`) and gives the expected volume.

## Fix

`TrimmedProfile._whole_end`: an extension takes with it what the bevel of the profile had taken off that end. End Miter with
**Extend** had the same slot (1996.5 mm3 less in the case above) and is fixed too. Not filled, as before: when the cut is all
inside the piece, which keeps its bevel; when a trim, a hole or a cutout already cut the face of the bevel, not to give back what
it took; when the offset of that end is negative.

Checked on 1.1.4 and 26.3: 108 random pieces of nine families, with other anchors, rotations, offsets, bevels at both ends and
oblique targets, against the same piece without that bevel: the same solid, the same length. Left: on pipes, round bars and some
double bevels FreeCAD does not join all the faces, so a line stays on the surface where the bevel was.

The 39 documents of v1.17.4 of the session of E2 (5343 objects, none with a beveled end extended): identical on 1.1.4 and 26.3,
shapes, links and lists.

## Documents saved with the slot

A Drill Hole goes by a vertex of its piece and a Cutout by a face. Where one was made ON a piece with the slot, its faces and
vertices change when the slot goes. Four documents were made with main (64 holes and 8 cutouts on 64 such pieces) and
recomputed with the fix: in the two read before the probe stopped, 10 holes moved, up to 400 mm, and stayed Valid, most of them
without the warning "The reference vertex changed"; 4 holes and cutouts went into error. Documents without a hole or cutout on
such a piece only lose the slot.

Options:
1. (Recommended) Only trims made from now on leave the end whole; saved ones keep their slot until they are edited, told by a
   hidden mark on the new ones. No saved project changes. Cost: one more property, and old pieces keep the slot, which does not
   change their length nor their list.
2. Fix them all when recomputed, and say in the release notes to check the holes on extended beveled ends. Simple, but it moves
   holes without a word.
3. Leave it as it is: the lists are right, only the drawing is wrong.

Done as option 1: `WholeEnds`, a hidden property of the trims made from now on. One saved without it keeps its slot when it is
recomputed, and gains it when the Extend / Cut or the End Miter panel changes it (Cancel, or an OK that changes nothing, leave
it as it was). What stands on it may then move, as when its target or its gap change.
`TrimmedProfile._whole_end` cuts the end square before the extension is added.

First gentle-ai-verify (c2aa1d1): simple extensions, saved documents and undo right; five blocking cases, fixed. A miter over an
extension gave back the holes in it, and a notch in the bevel was filled: the end is now cut square as far as the bevel goes and
goes on from there, only while that end is as the profile makes it. OK without a change rounded a saved gap (1.5875 to 1.59) and
took the trim for changed: an untouched gap is kept as it was, in both panels. "Too far" named End Miter in Extend / Cut. The
length of pipes: an older fault, PR #284, that this branch needs.

Second gentle-ai-verify (27bfe34): not ready, fixed. Merging the faces (`removeSplitter`) raises an error without text on some
pipes, in main too (20 of 216 beveled pipes extended, 1.1.4 and 26.3): the solid is then used with its lines (`_merged`). Two equal
pipes cut one by the other may leave all of one, so an end was taken for changed and kept its slot: told by volume and center now
(`_same_solid`). A saved trim changed in its panel left 18 of 18 cutouts on it in error: with a cutout on it, it keeps its slot
(`ends_whole_once_changed`); drill holes keep their place by themselves since PR #274. Known: a short piece whose bevels overlap
keeps the slot, as in main; a gap set by an expression with the preview off keeps it until the next change; a cutout made where
the bevel had taken the wall is covered when the end is filled.

Third gentle-ai-verify (734717d): one blocking fault, fixed. Sections of about 120 mm or more kept the slot, as in main, when the
other end had been trimmed first: the limit for two equal volumes was absolute and the rounding grows with the volume, so it is
relative now. A drill hole on a saved trim that went by a corner of the slot slid 87 mm without a warning once the panel changed
the trim: under a drill hole the slot stays too. Not a regression, left: a round piece with lines on it gets another ID than an
equal one without them.

Fourth gentle-ai-verify (7c0e82a): large sections, saved trims, holes and cutouts right (433 + 128 cases). One case of the same
family left, so work stops here until it is decided: a pipe or round bar beveled at both ends, one end cut back into the piece
first and the other one extended then, keeps its slot, as in main, in 26 of 45 pieces made so; none of 237 other round pieces.
Valid, with the right length and lists. Cause: the volume of round solids is rounded up to 5e-7 of itself, above the limit of
`_same_solid`; its center check would also fail far from the origin. Suggested: 2e-6 for round sections, and each center divided
by its own volume.
