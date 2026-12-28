"""The errors of the pieces as the user reads them: the text, and the area of a panel it is shown in.

While a panel is open it shows the errors of its pieces until they are corrected. With none open nothing is needed:
FreeCAD itself notifies the pieces a recompute leaves in error, all in one box, each with its status string, and writes
them to the Report view (odd/tasks/error-messages.md).

What stops an action without leaving a piece in error is told with tell(). Neither opens a window: that is only for what
the user must decide or could lose.
"""

import FreeCAD as App
import Part
from PySide import QtCore, QtWidgets

from freecad.maxproframe.ff_tools import translate

# Failures a panel shows, one line each; the rest are counted.
MAX_SHOWN = 3


def _lines(objects):
    lines = []
    for obj in objects:
        if not obj.isValid():
            status = obj.getStatusString()
            # The errors of a bent profile name it themselves.
            lines.append(status if status.startswith(f"{obj.Label}: ") else f"{obj.Label}: {status}")
    return lines


def failures(objects):
    """One line per object that failed to recompute, with FreeCAD's reason; "" when all are valid."""
    return "\n".join(_lines(objects))


def show_failures(label, objects):
    """Show in ``label`` why ``objects`` failed to recompute, the first MAX_SHOWN of them; hide it when all are valid."""
    lines = _lines(objects)
    more = len(lines) - MAX_SHOWN
    if more > 0:
        lines[MAX_SHOWN:] = [translate("MaxProFrame", "{} more in error").format(more)]
    label.setText("\n".join(lines))
    label.setVisible(bool(lines))


def color_errors(label):
    """Give ``label`` the orange of the errors, light or dark as the theme needs. The palette of a style sheet keeps the
    background of the system, so the ink of the theme tells which."""
    label.ensurePolished()
    dark_theme = label.palette().color(label.foregroundRole()).lightness() > 127
    label.setStyleSheet(f"color: {'#ffcc90' if dark_theme else '#a85000'};")


def tell(text, label=None):
    """Tell ``text`` in ``label``, of the panel the user is looking at, or by a notification of FreeCAD when there is
    none. The Report view always gets it, once."""
    if label is None:
        # Both: FreeCAD notifies the errors of the Report view.
        App.Console.PrintError(f"{text}\n")
        return
    App.Console.PrintMessage(f"{text}\n")
    label.setText(text)
    label.show()
    bring_into_sight(label)


def bring_into_sight(label, editing=False):
    """Scroll the panel to ``label``, or make its dialog tall enough: Qt does neither when a text appears. ``editing``:
    the text may come while a value is typed, whose field stays in sight first."""
    area = label.parentWidget()
    while area is not None and not isinstance(area, QtWidgets.QScrollArea):
        area = area.parentWidget()
    if area is None:
        window = label.window()
        layout = window.layout()
        if layout is not None:
            window.resize(window.width(), max(window.height(), layout.totalHeightForWidth(window.width())))
        return
    (label.findChild(_Scroller) or _Scroller(area, label)).follow(editing)


class _Scroller(QtCore.QTimer):
    """Keeps ``label`` in sight in ``area`` while the panel is still laid out, in several steps and slower on some
    systems: each change of its height scrolls again, until the user scrolls or the text is hidden. One for each label,
    its parent, which it lives as long as."""

    def __init__(self, area, label):
        super().__init__(label)
        self.area, self.label = area, label
        self.following = self.editing = False
        self.setSingleShot(True)
        self.timeout.connect(self.scroll)
        area.verticalScrollBar().rangeChanged.connect(self.laid_out)
        area.verticalScrollBar().actionTriggered.connect(self.leave)

    def follow(self, editing):
        self.following, self.editing = True, editing
        self.start()

    def leave(self, *_action):
        self.following = False

    def laid_out(self, *_range):
        if self.following:
            self.start()  # Not at once: the range changes before the text has its new place.

    def scroll(self):
        self.following = self.following and not self.label.isHidden() and bool(self.label.text())
        if not self.following:
            return
        self.area.ensureWidgetVisible(self.label)
        # Only a value being typed: FreeCAD gives the focus of a panel that opens to its first control.
        # Not focusWidget() of the window: on FreeCAD 1.1 the field is lost with the wrapper of the window.
        field = QtWidgets.QApplication.focusWidget() if self.editing else None
        if isinstance(field, QtWidgets.QAbstractSpinBox) and self.area.widget().isAncestorOf(field):
            self.area.ensureWidgetVisible(field)


def _millimeters(value):
    return f"{value:.1f}".removesuffix(".0")


def axis_reached(name, edge, run, section):
    """Why ``section``, at the start of the bend ``run`` (profile_chain.Run) over ``edge``, cannot follow it: it reaches
    the axis. The radius and how far the section reaches are both measured from the path line toward that axis."""
    outward = run.start - run.center
    outward -= run.axis * outward.dot(run.axis)
    radius = outward.Length
    # A line past the whole section, parallel to the axis: its distance tells where the section ends on that side.
    size = section.BoundBox.DiagonalLength + (section.BoundBox.Center - run.start).Length
    foot = run.start - outward * (size / radius)
    line = Part.makeLine(foot - run.axis * size, foot + run.axis * size)
    reach = size - section.distToShape(line)[0]
    radius, reach = _millimeters(radius), _millimeters(reach)
    if radius == reach:
        text = translate(
            "MaxProFrame",
            "{name}: the section reaches the axis of the bend at {edge}: the radius is {radius} mm and the section "
            "reaches just as far toward the center. Make the radius larger or move the section away from the center.",
        )
    else:
        text = translate(
            "MaxProFrame",
            "{name}: the section reaches the axis of the bend at {edge}: the radius is {radius} mm and the section "
            "reaches {reach} mm toward the center. Make the radius larger or move the section away from the center.",
        )
    return text.format(name=name, edge=edge, radius=radius, reach=reach)
