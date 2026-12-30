# MaxProFrame frame workflow

Model welded frames from catalog profiles: a path sketch, one profile per edge, mitered corners, checked with describe, then the BOM and cut list.

## Workflow

1. **Pick the section.** Families, sizes and libraries (`material`) come from the installed catalogs, so read them
   with `maxproframe.find_profiles` instead of guessing. Without params it lists the families
   (`{families: [{family, sizes, materials}], total}`); with `family` and/or `query` (for example
   `{"family": "Square Hollow", "query": "40x"}`) it returns `{profiles, total, truncated}`, at most `limit`
   (default 50) sizes: narrow the query when `truncated` is true. `dims` are in mm, `weight` in kg/m.
2. **Draw the path.** Any sketch, wire, `Part::Line` or parametric line. With MaxFCAgent: `partdesign.body`, then
   `sketch.create` on `XY` with a `rectangle` (its edges are Edge1..Edge4: bottom, right, top, left) or `line`s,
   fully constrained. The profiles are not put in the Body: they go beside it.
3. **One profile per edge.** `maxproframe.make_profile` with `edges` `[{"name": "Sketch"}]` (every edge) or
   `[{"name": "Sketch", "sub": ["Edge1", "Edge3"]}]`, the `family` and `size`, and optionally `alignment`
   (`{"x": "Left|Center|Right", "y": "Bottom|Center|Top"}`), `offset_x`/`offset_y` (mm), `rotation` (degrees). The
   profiles come back in edge order; FreeCAD names them `Profile_000`, `Profile_001`, ...
   Edges may be straight or open circular arcs. Straight edges and arcs joined tangent make one bent piece, a single
   profile over all of them; `"one_piece": false` makes one profile per edge instead, to weld. The result's `warnings`
   say where a sharp corner, a fork or edges that nearly join split a bent path. A bent piece
   is mitered, extended or cut at its straight ends. To extend or cut another piece up to it, give a flat face of one of
   its straight runs, never the whole piece. `maxproframe.notch` refuses it for now.
4. **Miter every corner.** One `maxproframe.end_miter` per piece, with the pieces it meets as `trimming_boundary`:
   at a frame corner, its two neighbours. Boundaries are the profiles, not their miters. The result,
   `<piece>_Mt`, is now the piece: describe it and list it in the BOM. A T joint takes `maxproframe.notch` or
   `maxproframe.extend_cut` instead.
5. **Check with describe.** The core `describe {object, sub?}` hands MaxProFrame pieces to MaxProFrame
   (`"describer": "maxproframe"`). On each piece it gives `length`,
   `ends.A`/`ends.B` with each treatment (a corner miter of a rectangle reads `"angle": 45.0`) and
   `unresolved_treatments`, which should be empty. With `sub` (`"Face3"`), it tells whether that face is an end
   (`role: "end"`, `end: "A"`) or a side (`side`, `layer`, `wall`).
6. **BOM and cut list.** `maxproframe.make_bom` with the End Miters (or the group holding them) and
   `"cut_list": true`. It returns the sheets and `bom_rows` / `cut_list_rows` as written: compare their lengths with
   describe. Length cells are plain numbers (`"640.0"`); text cells such as the angles and the cut list titles use the
   decimal separator of FreeCAD's language (`"45,0"` in Spanish), so read angles from describe.

## Conventions

- **Units and frame.** Lengths in mm, angles in degrees, every describe point in global coordinates
  (`"frame": "global"`): the placements of the Parts and Bodies holding a piece are applied.
- **End A.** End A is the end the cut list and `BevelACut` call A: the lower position along the piece's axis
  (`axes.z` runs from A to B). It is not necessarily the first vertex of the path edge: `path.points` gives which
  path point is at A and which at B.
- **Cut angles per end.** The `CuttingAngleA`/`CuttingAngleB` properties hold the cut angles of ends A and B;
  `ends.A` and `ends.B` give each treatment of those ends with its boundary.
- **References round-trip.** An object goes in by its Name, or by its Label when no object has that Name; a Label
  two objects share is refused with both Names listed, so prefer the Names results return. Every reference describe
  returns, `{"name", "label", "sub"}`, can be passed unchanged where a tool takes `{name, sub}` (`edges`,
  `trimming_boundary`, `extend_cut` `target`); its `label` key is ignored there, as `name` decides.
- **Errors list the options.** A wrong family, size, library, Name, edge or face is `invalid_params` whose message
  names the param and the valid options or the closest ones (`'Edge9' is not an edge of Sketch. Valid:
  Edge1..Edge4`). Fix that param and call again; nothing was changed.
- **No recompute, no transaction.** The core runs each call (or a `batch`) as one undo step and recomputes, before
  each step that follows a mutating one too.

## Worked example

Run the two blocks in order on one new, empty document: a 600 x 400 rectangle of 40 x 40 x 3 tube with four
45 degree miters, then its BOM and cut list.

The path, with MaxFCAgent's core tools:

```json
{
  "command": "batch",
  "params": {
    "steps": [
      {"command": "partdesign.body", "params": {}},
      {"command": "sketch.create", "params": {
        "body": "Body", "plane": "XY",
        "geometry": [{"type": "rectangle", "corner": [0, 0], "width": 600, "height": 400}],
        "constraints": [
          {"type": "lock", "geo1": 0, "pos1": "start"},
          {"type": "distance", "geo1": 0, "value": 600},
          {"type": "distance", "geo1": 1, "value": 400}
        ]}}
    ]
  }
}
```

The frame: profiles, miters, the check and the BOM. Each End Miter has the two neighbours of its profile as
boundaries (Profile_000 is the bottom side, Profile_001 the right one, and so on).

```json
{
  "command": "batch",
  "params": {
    "steps": [
      {"command": "maxproframe.find_profiles", "params": {"family": "Square Hollow", "query": "40x3"}},
      {"command": "maxproframe.make_profile", "params": {
        "edges": [{"name": "Sketch"}], "family": "Square Hollow", "size": "40x3.0"}},
      {"command": "maxproframe.end_miter", "params": {
        "trimmed_body": "Profile_000", "trimming_boundary": [{"name": "Profile_003"}, {"name": "Profile_001"}]}},
      {"command": "maxproframe.end_miter", "params": {
        "trimmed_body": "Profile_001", "trimming_boundary": [{"name": "Profile_000"}, {"name": "Profile_002"}]}},
      {"command": "maxproframe.end_miter", "params": {
        "trimmed_body": "Profile_002", "trimming_boundary": [{"name": "Profile_001"}, {"name": "Profile_003"}]}},
      {"command": "maxproframe.end_miter", "params": {
        "trimmed_body": "Profile_003", "trimming_boundary": [{"name": "Profile_002"}, {"name": "Profile_000"}]}},
      {"command": "describe", "params": {"object": "Profile_000_Mt"}},
      {"command": "describe", "params": {"object": "Profile_001_Mt"}},
      {"command": "describe", "params": {"object": "Profile_002_Mt"}},
      {"command": "describe", "params": {"object": "Profile_003_Mt"}},
      {"command": "maxproframe.make_bom", "params": {
        "objects": ["Profile_000_Mt", "Profile_001_Mt", "Profile_002_Mt", "Profile_003_Mt"], "cut_list": true}}
    ]
  }
}
```

Each describe result shows one `miter` of `"angle": 45.0` in `ends.A` and in `ends.B`; the BOM and the cut list
give the same lengths as describe's `length`.
