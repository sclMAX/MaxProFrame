---
title: Cuts — End Miter, Extend / Cut, Notch
owner: sclMAX
sources:
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/cut_ends.py
  - freecad/maxproframe/miter_geometry.py
  - freecad/maxproframe/miter_joints.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/recompute_gate.py
verified: a65d5221
status: current
---

# Cuts

Cuts shape the ends of a profile against other profiles. Each cut is one parametric FreeCAD object, a **trim**
(`TrimmedProfile` proxy on a `Part::FeaturePython`, `freecad/maxproframe/trimmed_profile.py:TrimmedProfile`), that
wraps the piece it cuts and recomputes when that piece or its target changes. The value of
`TrimmedProfileType` picks the joint (`trimmed_profile.py:JOINTS`):

- **End Miter** (`MaxProFrame_EndMiter`, shortcut `M, M`): click two or more profiles, and the tool miters every
  corner they form; of two profiles that meet at both ends, the corner nearest the clicks. Each profile is cut, and optionally extended, up to the plane that bisects the corner
  (`create_end_miter_tool.py:CreateEndMiterCommand`, `miter_geometry.py:miter_plane`).
- **Extend / Cut** (`MaxProFrame_ExtendCut`, shortcut `M, E`): the profile end nearest a target (a planar face or a whole
  profile) is extended or cut so it ends on the target plane, with an optional gap
  (`create_extend_cut_tool.py:ExtendCutCommand`, `trimmed_profile.py:TrimmedProfile._extend_cut`).
- **Notch** (`MaxProFrame_Notch`, shortcut `M, N`): the target profile, optionally grown by a clearance, is cut
  out of the profile. The piece that reaches the far end stays, so it fits the exact outline of the target. Notches saved
  without [`OneCut`](data.md#data-dictionary) split the profile instead: the solid is the same, but its faces have other
  names, so [they are not converted](flows.md#notch-create): the holes and cutouts on them could move
  (`create_notch_tool.py:NotchCommand`, `trimmed_profile.py:TrimmedProfile._notch`).

End Miter and Extend / Cut also work on the straight ends of a bent piece: see
[Bent pieces](#bent-pieces).

The commands sit in the `MaxProFrame` toolbar (`freecad/maxproframe/init_gui.py`, `toolbox_maxproframe`). The
step-by-step guide for users is [docs/tutorial.md](../../tutorial.md) (sections "Via End Miter Command", "Via Notch
Command", "Via Extend / Cut Command"). Terms are defined in the [glossary](../../glossary.md).

## Components (C4 level 3)

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI process: MaxProFrame workbench"]
        cmdM["CreateEndMiterCommand"]
        cmdE["ExtendCutCommand"]
        cmdN["NotchCommand"]
        panM["EndMiterTaskPanel"]
        panE["ExtendCutTaskPanel"]
        panN["NotchTaskPanel"]
        gate["RecomputeGate"]
        vp["ViewProviderTrimmedProfile"]
    end
    subgraph model["Document model"]
        mkM["make_end_miter_profile"]
        mkT["make_target_joint"]
        tp["TrimmedProfile proxy"]
        obs["TrimPlacementObserver"]
        bent["BentMember"]
        geo["miter_geometry"]
        joints["miter_joints"]
        ends["cut_ends"]
    end
    cmdM --> panM
    cmdE --> panE
    cmdN --> panN
    panN -->|"subclass of"| panE
    panM --> joints
    panM --> mkM
    panE --> mkT
    panM --> gate
    panE --> gate
    mkM --> tp
    mkT --> tp
    tp --> geo
    tp -->|"meeting_pairs"| joints
    tp -->|"bent piece"| bent
    bent -->|"end_bar, bent_parts"| prof["Profile proxy (profiles)"]
    tp -->|"mitered: bent solid"| prof
    tp -->|"observers.ensure"| obs
    vp -->|"setEdit opens"| panM
    vp -->|"setEdit opens"| panE
    ends -->|"reads finished solid, or the cuts of a bent piece"| tp
    tp -->|"Shape.cut, BOPTools slice"| occ["FreeCAD Part / OCC (external)"]
```

| Component | Responsibility | Code |
|---|---|---|
| `CreateEndMiterCommand` | Opens the End Miter panel with the preselected pieces (a whole Folded Bar stands for its free-end tubes). | `freecad/maxproframe/create_end_miter_tool.py:CreateEndMiterCommand.Activated` |
| `EndMiterTaskPanel` | Lists members, plans joints (markers for joints and skipped points), previews the miters in one transaction, edits Extend and Gap of an existing miter and its partner miters. | `create_end_miter_tool.py:EndMiterTaskPanel` |
| `find_joints` | Finds two-member corners from path ends and reports points where three or more members meet (`SkippedPoint`). Two members may meet at a second pair of ends when one of them is bent (`meeting_pairs`). | `freecad/maxproframe/miter_joints.py:find_joints`, `meeting_pairs` |
| `make_end_miter_profile` | Creates one End Miter trim (`<Name>_Mt`) in the container of its body, after [checking its arguments](flows.md#created-from-a-script). | `create_end_miter_tool.py:make_end_miter_profile` |
| `ExtendCutCommand` / `ExtendCutTaskPanel` | Target plus profiles. Validates picks, previews live, Flip side (KeepEnd), Apply and continue, edit with an Fx-bound Gap. | `freecad/maxproframe/create_extend_cut_tool.py:ExtendCutTaskPanel` |
| `NotchCommand` / `NotchTaskPanel` | The Extend / Cut panel with a whole-profile target and auto preview off by default. | `freecad/maxproframe/create_notch_tool.py:NotchTaskPanel` |
| `make_target_joint` | Creates an Extend Cut or Notch trim (`<Name>_Tr`) in the container of its body, after [checking its arguments](flows.md#created-from-a-script). | `create_extend_cut_tool.py:make_target_joint`, `make_extend_cut_profile`, `create_notch_tool.py:make_notch_profile` |
| `TrimmedProfile` | Proxy: properties, `execute` dispatches to `_notch` / `_end_miter` / `_extend_cut` (a bent piece: `work_out_bent_miters`), copies profile data, tracks the target face of an Extend Cut. | `freecad/maxproframe/trimmed_profile.py:TrimmedProfile` |
| `BentMember` | A bent piece seen as two straight bars, one along the straight run at each end. Refuses the ends that take no cut. | `trimmed_profile.py:BentMember` |
| `TrimPlacementObserver` | Touches the trims whose body and target sit in different containers when one of those containers moves, keeps the in-memory face memory across Undo / Redo, and drops what is kept by object name when a shape changes, or an object or document goes (see [data](data.md)). | `trimmed_profile.py:TrimPlacementObserver` |
| `ViewProviderTrimmedProfile` | Hides the wrapped bodies, shows the per-joint icon, opens the matching panel on double-click, and shows the body again on delete. | `trimmed_profile.py:ViewProviderTrimmedProfile` |
| `miter_geometry` | `Member` (path edge plus placed section), `MiterPlane` (extension prism, removal half-space, cut angle), `real_stretch`, `MiterError`. | `freecad/maxproframe/miter_geometry.py` |
| `RecomputeGate` | Holds clicks, previews and dialog buttons that arrive while a panel recomputes. Documented in [recompute and observers](../recompute-and-observers/README.md). | `freecad/maxproframe/recompute_gate.py:RecomputeGate` |
| `cut_ends` | Reads the cut angle of each end and the Ends symbol from the finished solid (of a bent piece, from the straight bar it is bent from), for the BOM and the piece table. | `freecad/maxproframe/cut_ends.py:cut_ends` |

> Inferred: `cut_ends` lives with the cuts because it reads what the cuts produce, but its only callers are
> `create_bom.py` and `piece_table.py`, so it is documented here and consumed by [output](../output/README.md).

## Bent pieces

What a bent piece is belongs to [profiles](../profiles/README.md). A cut takes one as follows; the same rule
(`profile_chain.py:miter_problem`, `bent_problem`) runs in the panels, in the `make_*` functions and in
`TrimmedProfile.execute`:

| Joint | Piece being cut | Target or partner |
|---|---|---|
| End Miter | straight, or bent over several path edges | straight, or bent over several path edges |
| Extend / Cut | straight, or bent over several path edges | straight, or a flat face of a straight run of one bent over several path edges (`trimmed_profile.py:target_problem`) |
| Notch | straight only | straight only |

Even where bent pieces are taken, these are refused: a piece over a single arc, a Link to a bent piece, one with a hole
or cutout under the cut, and a loop mitered with itself. The message is "{} is a bent piece: this tool does not follow
its bends yet." (`profile_chain.py:_problem`).

Each end of the piece is cut as the end of a straight bar along the straight run it finishes in
(`trimmed_profile.py:BentMember`). The solid is then made again from the profile with those ends cut
(`trimmed_profile.py:work_out_bent_miters`, `profile.py:Profile.mitered`), so no other leg is touched. An end is
refused at recompute when:

- the path is closed, or the end finishes in a bend (`BentMember.check_end`);
- the cut goes further into the piece than its straight run (`profile.py:Profile._beveled_ends`);
- a trim made before left that end shorter, so the cut does not reach its target (`BentMember.check_reach`). The
  message names that trim.

Which end an Extend / Cut takes is in [states](states.md#which-end-of-a-bent-piece-is-cut).

## Depends on / used by

- Uses: [profiles](../profiles/README.md) (every trim is built on a profile: `_utils.py:get_profile_from_trimmedbody`,
  its path edge via `TrimmedProfile.getTarget`), [folded bars](../folded-bars/README.md) (`folded_bar.segment_at`,
  `release_piece`, `folded_bar_ends.free_end_tubes`, `folded_chain.base_profile`),
  [recompute and observers](../recompute-and-observers/README.md) (`observers.ensure`, `RecomputeGate`),
  `ff_tools.py:place_in_container_of`, `expression_fields.py:bind` (Fx on the Gap while editing).
- Used by: [joints](../joints/README.md) (fingers need an End Miter corner:
  `miter_finger_interlock.py`, tabs read Extend Cut trims: `tab_interlock.py`), [cutouts and holes](../cutouts-and-holes/README.md)
  (a cutout can wrap a trim: `extruded_cutout.py`), [profile pattern](../profile-pattern/README.md)
  (`profile_pattern.py` reuses `_target_frame`, `_on_plane`, `face_normal`), [output](../output/README.md)
  (`CuttingAngleA/B`, `Length`, `cut_ends`, BOM warning in `create_bom.py`; `populate_ids.py:bent_cuts` reads the cuts of
  a bent piece through `BentMember`), `describe.py` (end treatments: `_trim_treatments`) and `agent_tools.py`, which
  calls the `make_*` functions.
- Configuration: the remembered "Update automatically" check boxes `Miter Auto Preview`, `Extend Cut Auto Preview`
  and `Notch Auto Preview` (see [config](../../operations/config.md)).

## Findings

- The tutorial (`docs/tutorial.md`, "Via Extend / Cut Command") says that choosing another target, also when editing,
  puts every profile back to **Auto**. That holds for straight pieces; an edited trim of a bent piece keeps its end
  (`create_extend_cut_tool.py:ExtendCutTaskPanel._keep_end`, `_held`), as its "Bent pieces" section says.

## Open questions

- Should `TrimmedProfileType`, `TrimmedBody` and `TrimmingBoundary` stay editable in the property editor?
  None of them is read-only (no `setEditorMode` in `trimmed_profile.py:TrimmedProfile.__init__`). See
  [states findings](states.md#findings). TBD (owner: sclMAX). Answered for `KeepEnd`: setting it by hand is supported,
  and confirms the side of a cut that asks for it (`trimmed_profile.py:TrimmedProfile.onChanged`).
- Are `ApproxWeight` and `Price` of a trim meant to be those of the untrimmed profile? See [data](data.md#findings).
  TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Errors](../../operations/errors.md) ·
[C4 context](../../architecture/c4-context.md) · [Docs map](../../README.md)
