"""Task panel number fields that take FreeCAD expressions (the Fx button), bound to a document object property.

The fields are FreeCAD's ``Gui::DoubleSpinBox`` and ``Gui::IntSpinBox``: a ``QDoubleSpinBox`` and a
``QSpinBox`` with the expression editor once bound. The Fx editor sets the expression on the bound
property at once, inside the transaction the panel holds open; OK keeps it, Cancel takes it back.

A length field shows the unit schema of the active document, and its value is always in mm. Where the schema
shows inches, feet, cm or m the field is FreeCAD's ``Gui::QuantitySpinBox`` (see _LengthKeeper).
"""

import re

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui


def _widget(class_name, fallback):
    widget = Gui.UiLoader().createWidget(class_name)
    widget = widget if widget is not None else fallback()
    _keep_theme_text(widget)
    return widget


# Object name of the event filter that keeps the text of a field in the colors of the theme.
_THEME_TEXT = "maxproframe_theme_text"


class _ThemeText(QtCore.QObject):
    """Gives the text of an editable field the colors of the theme back when FreeCAD resets them.

    FreeCAD's spin box keeps the palette its field had before the stylesheet styled it and, whenever the field
    is resized or bound with no expression, sets the text of the active window to that palette's: black on the
    dark field of FreeCAD Dark. A field driven by an expression is read-only: its gray (or red, when invalid)
    text is FreeCAD's and stays.
    """

    def __init__(self, spin):
        super().__init__(spin)
        self.setObjectName(_THEME_TEXT)
        self.spin = spin
        self.syncing = False

    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.PaletteChange and not self.syncing:
            self.sync()
        return False

    def sync(self):
        line = self.spin.lineEdit()
        if line is None or self.spin.isReadOnly():
            return
        theme = self.spin.palette()
        palette = line.palette()
        text = QtGui.QPalette.Text
        groups = (QtGui.QPalette.Active, QtGui.QPalette.Inactive)
        if all(palette.color(group, text) == theme.color(group, text) for group in groups):
            return
        for group in groups:
            palette.setColor(group, text, theme.color(group, text))
        self.syncing = True
        try:
            line.setPalette(palette)
        finally:
            self.syncing = False


def _keep_theme_text(spin):
    """Keep the text of ``spin`` in the colors of the theme (see _ThemeText); once per field."""
    line = spin.lineEdit()
    if line is None or spin.findChildren(QtCore.QObject, _THEME_TEXT):
        return
    keeper = _ThemeText(spin)
    # The field's own palette changes when the theme does; its line edit's when FreeCAD sets its colors.
    spin.installEventFilter(keeper)
    line.installEventFilter(keeper)
    keeper.sync()


# FreeCAD's unit schemas that do not show lengths in mm, and the decimals that tell 0.01 mm apart in their unit:
# Imperial, Imperial decimal, Centimeter, Imperial building (fractions), Imperial civil (feet), Meter decimal.
LENGTH_DECIMALS = {2: 4, 3: 4, 4: 3, 5: 4, 7: 5, 9: 5}


def shows_mm():
    """Whether the unit schema of the user shows lengths in mm."""
    return App.Units.getSchema() not in LENGTH_DECIMALS


def length_quantity(value):
    """``value`` in mm as a Quantity whose UserString tells 0.01 mm apart in the unit of the user."""
    quantity = App.Units.Quantity(float(value), App.Units.Length)
    shown = quantity.Format
    shown["Precision"] = max(shown["Precision"], LENGTH_DECIMALS.get(App.Units.getSchema(), 0))
    quantity.Format = shown
    return quantity


class _LengthKeeper(QtCore.QObject):
    """Gives a ``Gui::QuantitySpinBox`` the value(), setValue(), setRange() and valueChanged of a field in mm.

    PySide knows that field as a QAbstractSpinBox, without them. FreeCAD 1.1.4 also rounds its value to the text it
    shows (1/16 in turns into 0.06 in), so the exact value is kept here: a length nobody touched stays as it was.
    """

    valueChanged = QtCore.Signal(float)

    def __init__(self, spin, minimum, maximum, value):
        super().__init__(spin)
        self.spin = spin
        self.exact = None
        self.typed = None  # The last text the user wrote.
        self.showing = False
        spin.setLocale(QtCore.QLocale())  # The one FreeCAD 1.1.4 reads the text with.
        spin.setProperty("unit", "mm")
        self.setRange(minimum, maximum)
        self.setValue(value)
        spin.value, spin.setValue, spin.setRange = self.value, self.setValue, self.setRange
        spin.valueChanged, spin.setSpecialValueText = self.valueChanged, self.setSpecialValueText
        spin.lineEdit().textEdited.connect(self._text_edited)
        spin.editingFinished.connect(self._show)
        QtCore.QObject.connect(spin, QtCore.SIGNAL("valueChanged(double)"), self._native_changed)
        spin.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() != QtCore.QEvent.Show:
            return False
        # FreeCAD writes its value again as the field is shown, over the special text.
        watched.event(event)
        self._show()
        return True

    def value(self):
        return self.exact

    def setValue(self, value):
        self._take(value, show=True)

    def setRange(self, minimum, maximum):
        self.minimum, self.maximum = minimum, maximum
        # FreeCAD refuses the key that takes the text out of its range, as the first m of "12 mm" does (12 m), so
        # its range is wider and _take keeps the real one.
        self.spin.setProperty("minimum", min(0.0, minimum * 1000.0))
        self.spin.setProperty("maximum", max(0.0, maximum * 1000.0))
        if self.exact is not None:
            self.setValue(self.exact)

    def setSpecialValueText(self, text):
        """Show ``text`` for the minimum, as Qt's own fields do."""
        QtGui.QAbstractSpinBox.setSpecialValueText(self.spin, text)
        self._show()

    def _take(self, value, show=False):
        value = min(max(float(value), self.minimum), self.maximum)
        changed = value != self.exact
        self.exact = value
        if show:
            self._show()
        # Last: the panel may set another value or close meanwhile.
        if changed and not self.spin.signalsBlocked():
            self.valueChanged.emit(value)

    def _show(self):
        if self.spin.isReadOnly():  # Driven by an expression: FreeCAD shows its result.
            return
        self.showing = True
        try:
            self.spin.setProperty("value", length_quantity(self.exact))
            special = self.spin.specialValueText()
            if special and self.exact == self.minimum:
                self.spin.lineEdit().setText(special)
        finally:
            self.showing = False

    def _text_edited(self, text):
        self.typed = text

    def _native_changed(self, value):
        if self.showing:
            return
        text = self.spin.lineEdit().text()
        # FreeCAD writing the exact value its own way is no change; the user writing it is.
        if text == self.typed or text != length_quantity(self.exact).UserString:
            # The arrows may go out of the range, or reach the value with a text of its own.
            self._take(value, show=text != self.typed)


def length_field(minimum, maximum, value, decimals=2):
    """A length field from ``minimum`` to ``maximum`` showing ``value``, all in mm; it shows the user's unit."""
    if not shows_mm():
        spin = Gui.UiLoader().createWidget("Gui::QuantitySpinBox")
        if spin is not None:
            _keep_theme_text(spin)
            _LengthKeeper(spin, minimum, maximum, value)
            return spin
    spin = _widget("Gui::DoubleSpinBox", QtGui.QDoubleSpinBox)
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setSuffix(" mm")
    spin.setValue(value)
    return spin


def show_user_unit(form, names):
    """Put a length_field in the place of each spin box of the .ui ``form`` in ``names``; in mm they stay."""
    if shows_mm():
        return
    for name in names:
        old = getattr(form, name)
        spin = length_field(old.minimum(), old.maximum(), old.value())
        spin.setToolTip(old.toolTip())
        spin.setSizePolicy(old.sizePolicy())
        spin.setEnabled(old.isEnabled())
        old.parentWidget().layout().replaceWidget(old, spin)
        old.setObjectName("")
        old.hide()
        old.deleteLater()
        spin.setObjectName(name)
        setattr(form, name, spin)


def number_field(minimum, maximum, value, decimals=2):
    """A field for a number with no unit, from ``minimum`` to ``maximum``, showing ``value``."""
    spin = _widget("Gui::DoubleSpinBox", QtGui.QDoubleSpinBox)
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setValue(value)
    return spin


def length_changed(spin, stored, tolerance):
    """Whether the length field ``spin`` holds another value than ``stored``, as far as it can tell.

    A stored length finer than a field in mm (4.7625 shown as 4.76) is kept until the field is changed.
    """
    if isinstance(spin, QtGui.QDoubleSpinBox):
        # Rounded the way the field rounds it: Python's round(30.125, 2) is 30.12, the field shows 30.13.
        # Not through the field's textFromValue: FreeCAD's expression field gives every decimal there.
        stored = float(QtCore.QLocale.c().toString(stored, "f", spin.decimals()))
    return abs(stored - spin.value()) > tolerance


def angle_field(minimum, maximum, value, decimals=2):
    """An angle field in degrees, from ``minimum`` to ``maximum``, showing ``value``."""
    spin = _widget("Gui::DoubleSpinBox", QtGui.QDoubleSpinBox)
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setSuffix(" °")
    spin.setValue(value)
    return spin


def count_field(minimum, maximum, value):
    """A whole number field from ``minimum`` to ``maximum``, showing ``value``."""
    spin = _widget("Gui::IntSpinBox", QtGui.QSpinBox)
    spin.setRange(minimum, maximum)
    spin.setValue(value)
    return spin


# Object name of the event filter unbind installs on a field.
_NO_EDITOR = "maxproframe_no_expression_editor"


class _NoEditor(QtCore.QObject):
    """Swallows the = that opens the expression editor of a field: the object it was bound to is done."""

    def eventFilter(self, watched, event):
        return event.type() == QtCore.QEvent.KeyPress and event.text() == "="


def bind(widget, obj, prop):
    """Bind ``widget`` to ``obj.prop`` so it offers the expression editor; False when it cannot.

    A field unbound before gets its editor back only once bound: a failed bind leaves it bound to the old
    object, whose editor stays taken away.
    """
    _keep_theme_text(widget)
    try:
        Gui.ExpressionBinding(widget).bind(obj, prop)
    except Exception:
        return False
    for blocker in widget.findChildren(QtCore.QObject, _NO_EDITOR):
        widget.removeEventFilter(blocker)
        # deleteLater deletes it on the next event loop: unnamed, unbind no longer takes it for the one in place.
        blocker.setObjectName("")
        blocker.deleteLater()
    _place_icon(widget)
    return True


def unbind(widget):
    """Take the expression editor away from ``widget`` until it is bound again; FreeCAD has no unbind.

    The field stays bound to the object it showed: its Fx icon is hidden and its = swallowed, so the editor
    cannot set an expression on that object. Binding the field again shows the icon.
    """
    _keep_theme_text(widget)
    for label in widget.lineEdit().findChildren(QtGui.QLabel):
        label.hide()
    if not widget.findChildren(QtCore.QObject, _NO_EDITOR):
        blocker = _NoEditor(widget)
        blocker.setObjectName(_NO_EDITOR)
        widget.installEventFilter(blocker)


def _place_icon(widget):
    """Put the Fx icon of ``widget`` at the right end of the field, vertically centered.

    FreeCAD places the icon only when the field is resized, and the icon is sized when the field is
    bound: a field bound once shown (the Drill Hole panel binds to its first preview) keeps the icon
    where its unbound size put it, short of the right end and above the middle.
    """
    size = widget.size()
    QtCore.QCoreApplication.sendEvent(widget, QtGui.QResizeEvent(size, size))


def expression_of(obj, prop):
    """The expression driving ``obj.prop``, or None."""
    for path, expression in getattr(obj, "ExpressionEngine", ()):
        if path.lstrip(".") == prop:
            return expression
    return None


def expressions_of(obj, props):
    """{prop: expression or None} for each of ``props`` of ``obj``."""
    return {prop: expression_of(obj, prop) for prop in props}


def restore_expressions(obj, expressions):
    """Give ``obj`` back the ``expressions`` taken by expressions_of; whether one changed."""
    changed = False
    for prop, expression in expressions.items():
        if expression_of(obj, prop) != expression:
            obj.setExpression(prop, expression)
            changed = True
    return changed


def fit_width(spin, longest):
    """Fix the width of ``spin`` to show the text of ``longest`` beside its Fx icon.

    FreeCAD draws the icon over the end of the text and no layout keeps the field wide enough for both:
    a Pattern field would be squeezed under its value in a narrow panel and stretched in a wide one.
    """
    spin.ensurePolished()
    metrics = spin.fontMetrics()
    if not hasattr(spin, "textFromValue"):  # A field in the user's unit: its text, the frame and arrows, the icon.
        text = metrics.horizontalAdvance(length_quantity(longest).UserString)
        option = QtGui.QStyleOptionSpinBox()
        option.initFrom(spin)
        size = QtCore.QSize(text + 4, spin.sizeHint().height())  # Qt's own margin for the cursor.
        size = spin.style().sizeFromContents(QtGui.QStyle.CT_SpinBox, option, size, spin)
        spin.setFixedWidth(size.width() + spin.sizeHint().height())
        return
    hint = spin.sizeHint()
    # The size hint fits the text of the maximum; the rest is the frame, the margins and the arrows.
    frame = hint.width() - metrics.horizontalAdvance(spin.textFromValue(spin.maximum()) + spin.suffix())
    # The icon is a square as high as the field.
    spin.setFixedWidth(frame + metrics.horizontalAdvance(spin.textFromValue(longest) + spin.suffix()) + hint.height())


def length_text(value):
    """``value`` in mm as a pattern shows it, in the unit of the user: up to two decimals of a mm, no trailing
    zeros (12.5 mm).

    The decimal separator is the current locale's, as the number fields show it (12,5 mm in Spanish); no group
    separator.
    """
    if not shows_mm():
        # 2.5000 in is 2.5 in and 2.0000 in is 2 in; the fractions of 1' 6" have no decimals.
        text = length_quantity(value).UserString
        return re.sub(r"([.,]\d*?)0+(?=\D*$)", lambda found: found.group(1).rstrip(".,"), text)
    locale = QtCore.QLocale()
    locale.setNumberOptions(QtCore.QLocale.OmitGroupSeparator)
    text = locale.toString(float(value), "f", 2)
    point = locale.decimalPoint()
    if point in text:
        text = text.rstrip("0").rstrip(point)
    return text + " mm"
