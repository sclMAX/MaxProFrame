---
title: Folded bars — flows
owner: sclMAX
sources:
  - freecad/maxproframe/create_folded_bar_tool.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/folded_bar_ends.py
  - freecad/maxproframe/folded_bent.py
  - freecad/maxproframe/unfolded_bent.py
  - freecad/maxproframe/folded_chain.py
  - freecad/maxproframe/folded_corner.py
  - freecad/maxproframe/folded_geometry.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/error_messages.py
  - freecad/maxproframe/_utils.py
verified: 5027b899
status: current
---

# Folded bars — flows

Every panel flow runs inside one document transaction: "Create Folded Bar" or "Edit Folded Bar"
(`FoldedBarTaskPanel._open_transaction`). OK commits it and Cancel aborts it. Messages are quoted from the code; how
each kind reaches the user is in [errors](../../operations/errors.md).

The panel shows its messages in one label at its bottom: the problems, then the recompute error of the preview, then why
the last click was not taken (`_show_messages`). A recompute error starts with the label of the bar
(`error_messages.py:failures`). The label is not coloured nor scrolled into sight. With no panel open, FreeCAD itself
notifies the bars a recompute leaves in error (`error_messages.py` module docstring).

## Create a folded bar from a chain

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as FoldedBarCommand
    participant P as FoldedBarTaskPanel
    participant FC as folded_chain
    participant UG as unfolded_geometry
    participant FB as folded_bar
    participant D as FreeCAD document
    U->>C: Folded Bar (pieces selected or not)
    C->>P: FoldedBarTaskPanel(selection), show_panel, addObserver
    loop each click on a tube piece
        U->>P: addSelection
        P->>P: add_member (refuse a tube another bar folds)
        P->>FC: build_chain(selection, open pair)
        P->>FC: cuts_at_folds
        P->>UG: check_settings(chain, settings, open settings)
        alt problems
            P-->>U: messages, OK disabled, preview dropped if it shows other pieces
        else no problem, after GAP_DELAY_MS or at once
            P->>D: openTransaction("Create Folded Bar")
            P->>FB: make_folded_bar or set_segments + update_corners
            FB->>D: addObject FoldedBar and FoldedCorners, recompute
            D-->>P: bar status (_failures)
            P-->>U: "Preview updated" or the recompute error
        end
    end
    alt OK
        U->>P: accept
        P->>P: _refresh, update_preview(force=True)
        alt problems or recompute error
            P-->>U: panel stays open with the message
        else valid
            P->>P: remember_values if changed
            P->>D: commitTransaction
        end
    else Cancel or dialog closed
        U->>P: reject or closed
        P->>D: abortTransaction (or removeObject if undo is off)
        P->>D: tips shown as before, recompute if changed
    end
```

- **Ordering.** The first piece is where the bar starts. On an open chain it must have a free end ("Select first a
  profile at one end of the chain: {} is in its middle."). A closed frame opens at the corner chosen in the panel,
  else where the first and last pieces meet, else at the start of the first path (`build_chain`). Two pieces that meet
  at both corners open at the first end of the path of the one of the lower Name when it is first in the bar, and at
  the other corner when the other one is: Remove swaps them. A click on either of them in the panel puts them in the order
  that folds the corner nearest it (`_fold_clicked_corner`).
- **New corners** start with the values last set in the panel, else `FIRST_VALUES`. OK stores them for the next
  session (`last_values`, `remember_values`; keys in [config](../../operations/config.md)).
- **Auto preview.** With "Update automatically" unchecked, the preview only runs on OK, which forces it
  (`update_preview(force=True)`). The check box state is saved under `Folded Bar Auto Preview`.
- **Dropped preview.** When the listed pieces no longer fold, the preview bar is removed. The expressions of its
  corners are kept for the next preview (`_drop_preview`, `_restore_kept_expressions`).
- **Waiting while a recompute runs** (S15). Recomputes pump Qt events. Any key, click, timer, OK or Cancel that
  arrives while any open document recomputes is queued, and runs after the recompute ends (`_busy`, `_wait`,
  `_RecomputeEnd`, `_defer`, `_run_waiting`). Running an OCC boolean inside the recompute would freeze FreeCAD
  (`_wait` docstring). This queue is the panel's own; see
  [recompute and observers](../recompute-and-observers/README.md) for the shared gate the other panels use.

## Recompute of a Folded Bar

```mermaid
sequenceDiagram
    autonumber
    participant D as FreeCAD document
    participant O as NewPieceObserver
    participant B as FoldedBar.execute
    participant FC as folded_chain
    participant UG as unfolded_geometry
    participant FG as folded_geometry
    alt GUI, or FreeCAD 26.3
        D->>O: slotBeforeRecomputeDocument (document marked)
    else FreeCAD 1.1.4 without the GUI
        D->>O: slotRecomputedObject, first object computed (document marked)
    end
    O->>D: follow_new_pieces: set_segments(bar, bar_tips(bar))
    D->>B: execute(bar)
    B->>FC: bar_chain: build_chain(tips, open corner pair)
    B->>B: _follow_tips (recompute touched tips first)
    B->>UG: unfold_bar: bar_settings, corner_interlocks, open_settings, unfold
    B->>FG: fold_bar(chain, unfolded)
    B->>UG: sound_solid
    alt one sound solid
        B->>D: Shape (bar frame), DevelopedLength, Family, Weight, Price
        B->>D: hide segment tips; warn if longer than Stock Length
    else ChainError or UnfoldError
        B-->>D: exception: bar in error with the message
    end
```

`follow_new_pieces` catches its own exceptions per bar and prints "MaxProFrame: {bar} does not follow its pieces:
{error}". The observer keeps a document marked when `follow` fails (`observers.PieceFollower` docstring). Without the GUI
on FreeCAD 1.1.4, a bar computed before the relink is computed again when the recompute ends: see
[states](states.md#following-without-the-gui). The last
`unfold` result is cached on the proxy for the Unfolded Bar (`FoldedBar.unfolded`).

## Edit a folded bar

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant V as ViewProviderFoldedBar
    participant P as FoldedBarTaskPanel(edited)
    participant FB as folded_bar
    participant D as FreeCAD document
    U->>V: double-click or Edit
    alt another task dialog is open
        V-->>U: "close the active task dialog before editing a folded bar."
    else
        V->>P: FoldedBarTaskPanel(edited=bar), show_panel, addObserver
        P->>P: _snapshot(bar), load corner values
        P->>D: openTransaction("Edit Folded Bar")
        U->>P: select corners, change fields, Remove, click tubes
        P->>FB: set_segments, update_corners
        FB->>D: recompute
        alt OK
            P->>P: update_preview(force=True)
            alt nothing changed (_unchanged)
                P->>D: abortTransaction (no Undo step)
            else
                P->>D: commitTransaction
            end
        else Cancel
            P->>D: abortTransaction
            P->>P: _restore_edited (links, corners, values, expressions)
            P->>D: recompute if anything was put back
        end
    end
```

- A value typed goes to every selected corner. A field whose value differs between them shows "Mixed values". A
  field driven by an expression only shows the value (`_present_fields`, `_field_changed`, `_driven`).
- With exactly one corner selected and its object existing, the number fields bind to it for the expression editor
  (`_bind_fields`). The open corner binds `Clearance` and `StepDepth` only.
- Remove: see [states](states.md#chain-open-bar-and-closed-frame). Pieces that leave the bar become visible again
  (`_show_removed`).

## Extend a folded bar

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant N as New-bar panel
    participant E as Edit panel
    participant FC as folded_chain
    alt editing a bar
        U->>E: click a tube
        E->>E: _extend_clicked (deferred out of observer dispatch)
        E->>FC: build_chain(selection + tube), then (tube + selection)
        alt one of them chains
            E-->>U: tube added at that end, preview follows
        else refused
            E-->>U: notice, OK unchanged
        end
    else new-bar panel, click on another Folded Bar
        U->>N: click the bar
        N->>N: _extend_other: clean, discard, close dialog
        N->>E: setEdit(bar), extend_with(listed tubes)
        E->>FC: _extend each tube that chains to an end
        E-->>U: why the first tube left out was refused
    end
```

## Unfold a bar

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as UnfoldBarCommand
    participant FB as folded_bar
    participant D as FreeCAD document
    participant UB as UnfoldedBar.execute
    U->>C: Unfold Bar (one Folded Bar selected)
    C->>D: openTransaction("Unfold Bar")
    C->>FB: make_unfolded_bar(bar)
    FB->>D: addObject UnfoldedBar, Label "<bar>_Unfolded", FoldedBar = bar, recompute
    D->>UB: execute
    UB->>FB: bar.Proxy.unfolded_bar(bar) (cache, or unfold now if touched)
    alt one sound solid
        UB->>D: Shape from X = 0 along +X
    else
        UB-->>D: UnfoldError "{bar} does not unfold into one solid: change its bend settings." or the _sound message
    end
    C->>D: commitTransaction
```

The user then exports the Unfolded Bar with File > Export (STEP, IGES, BREP), as the command tooltip says. Each call
makes another Unfolded Bar; the command does not reuse an existing one (`make_unfolded_bar`).

## Unfold a bent piece

The same command takes a bent piece in no Folded Bar: `make_unfolded_bar` calls `unfolded_bent.py:unfold_piece` once before
it makes anything, so a refusal leaves nothing. The command tells it in the status bar and the Report view
(`apply_in_transaction`).

1. The piece with its bevels and trims, without holes, is laid out by `folded_bent.unfold_bent`, as a chain of one.
2. Each hole and cutout is cut in that bar with the solid it cuts the piece with (`_cuts`), one for each copy of a pattern.
   `lay_out` moves it rigidly from the frame of the profile at its center to the same place along the bar: on a bend, to the
   same part of it, which the K-factor makes longer or shorter.
3. Refused: a cut that takes something off apart along the piece (`_in_one_place`), one on a side that does not follow the
   bend (`_stretch_under`), cuts not made one on another, and a cut whose shape is not what its values say.

The holes and cutouts that touch a bend of a bent piece of a Folded Bar are laid out the same way (`laid_tools`), from
`folded_bent.unfold_bent`.

The bar links the profile in `FoldedBar` and its newest piece in `BentPiece`; `NewPieceObserver` keeps the second one up to
date. On recompute a refusal leaves the bar in error with the reason.

## A cut tool on a tube of the bar

Drill Hole, Cutout, End Miter, Extend Cut, Notch and Interlock resolve a click on the bar with `segment_at` (see
[cuts flows](../cuts/flows.md) and [joints](../joints/README.md) for the tools themselves):

1. The clicked point must lie on exactly one planar face of one tube tip, parallel to the clicked face. Otherwise the
   tool shows "Click a straight part of the folded bar." (`straight_part_message`). With `nearest=True` (End Miter,
   Notch, the profiles of an Extend Cut) the nearest tip is taken instead.
2. A whole bar picked with no face stands for its free-end tubes (`folded_bar_ends.free_end_tubes`). A closed one
   stands for none. As an Extend Cut target it is refused: "Click a face of the folded bar."
3. The new piece is built on the tube, not on the bar. At the next recompute `NewPieceObserver` relinks the bar to
   it (recompute flow above). A trim, hole or cutout a script makes on a tube is followed the same way.
4. A tool that removes a preview piece outside an aborted transaction first calls `release_piece`, so the bar never
   links a removed object.

## Checks of the make_ functions

The factories need no GUI and open no transaction. How to call them is in
[scripting](../../scripting.md#folded-bars-and-interlocks). An object is given as itself, its Name or its unique Label
(`_utils.py:resolve_object`).

| Function | Refused with `ValueError`, nothing made | Not refused: what stays in the document |
|---|---|---|
| `folded_bar.py:make_folded_bar` (recomputes) | no piece ("A Folded Bar needs tube pieces: none given."); a piece that is not found; a wrong number of corner settings, when the pieces chain (`_per_corner`) | pieces that do not chain: a bar in error without corners. Settings that do not unfold: a bar in error with its corners |
| `folded_bar.py:make_unfolded_bar` (recomputes) | a straight piece or another object ("{} is not a Folded Bar."); a bent piece in a Folded Bar, in error, not recomputed, or with a cut that has no place on the bar | a Folded Bar that does not unfold: an Unfolded Bar in error |
| `folded_corner.py:make_folded_corner` (does not recompute) | an object that is not found; an unknown joint (`_utils.py:check_choice`) | the corner is made but no bar links it: the caller adds it to `Corners`, as `update_corners` does |

- **Unknown joint in `make_folded_bar`.** The joint is checked by `make_folded_corner`, after the bar was added. The
  `ValueError` then leaves in the document the bar, linked to its pieces and without `Corners`, and the corners made
  before the wrong one.
- **`open_corner` that does not suit the pieces**, for example on an open chain: `build_chain` refuses it, so the bar is
  made without corners. The recompute builds the chain without the pair, and the bar reports "The corner between {} and
  {} has no Folded Corner object." instead of what was wrong with the pair.
- **Not checked:** a tube that another bar already folds, and cuts at a folded corner. Only the panels refuse them.

> Inferred: these three points come from reading `make_folded_bar`, `update_corners` and `bar_chain`; they were not
> reproduced.

## Failure catalogue

| Check | Message (exact text, `{}` filled with labels) | Raised in | Seen as |
|---|---|---|---|
| Fewer than two profiles | "Select at least two profiles that meet end to end." | `build_chain` | panel message, bar in error |
| Not a profile / duplicate | "{} is not a profile." / "{} is selected more than once." | `build_chain` | same |
| Family | "{} is a {} profile: only Square Hollow and Rectangular Hollow tubes can be folded." | `_check_tubes` | same |
| Size or material | "{} is not the same tube as {}: {} instead of {}." | `_check_tubes` | same |
| Path | "{} has no path to fold." / "{} follows a curved path: only straight profiles can be folded." (a path that is neither straight nor bent) | `_path_ends` | same |
| Bent piece in error | "{} is in error." | `bent_axis.bent_path` | same |
| Stepped open corner with a bent piece | "{} is bent: the open corner of its frame cannot be Stepped, set its Joint to Miter." | `folded_bent._refuse_stepped` | same |
| Cut on a bend | "{} is on a side of {} that does not follow its bend there: it has no place on its straight bar." / "{} cuts {} in places that are apart along it: they have no one place on its straight bar. Use a cut for each." / "{} is not up to date: recompute it, and check its sketch and values." | `unfolded_bent.laid_tools` | same |
| Cut on a bend, up to a fold | "{} has a cut on a bend that reaches its fold: move it, or leave more straight between them." | `_check_runs` | same |
| Straight next to a bend | "{} needs at least {need} mm of straight between its fold and its bend: it has {length} mm." | `_check_runs` | same |
| Bends across the bar | "The bar goes through itself with the bends of {}." | `folded_bent._joined` | recompute error of the preview, bar in error |
| Topology | "More than two of the selected profiles meet at one point." / "The selected profiles do not form one chain: {} meets none of the others." / "The selected profiles do not form one chain." | `_meeting_points`, `build_chain` | same |
| Corner geometry | "{} and {} are in line: there is nothing to fold." / "{1} turns back on {0}: a corner can fold less than 180 degrees." / "… bends across a corner of the tube: its walls must be parallel to the bend." / "{1} does not continue {0} across the fold: give both the same anchor, offsets and rotation." | `folded_chain._corner` | same |
| Open corner | "Only a closed frame has an open corner: …" / "{} and {} do not meet at a corner." / "The open corner must be at one end of the first selected profile ({})." | `build_chain` | same |
| Cut at a fold | "{} cuts {} at its folded corner with {}: delete it." (closed frame: "… or make that corner the open one.") | `cut_at_fold_message` | panel only |
| Radius | "The outer radius of the corner between {} and {} must be between {min} and {max} mm." | `_Bend.check_radius` | panel, bar in error |
| K-factor | "The K-factor of the corner between {} and {} must be between 0 and 1." | `_Bend.check_k_factor` | same |
| Step | "The step depth of the corner between {} and {} must be between {min} and {max} mm." / "The step of the corner between {} and {} does not fit at this angle: make the step depth smaller." | `_check_step_depth`, `_step_misfit` | same |
| Key | "The key does not fit in the notch between {} and {}: make it smaller." / "… with this radius: make the radius smaller or turn the key off." | `_Bend.check_key` | same |
| Tube length | "{} is too short for the radius of its corners." / "{} is too short for the stepped joint of the open corner." | `_check_lengths`, `_check_open_lengths` | same |
| Corner object | "The corner between {} and {} has no Folded Corner object." | `bar_settings` | bar in error |
| Interlock | "The interlock between {} and {} is not on a folded corner of {}." / "The corner between {} and {} has two interlocks: {} and {}." | `corner_interlocks` | bar in error |
| Solid | "{} does not fold into one solid: change its bend settings." / "{} does not fold into a valid solid: check the cuts on its tubes (…)." | `FoldedBar.execute`, `_sound` | bar in error |
| Extend refusals | "{} is another Folded Bar: a tube folds into one bar only." / "{} is a closed frame: it takes no more tubes." / "{} is folded by {}: a tube folds into one bar only." / "{} meets neither end of the bar." | `_extend`, `add_member` | panel notice |
| Stock length | "{}: its developed length ({:.1f} mm) is longer than the stock length of the cut list ({:.1f} mm)." | `warn_if_longer_than_stock` | Report view warning |
| Unfold a bent piece | "{} has cuts that are not made one on another: its straight bar would lack some of them." / "{} is not bent any more." / "{} does not unfold into one valid solid: check its cuts." | `unfolded_bent.unfold_piece` | status bar and Report view, Unfolded Bar in error |
| Unfold a bent piece of a bar | "{} is folded into {}: unfold that bar." | `make_unfolded_bar` | status bar and Report view |

While a bar is edited, "{} meets neither end of the bar." is also what a clicked tube gets when `build_chain` refuses it
for another reason, such as another size: `_extend` tries both ends and drops the `ChainError`.

There are no retries. A refused state stays until the user changes the pieces or the settings; the next recompute
or panel refresh checks again.
