#!/usr/bin/env python3
"""Capture the 3D, spreadsheet and TechDraw screenshots of the GitHub README.

Run from the repository root with the host Python, on an X11 (or XWayland) display, with a FreeCAD AppImage, an
extracted AppImage ``AppRun`` or a FreeCAD binary::

    python3 tools/capture_readme_scenes.py --freecad-bin /path/to/FreeCAD.AppImage

The launcher starts a visible FreeCAD (the 3D view needs a real OpenGL context) with a throwaway profile in a
temporary directory: the user's real FreeCAD profile is never read or written. The profile loads the workbench from
this checkout, uses the default theme, English, and no navigation cube, corner axis or preselection highlight.
FreeCAD runs this same file as a macro, which builds every document in temporary directories with the workbench's own
Python API, renders the 3D scenes offscreen with ``View3DInventor.saveImage`` on a transparent background painted over
with the README gradient (two scenes side by side for the folded/unfolded close-ups; the Tabs crossbar is shown pulled
back from its rail by a display-only copy), grabs the Cut List spreadsheet and the TechDraw page with
``QWidget.grab()`` and writes the PNGs to ``docs/images/readme/``, printing each written path. Re-running overwrites
them.
"""

import math
import os
import sys

OUTPUT_ENV = "MPF_README_SCENES_OUT"
ROOT_ENV = "MPF_README_SCENES_ROOT"
ONLY_ENV = "MPF_README_SCENES_ONLY"
ARMCHAIR_ENV = "MPF_README_SCENES_ARMCHAIR"
SCENES = ("armchair", "bent-chair", "workflow", "joints", "folded-bar", "fingers", "tabs", "table")

# 3D style of every scene.
BACKGROUND_TOP = "#ECF0F5"
BACKGROUND_BOTTOM = "#B2BCC8"
SHAPE_COLOR = "#3A6EA5"
LINE_COLOR = "#18222D"
ACCENT_COLOR = "#E0873E"  # The piece a joint is made on.
WOOD_COLOR = "#D9A866"
LINE_WIDTH = 2
IMAGE_WIDTH, IMAGE_HEIGHT = 1500, 1000
HALF = IMAGE_WIDTH // 2


# --------------------------------------------------------------------------
# Host launcher
# --------------------------------------------------------------------------


def _user_cfg(destination):
    """Write a user.cfg with the capture settings on top of FreeCAD's defaults."""
    import xml.etree.ElementTree as ET

    root = ET.Element("FCParameters")
    preferences = ET.SubElement(
        ET.SubElement(ET.SubElement(root, "FCParamGroup", Name="Root"), "FCParamGroup", Name="BaseApp"),
        "FCParamGroup",
        Name="Preferences",
    )

    def group(name, values):
        node = ET.SubElement(preferences, "FCParamGroup", Name=name)
        for tag, key, value in values:
            if tag == "FCText":
                ET.SubElement(node, tag, Name=key).text = value
            else:
                ET.SubElement(node, tag, Name=key, Value=value)

    group("General", [("FCText", "Language", "English")])
    group(
        "View",
        [
            ("FCBool", "ShowNaviCube", "0"),
            ("FCBool", "CornerCoordSystem", "0"),
            ("FCBool", "EnablePreselection", "0"),
            # Multisampling: saveImage renders smooth edges with it.
            ("FCInt", "AntiAliasing", "4"),
        ],
    )
    ET.ElementTree(root).write(destination, encoding="utf-8", xml_declaration=True)


def launch():
    import argparse
    import pathlib
    import shutil
    import subprocess
    import tempfile

    parser = argparse.ArgumentParser(description="Capture the README 3D and drawing screenshots in a visible FreeCAD.")
    parser.add_argument("--freecad-bin", required=True, help="FreeCAD AppImage, extracted AppImage AppRun or binary")
    parser.add_argument("--only", nargs="+", choices=SCENES, default=SCENES, help="Scenes to capture (default: all)")
    parser.add_argument(
        "--armchair", help="The armchair document of hero.png, not in the repository; without it, skipped"
    )
    parser.add_argument("--timeout", type=float, default=600.0, help="Seconds before FreeCAD is killed")
    args = parser.parse_args()

    if not os.environ.get("DISPLAY"):
        parser.error("an X11 DISPLAY is required: the 3D view needs a real OpenGL context")
    root = pathlib.Path(__file__).resolve().parents[1]
    output = root / "docs" / "images" / "readme"
    freecad_bin = pathlib.Path(args.freecad_bin).resolve()
    if not freecad_bin.is_file():
        parser.error(f"FreeCAD binary not found: {freecad_bin}")
    env = os.environ.copy()
    if freecad_bin.name == "AppRun":
        # Reproduce the AppRun bootstrap without running its script (same as ci/run_tests.py).
        dist = freecad_bin.parent
        freecad_bin = dist / "usr" / "bin" / "freecad"
        env["PREFIX"] = str(dist / "usr")
        env["PYTHONHOME"] = str(dist / "usr")
        env["PATH_TO_FREECAD_LIBDIR"] = str(dist / "usr" / "lib")
        env["FONTCONFIG_FILE"] = "/etc/fonts/fonts.conf"
        env["FONTCONFIG_PATH"] = "/etc/fonts"
    else:
        # An AppImage sets up its own environment; a plain binary uses its installation's Python.
        env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env.pop("WAYLAND_DISPLAY", None)
    env["QT_QPA_PLATFORM"] = env["FREECAD_QT_QPA_PLATFORM"] = "xcb"
    # English number formatting regardless of the host locale.
    env["LANG"] = env["LC_ALL"] = "C.UTF-8"
    env["LANGUAGE"] = "en"

    with tempfile.TemporaryDirectory(prefix="mpf_readme_scenes_") as scratch:
        scratch = pathlib.Path(scratch)
        for key, name in (
            ("HOME", "home"),
            ("XDG_CONFIG_HOME", "config"),
            ("XDG_DATA_HOME", "data"),
            ("XDG_CACHE_HOME", "cache"),
            ("TMPDIR", "tmp"),
            ("FREECAD_USER_HOME", "freecad"),
            ("MAXPROFRAME_USER_PROFILES_DIR", "profiles"),
        ):
            (scratch / name).mkdir()
            env[key] = str(scratch / name)
        # Load the workbench from this checkout through the throwaway profile's Mod folder.
        env["FREECAD_USER_DATA"] = str(scratch / "data" / "FreeCAD")
        modules = scratch / "data" / "FreeCAD" / "Mod"
        modules.mkdir(parents=True)
        (modules / "MaxProFrame").symlink_to(root, target_is_directory=True)
        env[ROOT_ENV] = str(root)
        env[OUTPUT_ENV] = str(output)
        env[ONLY_ENV] = " ".join(name for name in args.only if name != "armchair" or args.armchair)
        if args.armchair:
            # A copy: the original is never opened.
            env[ARMCHAIR_ENV] = shutil.copy(args.armchair, scratch / "armchair.FCStd")
        user_cfg = scratch / "config" / "user.cfg"
        _user_cfg(str(user_cfg))
        # Run a copy as an FCMacro: FreeCAD would import a .py argument as a module
        # and leave a __pycache__ folder in the checkout.
        macro = scratch / "capture_readme_scenes.FCMacro"
        shutil.copyfile(__file__, macro)
        command = [str(freecad_bin), "--user-cfg", str(user_cfg), str(macro)]
        try:
            result = subprocess.run(command, cwd=root, env=env, timeout=args.timeout, start_new_session=True)
        except subprocess.TimeoutExpired:
            raise SystemExit(f"capture error: FreeCAD timed out after {args.timeout}s")
    return result.returncode


# --------------------------------------------------------------------------
# FreeCAD macro
# --------------------------------------------------------------------------


def capture():
    import shutil
    import tempfile
    import traceback

    sys.dont_write_bytecode = True
    root = os.environ[ROOT_ENV]
    output = os.environ[OUTPUT_ENV]
    if root not in sys.path:
        sys.path.insert(0, root)
    import freecad

    package = os.path.join(root, "freecad")
    if package not in freecad.__path__:
        freecad.__path__ = [package] + list(freecad.__path__)

    import FreeCADGui as Gui
    from PySide import QtCore, QtWidgets

    app = QtWidgets.QApplication.instance()
    QtCore.QLocale.setDefault(QtCore.QLocale(QtCore.QLocale.English, QtCore.QLocale.UnitedStates))
    window = Gui.getMainWindow()
    window.showMaximized()
    for dock in window.findChildren(QtWidgets.QDockWidget):
        dock.hide()
    Gui.activateWorkbench("MaxProFrame")
    _settle(app, 1000)
    os.makedirs(output, exist_ok=True)
    scratch = tempfile.mkdtemp(prefix="mpf_readme_scenes_")
    status = 0
    try:
        jobs = (
            _armchair,
            _bent_chair,
            _workflow,
            _joints,
            _folded_bar_scenes,
            _interlock_fingers,
            _interlock_tabs,
            _table_scenes,
        )
        only = os.environ[ONLY_ENV].split()
        for job in (job for name, job in zip(SCENES, jobs) if name in only):
            job(app, scratch, output)
            _close_documents()
    except BaseException:
        traceback.print_exc(file=sys.__stderr__)
        status = 1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(status)


def _report(text):
    # FreeCAD redirects sys.stdout to its report view; write to the process stdout.
    sys.__stdout__.write(text + "\n")
    sys.__stdout__.flush()


def _settle(app, milliseconds=300):
    """Process events for a fixed wall-clock time."""
    import time

    from PySide import QtCore

    deadline = time.monotonic() + milliseconds / 1000.0
    while True:
        app.processEvents()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        if time.monotonic() >= deadline:
            break
        time.sleep(0.01)


def _close_documents():
    import FreeCAD as App

    for name in list(App.listDocuments()):
        App.closeDocument(name)


def _check(*objs):
    for obj in objs:
        if obj.getStatusString() != "Valid":
            raise RuntimeError(f"{obj.Label}: {obj.getStatusString()}")


# ---- model -------------------------------------------------------------


def _sketch(doc, *edges, name="Path"):
    import FreeCAD as App
    import Part
    import Sketcher  # noqa: F401  (registers the sketch type)

    sketch = doc.addObject("Sketcher::SketchObject", name)
    for a, b in edges:
        sketch.addGeometry(Part.LineSegment(App.Vector(*a), App.Vector(*b)))
    doc.recompute()
    return sketch


def _line(doc, a, b, name="Line"):
    line = doc.addObject("Part::Line", name)
    line.X1, line.Y1, line.Z1 = a
    line.X2, line.Y2, line.Z2 = b
    doc.recompute()
    return line


def _tube(doc, support, edge, family, width, height, thickness, radius, label):
    """A hollow tube centered on ``edge`` of ``support``, made as the tests and Create Profiles make it."""
    from freecad.maxproframe.profile import Profile, ViewProviderProfile

    obj = doc.addObject("Part::FeaturePython", "Profile")
    obj.addExtension("Part::AttachExtensionPython")
    obj.MapMode = "NormalToEdge"
    obj.AttachmentSupport = (support, edge)
    obj.MapPathParameter = 1
    Profile(
        obj,
        init_w=width,
        init_h=height,
        init_mt=thickness,
        init_ft=0.0,
        init_r1=radius,
        init_r2=max(radius - thickness, 0.0),
        init_len=0.0,
        init_wg=1.0,
        init_unit_price=1.0,
        init_mf=radius > 0,
        init_anchor_x=1,
        init_anchor_y=1,
        material="Steel",
        fam=family,
        size_name=f"{width:g}x{height:g}x{thickness:g}",
        bevels_combined=False,
        catalog_family=family,
        link_sub=(support, (edge,)),
    )
    ViewProviderProfile(obj.ViewObject)
    obj.Label = label
    doc.recompute()
    _check(obj)
    return obj


def _square(doc, support, edge, label):
    return _tube(doc, support, edge, "Square Hollow", 40.0, 40.0, 2.0, 4.0, label)


def _face_towards(obj, direction):
    """Name of the planar face of ``obj`` whose outward normal points along ``direction``, farthest out."""
    import Part

    candidates = [
        (face.CenterOfMass.dot(direction), f"Face{index}")
        for index, face in enumerate(obj.Shape.Faces, start=1)
        if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).getAngle(direction) < 1e-6
    ]
    return max(candidates)[1]


def _end_miters(doc, pairs):
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

    miters = [make_end_miter_profile(body, list(others), True, 0.0) for body, others in pairs]
    doc.recompute()
    _check(*miters)
    return miters


def _rectangle_bar(doc, width, depth):
    """(tubes, bar): a rectangle of 40x40x2 tubes folded at three corners with the hinge at tangent (the rounded
    edges bend with the wall), End Mitered at the open one (0, 0)."""
    from freecad.maxproframe.folded_bar import make_folded_bar
    from freecad.maxproframe.unfolded_geometry import CornerSettings

    sketch = _sketch(
        doc,
        ((0, 0, 0), (width, 0, 0)),
        ((width, 0, 0), (width, depth, 0)),
        ((width, depth, 0), (0, depth, 0)),
        ((0, depth, 0), (0, 0, 0)),
        name="Frame",
    )
    tubes = [_square(doc, sketch, f"Edge{index}", label) for index, label in enumerate(("A", "B", "C", "D"), 1)]
    _end_miters(doc, ((tubes[0], [tubes[3]]), (tubes[3], [tubes[0]])))
    bar = make_folded_bar(tubes, CornerSettings(outer_radius=16.0, clearance=0.5, key=True, tangent_hinge=True))
    bar.Label = "Frame"
    doc.recompute()
    _check(bar)
    return tubes, bar


# ---- 3D rendering ------------------------------------------------------


def _new_document(app, name):
    import FreeCAD as App
    import FreeCADGui as Gui

    doc = App.newDocument(name)
    _settle(app, 300)
    return doc, Gui.getDocument(doc.Name).activeView()


def _color(text):
    text = text.lstrip("#")
    return tuple(int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def _style(doc, colors=()):
    """The README colors on every shown shape of ``doc``; ``colors``: (color, objects) of those that have their own."""
    import FreeCADGui as Gui

    Gui.Selection.clearSelection()
    for obj in doc.Objects:
        vobj = getattr(obj, "ViewObject", None)
        if vobj is None or not hasattr(vobj, "ShapeColor") or not vobj.Visibility:
            continue
        vobj.ShapeColor = _color(SHAPE_COLOR)
        vobj.LineColor = _color(LINE_COLOR)
        vobj.PointColor = _color(LINE_COLOR)
        vobj.LineWidth = LINE_WIDTH
        vobj.PointSize = LINE_WIDTH
    for color, objs in colors:
        for obj in objs:
            obj.ViewObject.ShapeColor = _color(color)


def _show_only(doc, shown):
    for obj in doc.Objects:
        if getattr(obj, "ViewObject", None) is not None and hasattr(obj, "Shape"):
            obj.ViewObject.Visibility = obj in shown


def _aim(view, direction, box, fill=0.92, aspect=IMAGE_WIDTH / IMAGE_HEIGHT, up=(0, 0, 1)):
    """Look along ``direction`` with an orthographic camera framing the BoundBox ``box`` in a ``fill`` of the image."""
    import FreeCAD as App

    look = App.Vector(*direction).normalize()
    rotation = App.Rotation(App.Vector(), App.Vector(*up), look * -1, "ZYX")
    view.setCameraType("Orthographic")
    right, upward = rotation.multVec(App.Vector(1, 0, 0)), rotation.multVec(App.Vector(0, 1, 0))
    corners = [box.getPoint(index) for index in range(8)]
    us, vs, ws = ([p.dot(axis) for p in corners] for axis in (right, upward, look))
    center = right * ((min(us) + max(us)) / 2) + upward * ((min(vs) + max(vs)) / 2) + look * ((min(ws) + max(ws)) / 2)
    height = max(max(vs) - min(vs), (max(us) - min(us)) / aspect) / fill
    # Far enough to see every scene whole; the offscreen render keeps these clipping planes.
    distance = 5000.0
    camera = view.getCameraNode()
    # On the camera node: View3DInventor.setCameraOrientation may animate the turn.
    camera.orientation.setValue(*rotation.Q)
    position = center - look * distance
    camera.position.setValue(position.x, position.y, position.z)
    camera.focalDistance.setValue(distance)
    camera.nearDistance.setValue(1.0)
    camera.farDistance.setValue(2 * distance)
    camera.height.setValue(height)


def _box(center, half):
    import FreeCAD as App

    x, y, z = center
    hx, hy, hz = half
    return App.BoundBox(x - hx, y - hy, z - hz, x + hx, y + hy, z + hz)


def _render(app, view, scratch, width=IMAGE_WIDTH, height=IMAGE_HEIGHT):
    """The 3D view rendered offscreen at ``width`` x ``height`` on a transparent background."""
    from PySide import QtGui

    _settle(app, 300)
    path = os.path.join(scratch, "render.png")
    view.saveImage(path, width, height, "Transparent")
    image = QtGui.QImage(path)
    if image.isNull():
        raise RuntimeError("the 3D view rendered nothing")
    return image


def _write(parts, output, name, captions=(), height=IMAGE_HEIGHT):
    """Paint ``parts`` ((QImage, x, y)) on the README gradient and save the PNG; two ``captions`` name the two
    halves of a side by side image."""
    from PySide import QtCore, QtGui

    canvas = QtGui.QImage(IMAGE_WIDTH, height, QtGui.QImage.Format_RGB32)
    painter = QtGui.QPainter(canvas)
    gradient = QtGui.QLinearGradient(0, 0, 0, height)
    gradient.setColorAt(0.0, QtGui.QColor(BACKGROUND_TOP))
    gradient.setColorAt(1.0, QtGui.QColor(BACKGROUND_BOTTOM))
    painter.fillRect(QtCore.QRect(0, 0, IMAGE_WIDTH, height), gradient)
    for image, x, y in parts:
        painter.drawImage(x, y, image)
    if captions:
        painter.setPen(QtGui.QPen(QtGui.QColor(LINE_COLOR), 3))
        painter.drawLine(HALF, 0, HALF, height)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing)
        font = QtGui.QFont("Sans Serif")
        font.setPixelSize(40)
        font.setBold(True)
        painter.setFont(font)
        for index, text in enumerate(captions):
            painter.drawText(QtCore.QRect(index * HALF + 32, 24, HALF - 64, 60), QtCore.Qt.AlignLeft, text)
    painter.end()
    _save_image(canvas, output, name)


def _save_image(image, output, name):
    path = os.path.join(output, name)
    if not image.save(path, "PNG", 0):
        raise RuntimeError(f"could not save {path}")
    _report(f"wrote {os.path.relpath(path, os.environ[ROOT_ENV])} ({image.width()}x{image.height()})")


# ---- scenes ------------------------------------------------------------


def _bent_path(doc, name, y, points, radius):
    """A sketch on the XZ plane at ``y`` through the (x, z) ``points``, its inner corners rounded to ``radius``."""
    import FreeCAD as App
    import Part
    import Sketcher  # noqa: F401  (registers the sketch type)

    corners = [App.Vector(x, z, 0) for x, z in points]
    sketch = doc.addObject("Sketcher::SketchObject", name)
    sketch.Placement = App.Placement(App.Vector(0, y, 0), App.Rotation(App.Vector(1, 0, 0), 90))
    start = corners[0]
    for before, corner, after in zip(corners, corners[1:], corners[2:]):
        back, ahead = (before - corner).normalize(), (after - corner).normalize()
        half = back.getAngle(ahead) / 2
        reach = radius / math.tan(half)
        first, last = corner + back * reach, corner + ahead * reach
        middle = corner + (back + ahead).normalize() * (radius / math.sin(half) - radius)
        sketch.addGeometry(Part.LineSegment(start, first))
        sketch.addGeometry(Part.Arc(first, middle, last))
        start = last
    sketch.addGeometry(Part.LineSegment(start, corners[-1]))
    doc.recompute()
    return sketch


def _bar(doc, a, b, width, height=None, thickness=None, rotation=0.0, name="Bar"):
    """A square or rectangular tube, or a board without ``thickness``, from ``a`` to ``b``."""
    from freecad.maxproframe.profile_factory import make_profile

    height = height or width
    if thickness is None:
        family, dims = "Flat Sections", {"width": width, "height": height}
    else:
        family = "Square Hollow" if width == height else "Rectangular Hollow"
        dims = {"width": width, "height": height, "thickness": thickness}
        dims.update(radius1=2 * thickness, radius2=thickness)
    line = _line(doc, a, b, name)
    (bar,) = make_profile([(line, ["Edge1"])], family, dims=dims, rotation=rotation)
    doc.recompute()
    _check(bar)
    return bar


def _armchair(app, scratch, output):
    """hero.png: an armchair that comes apart in a seat, a back and two sides, assembled and exploded."""
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part

    doc = App.openDocument(os.environ[ARMCHAIR_ENV])
    _settle(app, 1000)
    view = Gui.getDocument(doc.Name).activeView()
    # (label, way each part is pulled out, color)
    parts = (
        ("Asiento", (0, 0, 0), ACCENT_COLOR),
        ("Respaldo", (0, 220, 230), ACCENT_COLOR),
        ("Lateral_Derecho", (330, 0, 0), SHAPE_COLOR),
        ("Lateral_Izquierdo", (-330, 0, 0), SHAPE_COLOR),
    )
    assembled, exploded = [], []
    for label, way, color in parts:
        (part,) = doc.getObjectsByLabel(label)
        shape = Part.getShape(part)
        for group, move in ((assembled, (0, 0, 0)), (exploded, way)):
            copy = doc.addObject("Part::Feature", "Copy")
            copy.Shape = shape.translated(App.Vector(*move))
            group.append((copy, color))
    for obj in doc.Objects:
        if getattr(obj, "ViewObject", None) is not None:
            obj.ViewObject.Visibility = False
    height, look, images, left = 760, (-1, 1.4, -0.85), [], 0
    for group, width in ((assembled, 640), (exploded, 860)):
        shown = [obj for obj, _ in group]
        for obj in shown:
            obj.ViewObject.Visibility = True
        _style(doc, [(color, [obj]) for obj, color in group])
        _aim(view, look, _bounds(shown), fill=0.92, aspect=width / height)
        images.append((_render(app, view, scratch, width, height), left, 0))
        left += width
        for obj in shown:
            obj.ViewObject.Visibility = False
    _write(images, output, "hero.png", height=height)


def _bent_chair(app, scratch, output):
    """bent-chair.png: a chair of two bent tubes and a table with mitered corners, both with wooden slats."""
    import FreeCAD as App

    from freecad.maxproframe.profile_factory import make_profile

    doc, view = _new_document(app, "Hero")
    tube, width = 30.0, 560.0
    # The side of the chair from the back to the floor: back, seat, front leg and foot.
    side = ((-215, 830), (-20, 330), (520, 390), (500, 15), (-130, 15))
    dims = {"width": tube, "height": tube, "thickness": 2.0, "radius1": 4.0, "radius2": 2.0}
    steel, wood = [], []
    for y in (0.0, width):
        path = _bent_path(doc, "Side", y, side, 80.0)
        steel += make_profile([(path, [])], "Square Hollow", dims=dims)
    doc.recompute()
    _check(*steel)
    inner = (tube / 2, width - tube / 2)
    for x, z in ((-100, 15), (440, 381), (62, 339)):
        steel.append(_bar(doc, (x, inner[0], z), (x, inner[1], z), tube, thickness=2.0, name="Cross"))

    def slats(start, end, count, lift):
        """``count`` boards across the chair, spread from ``start`` to ``end`` (x, z) on the line, ``lift`` over it."""
        (x1, z1), (x2, z2) = start, end
        angle = math.atan2(z2 - z1, x2 - x1)
        for index in range(count):
            at = index / (count - 1)
            x = x1 + (x2 - x1) * at - math.sin(angle) * lift
            z = z1 + (z2 - z1) * at + math.cos(angle) * lift
            ends = (x, -tube, z), (x, width + tube, z)
            wood.append(_bar(doc, *ends, 58.0, 18.0, rotation=math.degrees(angle), name="Slat"))

    lift = tube / 2 + 9
    slats((95, 343), (425, 379), 5, lift)
    slats((-205, 804), (-85, 497), 5, lift)

    # The table: a mitered top frame, four legs and boards.
    x0, y0, length, depth, top = 760.0, -60.0, 460.0, 680.0, 430.0
    corners = ((x0, y0), (x0 + length, y0), (x0 + length, y0 + depth), (x0, y0 + depth))
    frame = _sketch(doc, *(((*corners[i], 0), (*corners[(i + 1) % 4], 0)) for i in range(4)), name="Top")
    frame.Placement = App.Placement(App.Vector(0, 0, top), App.Rotation())
    doc.recompute()
    rails = [_square(doc, frame, f"Edge{index}", "Rail") for index in range(1, 5)]
    steel += _end_miters(doc, [(rail, [rails[i - 1], rails[(i + 1) % 4]]) for i, rail in enumerate(rails)])
    for x, y in corners:
        steel.append(_bar(doc, (x, y, 0), (x, y, top - 20), 40.0, thickness=2.0, name="Leg"))
    for index in range(6):
        x = x0 + 12 + index * (length - 24) / 5
        wood.append(_bar(doc, (x, y0 - 20, top + 29), (x, y0 + depth + 20, top + 29), 80.0, 18.0, name="Board"))

    _show_only(doc, steel + wood)
    _style(doc, [(WOOD_COLOR, wood)])
    box = _bounds(steel + wood)
    height = 800
    _aim(view, (-1, 1.35, -0.72), box, fill=0.95, aspect=IMAGE_WIDTH / height)
    _write([(_render(app, view, scratch, IMAGE_WIDTH, height), 0, 0)], output, "bent-chair.png", height=height)


def _bounds(objs):
    import FreeCAD as App

    box = App.BoundBox()
    for obj in objs:
        box.add(obj.Shape.BoundBox)
    return box


def _tiles(output, name, tiles, columns, tile_width, tile_height):
    """Save a grid of ``tiles`` (image, caption): a render at the bottom of its tile, a smaller image in the middle."""
    from PySide import QtCore, QtGui

    rows = -(-len(tiles) // columns)
    canvas = QtGui.QImage(columns * tile_width, rows * tile_height, QtGui.QImage.Format_RGB32)
    painter = QtGui.QPainter(canvas)
    painter.setRenderHint(QtGui.QPainter.TextAntialiasing)
    font = QtGui.QFont("Sans Serif")
    font.setPixelSize(38)
    font.setBold(True)
    painter.setFont(font)
    for index, (image, caption) in enumerate(tiles):
        x, y = index % columns * tile_width, index // columns * tile_height
        gradient = QtGui.QLinearGradient(0, y, 0, y + tile_height)
        gradient.setColorAt(0.0, QtGui.QColor(BACKGROUND_TOP))
        gradient.setColorAt(1.0, QtGui.QColor(BACKGROUND_BOTTOM))
        painter.fillRect(QtCore.QRect(x, y, tile_width, tile_height), gradient)
        below = tile_height - image.height()
        painter.drawImage(
            x + (tile_width - image.width()) // 2,
            y + (below if image.width() == tile_width else below // 2 + 20),
            image,
        )
        painter.setPen(QtGui.QColor(LINE_COLOR))
        painter.drawText(QtCore.QRect(x + 28, y + 20, tile_width - 56, 56), QtCore.Qt.AlignLeft, caption)
    painter.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF"), 8))
    for column in range(1, columns):
        painter.drawLine(column * tile_width, 0, column * tile_width, canvas.height())
    for row in range(1, rows):
        painter.drawLine(0, row * tile_height, canvas.width(), row * tile_height)
    painter.end()
    _save_image(canvas, output, name)


def _workflow(app, scratch, output):
    """workflow.png: a table as its skeleton, its profiles, its joints and its cut list."""
    from PySide import QtCore

    tile_width, tile_height = 800, 580
    size = tile_width, tile_height - 80
    look, tiles = (-1, 1.5, -0.9), []

    doc, view, pieces = _table(app)
    paths = [obj for obj in doc.Objects if obj.TypeId in ("Sketcher::SketchObject", "Part::Line")]
    box = _bounds(pieces)
    _show_only(doc, paths)
    for path in paths:
        path.ViewObject.LineColor = path.ViewObject.PointColor = _color(ACCENT_COLOR)
        path.ViewObject.LineWidth, path.ViewObject.PointSize = 7, 14
    _aim(view, look, box, fill=0.9, aspect=size[0] / size[1])
    tiles.append((_render(app, view, scratch, *size), "1. Draw the skeleton"))

    profiles = [getattr(piece, "TrimmedBody", None) or piece for piece in pieces]
    _show_only(doc, profiles)
    _style(doc)
    _aim(view, look, box, fill=0.9, aspect=size[0] / size[1])
    tiles.append((_render(app, view, scratch, *size), "2. Put profiles on it"))

    _show_only(doc, pieces)
    _style(doc, [(ACCENT_COLOR, pieces[1:4:2])])
    _aim(view, look, _box((60, 60, TABLE_HEIGHT - 30), (95, 95, 70)), fill=0.95, aspect=tile_width / tile_height)
    tiles.append((_render(app, view, scratch, tile_width, tile_height), "3. Fit the joints"))

    sheet = _cut_list(app, doc, pieces)
    sheet = sheet.scaled(size[0] - 56, size[1], QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
    tiles.append((sheet, "4. Get the cut list"))
    _tiles(output, "workflow.png", tiles, 2, tile_width, tile_height)


def _joints(app, scratch, output):
    """joints.png: six joints and cuts, the piece each one is made on in the accent color."""
    import FreeCAD as App

    from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
    from freecad.maxproframe.create_notch_tool import make_notch_profile
    from freecad.maxproframe.drill_hole import make_drill_hole
    from freecad.maxproframe.profile_factory import make_profile
    from freecad.maxproframe.profile_pattern import make_profile_pattern

    tile_width, tile_height = 600, 560
    tiles = []

    def shoot(doc, view, caption, plain, accent, look, box, fill=0.92, size=(tile_width, tile_height - 80)):
        _show_only(doc, plain + accent)
        _style(doc, [(ACCENT_COLOR, accent)])
        _aim(view, look, box, fill=fill, aspect=size[0] / size[1])
        tiles.append((_render(app, view, scratch, *size), caption))
        _close_documents()

    def apart(doc, obj, x, y, z):
        """A display-only copy of ``obj`` pulled back from its joint."""
        copy = doc.addObject("Part::Feature", "Apart")
        copy.Shape = obj.Shape.copy()
        copy.Shape = copy.Shape.translated(App.Vector(x, y, z))
        return copy

    doc, view = _new_document(app, "Miter")
    first = _bar(doc, (0, 0, 0), (260, 0, 0), 60.0, thickness=3.0)
    second = _bar(doc, (0, 0, 0), (0, 260, 0), 60.0, thickness=3.0)
    first, second = _end_miters(doc, [(first, [second]), (second, [first])])
    shown = apart(doc, second, -22, 22, 0)
    shoot(doc, view, "End Miter", [first], [shown], (-0.55, 1, -0.95), _bounds([first, shown]))

    doc, view = _new_document(app, "Notch")
    pipe = {"height": 60.0, "thickness": 3.0}
    lines = _line(doc, (-150, 0, 0), (150, 0, 0)), _line(doc, (0, 0, 0), (0, -190, 60))
    target, body = (make_profile([(line, ["Edge1"])], "Pipe", dims=pipe)[0] for line in lines)
    doc.recompute()
    notch = make_notch_profile(body, target)
    doc.recompute()
    _check(notch)
    shown = apart(doc, notch, 0, -72, 23)
    shoot(doc, view, "Notch", [target], [shown], (-1, -0.5, -0.85), _bounds([target, shown]))

    doc, view = _new_document(app, "ExtendCut")
    post = _bar(doc, (0, 0, -30), (0, 0, 330), 60.0, thickness=3.0)
    rail = _bar(doc, (30, 0, 0), (330, 0, 0), 60.0, thickness=3.0)
    brace = _bar(doc, (-10, 0, 250), (260, 0, -20), 40.0, thickness=2.0)
    cut = make_extend_cut_profile(brace, (post, (_face_towards(post, App.Vector(1, 0, 0)),)))
    doc.recompute()
    cut = make_extend_cut_profile(cut, (rail, (_face_towards(rail, App.Vector(0, 0, 1)),)))
    doc.recompute()
    _check(cut)
    shoot(doc, view, "Extend / Cut", [post, rail], [cut], (-0.7, 1, -0.55), _bounds([post, rail]))

    doc, view = _new_document(app, "Holes")
    tube = _bar(doc, (0, 0, 0), (360, 0, 0), 80.0, 40.0, 3.0)
    face = _face_towards(tube, App.Vector(0, 0, 1))
    plane = tube.getSubObject(face).BoundBox
    vertex = min(
        (index for index, v in enumerate(tube.Shape.Vertexes, 1) if abs(v.Z - plane.ZMax) < 1e-6),
        key=lambda index: tube.Shape.Vertexes[index - 1].Point.dot(App.Vector(1, 1, 0)),
    )
    hole = make_drill_hole((tube, face), f"Vertex{vertex}")
    hole.Diameter = 16.0
    hole.OffsetAlong, hole.OffsetAcross = 40.0, 16.0
    hole.AlongForwardCount, hole.AlongForwardPitch = 5, 56.0
    hole.AcrossForwardCount, hole.AcrossForwardPitch = 1, 36.0
    doc.recompute()
    _check(hole)
    shoot(doc, view, "Drill Hole", [], [hole], (-0.8, 1, -1.1), _bounds([hole]))

    doc, view = _new_document(app, "Pattern")
    rails = [_bar(doc, (0, y, 0), (560, y, 0), 40.0, thickness=2.0) for y in (0, 240)]
    rung = _bar(doc, (60, 20, 0), (60, 220, 0), 30.0, thickness=2.0)
    edge = next(obj for obj in doc.Objects if obj.TypeId == "Part::Line")
    before = {obj.Name for obj in doc.Objects}
    make_profile_pattern(rung, (edge, "Edge1"), count=4, pitch=110.0)
    doc.recompute()
    _settle(app, 500)
    doc.recompute()
    copies = [obj for obj in doc.Objects if obj.Name not in before and obj.TypeId == "App::Link"]
    if len(copies) != 4:
        raise RuntimeError(f"expected 4 copies, found {len(copies)}")
    rungs = [apart(doc, rung, 110.0 * index, 0, 0) for index in range(5)]
    for copy in copies:
        copy.ViewObject.Visibility = False
    shoot(doc, view, "Profile Pattern", rails, rungs, (-0.7, 1, -0.9), _bounds(rails))

    doc, view = _new_document(app, "Tabs")
    rail, crossbar = _tabbed_joint(doc)
    shoot(
        doc,
        view,
        "Interlock",
        [rail],
        [crossbar],
        (1, -0.9, -0.7),
        _box((335, 0, 26), (46, 60, 40)),
        size=(tile_width, tile_height),
    )

    _tiles(output, "joints.png", tiles, 3, tile_width, tile_height)


def _unfolded_frame(bar, index):
    """The frame of the folded corner ``index`` of ``bar`` on its Unfolded Bar: origin on the outer face of the bent
    wall at the section center, u along the bar, v into the tube, w along the bend axis."""
    from freecad.maxproframe.folded_bar import bar_chain, unfold_bar

    return unfold_bar(bar, bar_chain(bar)).corners[index].frame


def _notch_view(app, view, scratch, frame, depth=40.0):
    """A close-up of the notch at the unfolded corner ``frame``, seen from inside the bend over a side wall."""
    import FreeCAD as App

    rotation = frame.Rotation
    v_axis, w_axis = rotation.multVec(App.Vector(0, 1, 0)), rotation.multVec(App.Vector(0, 0, 1))
    center = frame.multVec(App.Vector(-15, depth / 2, 0))
    look = (w_axis * -1 - v_axis * 0.8 + rotation.multVec(App.Vector(1, 0, 0)) * 0.25).normalize()
    up = v_axis * -1
    _aim(view, look, _box(center, (45, 45, 45)), fill=0.95, aspect=HALF / IMAGE_HEIGHT, up=up)
    return _render(app, view, scratch, HALF, IMAGE_HEIGHT)


def _folded_bar_scenes(app, scratch, output):
    from freecad.maxproframe.folded_bar import make_unfolded_bar

    width, depth = 360.0, 240.0
    doc, view = _new_document(app, "FoldedBar")
    _tubes, bar = _rectangle_bar(doc, width, depth)
    unfolded = make_unfolded_bar(bar)
    _check(unfolded)

    # folded-bar.png: the frame above, its unfolded bar below.
    _show_only(doc, [bar])
    _style(doc)
    _aim(view, (-1, 1.6, -1.1), bar.Shape.BoundBox, fill=0.92, aspect=IMAGE_WIDTH / 640)
    frame = _render(app, view, scratch, IMAGE_WIDTH, 640)
    _show_only(doc, [unfolded])
    _style(doc)
    _aim(view, (0.2, 0.7, -1), unfolded.Shape.BoundBox, fill=0.96, aspect=IMAGE_WIDTH / 340)
    flat = _render(app, view, scratch, IMAGE_WIDTH, 340)
    _write([(frame, 0, 10), (flat, 0, 650)], output, "folded-bar.png")

    # folded-corner.png: the first folded corner, at (width, 0), folded (left) and unfolded (right).
    _show_only(doc, [bar])
    _style(doc)
    _aim(view, (-1, 1, -1.1), _box((width - 20, 20, 0), (40, 40, 25)), fill=0.95, aspect=HALF / IMAGE_HEIGHT)
    folded = _render(app, view, scratch, HALF, IMAGE_HEIGHT)
    _show_only(doc, [unfolded])
    _style(doc)
    notch = _notch_view(app, view, scratch, _unfolded_frame(bar, 0))
    _write([(folded, 0, 0), (notch, HALF, 0)], output, "folded-corner.png", ("Folded", "Unfolded"))


def _interlock_fingers(app, scratch, output):
    from freecad.maxproframe.folded_bar import make_unfolded_bar
    from freecad.maxproframe.interlock import make_interlock

    width, depth = 360.0, 240.0
    doc, view = _new_document(app, "Fingers")
    tubes, bar = _rectangle_bar(doc, width, depth)
    interlock = make_interlock(bar, tubes[0], tubes[1], Count=4, Depth=12.0, Clearance=0.4)
    doc.recompute()
    unfolded = make_unfolded_bar(bar)
    _check(interlock, bar, unfolded)
    # The inner vertex of the first folded corner from inside the frame (left), and its unfolded notch (right).
    _show_only(doc, [bar])
    _style(doc)
    _aim(view, (1, -1, -0.6), _box((width - 24, 24, 0), (18, 18, 22)), fill=0.95, aspect=HALF / IMAGE_HEIGHT)
    folded = _render(app, view, scratch, HALF, IMAGE_HEIGHT)
    _show_only(doc, [unfolded])
    _style(doc)
    notch = _notch_view(app, view, scratch, _unfolded_frame(bar, 0))
    _write([(folded, 0, 0), (notch, HALF, 0)], output, "interlock-fingers.png", ("Folded", "Unfolded"))


def _tabbed_joint(doc):
    """(rail with its slots, crossbar with its tabs pulled back from it by a display-only copy)."""
    import FreeCAD as App

    from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
    from freecad.maxproframe.tab_interlock import make_tab_interlock, tab_pieces

    x_axis, y_axis = App.Vector(1, 0, 0), App.Vector(0, 1, 0)
    rail_path = _sketch(doc, ((400, -300, 0), (400, 300, 0)), name="RailPath")
    rail = _tube(doc, rail_path, "Edge1", "Rectangular Hollow", 80.0, 40.0, 2.0, 4.0, "Rail")
    cross_path = _sketch(doc, ((0, 0, 0), (300, 0, 0)), name="CrossbarPath")
    crossbar = _tube(doc, cross_path, "Edge1", "Rectangular Hollow", 80.0, 40.0, 2.0, 4.0, "Crossbar")
    rail_face = _face_towards(rail, x_axis * -1)
    trim = make_extend_cut_profile(crossbar, (rail, (rail_face,)))
    doc.recompute()
    _check(trim)
    # Tabs on both side walls of the crossbar, as Apply and continue makes them.
    first = make_tab_interlock(trim, _face_towards(trim, y_axis), rail, rail_face, Count=2, Length=4.0)
    doc.recompute()
    tabbed, slotted = tab_pieces(first)
    second = make_tab_interlock(tabbed, _face_towards(tabbed, y_axis * -1), slotted, rail_face, Count=2, Length=4.0)
    doc.recompute()
    tabbed, slotted = tab_pieces(second)
    _check(first, second, tabbed, slotted)
    # Pull the crossbar back from the rail, in the display only, to show its tabs and the slots they go through.
    exploded = doc.addObject("Part::Feature", "CrossbarExploded")
    shape = tabbed.Shape.copy()
    shape.translate(App.Vector(-45, 0, 0))
    exploded.Shape = shape
    return slotted, exploded


def _interlock_tabs(app, scratch, output):
    doc, view = _new_document(app, "Tabs")
    rail, crossbar = _tabbed_joint(doc)
    _show_only(doc, [rail, crossbar])
    _style(doc)
    _aim(view, (1, -0.9, -0.7), _box((338, 0, 0), (40, 48, 22)), fill=0.95)
    _write([(_render(app, view, scratch), 0, 0)], output, "interlock-tabs.png")


TABLE_LENGTH, TABLE_WIDTH, TABLE_HEIGHT = 1200.0, 800.0, 750.0


def _table(app):
    """A table of 40x40x2 tubes: a top frame End Mitered at its four corners and four legs, numbered."""
    import FreeCAD as App

    from freecad.maxproframe._utils import get_profiles_and_links_from_document
    from freecad.maxproframe.populate_ids import populate_ids

    doc, view = _new_document(app, "Table")
    corners = ((0, 0), (TABLE_LENGTH, 0), (TABLE_LENGTH, TABLE_WIDTH), (0, TABLE_WIDTH))
    top = _sketch(doc, *(((*corners[i], 0), (*corners[(i + 1) % 4], 0)) for i in range(4)), name="Top")
    top.Placement = App.Placement(App.Vector(0, 0, TABLE_HEIGHT), App.Rotation())
    doc.recompute()
    rails = [_square(doc, top, f"Edge{index}", "Rail") for index in range(1, 5)]
    miters = _end_miters(doc, [(rail, [rails[i - 1], rails[(i + 1) % 4]]) for i, rail in enumerate(rails)])
    leg_top = TABLE_HEIGHT - 20.0
    legs = [_square(doc, _line(doc, (x, y, 0), (x, y, leg_top)), "Edge1", "Leg") for x, y in corners]
    pieces = miters + legs
    doc_profiles, doc_links = get_profiles_and_links_from_document()
    populate_ids(pieces, [], doc_profiles, doc_links, "all_numbers", False, True, False, False, "fill_selection")
    doc.recompute()
    return doc, view, pieces


def _mdi():
    import FreeCADGui as Gui
    from PySide import QtWidgets

    return Gui.getMainWindow().findChild(QtWidgets.QMdiArea)


def _cut_list(app, doc, pieces):
    """The Cut List that Create BOM writes for ``pieces``, as FreeCAD shows it."""
    import FreeCADGui as Gui

    from freecad.maxproframe.create_bom_tool import CreateBOMTaskPanel

    Gui.Selection.clearSelection()
    for obj in pieces:
        Gui.Selection.addSelection(obj)
    before = {obj.Name for obj in doc.Objects}
    panel = CreateBOMTaskPanel()
    Gui.Control.showDialog(panel)
    _settle(app, 300)
    panel.form.cut_list_cb.setChecked(True)
    panel.form.group_profiles_cb.setChecked(True)
    if panel.accept() is False:
        raise RuntimeError("Create BOM refused the selection")
    Gui.Control.closeDialog()
    Gui.Selection.clearSelection()
    _settle(app, 300)
    sheets = [obj for obj in doc.Objects if obj.Name not in before and obj.TypeId == "Spreadsheet::Sheet"]
    cut_list = next(sheet for sheet in sheets if sheet.Name.endswith("CutList"))
    # Columns as wide as their texts (the Material one shows its stock bar); the contents are as Create BOM wrote.
    for column, width in zip("ABCDEFGH", (330, 90, 85, 90, 95, 95, 55, 75)):
        cut_list.setColumnWidth(column, width)
    doc.recompute()
    Gui.getDocument(doc.Name).setEdit(cut_list)
    _settle(app, 1000)
    image = _sheet_area(_mdi().activeSubWindow().widget(), "H", 9)
    Gui.getDocument(doc.Name).resetEdit()
    return image


def _table_scenes(app, scratch, output):
    doc, view, pieces = _table(app)
    _save_image(_cut_list(app, doc, pieces), output, "bom-cutlist.png")
    # techdraw-pieces.png: an isometric view of the table with balloons and the Piece Table.
    _techdraw(app, doc, pieces, output)


def _sheet_area(sheet_view, last_column, last_row):
    """The cells of ``sheet_view`` up to ``last_column`` and ``last_row`` (1-based), with their headers."""
    from PySide import QtCore, QtWidgets

    # The cell table is in a zoomable graphics view, through a proxy widget: not a child of the sheet view.
    tables = [
        widget
        for widget in QtWidgets.QApplication.allWidgets()
        if widget.objectName() == "cells" and isinstance(widget, QtWidgets.QTableView) and widget.isVisible()
    ]
    if len(tables) != 1:
        raise RuntimeError(f"expected one spreadsheet cell table, found {len(tables)}")
    table = tables[0]
    column, row = ord(last_column) - ord("A"), last_row - 1
    right = table.verticalHeader().width() + table.columnViewportPosition(column) + table.columnWidth(column)
    bottom = table.horizontalHeader().height() + table.rowViewportPosition(row) + table.rowHeight(row)
    return table.grab(QtCore.QRect(0, 0, right + 2, bottom + 2)).toImage()


def _techdraw(app, doc, pieces, output):
    import datetime
    import glob
    import time

    import FreeCAD as App
    import FreeCADGui as Gui
    from PySide import QtWidgets

    from freecad.maxproframe.create_edit_balloons_tool import CreateBalloonsCommand
    from freecad.maxproframe.create_piece_table_tool import CreatePieceTableCommand

    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    pattern = os.path.join(App.getResourceDir(), "Mod", "TechDraw", "Templates", "**", "A3_Landscape*.svg")
    template.Template = sorted(glob.glob(pattern, recursive=True))[0]
    page.Template = template
    page.Scale = 0.125
    drawing = doc.addObject("TechDraw::DrawViewPart", "Isometric")
    page.addView(drawing)
    drawing.Source = pieces
    drawing.Direction = App.Vector(1, -1, 1)
    drawing.XDirection = App.Vector(1, 1, 0)
    drawing.ScaleType = "Page"
    drawing.X, drawing.Y = 120.0, 170.0
    doc.recompute()
    deadline = time.monotonic() + 60
    while not drawing.getVisibleEdges():
        if time.monotonic() > deadline:
            raise RuntimeError("the TechDraw view has no edges")
        _settle(app, 200)
    for command in (CreateBalloonsCommand, CreatePieceTableCommand):
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(drawing)
        _settle(app, 200)
        command().Activated()
        _settle(app, 500)
    Gui.Selection.clearSelection()
    table = next(obj for obj in doc.Objects if obj.TypeId == "TechDraw::DrawViewSpreadsheet")
    table.X, table.Y = 320.0, 245.0
    # The title block of this drawing instead of the template's sample texts; its other fields keep them. A cleared
    # field is a space: TechDraw marks an empty one with a placeholder line.
    blank = " "
    texts = template.EditableTexts
    texts.update(
        {
            "part_material": "Steel S235 - 40x40x2 tube",
            "title": "Table frame",
            "supplementary_title_1": blank,
            "supplementary_title_2": blank,
            "creator": "MaxProFrame",
            "approval_person": blank,
            "drawing_number": "MPF-001",
            "responsible_department": blank,
            "sheet_number": "1 / 1",
            "scale": "1 : 8",
            "language_code": "EN",
            "date_of_issue": datetime.date.today().isoformat(),
        }
    )
    template.EditableTexts = texts
    doc.recompute()
    page.ViewObject.doubleClicked()
    _settle(app, 2000)
    Gui.runCommand("Std_ViewFitAll", 0)
    _settle(app, 1000)
    graphics = _mdi().activeSubWindow().widget().findChild(QtWidgets.QGraphicsView)
    area = graphics.mapFromScene(graphics.scene().itemsBoundingRect()).boundingRect()
    _save_image(graphics.viewport().grab(area).toImage(), output, "techdraw-pieces.png")


# Inside FreeCAD this file runs as the copied macro; on the host it is the launcher.
if "FreeCAD" in sys.modules and os.environ.get(OUTPUT_ENV):
    capture()
elif __name__ == "__main__":
    raise SystemExit(launch())
