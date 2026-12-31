---
title: Parametric line — data model
owner: sclMAX
sources:
  - freecad/maxproframe/parametric_line.py
  - freecad/maxproframe/parametric_line_panel.py
  - freecad/maxproframe/parametric_line_drag.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/profile_factory.py
verified: a65d5221
status: current
---

# Parametric line — data model

A line is stored in the `.FCStd` document as one `Part::FeaturePython` object named `ParametricLine`, with a `ParametricLine` proxy (`parametric_line.py:make_line_from_vertex`, `make_line_between_vertices`). The feature has no database. What is persisted is the object's properties, its shape, and the view provider state, which is only `{"name": <object name>}` (`ParametricLineViewProvider.__getstate__`).

The tables below are hand-built from the `addProperty` calls in `parametric_line.py:_add_vertex_properties`, `_add_direction_properties` and `_migrate_local_links` (decision S6 of the docs plan: no generator exists).

```mermaid
erDiagram
    PARAMETRIC_LINE }o--|| VERTEX_SOURCE : "Vertex1 (global link, VertexN)"
    PARAMETRIC_LINE }o--o| VERTEX_SOURCE : "Vertex2, only when Direction is Vertex2"
    GEO_GROUP |o--o{ PARAMETRIC_LINE : "parent geo feature group"
    GEO_GROUP |o--o{ VERTEX_SOURCE : "parent geo feature group"
    PROFILE }o--o| PARAMETRIC_LINE : "Target (one edge)"
    EXPRESSION_SOURCE |o--o{ PARAMETRIC_LINE : "ExpressionEngine on Length, Angle"
    PARAMETRIC_LINE {
        string Name "ParametricLine, ParametricLine001, ..."
        enum Direction "Vertex2, axis, Custom, Angle"
        vector CustomDirection "used when Custom"
        enum Plane "XY XZ YZ, used when Angle"
        angle Angle "degrees, used when Angle"
        length Length "mm, used unless Vertex2"
        shape Shape "one segment or empty"
    }
    VERTEX_SOURCE {
        object source "any object with a Shape"
        string sub "VertexN, 1-based"
    }
```

- **VERTEX_SOURCE.** A link value is `(object, ["VertexN"])`. It resolves only when the object has a `Shape`, the subname is `Vertex` followed by digits, and the index is between 1 and the number of vertices. Otherwise `_global_vertex` returns `None` and the line is "broken" (see [states](states.md)). The point is made global with the placement of the source's parent group (`_group_placement`). In the panel a click inside a Part resolves to the innermost object of the clicked path (`parametric_line_panel.py:_clicked_vertex`, `getSubObjectList(sub)[-1]`).
- **GEO_GROUP.** An `App::Part` or other geo feature group returned by `getParentGeoFeatureGroup()`. The line computes its ends globally and then draws them in the coordinates of its own group (`ParametricLine.execute`, `_group_placement(obj).inverse()`).
- **PROFILE.** A profile uses a line as a path. The whole object counts as a path source because `profile_factory.py:is_path_source` tests `isinstance(obj.Proxy, ParametricLine)`. How the link is held is in [profiles data](../profiles/data.md).
- **EXPRESSION_SOURCE.** Any object that an expression on `Length` or `Angle` refers to, set with the Fx button of the panel (`EXPRESSION_PROPERTIES`). In a panel session, the expressions of the first line are copied to every line (`ParametricLineTaskPanel._update`).

## Data dictionary

Group `ParametricLine` for every property.

| Entity.field | Type | Meaning | Valid values | Units / precision | Written by |
|---|---|---|---|---|---|
| ParametricLine.Vertex1 | `App::PropertyLinkSubGlobal` | Start of the line | `(object, ["VertexN"])` that resolves (see above) | — | `make_line_between_vertices`, `make_line_from_vertex`; re-added by `_migrate_local_links` |
| ParametricLine.Vertex2 | `App::PropertyLinkSubGlobal` | End of the line when `Direction = "Vertex2"`; unused (empty) for lines from a vertex | as Vertex1 | — | `make_line_between_vertices`; re-added by `_migrate_local_links` |
| ParametricLine.Direction | `App::PropertyEnumeration` | How the end is found: join the vertices, or run from Vertex1 along an axis, a custom vector or an angle in a plane | `Vertex2`, `+X`, `-X`, `+Y`, `-Y`, `+Z`, `-Z`, `Custom`, `Angle` (`DIRECTIONS`, in this order). The panel offers all except `Vertex2` | — | `_add_direction_properties` (adds it, value `Vertex2`), `make_line_from_vertex`, `ParametricLineTaskPanel._update`, property editor |
| ParametricLine.CustomDirection | `App::PropertyVector` | Global direction when `Custom`; only its direction counts | non-zero vector (a zero vector empties the shape). Panel fields: −1e6 to 1e6, 3 decimals (`VECTOR_LIMIT`) | — (normalized) | `_add_direction_properties` (default `(0, 0, -1)`), `make_line_from_vertex`, `_update` |
| ParametricLine.Plane | `App::PropertyEnumeration` | Global plane of `Angle` | `XY`, `XZ`, `YZ` (`PLANES`) | — | `_add_direction_properties` (first item `XY`), `make_line_from_vertex`, `_update`, drag (`_set_fields`) |
| ParametricLine.Angle | `App::PropertyAngle` | Angle in `Plane`, counterclockwise from its first axis (XY and XZ from X, YZ from Y) | property: no constraint set in code. Panel field: −180 to 180, 2 decimals (`angle_field(-180, 180, …)`). Drag: multiples of 15 | degrees (`angle_direction` uses `math.radians`) | `make_line_from_vertex`, `_update`, drag (`snapped_direction`) |
| ParametricLine.Length | `App::PropertyLength` | Length of a line along a direction; ignored for `Vertex2` | > 0 (≤ 0 empties the shape). Panel field: 0.01 to 1e7, 2 decimals in mm, or in the unit of the user. Drag: multiples of 10 (or 1 with Shift), at least one step | mm, also when the field shows another unit (`length_field`) | `_add_direction_properties` (default `DEFAULT_LENGTH = 100.0`), `make_line_from_vertex`, `_update`, drag |
| ParametricLine.Shape | Part shape (inherited from `Part::FeaturePython`) | The segment, in the coordinates of the line's group | one `Part.LineSegment` edge, or an empty `Part.Shape()` | mm | `ParametricLine.execute` |

## Migrations on restore

`ParametricLine.onDocumentRestored` runs three steps in order:

1. `_migrate_local_links`. A `Vertex1` or `Vertex2` stored with another link type is unlinked, removed, re-added as `App::PropertyLinkSubGlobal`, and given its old value back. The code unlinks before removing because otherwise "deleting obj then crashes FreeCAD" (comment in `_migrate_local_links`).
2. `_add_direction_properties`. A line saved before direction modes existed gets `Direction = "Vertex2"` and keeps joining its vertices. An older enumeration list is replaced by `DIRECTIONS` and the value is kept by name, so new directions only go last ("a saved line keeps the index of its direction"). Missing `CustomDirection`, `Plane`, `Angle` and `Length` are added with their defaults. The edit panel also calls it on the line it opens (`ParametricLineTaskPanel.__init__`).
3. `restore_view`. A line saved without the GUI gets its `ParametricLineViewProvider`, and is shown or hidden as the file saves it ([view restore](../recompute-and-observers/states.md#view-of-an-object-opened-in-the-gui)).

## Preferences

The panel's starting values (direction, custom vector, length, plane, angle) are FreeCAD preferences, not document data. They are listed in [config](../../operations/config.md#parametric-line-parametric_line_panelpy).

## Retention

A line lives as long as the document object does. Cancelling a create panel removes its preview lines (`ParametricLineTaskPanel.reject`). No other retention rule applies.
