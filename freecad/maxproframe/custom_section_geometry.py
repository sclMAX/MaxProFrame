import Part

from freecad.maxproframe._utils import STRAIGHT_TOLERANCE, _in_line

SPLINES = (Part.BSplineCurve, Part.BezierCurve)
# Two points this close are one: OCC joins the edges that end there.
SAME_POINT = 1e-7


def section_box(shape):
    """The bounding box of the section ``shape`` as pieces are made of it.

    The box FreeCAD gives a spline goes by its poles, up to 0.75 mm off on a circle of 40: it is measured instead.
    """
    wires = exact_wires(shape)
    if wires:
        shape = Part.Compound(wires)
    if any(isinstance(edge.Curve, SPLINES) for edge in shape.Edges):
        return shape.optimalBoundingBox(False, False)
    return shape.BoundBox


def exact_wires(shape):
    """The wires of the section ``shape`` with the splines that draw lines and arcs of a circle turned into them.

    None when there is nothing to turn, as in any section without splines: it is to be used as it is.
    """
    wires = [_exact_wire(wire) for wire in shape.Wires]
    return [new or wire for new, wire in zip(wires, shape.Wires)] if any(wires) else None


def _exact_wire(wire):
    """``wire`` in lines, arcs and what is neither; None when no spline changes.

    Edges drawn apart stay apart, though they go on one line: joining them would take the corner a drill hole of a
    saved piece is measured from.
    """
    edges = _in_drawn_order(wire)
    if not any(isinstance(edge.Curve, SPLINES) for edge in edges):
        return None
    stretches, changed = [], False
    for edge in edges:
        whole = len(edges) == 1 and wire.isClosed()
        own = _joined(_stretches(edge, whole))
        if whole and len(own) > 1:
            joined = _join(own[-1], own[0])
            if joined:
                own = [joined, *own[1:-1]]
        changed = changed or len(own) > 1 or own[0][1] is not edge
        stretches += own
    if not changed:
        return None
    new = Part.Wire([edge for _, edge in stretches])
    new.Tag = wire.Tag  # Without it FreeCAD names no face of the piece, and what is linked to one loses it.
    return new


def _in_drawn_order(wire):
    """The edges of ``wire`` one after the other from its first one: the faces of the piece are numbered after them."""
    edges, first = wire.OrderedEdges, wire.Edges[0]
    start = next((index for index, edge in enumerate(edges) if edge.isSame(first)), 0)
    return edges[start:] + edges[:start] if wire.isClosed() else edges


def _stretches(edge, closed):
    """``edge`` as [(points along it, edge)] in the direction of its wire; no points when it is no line nor arc.

    ``closed``: it is a whole outline, so its start is a corner only if it turns there.
    """
    if not isinstance(edge.Curve, SPLINES):
        low, high = edge.ParameterRange
        round_or_straight = isinstance(edge.Curve, (Part.Line, Part.Circle))
        found = [([edge.valueAt(low + (high - low) * i / 4) for i in range(5)] if round_or_straight else None, edge)]
    else:
        curve = edge.Curve.copy()
        curve.segment(*edge.ParameterRange)
        if isinstance(curve, Part.BezierCurve):
            curve = curve.toBSpline()
        knots = curve.getKnots()
        # A line meets an arc, and an arc another one, where the curvature jumps: no other knot can end them.
        inner = zip(knots[1:-1], curve.getMultiplicities()[1:-1])
        ends = [knots[0], *(knot for knot, times in inner if times >= curve.Degree - 1), knots[-1]]
        found, free = [], None  # ``free``: where the stretch that is neither, still going on, starts.
        for low, high in zip(ends, ends[1:]):
            points = _points(curve, [knot for knot in knots if low <= knot <= high])
            exact = _line_or_arc(points)
            if free is not None and (exact or _turns(curve, (ends[0], low), (low, high))):
                found.append((None, _part(curve, free, low).toShape()))
                free = None
            if exact:
                found.append((points, exact))
            elif free is None:
                free = low
        if free is not None:
            if free == ends[0]:
                return [(None, edge)]
            found.append((None, _part(curve, free, ends[-1]).toShape()))
        if closed and len(found) > 1 and found[0][0] is found[-1][0] is None:
            if not _turns(curve, (ends[-2], ends[-1]), (ends[0], ends[1])):
                whole = found.pop()[1].Curve
                whole.join(found[0][1].Curve)
                found[0] = (None, whole.toShape())
    if edge.Orientation == "Reversed":
        found = [(points and points[::-1], part) for points, part in reversed(found)]
    return found


def _part(curve, low, high):
    part = curve.copy()
    part.segment(low, high)
    return part


def _points(curve, knots):
    """Points along ``curve`` through ``knots``, enough to tell a line or an arc in each polynomial."""
    steps = curve.Degree + 1
    inside = [low + (high - low) * i / steps for low, high in zip(knots, knots[1:]) for i in range(steps)]
    return [curve.value(at) for at in [*inside, knots[-1]]]


def _turns(curve, before, after):
    """Whether ``curve`` has a corner between its ranges ``before`` and ``after``."""
    (arriving,), (leaving,) = _part(curve, *before).tangent(before[1]), _part(curve, *after).tangent(after[0])
    return arriving.dot(leaving) < 0 or arriving.cross(leaving).Length > STRAIGHT_TOLERANCE


def _line_or_arc(points):
    """The line, arc or whole circle through ``points``, from the first to the last; None when they are on none.

    FreeCAD writes an arc as a spline up to 1e-7 mm off, so it takes the tolerance that tells a straight stretch.
    """
    start, end = points[0], points[-1]
    if _in_line(points):
        return Part.makeLine(start, end)
    whole = start.distanceToPoint(end) <= SAME_POINT
    if whole:  # Up to the opposite side: the circle is told from points far apart.
        end = max(points, key=start.distanceToPoint)
    middle = max(
        points[: points.index(end) + 1], key=lambda point: min(point.distanceToPoint(start), point.distanceToPoint(end))
    )
    try:
        circle = Part.Circle(start, middle, end)
    except Part.OCCError:  # On one line, but not one after the other.
        return None
    if any(abs(point.distanceToPoint(circle.Center) - circle.Radius) > STRAIGHT_TOLERANCE for point in points):
        return None
    return circle.toShape() if whole else Part.Arc(start, middle, end).toShape()


def _join(one, other):
    """The stretches ``one`` and ``other``, that follow each other, as a single one; None when they are not."""
    if one[0] is None or other[0] is None:
        return None
    points = one[0] + other[0][1:]
    edge = _line_or_arc(points)
    return edge and (points, edge)


def _joined(stretches):
    """``stretches`` with the neighbours on one line or circle as one. By halves: a drawing may bring a thousand."""
    if len(stretches) < 2:
        return stretches
    middle = len(stretches) // 2
    before, after = _joined(stretches[:middle]), _joined(stretches[middle:])
    whole = _join(before[-1], after[0])
    return [*before[:-1], whole, *after[1:]] if whole else before + after


def build_custom_section_face(source):
    """
    Validates that source (a Part.Face, Part.Wire, or Sketch/Compound) produces
    exactly one connected material region with valid closed contours and positive area,
    and returns the resulting Part.Face.

    Supports holes and curves via Part::FaceMakerBullseye. Splines that draw lines and arcs come out as them (exact_wires).
    Ignores construction geometry via the Sketch.Shape path.
    Rejects invalid, open, intersecting, crossing, disconnected, or non-coplanar geometry.
    """
    if source is None:
        raise ValueError("Custom profile source is missing")

    if not hasattr(source, "Shape") or source.Shape is None:
        raise ValueError("Custom profile source has no geometry")

    shape = source.Shape
    if shape.isNull():
        raise ValueError("Custom profile source is empty or contains only construction geometry")

    # Direct prebuilt Part.Face input
    if isinstance(shape, Part.Face):
        if not shape.isValid():
            raise ValueError("Custom profile face is invalid")
        if shape.Area <= 0.0:
            raise ValueError("Custom profile face has zero or negative area")
        if len(shape.Faces) != 1:
            raise ValueError(
                "Custom profile must contain exactly one connected material region, got multiple disconnected regions"
            )
        wires = exact_wires(shape)
        if wires is None:
            return shape
        shape = Part.Compound(wires)

    # Restrict source topology to Wire and Sketch multi-wire Compound
    if not isinstance(shape, (Part.Wire, Part.Compound)):
        raise ValueError("Custom profile must be a Face or Sketch")

    if shape.Solids or shape.Shells:
        raise ValueError("Custom profile must be a Face or Sketch")

    # Collect wires (excludes construction geometry via Sketch.Shape path)
    wires = list(shape.Wires)
    if not wires:
        raise ValueError("Custom profile source is empty or contains only construction geometry")

    # Ensure no stray open edges exist outside closed wires
    wire_edges = sum(len(w.Edges) for w in wires)
    if len(shape.Edges) != wire_edges:
        raise ValueError("Custom profile contains open contours; all contours must be closed")

    # Check for open contours
    for w in wires:
        if not w.isClosed():
            raise ValueError("Custom profile contains open contours; all contours must be closed")

    # Check for intersecting/crossing contours between distinct wires
    if len(wires) > 1:
        for i in range(len(wires)):
            for j in range(i + 1, len(wires)):
                sec = wires[i].section(wires[j])
                if not sec.isNull() and (len(sec.Vertexes) > 0 or len(sec.Edges) > 0):
                    raise ValueError("Custom profile contours must not intersect or cross each other")

    wires = exact_wires(shape) or wires

    # Build face using native Part::FaceMakerBullseye
    try:
        face = Part.makeFace(wires, "Part::FaceMakerBullseye")
    except ValueError as e:
        err_msg = str(e).lower()
        if "coplanar" in err_msg:
            raise ValueError("Custom profile contours are not coplanar") from e
        if "not closed" in err_msg:
            raise ValueError("Custom profile contains open contours; all contours must be closed") from e
        raise ValueError(f"Custom profile face creation failed: {e}") from e
    except Exception as e:
        err_msg = str(e).lower()
        if "coplanar" in err_msg:
            raise ValueError("Custom profile contours are not coplanar") from e
        raise ValueError(f"Custom profile face creation failed: {e}") from e

    # Check connected region and face validity
    faces = getattr(face, "Faces", [])
    if len(faces) == 0:
        raise ValueError("Custom profile produces no valid face geometry")
    if len(faces) > 1:
        if len(wires) == 1:
            raise ValueError("Custom profile contours must not self-intersect")
        raise ValueError(
            "Custom profile must contain exactly one connected material region, got multiple disconnected regions"
        )

    single_face = faces[0]
    # Ensure all wire content was consumed into this single face without stray omissions
    if len(single_face.Wires) != len(wires):
        raise ValueError(
            "Custom profile must contain exactly one connected material region, got multiple disconnected regions"
        )

    if not single_face.isValid():
        raise ValueError("Custom profile face is invalid")
    if single_face.Area <= 0.0:
        raise ValueError("Custom profile face has zero or negative area")

    return single_face
