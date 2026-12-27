# Extending a beveled end of a straight profile leaves a slot

Status: noted, not started; waits for the user's decision. Not a fault of the curved profiles: v1.17.4 does the same.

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
for, and its volume and weight are short by about 1 to 2 %.

## Cause (read, not tried)

`MiterPlane.extension` adds a prism from the end of the path outwards; the bevel cut into the piece past that point is left.
An End Miter that extends uses the same prism: not measured. A bent piece leaves the bevel out when it is extended
(`EndCuts.extended`) and gives the expected volume.
