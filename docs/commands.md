---
title: Profile task panel, and adding a command
owner: sclMAX
sources:
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/alignment_widget.py
  - freecad/maxproframe/task_panel_widgets.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/init_gui.py
verified: 5027b899
status: current
---

# Profile task panel

Create Profiles separates catalog selection from placement. **Profile** and **Placement** start expanded and can be collapsed independently without changing values or previews; **Settings** starts collapsed. Use the heading buttons or Space when focused.

- **Library** chooses the catalog; its material is shown separately. **Size** becomes **Profile** for custom sections. Catalog identifiers and saved `Material` values are unchanged.
- Custom profiles show the selected section's real silhouette, code, description (when supplied), and weight in **kg/m**, or lb/ft with imperial units. Size changes refresh this information; missing or corrupt assets show a safe placeholder. Viewing a thumbnail does not import sketches or modify the catalog, document, selection, or preview state. Standard families retain their dimensional drawings and original colors. Images fit the available width without cropping or stretching; custom silhouettes follow FreeCAD's live native foreground color.
- **Placement** lists the paths being edited. Selecting a whole sketch, 2D object, parametric line or wire-only shape uses all its edges. A whole Part, Body, group, solid or profile contributes no edges: no profile is created for it, and **Placement** shows *Ignored <name>: select a sketch, wire or specific edges.* Edges picked individually on a solid, such as a Pad, remain valid paths. Profiles follow straight edges and open circular arcs: on an arc the profile is bent along it, cut to its developed length on the axis through the section's centroid, with its bend radius and angle in its **Bend** properties. Its section lies on the plane of the bend whatever the tilt of the sketch, and **Rotation** and the offsets apply from there; a straight profile stays upright, unless it is made with **One piece per edge** next to a bend. A section that reaches the axis of the bend, or a path that crosses itself, is an error that names the profile (*Errors*, below). Other curves (whole circles, ellipses, splines) are left out and **Placement** shows *Curved edges are skipped: <name> <edge>*. Clicking inside a filled sketch likewise selects its entire outline; selecting an individual sketch edge uses only that edge. Faces on other objects and vertices are not expanded into paths. Without paths, enter a positive manual length in **mm**; attached paths disable manual length.
- **Errors**: when a profile of the operation cannot be made, the panel says why in orange, under **Placement**, one line per profile (the first three, then *N more in error*), until it is corrected, removed or undone; Edit Profile does the same with its profile. For a section that reaches the axis of a bend it gives the radius and how far the section reaches toward the center, both measured from the path line. OK keeps a profile in error, to correct it later. With no panel open, such as after editing a sketch, FreeCAD notifies the profiles left in error, all in one box, and writes them to the Report view.
- **Curved path** appears under the edge list while the selection holds straight edges and arcs of one object joined tangent to each other, and says what they become. **One bent piece** (the default) makes one profile over all of them, its straight ends included: one tube, bent, with one row in the list (*Edges 1-3*), one preview and one placement, and with **Extend** acting on its two ends. A click on any of its edges, or a Ctrl-click to remove it, acts on the whole piece. **One piece per edge** makes one profile per straight edge and per arc, to weld them. Each one has the section the bent piece has there, so the ends match and the lengths add up to the same total. Straight edges without an arc always give one profile each. The pieces are regrouped as edges are added and removed. A bent piece ends at a sharp corner, and where more than one edge continues it: **Placement** then shows *Split into separate pieces at sharp corners: <name> <edges>* or *Split into separate pieces where more than one edge continues the path: <name> <edges>*. Edges join within 0.01 mm and 0.05 degrees, which takes a DXF of four decimals; one of three may leave short or tight edges apart; edges past that, but up to 1 mm apart or 1 degree out of tangency, stay apart and **Placement** shows *Separate pieces where edges nearly meet or are nearly tangent: <name> <edges>*. A loop with a single sharp corner is one piece. A closed path without sharp corners is one piece, with its joint in the middle of its longest straight edge, and **Extend** does not change it. Changing the option rebuilds the previews and keeps their values: every edge takes those of its piece; a piece made from edges with different values takes those of the edge being edited when it is one of them, else those of its first edge in the list. OK remembers the option for the next session.
- **Bent profiles and the other tools**: **Miter Ends** takes a bent profile at the ends that finish in a straight run, as the body and as what it meets; both ends may be mitered. Two pieces are joined at their closest ends; at their other ends too, as a bar that closes a U, only when those are as close, or within half the diagonal of the smaller section: otherwise miter that end against another piece. When they meet at both ends, only the corner nearest the clicks is mitered; both are when the pieces are selected in the tree. An end in a bend, a straight shorter than the miter, a closed path, a loop with itself and a profile over a single arc are refused with the reason. **Extend / Cut** cuts or extends those same ends up to its target, as on a straight profile, and leaves the rest of the piece as it is: the end nearest the target plane along its own straight run moves, and **Flip side** moves the other one when it can end on that plane too, so both legs of a U may end on one target, each with its own trim, which keeps its end when the target moves. A trim edited to another target keeps its end, also when only the other one can end there: press **Flip side** to cut that one; when that end cannot finish on the target any more, the trim is in error, never a cut at the other end. A trim saved before this keeps the end it had cut. A cut that takes all the straight run of its end, or more, is refused with both lengths. One that would have to go past an earlier cut of the same end is an error that names that cut: change it or delete it. **Drill Hole** and **Cutout / Hole** work on its flat faces: the sides of its straight runs and the flat sides of its bends, over one arc or a whole bent piece, with the distances and patterns along a bend measured on the axis through the section's centroid. As the target of **Extend / Cut**, click a flat face of a straight run of a bent profile over several edges: the whole profile, a bend or an end is refused with *<name> is a bent piece: pick a flat face of one of its straight runs, not the whole piece, a bend or an end.* The end that moves is then the one nearest that face. When the path or the section of the target changes so that the face cannot be told, the cut is in error with its last shape until you edit it and pick the face again. **Folded Bar** folds a bent profile at its straight ends, in an open bar or a closed frame, with the holes and cutouts on its bends. It refuses a Stepped open corner in a closed frame, a cut on a bend that reaches a fold or has no one place on the straight bar, and too little straight between a fold and a bend (see [Tubes with bends in the bar](tutorial.md#tubes-with-bends-in-the-bar)); the fingers of **Interlock** work at those folds. Notch and any other Interlock on a bent profile do not work yet, and say *<name> is a bent piece: this tool does not follow its bends yet.* Its bevels (the `Bevel` properties) are cut at an end that finishes in a straight run at least as long as the cut; in a bend, or at the joint of a closed path, they are an error that names the profile and the end. To notch the straight ends, use **One piece per edge**.
- A normal canvas pick adds a path and activates its row for editing. Clicking a preview from this operation activates its base path instead of creating a profile on the preview; existing profiles remain valid supports. Ctrl-click a listed path or its preview to remove it, or use its **X** button. Pick the path normally to add it again. Replacing or clearing the canvas selection does not remove listed paths or previews; the previews and OK use the retained paths.
- Click an edge row to select it; Ctrl-click adds or removes rows, Shift-click selects a range, and Ctrl+A selects all rows. Selection alone never changes a profile. The header identifies one edge or counts multiple edges. Selected previews are blue; unselected previews keep their appearance. Clearing the list selection disables editing existing profiles. Highlighting does not change FreeCAD's selection and is restored on deselection or closing.
- Common values appear normally; differing values show **Mixed values**, including mirrors, extension and anchors. An explicit edit changes only that property on selected edges. Choosing a different profile preserves their placements. New edges inherit the active edge's settings without changing earlier edges.
- Path alignment, length, rotation, offset, mirrors and extension remain editable in **Placement**. Expand **Settings** below it for naming, container preferences and **Price per metre**. The naming options build the label shown in the tree and the cut list, which follows later size changes; the internal object name keeps the prefix, sketch and family but never the size, because FreeCAD cannot rename it. No currency is assumed. Combined bevels are not shown; existing profiles retain their bevel settings.
- **In place** creates profiles at the same level as their sketch: in the sketch's own Part or folder (the nearest one, not an outer assembly Part). A Body does not accept profiles, so for a sketch inside a Body they go to the Part or folder that holds the Body, or to the document root. **Create a Part** groups a sketch and its profiles as one component: when the sketch already sits in a Part, that Part is reused, so a later session adds profiles to the same component instead of creating a new Part. A sketch inside a PartDesign Body is never moved out of it: the whole Body goes into the Part (or the Part that already holds the Body is reused), so the Body keeps its shape. Switching between **In place** and **Create a Part** while previews exist re-places them immediately, and OK commits what the preview shows: **In place** returns every sketch or Body that the session moved to its original group (or the document root), places each profile next to its sketch, and deletes the Part the session created once it is empty. A Part that already held the sketch is never deleted. Cancel discards every change. The chosen option is remembered for the next session.
- **Offset** X and Y displace the profile from its path edge, in [your units](tutorial.md#units), in the edge frame: X lies in the sketch plane, perpendicular to the edge; Y runs along the sketch normal. Rotating or mirroring the section does not change the direction of the displacement. Offsets are stored per edge like rotation and mirrors; differing values among selected edges show **Mixed values**, and editing one axis changes only that axis. With a nonzero offset, the alignment preview marks where the edge lies with a highlighted crosshair, joined to the selected anchor by a dashed line; the marker is hidden while the offset is mixed. The section never shrinks below half its own fitted size, so its anchors stay readable: when the edge lies farther away, the dashed line ends in an arrow on the preview border pointing toward it, labelled with the typed offset values (for example `X 20 · Y 100 mm`; a zero axis is omitted). The marker uses the theme's highlight color when it contrasts at least 3:1 with the preview background, and the theme's text color otherwise, so it stays readable after FreeCAD theme changes.
- **K-factor**, in **Placement**, shows only while a selected piece is bent; in Edit Profile, for a bent profile. It corrects the length to cut, and the weight and price that follow from it; the solid does not change. Every new piece starts at 0.5, the center of the section, whatever the others have. **Calculator** opens the fields of a test piece under it: **Length cut**, **Outer face, by tape** and **Total angle** (90° at first). It shows the K-factor they give, and **Use** puts it in the field. *It is good for that tube and that radius.* How to make the test is in [The K-factor of your bender](tutorial.md#the-k-factor-of-your-bender).
- **Information** below Settings starts collapsed and displays only applicable section dimensions and radii as read-only values. Circular sections show diameter; custom section dimensions come from the actual section geometry. Select another profile to update the information. Change section dimensions in the library, not in the task panel; existing fillet settings are retained.
- **Create a part** reuses one Part container for the session's attached paths and profiles, including previews created before selecting this option. Repeated preview updates and OK do not create additional Parts. Custom-section sketches remain shared library sources; their profile links can cross Part boundaries.
- Previews update in the 3D view on every change: picking or removing a path, setting a manual length, or editing a value updates the affected previews immediately, without closing the panel. **OK** confirms the current values; **Cancel** discards the session preview and leaves the document as before.

Edit Profile retains live updates, including when its catalog is unavailable. Its naming controls remain disabled; changing the family or size replaces the old family (spaces written as `_`) and the old size in the label when the label holds them as whole `_`-separated parts, and leaves any other label unchanged. Cancelling restores the previous label. Task-panel controls inherit FreeCAD styling and palette; Spanish labels do not change Python commands or preference keys.

## Visual section alignment

The Placement group includes a 2D silhouette with nine clickable bounding-box
anchors. Click a point to select the corresponding local anchor; the highlighted
point and existing radio controls stay synchronized. The radio controls retain
keyboard access. Rotation (including typed angles) rotates both the silhouette
and points. Mirrors flip the section about its bounding-box center, without
renaming the local anchors, matching profile placement.

The silhouette uses the actual extrusion section, including custom-section holes;
it is independent of the existing catalog thumbnail. Changing its anchor updates
the 3D preview; **OK** confirms the current values and **Cancel** discards the
session. Edit retains immediate updates
and its existing OK/Cancel behavior. Invalid or unavailable section geometry shows
**No Preview**; the existing controls remain usable. Existing unsupported filleted
HEA/HEB/HEM geometry is not approximated or repaired by the widget.

## Circular profile alignment correction

Round Bar and Pipe now use **Height (diameter)** for both section extents, even
when the catalog omits Width or an older object has a different Width. Horizontal
alignment is independent of vertical alignment; mirrors retain the same bounding
box. Recomputing existing circular profiles can therefore move their section.

Precisely, let `D = ProfileHeight`, `W = stored ProfileWidth`, and `ax`, `ay` be
anchor indices (0 = left/bottom, 1 = center, 2 = right/top). The new local section
center is `(D*(1-ax)/2, D*(1-ay)/2)`. Relative to the old geometry, only X changes:

- Without horizontal mirror: `deltaX = D*(ay-ax)/2`.
- With horizontal mirror: `deltaX = D*(2-ax-ay)/2 - W*(1-ax)`.

Zero deltas leave placement unchanged. Vertical mirror does not alter these
formulas. Attachment rotation rotates this local displacement into world space.
Diameter, pipe wall thickness, length, stored properties and other families are
unchanged. Both extruded and zero-length sections use the corrected alignment;
the legacy zero-length Pipe face still represents its outer disk (not its bore).

# Keyboard shortcuts

Every shortcut is **M** followed by one letter: press M, release it, then press the letter.

| Command | Shortcut | Command | Shortcut |
|---|---|---|---|
| Create Profile | `M, P` | Attached Link | `M, K` |
| Create a Parametric Line | `M, L` | Populate IDs | `M, U` |
| Create Miter Ends | `M, M` | Create Balloons | `M, O` |
| Extend / Cut | `M, E` | Create BOM | `M, B` |
| Notch | `M, N` | Recompute all profiles | `M, R` |
| Cutout / Hole | `M, H` | Export all TechDraw Pages as PDF | `M, T` |
| Drill Hole | `M, D` | | |

None of them is used by a command of another workbench shipped with FreeCAD. Change them in **Tools → Customize → Keyboard**, category MaxProFrame.

# Code Snippets
There is no way to add a button, menu entry from python to a workbench which is added with c++. So here is a comparison how to do that with python and with c++.

## Adding a command:
This can be done either with python or c++.

### 1. python

```python
import FreeCAD as App

class MyCommand(object):
    def IsActive(self):
        """
        availability of the command (eg.: check for existence of a document,...)
        if this function returns False, the menu/ buttons are ßdisabled (gray)
        """
        if App.ActiveDocument is None:
            return False
        else:
            return True

    def GetResources(self):
        """
        resources which are used by buttons and menu-items
        """
        return {'Pixmap': 'path_to_icon.svg', 'MenuText': 'my command', 'ToolTip': 'very short description'}

    def Activated(self):
        """
        the function to be handled, when a user starts the command
        """
```
To register the command in FreeCAD:

```python
import FreeCADGui as Gui
Gui.addCommand('MyCommand', MyCommand())
```

Adding a new toolbar/menu:
```python
from FreeCADGui import Workbench
class myWorkbench(Workbench):
    MenuText = "name_of_workbench"
    ToolTip = "short description of workbench"
    Icon = "path_to_icon.svg"

    def GetClassName(self):
        return "Gui::PythonWorkbench"

    def Initialize(self):
        from FreeCAD.Qt import QT_TRANSLATE_NOOP

        # The names are identifiers: pass them untranslated, marked for the Workbench context.
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "Gear Tools"), ["MyCommand"])
        self.appendMenu(QT_TRANSLATE_NOOP("Workbench", "Gear"), ["MyCommand"])
        # A list is a path: the commands go in the submenu "Tools" of the menu "Gear".
        self.appendMenu(
            [QT_TRANSLATE_NOOP("Workbench", "Gear"), QT_TRANSLATE_NOOP("Workbench", "Tools")],
            ["MyCommand", "Separator", "MyOtherCommand"],
        )
```

FreeCAD keeps the user's toolbar placement and customizations under the toolbar name and translates it for display
with the `Workbench` context, so `translate()` there would tie them to the language. Toolbar names are global: start
them with the workbench name (`Gear Tools`, not `Tools`).

MaxProFrame uses that path form: one **MaxProFrame** menu with a submenu per group of commands, while every group keeps its own toolbar, named **MaxProFrame …**. Its own texts use one translation context, `MaxProFrame` (`translate("MaxProFrame", ...)`), except the command texts (the command name, as FreeCAD does), property tooltips (`App::Property`) and toolbar and menu names (`Workbench`). A source with two meanings gets a disambiguation, like `translate("MaxProFrame", "Square", "interlock tip")` beside the profile family `Square`.

### 2. C++

```c++

#include <App/Document.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>

using namespace std;

DEF_STD_CMD_A(MyCommand)

MyCommand::MyCommand()
  : Command("MyCommand")
{
    sAppModule    = "module";
    sGroup        = QT_TR_NOOP("Mesh");
    sMenuText     = QT_TR_NOOP("my command");
    sToolTipText  = QT_TR_NOOP("very short description");
    sWhatsThis    = "MyCommand";
    sStatusTip    = sToolTipText;
}

void MyCommand::activated(int)
{
    // the function to be handled, when a user starts the command
}

bool MyCommand::isActive(void)
{
    // availability of the command (eg.: check for existence of a document,...)
    // if this function returns False, the menu/ buttons are ßdisabled (gray)
    return (hasActiveDocument() && !Gui::Control().activeDialog());
}
```
To register the command in FreeCAD:

```c++
#include <Gui/Command.h>

Gui::CommandManager &rcCmdMgr = Gui::Application::Instance->commandManager();
rcCmdMgr.addCommand(new MyCommand());
```
Adding a item to a menu/toolbar:

if your command is added with python you have to run this code:
in src/module/Gui/AppModuleGui.cpp add to PyMOD_INIT_FUNC:

```c++
// try to instantiate a python module
try{
    Base::Interpreter().runStringObject("import MyCommands");
} catch (Base::PyException &err){
    err.ReportException();
}
```

and add the name of the command to a tooltip/menu in src/module/Gui/Workbench.cpp Workbench::setupToolBars


```c++
Gui::ToolBarItem* Workbench::setupToolBars() const
{
    Gui::ToolBarItem* root = StdWorkbench::setupToolBars();
    Gui::ToolBarItem* myToolbar = new Gui::ToolBarItem(root);
    myToolbar->setCommand("my_commands");
    *myToolbar << "MyCommand";
    return root;
}
```
