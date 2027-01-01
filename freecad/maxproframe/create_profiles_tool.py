import glob
import json
import math
import os
import re
import weakref
from abc import ABC, abstractmethod
from contextlib import contextmanager
from functools import wraps
from itertools import groupby
from types import SimpleNamespace

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

from freecad.maxproframe._utils import NOMINAL_K, is_circular_arc, is_profile_path
from freecad.maxproframe.alignment_widget import AlignmentWidget
from freecad.maxproframe.custom_profile_cards import custom_section_cache_key, render_custom_section_thumbnail
from freecad.maxproframe.custom_section_geometry import build_custom_section_face
from freecad.maxproframe.error_messages import color_errors, show_failures, tell
from freecad.maxproframe.expression_fields import (
    angle_field,
    length_field,
    length_text,
    number_field,
    show_user_unit,
    shows_mm,
)
from freecad.maxproframe.ff_tools import (
    ICONPATH,
    PROFILEIMAGES_PATH,
    PROFILESPATH,
    QT_TRANSLATE_NOOP,
    UIPATH,
    FormProxy,
    add_command,
    get_param_group,
    place_in_container_of,
    translate,
)
from freecad.maxproframe.library_manager import LibraryManager, get_canonical_family
from freecad.maxproframe.profile import FIXED_SECTION_FAMILIES, PROFILE_COLOR
from freecad.maxproframe.profile_chain import Piece, apart, group_edges
from freecad.maxproframe.profile_factory import build_profile
from freecad.maxproframe.profile_factory import is_container as _is_container
from freecad.maxproframe.profile_factory import is_path_source as _is_path_source
from freecad.maxproframe.profile_factory import place_beside_source
from freecad.maxproframe.qt_lifetime import invalidate_wrapper_on_destroy, is_alive, release_layout_item_wrappers
from freecad.maxproframe.section_library import (
    find_existing_section_sketch,
    find_imported_section_sketch,
    get_or_import_section_sketch,
)
from freecad.maxproframe.section_outline import build_section_face
from freecad.maxproframe.task_panel_widgets import (
    EdgeListWidget,
    SectionHeaderButton,
    SectionHeaderRule,
    create_mirror_h_icon,
    create_mirror_v_icon,
    create_placement_icon,
    create_pre_extend_icon,
    create_profile_section_icon,
)
from freecad.maxproframe.ui_forms import load_form
from freecad.maxproframe.user_units import linear_weight_text


def _bind_ui_children(form, path):
    # Native PySideUic aliases can retain QWidgetItem wrappers after successive
    # task dialogs. Resolve declared children by their actual QObject type/name,
    # before any layout moves or FormProxy snapshots use those aliases.
    from xml.etree import ElementTree

    # The addon's own .ui resource, not user data.
    tree = ElementTree.parse(path)  # nosec B314
    # Promoted FreeCAD widgets (Gui::DoubleSpinBox) resolve as the Qt class they extend.
    extends = {custom.findtext("class"): custom.findtext("extends") for custom in tree.iter("customwidget")}
    for element in tree.iter():
        if element.tag in ("widget", "layout"):
            kind = getattr(QtWidgets, extends.get(element.get("class", ""), element.get("class", "")), None)
            name = element.get("name", "")
            if kind is not None and name:
                child = form.findChild(kind, name)
                if child is not None:
                    setattr(form, name, child)
    return form


def load_ui_file(path):
    if hasattr(Gui, "UiLoader"):
        return _bind_ui_children(load_form(path), path)
    from PySide import QtCore, QtUiTools, QtWidgets

    _ = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    f = QtCore.QFile(path)
    if f.open(QtCore.QFile.ReadOnly):
        try:
            loader = QtUiTools.QUiLoader()
            return _bind_ui_children(loader.load(f), path)
        finally:
            f.close()
    raise RuntimeError(f"Unable to load UI file: {path}")


def _safe_unwrap_widget(widget_or_item):
    """Safely unwraps a widget if it was wrapped in a QWidgetItem or similar layout item."""
    if widget_or_item is None:
        return None
    if hasattr(widget_or_item, "widget") and callable(widget_or_item.widget):
        w = widget_or_item.widget()
        if w is not None:
            return w
    return widget_or_item


def _safe_remove_layout_widget(layout, widget_or_item):
    """Safely removes a widget or layout item from layout, handling PySide QWidgetItem wrapper aliasing."""
    if layout is None or widget_or_item is None:
        return None
    widget = widget_or_item
    if hasattr(widget_or_item, "widget") and callable(widget_or_item.widget):
        w = widget_or_item.widget()
        if w is not None:
            widget = w
    if hasattr(layout, "removeItem") and isinstance(widget_or_item, QtWidgets.QLayoutItem):
        try:
            layout.removeItem(widget_or_item)
        except Exception:
            pass
    elif hasattr(layout, "removeWidget") and isinstance(widget, QtWidgets.QWidget):
        try:
            layout.removeWidget(widget)
        except Exception:
            pass
    return widget


class _TranslatedFamilyPresentation(QtWidgets.QStyledItemDelegate):
    """Translate only the native popup items; combo text and catalog keys stay canonical."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.text = translate("MaxProFrame", option.text)


class _TranslatedFamilyLabel(QtCore.QObject):
    """Paint the translated current family on the closed combo.

    Kept apart from the item delegate: a delegate's own event filter treats
    every watched widget as an item editor, so filtering the combo with it made
    focus changes and Tab/Enter/Escape commit and close the combo as an editor
    of the popup view ("editor that does not belong to this view").
    """

    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.Paint:
            option = QtWidgets.QStyleOptionComboBox()
            watched.initStyleOption(option)
            option.currentText = (
                translate("MaxProFrame", "Mixed values")
                if watched.property("mixedValues")
                else translate("MaxProFrame", watched.currentText())
            )
            painter = QtWidgets.QStylePainter(watched)
            painter.drawComplexControl(QtWidgets.QStyle.CC_ComboBox, option)
            painter.drawControl(QtWidgets.QStyle.CE_ComboBoxLabel, option)
            painter.end()
            return True
        return False


class _MixedLabel(QtWidgets.QLabel):
    """Mixed values over the text of a spin box, painted on the field's own background.

    The label paints its background itself: a FreeCAD theme styles every widget, and the style then ignores
    autoFillBackground, which left the value under the label showing through. It covers the text of the field
    up to its Fx icon, when one shows.
    """

    def __init__(self, spin):
        super().__init__(translate("MaxProFrame", "Mixed values"), spin)
        self.spin = spin
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, event):
        line = self.spin.lineEdit()
        # Laid over the line edit: the line edit's coordinates are the label's.
        area = self.rect()
        icons = [label.geometry().left() for label in line.findChildren(QtWidgets.QLabel) if not label.isHidden()]
        if icons:
            area.setRight(min(icons) - 1)
        enabled = line.isEnabled()
        palette = line.palette()
        # The text of the field as it reads with its window active or not (they differ only while FreeCAD resets it).
        background = palette.color(QtGui.QPalette.Active if enabled else QtGui.QPalette.Disabled, QtGui.QPalette.Base)
        foreground = palette.color(QtGui.QPalette.Inactive if enabled else QtGui.QPalette.Disabled, QtGui.QPalette.Text)
        margins = line.textMargins()
        text_area = area.adjusted(margins.left() + 2, 0, -margins.right() - 2, 0)
        painter = QtGui.QPainter(self)
        painter.fillRect(area, background)
        painter.setPen(foreground)
        painter.setFont(line.font())
        text = line.fontMetrics().elidedText(self.text(), QtCore.Qt.ElideRight, max(0, text_area.width()))
        painter.drawText(text_area, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
        painter.end()


class _MixedPresentation(QtCore.QObject):
    """Paint mixed values without changing the catalog keys or spin-box values.

    A combo box paints Mixed values as its text; a spin box shows them on a label over its text, which hides the
    value under it until the field takes the focus to be typed in.
    """

    def __init__(self, widget, combo=False):
        super().__init__(widget)
        self.widget = widget
        self.combo = combo
        self.label = None
        self._refresh_due = False
        widget.installEventFilter(self)
        if not combo:
            self.label = _MixedLabel(widget)
            # The line edit moves and resizes once the spin box has handled its own resize.
            widget.lineEdit().installEventFilter(self)

    def set_mixed(self, mixed):
        self.widget.setProperty("mixedValues", mixed)
        if self.label is not None:
            self.label.setGeometry(self.widget.lineEdit().geometry())
            self.label.setVisible(mixed and not self.widget.hasFocus())
            self.label.update()
        self.widget.update()

    def eventFilter(self, watched, event):
        if self.combo and event.type() == QtCore.QEvent.Paint and watched.property("mixedValues"):
            option = QtWidgets.QStyleOptionComboBox()
            watched.initStyleOption(option)
            option.currentText = translate("MaxProFrame", "Mixed values")
            painter = QtWidgets.QStylePainter(watched)
            painter.drawComplexControl(QtWidgets.QStyle.CC_ComboBox, option)
            painter.drawControl(QtWidgets.QStyle.CE_ComboBoxLabel, option)
            painter.end()
            return True
        if self.label is not None and event.type() in (
            QtCore.QEvent.Resize,
            QtCore.QEvent.Move,
            QtCore.QEvent.Show,
            QtCore.QEvent.FocusIn,
            QtCore.QEvent.FocusOut,
        ):
            # Once the event is over: a field that loses the focus as it is deleted (its dialog closed) sends
            # FocusOut from its destructor, when the spin box is half gone.
            if not self._refresh_due:
                self._refresh_due = True
                # A weak reference: PySide keeps the callable of a timer whose receiver is deleted before it fires.
                presentation = weakref.ref(self)
                QtCore.QTimer.singleShot(0, self, lambda: _refresh_mixed_label(presentation))
        return False

    def _refresh_label(self):
        self._refresh_due = False
        if all(is_alive(obj) for obj in (self, self.widget, self.label)):
            self.set_mixed(bool(self.widget.property("mixedValues")))


def _refresh_mixed_label(presentation):
    """Refresh the Mixed values label of ``presentation`` (a weak reference) if it still exists."""
    mixed = presentation()
    if mixed is not None:
        mixed._refresh_label()


class _TaskPreviewLabel(QtWidgets.QLabel):
    """Keep original image data public; fit and optionally tint only at paint time."""

    def __init__(self, parent=None):
        widget_parent = parent if isinstance(parent, QtWidgets.QWidget) else None
        super().__init__(widget_parent)
        self._source = None
        self.is_custom = False

    def setPixmap(self, pixmap):
        self._source = pixmap
        self.update()

    def pixmap(self):
        return self._source

    def sizeHint(self):
        return QtCore.QSize(160, 100)

    def minimumSizeHint(self):
        return QtCore.QSize(0, 0)

    def paintEvent(self, event):
        # Let QLabel render its native styled background, not a cached palette.
        super().paintEvent(event)
        source = self.pixmap()
        if source is None or source.isNull():
            return
        if self.is_custom:
            source = source.copy()
            tint = QtGui.QPainter(source)
            tint.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)
            tint.fillRect(source.rect(), self.palette().color(self.foregroundRole()))
            tint.end()
        rect = self.contentsRect()
        fitted = source.scaled(rect.size(), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        painter = QtGui.QPainter(self)
        painter.drawPixmap(
            rect.x() + (rect.width() - fitted.width()) // 2, rect.y() + (rect.height() - fitted.height()) // 2, fitted
        )
        painter.end()


class BaseProfileTaskPanel(ABC):
    def __init__(self):
        self._objects = {}

        self.form = [load_ui_file(os.path.join(UIPATH, "create_profiles1.ui"))]
        # Keep designer controls alive for the existing model bindings without
        # exposing a second task panel to FreeCAD's task dialog.
        self._legacy_form = load_ui_file(os.path.join(UIPATH, "create_profiles2.ui"))
        show_user_unit(self.form[0], ("sb_length",))
        for form in self.form + [self._legacy_form]:
            invalidate_wrapper_on_destroy(form)
        # The task view deletes only the form it shows.
        self.form[0].destroyed.connect(self._legacy_form.deleteLater)

        # Replace before FormProxy discovers children, so no stale label survives.
        raw_image = getattr(self.form[0], "label_image", None)
        if hasattr(raw_image, "widget") and callable(raw_image.widget):
            actual_widget = raw_image.widget()
            old_image = actual_widget if actual_widget is not None else raw_image
        else:
            old_image = raw_image

        parent_widget = (
            old_image.parentWidget()
            if hasattr(old_image, "parentWidget") and isinstance(old_image, QtWidgets.QWidget)
            else self.form[0]
        )
        image = _TaskPreviewLabel(parent_widget if isinstance(parent_widget, QtWidgets.QWidget) else self.form[0])
        if hasattr(old_image, "objectName"):
            image.setObjectName(old_image.objectName())
        if hasattr(old_image, "alignment"):
            image.setAlignment(old_image.alignment())

        layout = getattr(self.form[0], "horizontalLayout", None)
        if layout is None and parent_widget is not None and hasattr(parent_widget, "layout"):
            layout = parent_widget.layout()

        if layout is not None and hasattr(layout, "replaceWidget"):
            layout.replaceWidget(old_image, image)
        elif layout is not None and hasattr(layout, "addWidget"):
            if hasattr(layout, "removeWidget"):
                layout.removeWidget(old_image)
            layout.addWidget(image)

        if hasattr(old_image, "hide"):
            old_image.hide()
        if hasattr(old_image, "setObjectName"):
            old_image.setObjectName("")
        if hasattr(old_image, "deleteLater"):
            old_image.deleteLater()
        self.form[0].label_image = image
        self._thumbnail_cache = {}
        self._section_cache = {}
        self._alignment_custom_face = None
        self._alignment_geometry_key = None
        self._preview_family = None
        self._rendering_thumbnail = False
        self.form_proxy = FormProxy(self.form + [self._legacy_form])
        self._configure_presentation()

        self.load_data()
        # self.initialize_ui() # Must be call in Child class, AFTER openTransaction

    def _configure_presentation(self):
        """Rearrange the shared widgets without changing their identities or signals."""
        first, second = self.form[0], self._legacy_form
        second_hl = _safe_unwrap_widget(getattr(second, "horizontalLayout", None))
        if second_hl is not None and hasattr(second_hl, "setDirection"):
            second_hl.setDirection(QtWidgets.QBoxLayout.TopToBottom)
        second_hl4 = _safe_unwrap_widget(getattr(second, "horizontalLayout_4", None))
        if second_hl4 is not None and hasattr(second_hl4, "setDirection"):
            second_hl4.setDirection(QtWidgets.QBoxLayout.TopToBottom)
        first_combo_fam = _safe_unwrap_widget(getattr(first, "combo_family", None))
        self.family_presentation = _TranslatedFamilyPresentation(first_combo_fam)
        if first_combo_fam is not None:
            first_combo_fam.setItemDelegate(self.family_presentation)
            self.family_label = _TranslatedFamilyLabel(first_combo_fam)
            first_combo_fam.installEventFilter(self.family_label)
        # Keep the designer widgets (and FormProxy membership) when moving rows.
        first_gb = _safe_unwrap_widget(getattr(first, "groupBox", None))
        catalog = first_gb.layout() if first_gb is not None and hasattr(first_gb, "layout") else None
        rows = QtWidgets.QFormLayout()
        for label_ref, combo_ref in (
            (first.label_10, first.combo_material),
            (first.label, first.combo_family),
            (first.label_2, first.combo_size),
        ):
            w_label = _safe_remove_layout_widget(catalog, label_ref) or label_ref
            w_combo = _safe_remove_layout_widget(catalog, combo_ref) or combo_ref
            rows.addRow(w_label, w_combo)
        if catalog is not None and hasattr(catalog, "insertLayout"):
            catalog.insertLayout(0, rows)
        first_l10 = _safe_unwrap_widget(getattr(first, "label_10", None))
        if first_l10 is not None and hasattr(first_l10, "setText"):
            first_l10.setText("Library")

        # Reorganize metadata into a compact 2-column grid instead of a tall vertical stack.
        parent_w = first_gb if isinstance(first_gb, QtWidgets.QWidget) else first
        self.material_info = QtWidgets.QLabel(parent_w)
        self.material_info.setWordWrap(True)

        self.custom_info = QtWidgets.QLabel(parent_w)
        self.custom_info.setTextFormat(QtCore.Qt.PlainText)
        self.custom_info.setWordWrap(True)
        self.custom_info.hide()

        vlayout = getattr(first, "verticalLayout", None)
        if hasattr(vlayout, "layout") and callable(vlayout.layout):
            actual_v = vlayout.layout()
            if actual_v is not None:
                vlayout = actual_v
        lbl_11 = _safe_remove_layout_widget(vlayout, getattr(first, "label_11", None))
        lbl_norm = _safe_remove_layout_widget(vlayout, getattr(first, "label_norm", None))
        lbl_13 = _safe_remove_layout_widget(vlayout, getattr(first, "label_13", None))
        lbl_unit = _safe_remove_layout_widget(vlayout, getattr(first, "label_unit", None))

        hlayout = getattr(first, "horizontalLayout", None)
        if hasattr(hlayout, "layout") and callable(hlayout.layout):
            actual_h = hlayout.layout()
            if actual_h is not None:
                hlayout = actual_h
        if catalog is not None and hlayout is not None:
            _safe_remove_layout_widget(catalog, hlayout)

        meta_grid = QtWidgets.QGridLayout()
        meta_grid.setContentsMargins(0, 4, 0, 0)
        meta_grid.setHorizontalSpacing(12)
        meta_grid.setVerticalSpacing(2)

        meta_grid.addWidget(self.material_info, 0, 0)

        norm_box = QtWidgets.QHBoxLayout()
        norm_box.setContentsMargins(0, 0, 0, 0)
        norm_box.setSpacing(0)
        if lbl_11 is not None:
            norm_box.addWidget(lbl_11)
        self.colon_norm = QtWidgets.QLabel(":", parent_w)
        norm_box.addWidget(self.colon_norm)
        if lbl_norm is not None:
            lbl_norm.setContentsMargins(4, 0, 0, 0)
            norm_box.addWidget(lbl_norm)
        norm_box.addStretch()
        meta_grid.addLayout(norm_box, 0, 1)

        unit_box = QtWidgets.QHBoxLayout()
        unit_box.setContentsMargins(0, 0, 0, 0)
        unit_box.setSpacing(0)
        if lbl_13 is not None:
            unit_box.addWidget(lbl_13)
        self.colon_unit = QtWidgets.QLabel(":", parent_w)
        unit_box.addWidget(self.colon_unit)
        if lbl_unit is not None:
            lbl_unit.setContentsMargins(4, 0, 0, 0)
            unit_box.addWidget(lbl_unit)
        unit_box.addStretch()
        meta_grid.addLayout(unit_box, 1, 0)

        meta_grid.addWidget(self.custom_info, 1, 1)

        if catalog is not None and hasattr(catalog, "addLayout"):
            catalog.addLayout(meta_grid)
        lbl_img = _safe_unwrap_widget(getattr(first, "label_image", None))
        if lbl_img is not None:
            if hasattr(lbl_img, "setMinimumHeight"):
                lbl_img.setMinimumHeight(0)
            if hasattr(lbl_img, "setMaximumHeight"):
                lbl_img.setMaximumHeight(100)
            if hasattr(lbl_img, "setSizePolicy"):
                lbl_img.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
            if hasattr(lbl_img, "hide"):
                lbl_img.hide()
        # The metadata block no longer needs expansion spacers.
        metadata = getattr(first, "verticalLayout", None)
        if hasattr(metadata, "layout") and callable(metadata.layout):
            actual_layout = metadata.layout()
            if actual_layout is not None:
                metadata = actual_layout
        if hasattr(metadata, "count"):
            for index in reversed(range(metadata.count())):
                if metadata.itemAt(index) is not None and metadata.itemAt(index).spacerItem() is not None:
                    metadata.takeAt(index)
        sb_len = _safe_unwrap_widget(getattr(first, "sb_length", None))
        if sb_len is not None and hasattr(sb_len, "setSuffix"):
            sb_len.setSuffix(" mm")
        gb4 = _safe_unwrap_widget(getattr(first, "groupBox_4", None))
        if gb4 is not None and hasattr(gb4, "setTitle"):
            gb4.setTitle("Placement")
        placement = gb4.layout() if gb4 is not None and hasattr(gb4, "layout") else None
        self.alignment_widget = AlignmentWidget(gb4 if isinstance(gb4, QtWidgets.QWidget) else first)
        if placement is not None and hasattr(placement, "addRow"):
            placement.addRow(self.alignment_widget)
        self.alignment_widget.anchorClicked.connect(self._on_alignment_clicked)

        parent_placement = gb4 if isinstance(gb4, QtWidgets.QWidget) else first
        self.label_profile_name = QtWidgets.QLabel(parent_placement)
        self.label_profile_name.setObjectName("label_profile_name")
        self.label_profile_name.setAlignment(QtCore.Qt.AlignCenter)
        f_pname = self.label_profile_name.font()
        f_pname.setBold(True)
        self.label_profile_name.setFont(f_pname)
        if hasattr(first, "combo_size"):
            self.label_profile_name.setText(f"{translate('MaxProFrame', 'Profile')}: {first.combo_size.currentText()}")
        if placement is not None and hasattr(placement, "addRow"):
            placement.addRow(self.label_profile_name)

        sec_gb3 = _safe_unwrap_widget(getattr(second, "groupBox_3", None))
        gb3_layout = sec_gb3.layout() if sec_gb3 is not None and hasattr(sec_gb3, "layout") else None
        sec_rot = _safe_unwrap_widget(getattr(second, "widget_rotation", None))
        if isinstance(sec_rot, QtWidgets.QWidget):
            _safe_remove_layout_widget(gb3_layout, sec_rot)
            if placement is not None and hasattr(placement, "addRow"):
                placement.addRow(sec_rot)

        # Edge-frame displacement: X in the sketch plane, Y along the sketch normal.
        self.widget_offset = QtWidgets.QWidget(parent_placement)
        self.widget_offset.setObjectName("widget_offset")
        offset_row = QtWidgets.QHBoxLayout(self.widget_offset)
        offset_row.setContentsMargins(0, 0, 0, 0)
        offset_row.setSpacing(6)
        self.label_offset = QtWidgets.QLabel(translate("MaxProFrame", "Offset"), self.widget_offset)
        self.label_offset.setObjectName("label_offset")
        offset_row.addWidget(self.label_offset)
        for axis, tip in (
            ("x", "Displacement from the edge, in the sketch plane"),
            ("y", "Displacement from the edge, along the sketch normal"),
        ):
            spin = length_field(-100000.0, 100000.0, 0.0)
            spin.setParent(self.widget_offset)
            spin.setObjectName(f"sb_offset_{axis}")
            if hasattr(spin, "setPrefix"):
                spin.setPrefix(f"{axis.upper()} ")
            else:
                offset_row.addWidget(QtWidgets.QLabel(axis.upper(), self.widget_offset))
            spin.setKeyboardTracking(False)
            spin.setAccessibleName(f"{translate('MaxProFrame', 'Offset')} {axis.upper()}")
            spin.setToolTip(translate("MaxProFrame", tip))
            spin.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            offset_row.addWidget(spin, 1)
            setattr(first, spin.objectName(), spin)
            self.form_proxy.members[spin.objectName()] = first
        if placement is not None and hasattr(placement, "addRow"):
            placement.addRow(self.widget_offset)
            placement.insertRow(0, self._bend_k_row(parent_placement))

        # Leave legacy checkboxes in second, hidden without cross-form reparenting
        sec_mh = _safe_unwrap_widget(getattr(second, "cb_mirror_h", None))
        sec_mv = _safe_unwrap_widget(getattr(second, "cb_mirror_v", None))
        sec_extend = _safe_unwrap_widget(getattr(second, "cb_pre_extend", None))
        if sec_mh is not None and hasattr(sec_mh, "hide"):
            sec_mh.hide()
        if sec_mv is not None and hasattr(sec_mv, "hide"):
            sec_mv.hide()
        if sec_extend is not None and hasattr(sec_extend, "hide"):
            sec_extend.hide()

        self.btn_mirror_h = QtWidgets.QToolButton(parent_placement)
        self.btn_mirror_h.setObjectName("btn_mirror_h")
        self.btn_mirror_h.setText(f" {translate('MaxProFrame', 'Mirror H')}")
        self.btn_mirror_h.setIcon(create_mirror_h_icon())
        self.btn_mirror_h.setCheckable(True)
        self.btn_mirror_h.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.btn_mirror_h.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        self.btn_mirror_v = QtWidgets.QToolButton(parent_placement)
        self.btn_mirror_v.setObjectName("btn_mirror_v")
        self.btn_mirror_v.setText(f" {translate('MaxProFrame', 'Mirror V')}")
        self.btn_mirror_v.setIcon(create_mirror_v_icon())
        self.btn_mirror_v.setCheckable(True)
        self.btn_mirror_v.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.btn_mirror_v.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        self.btn_pre_extend = QtWidgets.QToolButton(parent_placement)
        self.btn_pre_extend.setObjectName("btn_pre_extend")
        self.btn_pre_extend.setText(f" {translate('MaxProFrame', 'Extend')}")
        self.btn_pre_extend.setIcon(create_pre_extend_icon())
        self.btn_pre_extend.setCheckable(True)
        self.btn_pre_extend.setChecked(False)
        self.btn_pre_extend.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.btn_pre_extend.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        # QToolButton uses toggled; alias stateChanged so legacy checkbox callers connect seamlessly
        self.btn_mirror_h.stateChanged = self.btn_mirror_h.toggled
        self.btn_mirror_v.stateChanged = self.btn_mirror_v.toggled
        self.btn_pre_extend.stateChanged = self.btn_pre_extend.toggled

        # Bind to form[0] so FormProxy and visibility contracts resolve to placement toggle buttons
        first.cb_mirror_h = self.btn_mirror_h
        first.cb_mirror_v = self.btn_mirror_v
        first.cb_pre_extend = self.btn_pre_extend
        self.form_proxy.members["cb_mirror_h"] = first
        self.form_proxy.members["cb_mirror_v"] = first
        self.form_proxy.members["cb_pre_extend"] = first

        mirror_row = QtWidgets.QHBoxLayout()
        mirror_row.setContentsMargins(0, 4, 0, 0)
        mirror_row.setSpacing(6)
        mirror_row.addWidget(self.btn_mirror_h)
        mirror_row.addWidget(self.btn_mirror_v)
        mirror_row.addWidget(self.btn_pre_extend)

        if placement is not None and hasattr(placement, "addRow"):
            placement.addRow(mirror_row)

        sec_anc = _safe_unwrap_widget(getattr(second, "group_anchor", None))
        if sec_anc is not None and hasattr(sec_anc, "hide"):
            sec_anc.hide()

        def section_header(title, name, parent, target, expanded):
            button = SectionHeaderButton(
                translate("MaxProFrame", title), target_widget=target, parent=parent, expanded=expanded
            )
            button.setObjectName(name)
            button.setAutoRaise(True)
            button.setStyleSheet(
                f"QToolButton#{name} {{ border: 1px solid transparent; background: transparent; }}"
                f"QToolButton#{name}:focus {{ border: 1px solid palette(highlight); }}"
            )
            button.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
            font = button.font()
            font.setBold(True)
            button.setFont(font)
            row = QtWidgets.QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(button)
            line = SectionHeaderRule(parent)
            line.setFrameShape(QtWidgets.QFrame.HLine)
            line.setFrameShadow(QtWidgets.QFrame.Sunken)
            row.addWidget(line, 1)
            return button, row

        outer_layout = first.layout()
        for group, title, name, attr in (
            (first_gb, "Profile", "button_profile", "profile_button"),
            (gb4, "Placement", "button_placement", "placement_button"),
        ):
            group.setTitle("")
            group.setFlat(True)
            group.setStyleSheet(f"QGroupBox#{group.objectName()} {{ border: none; margin-top: 0; padding-top: 0; }}")
            button, row = section_header(title, name, first, group, True)
            outer_layout.insertLayout(outer_layout.indexOf(group), row)
            setattr(self, attr, button)

        self.settings_group = QtWidgets.QWidget(first)
        settings_layout = QtWidgets.QVBoxLayout(self.settings_group)
        settings_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout = first.layout()
        outer_layout.insertWidget(outer_layout.indexOf(gb4) + 1, self.settings_group)
        self.advanced_button, header_row = section_header(
            "Settings", "button_advanced", self.settings_group, None, False
        )
        self.advanced_content = QtWidgets.QWidget(self.settings_group)
        self.advanced_button.target_widget = self.advanced_content
        advanced_layout = QtWidgets.QVBoxLayout(self.advanced_content)
        advanced_layout.setContentsMargins(0, 0, 0, 0)
        second_layout = second.layout() if hasattr(second, "layout") and callable(second.layout) else None
        sec_gb5 = _safe_unwrap_widget(getattr(second, "groupBox_5", None))
        _safe_remove_layout_widget(second_layout, getattr(second, "groupBox_5", None))
        if sec_gb5 is not None and hasattr(advanced_layout, "addWidget"):
            sec_gb5.setTitle("")
            sec_gb5.setFlat(True)
            sec_gb5.setStyleSheet("QGroupBox#groupBox_5 { border: none; margin-top: 0; padding-top: 0; }")
            advanced_layout.addWidget(sec_gb5)
        # Transfer widgets, not the owned child layout: removeItem can delete
        # the C++ layout immediately under PySide6.
        price_row = QtWidgets.QFormLayout()
        hl2 = _safe_unwrap_widget(getattr(first, "horizontalLayout_2", None))
        if hasattr(hl2, "layout") and callable(hl2.layout):
            actual_hl2 = hl2.layout()
            if actual_hl2 is not None:
                hl2 = actual_hl2
        lbl_3 = _safe_remove_layout_widget(hl2, getattr(first, "label_3", None))
        sb_price = _safe_remove_layout_widget(hl2, getattr(first, "sb_unitprice", None))
        price_row.addRow(lbl_3, sb_price)
        advanced_layout.addLayout(price_row)
        if lbl_3 is not None and hasattr(lbl_3, "setText"):
            lbl_3.setText("Price per metre")

        # Keep the legacy control for preference/model compatibility, outside the panel UI.
        sec_bevel = _safe_unwrap_widget(getattr(second, "cb_combined_bevel", None))
        if sec_bevel is not None:
            _safe_remove_layout_widget(gb3_layout, sec_bevel)
            sec_bevel.hide()

        self.advanced_content.hide()
        settings_layout.addLayout(header_row)
        settings_layout.addWidget(self.advanced_content)

        self.information_group = QtWidgets.QWidget(first)
        outer_layout.insertWidget(outer_layout.indexOf(self.settings_group) + 1, self.information_group)
        info_layout = QtWidgets.QVBoxLayout(self.information_group)
        info_layout.setContentsMargins(0, 0, 0, 0)
        self.information_content = QtWidgets.QWidget(self.information_group)
        self.information_button, info_header = section_header(
            "Information", "button_information", self.information_group, self.information_content, False
        )
        info_layout.addLayout(info_header)
        info_layout.addWidget(self.information_content)
        info_rows = QtWidgets.QFormLayout(self.information_content)
        self.information_values = {}
        self.information_labels = {}
        for name in (
            "Height",
            "Diameter",
            "Width",
            "Lip Length",
            "Main Thickness",
            "Flange Thickness",
            "Large Radius",
            "Exterior radius",
            "Small Radius",
        ):
            label = QtWidgets.QLabel(translate("MaxProFrame", name), self.information_content)
            value = QtWidgets.QLabel(self.information_content)
            value.setObjectName("information_" + name.lower().replace(" ", "_"))
            info_rows.addRow(label, value)
            self.information_labels[name] = label
            self.information_values[name] = value
        self.information_content.hide()
        # Under the offsets that correct them, outside what can be collapsed: showing it moves none of those controls.
        self.label_errors = QtWidgets.QLabel(first)
        self.label_errors.setObjectName("label_errors")
        self.label_errors.setTextFormat(QtCore.Qt.PlainText)
        self.label_errors.setWordWrap(True)
        self.label_errors.hide()
        color_errors(self.label_errors)
        settings_layout.insertWidget(0, self.label_errors)
        # UI files use the generic Dialog context; product copy uses frameforge.
        for form in self.form + [self._legacy_form]:
            form.setWindowTitle(translate("MaxProFrame", form.windowTitle()))
            for widget in form.findChildren(QtWidgets.QWidget):
                for getter, setter in (("text", "setText"), ("title", "setTitle"), ("toolTip", "setToolTip")):
                    if hasattr(widget, getter) and hasattr(widget, setter):
                        text = getattr(widget, getter)()
                        if text:
                            getattr(widget, setter)(translate("MaxProFrame", text))

    def _bend_k_row(self, parent):
        """The K-factor, with its calculator under it; it only shows for a bent piece."""
        self.widget_bend_k = QtWidgets.QWidget(parent)
        self.widget_bend_k.setObjectName("widget_bend_k")
        column = QtWidgets.QVBoxLayout(self.widget_bend_k)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        column.addLayout(row)
        self.label_bend_k = QtWidgets.QLabel(translate("MaxProFrame", "K-factor"), self.widget_bend_k)
        self.label_bend_k.setObjectName("label_bend_k")
        row.addWidget(self.label_bend_k)
        spin = number_field(-1000.0, 1000.0, NOMINAL_K, decimals=4)
        spin.setParent(self.widget_bend_k)
        spin.setObjectName("sb_bend_k_factor")
        spin.setSingleStep(0.01)
        spin.setKeyboardTracking(False)
        spin.setAccessibleName(self.label_bend_k.text())
        spin.setToolTip(
            translate(
                "MaxProFrame",
                "It only changes the length to cut. 0.5 is the center of the section; a test bend gives the value of "
                "your tube.",
            )
        )
        spin.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        row.addWidget(spin, 1)
        setattr(self.form[0], spin.objectName(), spin)
        self.form_proxy.members[spin.objectName()] = self.form[0]
        self.btn_bend_k_calculator = QtWidgets.QToolButton(self.widget_bend_k)
        self.btn_bend_k_calculator.setObjectName("btn_bend_k_calculator")
        self.btn_bend_k_calculator.setText(translate("MaxProFrame", "Calculator"))
        self.btn_bend_k_calculator.setToolTip(
            translate("MaxProFrame", "Work out the K-factor from a test piece with square ends")
        )
        self.btn_bend_k_calculator.setCheckable(True)
        self.btn_bend_k_calculator.toggled.connect(self._show_bend_k_calculator)
        row.addWidget(self.btn_bend_k_calculator)

        self.bend_k_calculator = QtWidgets.QWidget(self.widget_bend_k)
        self.bend_k_calculator.setObjectName("bend_k_calculator")
        rows = QtWidgets.QFormLayout(self.bend_k_calculator)
        rows.setContentsMargins(12, 0, 0, 0)
        self.sb_test_cut = length_field(0.0, 100000.0, 0.0)
        self.sb_test_outer = length_field(0.0, 100000.0, 0.0)
        self.sb_test_angle = angle_field(0.0, 100000.0, 90.0)
        for name, text in (
            ("sb_test_cut", translate("MaxProFrame", "Length cut")),
            ("sb_test_outer", translate("MaxProFrame", "Outer face, by tape")),
            ("sb_test_angle", translate("MaxProFrame", "Total angle")),
        ):
            field = getattr(self, name)
            field.setParent(self.bend_k_calculator)
            field.setObjectName(name)
            field.setAccessibleName(text)
            field.valueChanged.connect(self._refresh_calculated_k)
            rows.addRow(text, field)
        result = QtWidgets.QHBoxLayout()
        self.label_calculated_k = QtWidgets.QLabel(self.bend_k_calculator)
        self.label_calculated_k.setObjectName("label_calculated_k")
        result.addWidget(self.label_calculated_k, 1)
        self.btn_use_k = QtWidgets.QPushButton(translate("MaxProFrame", "Use"), self.bend_k_calculator)
        self.btn_use_k.setObjectName("btn_use_k")
        self.btn_use_k.clicked.connect(self._use_calculated_k)
        result.addWidget(self.btn_use_k)
        rows.addRow(self.label_bend_k.text(), result)
        note = QtWidgets.QLabel(
            translate("MaxProFrame", "It is good for that tube and that radius."), self.bend_k_calculator
        )
        note.setWordWrap(True)
        rows.addRow(note)
        self.bend_k_calculator.hide()
        column.addWidget(self.bend_k_calculator)
        self.widget_bend_k.hide()
        return self.widget_bend_k

    def _bent_profile(self):
        """The bent profile the K-factor field shows, or None."""
        return None

    def _calculated_k(self):
        """The K-factor the test piece of the calculator gives in the section of the panel; None without one."""
        profile = self._bent_profile()
        if profile is None or profile.Shape.isNull():
            return None
        placement, failed = profile.Placement, not profile.isValid()
        try:
            if failed:
                profile.positionBySupport()  # A recompute that fails leaves it as it was turned before.
            section, runs, _closed = profile.Proxy.bent_parts(profile)
            bend = next(run for run in runs if run.bent)
            angle = math.radians(self.sb_test_angle.value())
            return bend.measured_k(section, self.sb_test_cut.value(), self.sb_test_outer.value(), angle)
        except (ValueError, RuntimeError, Part.OCCError):
            return None  # The panel already shows the error of the piece.
        finally:
            if failed:
                profile.Placement = placement

    def _show_bend_k_calculator(self, shown):
        self.bend_k_calculator.setVisible(shown)
        self._refresh_calculated_k()

    def _refresh_calculated_k(self, *_args):
        if not self.btn_bend_k_calculator.isChecked():
            return
        k_factor = self._calculated_k()
        self.label_calculated_k.setText("" if k_factor is None else QtCore.QLocale().toString(k_factor, "f", 4))
        # An expression drives the field on its own.
        self.btn_use_k.setEnabled(k_factor is not None and not self.form_proxy.sb_bend_k_factor.isReadOnly())

    def _use_calculated_k(self):
        k_factor = self._calculated_k()
        if k_factor is None:  # Its piece is gone meanwhile: undone outside the panel.
            self._refresh_calculated_k()
            return
        field = self.form_proxy.sb_bend_k_factor
        blocked = field.blockSignals(True)
        field.setValue(k_factor)
        field.blockSignals(blocked)
        # Once, also when the field shows it already: it may stand for several pieces with mixed values.
        self._input_slot("bend_k_factor")()

    def load_data(self):
        self.library_manager = LibraryManager()
        self.profiles = self.library_manager.get_all_profiles()

    def enable_signals(self, enable):
        # Block signals during initialization to prevent unintended side effects
        self.form_proxy.combo_material.blockSignals(not enable)
        self.form_proxy.combo_family.blockSignals(not enable)
        self.form_proxy.combo_size.blockSignals(not enable)

        self.form_proxy.cb_make_fillet.blockSignals(not enable)
        self.form_proxy.sb_width.blockSignals(not enable)
        self.form_proxy.sb_height.blockSignals(not enable)
        self.form_proxy.sb_main_thickness.blockSignals(not enable)
        self.form_proxy.sb_flange_thickness.blockSignals(not enable)
        self.form_proxy.sb_radius1.blockSignals(not enable)
        self.form_proxy.sb_radius2.blockSignals(not enable)
        if hasattr(self.form_proxy, "sb_lip_length"):
            self.form_proxy.sb_lip_length.blockSignals(not enable)
        self.form_proxy.sb_length.blockSignals(not enable)
        self.form_proxy.cb_mirror_h.blockSignals(not enable)
        self.form_proxy.cb_mirror_v.blockSignals(not enable)
        self.form_proxy.combo_rotation.blockSignals(not enable)
        self.form_proxy.sb_offset_x.blockSignals(not enable)
        self.form_proxy.sb_offset_y.blockSignals(not enable)
        if hasattr(self, "btn_mirror_h"):
            self.btn_mirror_h.blockSignals(not enable)
        if hasattr(self, "btn_mirror_v"):
            self.btn_mirror_v.blockSignals(not enable)
        if hasattr(self, "btn_pre_extend"):
            self.btn_pre_extend.blockSignals(not enable)
        for ax in range(3):
            for ay in range(3):
                getattr(self.form_proxy, f"rb_anchor_{ax}_{ay}").blockSignals(not enable)

    def initialize_ui(self):
        self._initializing = True
        try:

            def execute_if_has_bool(key, func):
                if key in [k for t, k, v in param.GetContents()]:
                    func(param.GetBool(key))

            # Center anchor radio buttons in grid cells (create_profiles2.ui)
            form2 = self._legacy_form
            grid_anchor = form2.group_anchor.layout()
            for ax in range(3):
                for ay in range(3):
                    btn = getattr(form2, f"rb_anchor_{ax}_{ay}")
                    grid_anchor.setAlignment(btn, QtCore.Qt.AlignHCenter | QtCore.Qt.AlignVCenter)

            self.form_proxy.label_image.setPixmap(QtGui.QPixmap(os.path.join(PROFILEIMAGES_PATH, "Warehouse.png")))

            # sig/slot
            self.form_proxy.combo_material.currentIndexChanged.connect(self.on_material_changed)
            self.form_proxy.combo_family.currentIndexChanged.connect(self.on_family_changed)
            self.form_proxy.combo_size.currentIndexChanged.connect(self.on_size_changed)

            self.form_proxy.combo_material.addItems([k for k in self.profiles])

            for deg in ("0", "90", "180", "270"):
                self.form_proxy.combo_rotation.addItem(deg)
            self.form_proxy.combo_rotation.setCurrentIndex(0)

            param = get_param_group()
            if not param.IsEmpty():
                default_material_index = self.form_proxy.combo_material.findText(
                    param.GetString("Default Profile Material")
                )
                if default_material_index > -1:
                    self.form_proxy.combo_material.setCurrentIndex(default_material_index)

                    default_family_index = self.form_proxy.combo_family.findText(
                        param.GetString("Default Profile Family")
                    )
                    if default_family_index > -1:
                        self.form_proxy.combo_family.setCurrentIndex(default_family_index)

                        default_size_index = self.form_proxy.combo_size.findText(
                            param.GetString("Default Profile Size")
                        )
                        if default_size_index > -1:
                            self.form_proxy.combo_size.setCurrentIndex(default_size_index)

                execute_if_has_bool("Default Sketch in Name", self.form_proxy.cb_sketch_in_name.setChecked)
                execute_if_has_bool("Default Family in Name", self.form_proxy.cb_family_in_name.setChecked)
                execute_if_has_bool("Default Size in Name", self.form_proxy.cb_size_in_name.setChecked)
                execute_if_has_bool(
                    "Default Prefix Profile in Name", self.form_proxy.cb_prefix_profile_in_name.setChecked
                )
                execute_if_has_bool("Default Make Fillet", self.form_proxy.cb_make_fillet.setChecked)
                execute_if_has_bool("Default Mirror Horizontally", self.form_proxy.cb_mirror_h.setChecked)
                execute_if_has_bool("Default Mirror Vertically", self.form_proxy.cb_mirror_v.setChecked)
                execute_if_has_bool("Default Pre Extend", self.form_proxy.cb_pre_extend.setChecked)
                execute_if_has_bool(
                    "Default Profiles In Part",
                    lambda in_part: (
                        self.form_proxy.rb_profiles_in_part if in_part else self.form_proxy.rb_profiles_in_place
                    ).setChecked(True),
                )
                keys = [k for t, k, v in param.GetContents()]
                if "Default AnchorX" in keys:
                    ax = max(0, min(2, param.GetInt("Default AnchorX", 1)))
                    ay = max(0, min(2, param.GetInt("Default AnchorY", 1)))
                    self.set_anchor(ax, ay)
                elif "Default Width Centered" in keys or "Default Height Centered" in keys:
                    ax = 1 if param.GetBool("Default Width Centered", False) else 0
                    ay = 1 if param.GetBool("Default Height Centered", False) else 0
                    self.set_anchor(ax, ay)
                if "Default RotationAngle" in keys:
                    try:
                        val = float(param.GetString("Default RotationAngle", "0"))
                        self.form_proxy.combo_rotation.setCurrentText(str(int(val) if val == int(val) else val))
                    except (TypeError, ValueError):
                        self.form_proxy.combo_rotation.setCurrentText("0")
                execute_if_has_bool("Default Centered Bevel", self.form_proxy.cb_combined_bevel.setChecked)

            self.form_proxy.cb_make_fillet.stateChanged.connect(self.on_cb_make_fillet_changed)

            self.form_proxy.cb_mirror_h.stateChanged.connect(self._input_slot("mirror_h"))
            self.form_proxy.cb_mirror_v.stateChanged.connect(self._input_slot("mirror_v"))
            self.form_proxy.cb_pre_extend.stateChanged.connect(self._input_slot("pre_extend"))
            self.form_proxy.combo_rotation.currentTextChanged.connect(self._input_slot("rotation"))
            self.form_proxy.sb_offset_x.valueChanged.connect(self._input_slot("offset_x"))
            self.form_proxy.sb_offset_y.valueChanged.connect(self._input_slot("offset_y"))
            self.form_proxy.sb_bend_k_factor.valueChanged.connect(self._input_slot("bend_k_factor"))
            for ax in range(3):
                for ay in range(3):
                    self._connect_anchor_radio(getattr(self.form_proxy, f"rb_anchor_{ax}_{ay}"))

            for name in (
                "sb_width",
                "sb_height",
                "sb_main_thickness",
                "sb_flange_thickness",
                "sb_radius1",
                "sb_radius2",
                "sb_lip_length",
                "sb_length",
            ):
                if hasattr(self.form_proxy, name):
                    getattr(self.form_proxy, name).valueChanged.connect(self._input_slot(name))

            self.form_proxy.cb_sketch_in_name.stateChanged.connect(self.on_input_changed)
            self.form_proxy.cb_family_in_name.stateChanged.connect(self.on_input_changed)
            self.form_proxy.cb_size_in_name.stateChanged.connect(self.on_input_changed)
            self.form_proxy.cb_prefix_profile_in_name.stateChanged.connect(self.on_input_changed)
        finally:
            self._initializing = False
        if hasattr(self, "btn_mirror_h"):
            self.btn_mirror_h.setChecked(self.form_proxy.cb_mirror_h.isChecked())
        if hasattr(self, "btn_mirror_v"):
            self.btn_mirror_v.setChecked(self.form_proxy.cb_mirror_v.isChecked())
        if hasattr(self, "btn_pre_extend") and hasattr(self.form_proxy, "cb_pre_extend"):
            self.btn_pre_extend.setChecked(self.form_proxy.cb_pre_extend.isChecked())
        self._refresh_alignment()
        self._show_failures()

    def _panel_profiles(self):
        """The profiles whose errors the panel shows."""
        return [self.profile]

    def _show_failures(self):
        show_failures(self.label_errors, self._panel_profiles())

    def _input_slot(self, intent):
        return self.on_input_changed

    def _connect_anchor_radio(self, radio):
        radio.clicked.connect(self._input_slot("anchor"))

    def _on_alignment_clicked(self, ax, ay):
        self.set_anchor(ax, ay)
        self.on_input_changed()

    def _profile_target_document(self, source=None):
        return getattr(source, "Document", None) or getattr(self, "_target_doc", None) or App.ActiveDocument

    def _existing_alignment_source(self):
        material = self.form_proxy.combo_material.currentText()
        family = self.form_proxy.combo_family.currentText()
        size = self.form_proxy.combo_size.currentText()
        data = self.profiles.get(material, {}).get(family, {}).get("sizes", {}).get(size, {})
        folder = self.library_manager._get_registered_folder(material)
        if not folder or not data.get("asset_path"):
            return None
        target = getattr(self, "profile", None)
        if target is None:
            selections = Gui.Selection.getSelectionEx() if hasattr(Gui, "Selection") else []
            target = next((selection.Object for selection in selections if self._selection_edges(selection)), None)
        try:
            return find_existing_section_sketch(
                folder,
                data["asset_path"],
                data.get("object_name", "Section"),
                self._profile_target_document(target),
                data.get("asset_id", ""),
            )
        except (OSError, ValueError):
            # The catalog inspector already provides the unavailable-asset state.
            return None

    def _refresh_alignment(self):
        if (
            getattr(self, "_initializing", False)
            or self._rendering_thumbnail
            or getattr(self, "_accept_finalizing", False)
        ):
            return
        parameters = {"Family": self._preview_family}
        for prop, control in (
            ("ProfileWidth", "sb_width"),
            ("ProfileHeight", "sb_height"),
            ("Thickness", "sb_main_thickness"),
            ("ThicknessFlange", "sb_flange_thickness"),
            ("RadiusLarge", "sb_radius1"),
            ("RadiusSmall", "sb_radius2"),
            ("LipLength", "sb_lip_length"),
        ):
            if hasattr(self.form_proxy, control):
                parameters[prop] = getattr(self.form_proxy, control).value()
        parameters["MakeFillet"] = self.form_proxy.cb_make_fillet.isChecked()
        face = self._alignment_custom_face
        source = None
        profile = getattr(self, "profile", None)
        if (
            profile is not None
            and self._preview_family == "Custom Profile"
            and self.form_proxy.combo_family.currentText() == (getattr(profile, "CatalogFamily", "") or profile.Family)
            and self.form_proxy.combo_size.currentText() == profile.SizeName
            and self.form_proxy.combo_material.currentText() == profile.Material
        ):
            source = getattr(profile, "CustomProfile", None)
        if source is None and self._preview_family == "Custom Profile":
            source = self._existing_alignment_source()
        source_key = source.Shape.exportBrepToString() if source is not None else None
        key = (tuple(sorted(parameters.items())), source_key, face.exportBrepToString() if face is not None else None)
        if key != self._alignment_geometry_key:
            try:
                if source is not None:
                    face = build_custom_section_face(source)
                section = build_section_face(parameters, custom_face=face)
                self.alignment_widget.set_section(section)
                self.alignment_widget.setToolTip(
                    translate(
                        "MaxProFrame", "Click a section bounding-box anchor to align profile (or use arrow keys)."
                    )
                )
            except Exception as error:
                self.alignment_widget.set_section(None)
                self.alignment_widget.setToolTip(translate("MaxProFrame", "No Preview") + ": " + str(error))
            self._alignment_geometry_key = key
        self.alignment_widget.set_state(
            self.get_anchor(),
            self.get_rotation(),
            self.form_proxy.cb_mirror_h.isChecked(),
            self.form_proxy.cb_mirror_v.isChecked(),
        )
        self.alignment_widget.set_offset(self.get_offset())
        self._refresh_information()

    def _refresh_information(self):
        """Present section data without changing the controls or the model."""
        family = self._preview_family
        material = self.form_proxy.combo_material.currentText()
        key = self.form_proxy.combo_family.currentText()
        size = self.form_proxy.combo_size.currentText()
        entry = self.profiles.get(material, {}).get(key, {}).get("sizes", {}).get(size)
        available = set(entry) if entry is not None else None
        controls = {
            "Height": ("Height", "sb_height"),
            "Diameter": ("Height", "sb_height"),
            "Width": ("Width", "sb_width"),
            "Lip Length": ("Lip Length", "sb_lip_length"),
            "Main Thickness": ("Thickness", "sb_main_thickness"),
            "Flange Thickness": ("Flange Thickness", "sb_flange_thickness"),
            "Large Radius": ("Radius1", "sb_radius1"),
            "Exterior radius": ("Radius1", "sb_radius1"),
            "Small Radius": ("Radius2", "sb_radius2"),
        }
        circular = family in ("Pipe", "Round Bar")
        has_thickness = family in (
            "Pipe",
            "Square Hollow",
            "Rectangular Hollow",
            "Equal Leg Angles",
            "Unequal Leg Angles",
            "Channels",
            "C",
            "HEA",
            "HEB",
            "HEM",
            "IPE",
            "IPN",
            "UPE",
            "UPN",
        )
        has_flange = family in ("Channels", "HEA", "HEB", "HEM", "IPE", "IPN", "UPE", "UPN")
        has_radii = family in (
            "Square Hollow",
            "Rectangular Hollow",
            "Equal Leg Angles",
            "Unequal Leg Angles",
            "C",
            "HEA",
            "HEB",
            "HEM",
            "IPE",
            "IPN",
            "UPE",
            "UPN",
        )
        allowed = {"Diameter"} if circular else {"Height", "Width"}
        if has_thickness:
            allowed.add("Main Thickness")
        if has_flange:
            allowed.add("Flange Thickness")
        if family == "C":
            allowed.add("Lip Length")
        if has_radii:
            allowed.update(("Exterior radius",) if family == "C" else ("Large Radius", "Small Radius"))
        bounds = self.alignment_widget.section_bounds
        for name, (catalog_key, control) in controls.items():
            visible = name in allowed and (available is None or catalog_key in available)
            if family == "Custom Profile":
                visible = name in ("Height", "Width") and not bounds.isEmpty()
                number = bounds.width() if name == "Width" else bounds.height()
            else:
                number = getattr(self.form_proxy, control).value()
            mixed = bool(getattr(self.form_proxy, control).property("mixedValues"))
            if family == "Custom Profile":
                mixed = mixed or bool(self.form_proxy.combo_size.property("mixedValues"))
            mixed = mixed or bool(self.form_proxy.combo_family.property("mixedValues"))
            self.information_labels[name].setVisible(visible)
            self.information_values[name].setVisible(visible)
            text = "%g mm" % number if shows_mm() else length_text(number)
            self.information_values[name].setText(
                (translate("MaxProFrame", "Mixed values") if mixed else text) if visible else ""
            )

    def on_input_changed(self):
        if not getattr(self, "_initializing", False) and not self._rendering_thumbnail:
            self._refresh_alignment()
            self.proceed()
            self._show_failures()
            self._refresh_calculated_k()

    def _update_family_controls(self, canonical_family):
        is_c = canonical_family == "C"
        if hasattr(self.form_proxy, "sb_lip_length"):
            self.form_proxy.sb_lip_length.setVisible(is_c)
        if hasattr(self.form_proxy, "label_lip_length"):
            self.form_proxy.label_lip_length.setText(translate("MaxProFrame", "Lip Length"))
            self.form_proxy.label_lip_length.setVisible(is_c)

        if hasattr(self.form_proxy, "label_8"):
            if is_c:
                self.form_proxy.label_8.setText(translate("MaxProFrame", "Exterior radius"))
            else:
                self.form_proxy.label_8.setText(translate("MaxProFrame", "Large Radius"))

        if hasattr(self.form_proxy, "label_7"):
            self.form_proxy.label_7.setVisible(not is_c)
        if hasattr(self.form_proxy, "sb_flange_thickness"):
            self.form_proxy.sb_flange_thickness.setVisible(not is_c)
        if hasattr(self.form_proxy, "label_9"):
            self.form_proxy.label_9.setVisible(not is_c)
        if hasattr(self.form_proxy, "sb_radius2"):
            self.form_proxy.sb_radius2.setVisible(not is_c)

    def get_anchor(self):
        """Return (anchor_x, anchor_y) 0=left/bottom, 1=center, 2=right/top."""
        if hasattr(self, "_saved_anchor") and self._saved_anchor is not None:
            return self._saved_anchor
        for ax in range(3):
            for ay in range(3):
                if getattr(self.form_proxy, f"rb_anchor_{ax}_{ay}").isChecked():
                    return (ax, ay)
        return (1, 1)

    def set_anchor(self, anchor_x, anchor_y):
        ax = max(0, min(2, anchor_x))
        ay = max(0, min(2, anchor_y))
        getattr(self.form_proxy, f"rb_anchor_{ax}_{ay}").setChecked(True)
        if hasattr(self, "alignment_widget"):
            self.alignment_widget.set_state(
                (ax, ay),
                self.get_rotation(),
                self.form_proxy.cb_mirror_h.isChecked(),
                self.form_proxy.cb_mirror_v.isChecked(),
            )

    def get_rotation(self):
        """Return rotation angle in degrees (float)."""
        if hasattr(self, "_saved_rotation") and self._saved_rotation is not None:
            return self._saved_rotation
        try:
            return float(self.form_proxy.combo_rotation.currentText())
        except (TypeError, ValueError):
            return 0.0

    def get_offset(self):
        """Return the (x, y) edge-frame displacement in mm."""
        return (self.form_proxy.sb_offset_x.value(), self.form_proxy.sb_offset_y.value())

    def set_offset(self, offset_x, offset_y):
        self.form_proxy.sb_offset_x.setValue(float(offset_x))
        self.form_proxy.sb_offset_y.setValue(float(offset_y))

    def set_rotation(self, degrees):
        t = str(int(degrees) if degrees == int(degrees) else degrees)
        i = self.form_proxy.combo_rotation.findText(t)
        if i >= 0:
            self.form_proxy.combo_rotation.setCurrentIndex(i)
        else:
            self.form_proxy.combo_rotation.setCurrentText(t)

    def _update_material_info(self):
        library = str(self.form_proxy.combo_material.currentText())
        if library in self.profiles:
            material, _density = self.library_manager.get_library_material_info(library)
            self.material_info.setText(translate("MaxProFrame", "Material: %s") % material)
        else:
            self.material_info.setText(translate("MaxProFrame", "Material unavailable"))

    def on_material_changed(self, index):
        material = str(self.form_proxy.combo_material.currentText())

        self.enable_signals(False)

        self._update_material_info()
        self.form_proxy.combo_family.clear()
        self.form_proxy.combo_family.addItems([f for f in self.profiles[material]])

        self.enable_signals(True)

        self.form_proxy.combo_family.setCurrentIndex(0)
        self.on_family_changed(None)

    def on_family_changed(self, index):
        material = str(self.form_proxy.combo_material.currentText())
        family = str(self.form_proxy.combo_family.currentText())

        family_data = (
            self.profiles.get(material, {}).get(family) if hasattr(self, "profiles") and self.profiles else None
        )
        canonical = get_canonical_family(family, family_data)
        self._update_family_controls(canonical)

        is_custom = canonical == "Custom Profile"
        self.form[0].label_2.setText(translate("MaxProFrame", "Profile" if is_custom else "Size"))
        self.form_proxy.combo_family.setToolTip(translate("MaxProFrame", canonical))

        fillet_val = False if is_custom else bool(self.profiles.get(material, {}).get(family, {}).get("fillet", False))
        # The sizes still belong to the previous family; on_size_changed rebuilds once they match.
        was_blocked = self.form_proxy.cb_make_fillet.blockSignals(True)
        self.form_proxy.cb_make_fillet.setChecked(fillet_val)
        self.form_proxy.cb_make_fillet.blockSignals(was_blocked)
        self.form_proxy.cb_make_fillet.setEnabled(False if is_custom else fillet_val)

        self.update_image()

        fam_dict = self.profiles.get(material, {}).get(family, {})
        norm_val = fam_dict.get("norm", "Custom" if is_custom else "")
        unit_val = fam_dict.get("unit", "Metric Units" if is_custom else "")

        self.form_proxy.label_norm.setText(translate("MaxProFrame", norm_val))
        self.form_proxy.label_unit.setText(translate("MaxProFrame", unit_val))

        self.form_proxy.combo_size.blockSignals(True)
        self.form_proxy.combo_size.clear()
        sizes = fam_dict.get("sizes", {})
        self.form_proxy.combo_size.addItems([s for s in sizes])
        self.form_proxy.combo_size.blockSignals(False)

        self.form_proxy.combo_size.setCurrentIndex(0)
        self.on_size_changed(None)

    def on_size_changed(self, index):
        material = str(self.form_proxy.combo_material.currentText())
        family = str(self.form_proxy.combo_family.currentText())
        size = str(self.form_proxy.combo_size.currentText())

        if size != "":
            family_dict = self.profiles.get(material, {}).get(family, {})
            canonical = get_canonical_family(family, family_data=family_dict)
            profile = family_dict.get("sizes", {}).get(size, {})

            SETTING_MAP = {
                "Height": self.form_proxy.sb_height,
                "Width": self.form_proxy.sb_width,
                "Thickness": self.form_proxy.sb_main_thickness,
                "Flange Thickness": self.form_proxy.sb_flange_thickness,
                "Radius1": self.form_proxy.sb_radius1,
                "Radius2": self.form_proxy.sb_radius2,
                "Weight": self.form_proxy.sb_weight,
            }
            if hasattr(self.form_proxy, "sb_lip_length"):
                SETTING_MAP["Lip Length"] = self.form_proxy.sb_lip_length

            self.enable_signals(False)

            self.form_proxy.sb_height.setEnabled(False)
            self.form_proxy.sb_height.setValue(0.0)
            self.form_proxy.sb_width.setEnabled(False)
            self.form_proxy.sb_width.setValue(0.0)
            self.form_proxy.sb_main_thickness.setEnabled(False)
            self.form_proxy.sb_main_thickness.setValue(0.0)
            self.form_proxy.sb_flange_thickness.setEnabled(False)
            self.form_proxy.sb_flange_thickness.setValue(0.0)
            self.form_proxy.sb_radius1.setEnabled(False)
            self.form_proxy.sb_radius1.setValue(0.0)
            self.form_proxy.sb_radius2.setEnabled(False)
            self.form_proxy.sb_radius2.setValue(0.0)
            if hasattr(self.form_proxy, "sb_lip_length"):
                self.form_proxy.sb_lip_length.setEnabled(False)
                self.form_proxy.sb_lip_length.setValue(0.0)
            self.form_proxy.sb_weight.setEnabled(False)
            self.form_proxy.sb_weight.setValue(0.0)

            if canonical == "Custom Profile":
                GEOMETRY_METADATA = {"asset_path", "object_name", "asset_id", "Area", "Size", "Description"}
                for s in profile:
                    if s in GEOMETRY_METADATA:
                        continue
                    self._set_size_value(SETTING_MAP.get(s), size, s, profile[s])
            else:
                for s in profile:
                    if s == "Size":
                        continue

                    if self._set_size_value(SETTING_MAP.get(s), size, s, profile[s]):
                        SETTING_MAP[s].setEnabled(True)
                self._update_section_size_controls(canonical, profile)

            self.enable_signals(True)
            if hasattr(self, "label_profile_name") and self.label_profile_name is not None:
                self.label_profile_name.setText(
                    f"{translate('MaxProFrame', 'Profile')}: {self.form_proxy.combo_size.currentText()}"
                )
            self.update_image()
            self.on_input_changed()

    @staticmethod
    def _set_size_value(control, size, name, value):
        """Show in ``control`` the ``value`` a library gives ``name`` in ``size``. False, told in the Report view, when the
        panel has no control for it or it is not a number: libraries are edited by hand and come from other people."""
        try:
            number = float(value) if control is not None else math.nan
        except (ValueError, TypeError):
            number = math.nan
        if not math.isfinite(number):
            if value in ("", None):  # The dimensions of a section of the user's may be left empty.
                return False
            App.Console.PrintWarning(
                translate("MaxProFrame", "{}: the value {} = {} of the library is not used.\n").format(
                    size, name, value
                )
            )
            return False
        control.setValue(number)
        return True

    def _update_section_size_controls(self, canonical_family, size_data=None):
        """Width and height follow the catalog size, except on fixed-section families."""
        editable = canonical_family not in FIXED_SECTION_FAMILIES and canonical_family != "Custom Profile"
        for key, sb in (("Width", self.form_proxy.sb_width), ("Height", self.form_proxy.sb_height)):
            sb.setEnabled(editable and (size_data is None or key in size_data))

    def on_cb_make_fillet_changed(self, state):
        self.update_image()
        self.on_input_changed()

    def update_image(self):
        if self._rendering_thumbnail:
            return
        material = str(self.form_proxy.combo_material.currentText())
        family_key = str(self.form_proxy.combo_family.currentText())

        family_data = (
            self.profiles.get(material, {}).get(family_key) if hasattr(self, "profiles") and self.profiles else None
        )
        if family_data is not None:
            canonical_family = get_canonical_family(family_key, family_data)
        else:
            profile = getattr(self, "profile", None)
            if profile is not None:
                saved_catalog_family = getattr(profile, "CatalogFamily", None) or getattr(profile, "Family", "")
                if family_key == saved_catalog_family and hasattr(profile, "Family") and profile.Family:
                    canonical_family = profile.Family
                else:
                    canonical_family = get_canonical_family(family_key, None)
            else:
                canonical_family = get_canonical_family(family_key, None)

        self._preview_family = canonical_family
        is_custom = canonical_family == "Custom Profile"
        self.form_proxy.label_image.is_custom = is_custom
        self.custom_info.setVisible(is_custom)
        if is_custom:
            code = str(self.form_proxy.combo_size.currentText())
            size = (family_data or {}).get("sizes", {}).get(code, {})
            description = str(size.get("Description", ""))
            weight = size.get("Weight", getattr(getattr(self, "profile", None), "LinearWeight", ""))
            self.custom_info.setText(" · ".join(filter(None, (code, description, linear_weight_text(weight)))))
            self._rendering_thumbnail = True
            try:
                folder = self.library_manager._get_registered_folder(material)
                asset, name = size.get("asset_path"), size.get("object_name", "Section")
                pixmap = render_custom_section_thumbnail(
                    folder,
                    asset,
                    name,
                    width=160,
                    height=100,
                    cache=self._thumbnail_cache,
                    section_cache=self._section_cache,
                )
                self._alignment_custom_face = None
                if folder and asset:
                    try:
                        self._alignment_custom_face = self._section_cache.get(
                            custom_section_cache_key(folder, asset, name)
                        )
                    except (OSError, ValueError):
                        pass
                self.form_proxy.label_image.setPixmap(pixmap)
            finally:
                self._rendering_thumbnail = False
            self._refresh_alignment()
            return
        self.custom_info.clear()
        img_name = canonical_family.replace(" ", "_")
        if self.form_proxy.cb_make_fillet.isChecked():
            img_name += "_Fillet"
        img_name += ".png"

        # Check material-specific image directory first, fallback to Metal, then Warehouse.png
        img_path = os.path.join(PROFILEIMAGES_PATH, material, img_name)
        if not os.path.exists(img_path):
            img_path = os.path.join(PROFILEIMAGES_PATH, "Metal", img_name)
        if not os.path.exists(img_path):
            img_path = os.path.join(PROFILEIMAGES_PATH, "Warehouse.png")

        self.current_image_path = img_path
        self.form_proxy.label_image.setPixmap(QtGui.QPixmap(img_path))
        self._alignment_custom_face = None
        self._refresh_alignment()

    def update_profile(self, profile):
        material_name = self.form_proxy.combo_material.currentText()
        selected_family = self.form_proxy.combo_family.currentText()
        family_data = (
            self.profiles.get(material_name, {}).get(selected_family)
            if hasattr(self, "profiles") and self.profiles
            else None
        )
        if family_data is not None:
            canonical_family = get_canonical_family(selected_family, family_data)
        else:
            # Catalog unavailable or missing family entry in present library:
            # preserve saved canonical Family when selected identity unchanged, without guessing suffix
            saved_catalog_family = getattr(profile, "CatalogFamily", None) or getattr(profile, "Family", "")
            if selected_family == saved_catalog_family and hasattr(profile, "Family") and profile.Family:
                canonical_family = profile.Family
            else:
                canonical_family = get_canonical_family(selected_family, None)

        kwargs = {
            "init_mirror_h": self.form_proxy.cb_mirror_h.isChecked(),
            "init_mirror_v": self.form_proxy.cb_mirror_v.isChecked(),
            "init_rotation": self.get_rotation(),
            "catalog_family": selected_family,
        }
        if canonical_family == "Custom Profile":
            folder_root = self.library_manager._get_registered_folder(material_name)
            size_name = self.form_proxy.combo_size.currentText()
            size_data = family_data.get("sizes", {}).get(size_name, {}) if isinstance(family_data, dict) else {}
            asset_path = size_data.get("asset_path")
            object_name = size_data.get("object_name", "Section")
            asset_id = size_data.get("asset_id", "")
            if folder_root and asset_path:
                target_doc = self._profile_target_document(profile)
                pre_sketch_names = {
                    o.Name
                    for o in getattr(target_doc, "Objects", [])
                    if hasattr(o, "isDerivedFrom") and o.isDerivedFrom("Sketcher::SketchObject")
                }
                local_sk = get_or_import_section_sketch(
                    library_root=folder_root,
                    asset_path=asset_path,
                    object_name=object_name,
                    target_doc=target_doc,
                    asset_id=asset_id,
                    profile_code=size_name,
                )
                if local_sk is not None and local_sk.Name not in pre_sketch_names:
                    if hasattr(self, "_session_imported_sketches"):
                        self._session_imported_sketches.add((target_doc.Name, local_sk.Name))
                if local_sk is not None:
                    profile.CustomProfile = local_sk
        elif hasattr(profile, "CustomProfile") and profile.CustomProfile is not None:
            profile.CustomProfile = None

        if canonical_family == "C" and hasattr(self.form_proxy, "sb_lip_length"):
            kwargs["init_lip_length"] = self.form_proxy.sb_lip_length.value()

        props = self._get_properties_for_edge(None, None) if hasattr(self, "_get_properties_for_edge") else {}
        edge_key = None
        for k, o in getattr(self, "_objects", {}).items():
            if o == profile:
                edge_key = k
                break
        if edge_key is not None and hasattr(self, "_get_properties_for_edge"):
            props = self._get_properties_for_edge(edge_key[0], edge_key[1])

        kwargs["init_mirror_h"] = props.get("mirror_h", self.form_proxy.cb_mirror_h.isChecked())
        kwargs["init_mirror_v"] = props.get("mirror_v", self.form_proxy.cb_mirror_v.isChecked())
        kwargs["init_rotation"] = props.get("rotation", self.get_rotation())
        offset_x, offset_y = self.get_offset()
        kwargs["init_offset_x"] = props.get("offset_x", offset_x)
        kwargs["init_offset_y"] = props.get("offset_y", offset_y)
        ax, ay = props.get("anchor", self.get_anchor())

        profile.Proxy.set_properties(
            profile,
            self.form_proxy.sb_width.value(),
            self.form_proxy.sb_height.value(),
            self.form_proxy.sb_main_thickness.value(),
            self.form_proxy.sb_flange_thickness.value(),
            self.form_proxy.sb_radius1.value(),
            self.form_proxy.sb_radius2.value(),
            self.form_proxy.sb_length.value(),
            self.form_proxy.sb_weight.value(),
            self.form_proxy.sb_unitprice.value(),
            self.form_proxy.cb_make_fillet.isChecked(),
            ax,
            ay,
            material_name,
            canonical_family,
            self.form_proxy.combo_size.currentText(),
            **kwargs,
        )

    @abstractmethod
    def proceed(self):
        pass

    def _release_layout_item_wrappers(self):
        release_layout_item_wrappers(list(getattr(self, "form", [])) + [getattr(self, "_legacy_form", None)])

    @abstractmethod
    def open(self):
        pass

    @abstractmethod
    def reject(self):
        return True

    @abstractmethod
    def accept(self):
        return True


class _SnapshotWidget:
    def __init__(self, text="", value=0.0, checked=False):
        self._text = text
        self._value = value
        self._checked = checked

    def currentText(self):
        return self._text

    def value(self):
        return self._value

    def isChecked(self):
        return self._checked

    def text(self):
        return self._text

    def setText(self, *args, **kwargs):
        pass

    def setVisible(self, *args, **kwargs):
        pass

    def setEnabled(self, *args, **kwargs):
        pass

    def setToolTip(self, *args, **kwargs):
        pass

    def toolTip(self):
        return ""


class _SnapshotFormProxy:
    def __init__(self, real_proxy):
        self._widgets = {}
        for member in getattr(real_proxy, "members", {}):
            try:
                w = getattr(real_proxy, member)
                text = ""
                if hasattr(w, "currentText"):
                    try:
                        text = str(w.currentText())
                    except Exception:
                        pass
                elif hasattr(w, "text"):
                    try:
                        text = str(w.text())
                    except Exception:
                        pass
                val = 0.0
                if hasattr(w, "value"):
                    try:
                        val = float(w.value())
                    except Exception:
                        pass
                checked = False
                if hasattr(w, "isChecked"):
                    try:
                        checked = bool(w.isChecked())
                    except Exception:
                        pass
                self._widgets[member] = _SnapshotWidget(text=text, value=val, checked=checked)
            except Exception:
                pass
        self.members = dict(getattr(real_proxy, "members", {}))

    def __getattr__(self, name):
        if name in self._widgets:
            return self._widgets[name]
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")


def _guard_reconciliation(method):
    """Defer selection notifications during synchronous preview mutations."""

    @wraps(method)
    def guarded(self, *args, **kwargs):
        outer = self._mutation_depth == 0
        if outer:
            self._mutation_selection = self._selection_signature()
        self._mutation_depth += 1
        try:
            return method(self, *args, **kwargs)
        finally:
            self._mutation_depth -= 1
            if outer:
                pending = self._selection_pending
                self._selection_pending = False
                if pending and self._selection_signature() != self._mutation_selection:
                    self._selection_changed()

    return guarded


_SECTION_CONTROLS = (
    "combo_material",
    "combo_family",
    "combo_size",
    "sb_width",
    "sb_height",
    "sb_main_thickness",
    "sb_flange_thickness",
    "sb_radius1",
    "sb_radius2",
    "sb_lip_length",
    "sb_weight",
    "cb_make_fillet",
)

# Placement spin boxes and the per-edge property each one edits.
_PLACEMENT_SPINS = {"sb_offset_x": "offset_x", "sb_offset_y": "offset_y", "sb_bend_k_factor": "bend_k_factor"}


def _followable(obj, edge):
    return is_profile_path(obj.getSubObject(edge))


def _edge_names(edge):
    """The path edges of a panel key (path, edge), by number: ``edge`` is one name, or the Piece of a bent piece."""
    if isinstance(edge, Piece):
        return sorted(edge.names, key=lambda name: int(name.removeprefix("Edge")))
    return [edge]


def _edge_caption(edge):
    """Text of a key's edges: "Edge 4", or "Edges 1-3, 7" for a bent piece (ranges, so a long chain fits its row)."""
    if not isinstance(edge, Piece):
        return f"{translate('MaxProFrame', 'Edge')} {edge.removeprefix('Edge')}"
    numbers = [int(name.removeprefix("Edge")) for name in _edge_names(edge)]
    runs = [[number for _, number in run] for _, run in groupby(enumerate(numbers), lambda item: item[1] - item[0])]
    ranges = [str(run[0]) if len(run) == 1 else f"{run[0]}-{run[-1]}" for run in runs]
    return f"{translate('MaxProFrame', 'Edges')} {', '.join(ranges)}"


class CreateProfileTaskPanel(BaseProfileTaskPanel):
    # (path, edge name) -> its Piece as a profile of its own: replaced, never changed, by _profile_keys.
    _alone = {}

    def __init__(self):
        self._session_imported_sketches = set()
        self._target_doc = None
        self._accept_finalizing = False
        self._reject_called = False
        self._saved_anchor = None
        self._saved_rotation = None
        self._saved_selection = None
        self._saved_form_proxy = None
        self._excluded_edges = set()
        self._pending_removals = {}
        self._mutation_depth = 0
        self._selection_pending = False
        self._edge_properties = {}
        self._edge_sections = {}
        self._catalog_depth = 0
        self._active_edge_key = None
        self._preview_highlights = {}
        self._preview_closed = False
        self._updating_controls = False
        self._selection_disabled = {}
        self._mixed_presenters = {}
        self._presented_selection = None
        # The key of the piece the K-factor field shows; None while it is hidden.
        self._bend_k_key = None
        self._mixed_spin_edits = set()
        self._part_moves = {}
        self._placed_in_part = False
        # Kept apart from its control: a deferred OK creates the profiles once the form is gone.
        self._one_piece = True
        # The panel tells that there is nothing to make.
        self._nothing_told = False
        # OK failed and undid the previews: the panel tells why until a change makes them again.
        self._creation_failed = False
        super().__init__()
        # FreeCAD may close the dialog without OK or Cancel: the form is then deleted.
        self.form[0].destroyed.connect(self._form_gone)

    def initialize_ui(self):
        super().initialize_ui()
        # The mode-specific notice/list already presents the selected edges.
        self.form[0].label_14.hide()
        self.form_proxy.label_attach.hide()

        gb4 = _safe_unwrap_widget(getattr(self.form[0], "groupBox_4", None))
        placement = gb4.layout() if gb4 is not None and hasattr(gb4, "layout") else None
        if placement is not None and hasattr(placement, "insertRow") and not hasattr(self, "edge_list_widget"):
            self.edge_list_widget = EdgeListWidget(gb4)
            self.edge_list_widget.setObjectName("edge_list_widget")
            placement.insertRow(0, self.edge_list_widget)
            self.label_editing_edge = QtWidgets.QLabel(gb4)
            self.label_editing_edge.setObjectName("label_editing_edge")
            self.label_editing_edge.setWordWrap(True)
            self.label_editing_edge.hide()
            placement.insertRow(1, self._piece_mode_row(gb4))
            placement.insertRow(2, self.label_editing_edge)
            self.label_ignored_selection = QtWidgets.QLabel(gb4)
            self.label_ignored_selection.setObjectName("label_ignored_selection")
            self.label_ignored_selection.setWordWrap(True)
            self.label_ignored_selection.hide()
            placement.insertRow(3, self.label_ignored_selection)
            self.edge_list_widget.edgeSelected.connect(self._on_edge_selected)
            self.edge_list_widget.selectionChanged.connect(self._on_list_selection_changed)
            self.edge_list_widget.edgeRemoved.connect(self._on_edge_removed)

        for name in (
            "combo_material",
            "combo_size",
            "combo_rotation",
            "sb_offset_x",
            "sb_offset_y",
            "sb_bend_k_factor",
            "sb_width",
            "sb_height",
            "sb_main_thickness",
            "sb_flange_thickness",
            "sb_radius1",
            "sb_radius2",
            "sb_lip_length",
        ):
            if hasattr(self.form_proxy, name):
                widget = getattr(self.form_proxy, name)
                self._mixed_presenters[name] = _MixedPresentation(widget, name.startswith("combo_"))
        for name in ("combo_material", "combo_family", "combo_size", "combo_rotation"):
            widget = getattr(self.form_proxy, name)
            widget.activated.connect(lambda _index, n=name: self._activate_mixed_combo(n))
        for name in self._mixed_presenters:
            if name.startswith("sb_"):
                widget = getattr(self.form_proxy, name)
                widget.lineEdit().textEdited.connect(lambda _text, n=name: self._mixed_spin_edits.add(n))
                widget.editingFinished.connect(lambda n=name: self._finish_mixed_spin(n))
        self.edge_list_widget.list_widget.setToolTip(
            translate("MaxProFrame", "Click, Ctrl-click, Shift-click or Ctrl+A to select edges to edit.")
        )
        for name in ("rb_profiles_in_place", "rb_profiles_in_part", "rb_profiles_in_group"):
            getattr(self.form_proxy, name).toggled.connect(self._on_container_toggled)

    def _piece_mode_row(self, parent):
        """The choice for tangent chains with an arc; it only shows while the selection holds one."""
        self.widget_piece_mode = QtWidgets.QWidget(parent)
        self.widget_piece_mode.setObjectName("widget_piece_mode")
        row = QtWidgets.QHBoxLayout(self.widget_piece_mode)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.label_piece_mode = QtWidgets.QLabel(translate("MaxProFrame", "Curved path"), self.widget_piece_mode)
        self.label_piece_mode.setObjectName("label_piece_mode")
        row.addWidget(self.label_piece_mode)
        self.combo_piece_mode = QtWidgets.QComboBox(self.widget_piece_mode)
        self.combo_piece_mode.setObjectName("combo_piece_mode")
        self.combo_piece_mode.addItem(translate("MaxProFrame", "One bent piece"))
        self.combo_piece_mode.addItem(translate("MaxProFrame", "One piece per edge"))
        self.combo_piece_mode.setAccessibleName(self.label_piece_mode.text())
        self.combo_piece_mode.setToolTip(
            translate(
                "MaxProFrame",
                "Straight edges and arcs joined tangent: bend them from one tube, or make one piece per edge and "
                "weld them.",
            )
        )
        self._one_piece = get_param_group().GetBool("Default One Piece", True)
        self.combo_piece_mode.setCurrentIndex(0 if self._one_piece else 1)
        self.combo_piece_mode.currentIndexChanged.connect(self._on_piece_mode_changed)
        row.addWidget(self.combo_piece_mode, 1)
        self.widget_piece_mode.hide()
        return self.widget_piece_mode

    def _on_piece_mode_changed(self, index):
        self._one_piece = index == 0
        self._selection_changed()

    def _activate_mixed_combo(self, name):
        if getattr(self.form_proxy, name).property("mixedValues"):
            self.on_input_changed("rotation" if name == "combo_rotation" else "section")

    def _finish_mixed_spin(self, name):
        edited = name in self._mixed_spin_edits
        self._mixed_spin_edits.discard(name)
        if edited and getattr(self.form_proxy, name).property("mixedValues"):
            self.on_input_changed(_PLACEMENT_SPINS.get(name, name))

    def _snapshot_section(self):
        snapshot = _SnapshotFormProxy(self.form_proxy)
        return {name: snapshot._widgets[name] for name in _SECTION_CONTROLS if name in snapshot._widgets}

    @contextmanager
    def _section_for_edge(self, key):
        section = self._edge_sections.get(key)
        if section is None:
            yield
            return
        real_proxy = self.form_proxy
        proxy = _SnapshotFormProxy(real_proxy)
        proxy._widgets.update(section)
        self.form_proxy = proxy
        try:
            yield
        finally:
            self.form_proxy = real_proxy

    def _restore_section_controls(self, section):
        proxy = self.form_proxy
        # Catalog callbacks populate dependent selectors and their presentation.
        proxy.combo_material.setCurrentText(section["combo_material"].currentText())
        self.on_material_changed(None)
        proxy.combo_family.setCurrentText(section["combo_family"].currentText())
        self.on_family_changed(None)
        proxy.combo_size.setCurrentText(section["combo_size"].currentText())
        self.on_size_changed(None)
        for name in _SECTION_CONTROLS[3:]:
            if name not in section:
                continue
            widget, saved = getattr(proxy, name), section[name]
            if name == "cb_make_fillet":
                widget.setChecked(saved.isChecked())
            else:
                widget.setValue(saved.value())
        self.update_image()

    def _catalog_change(self, callback, index):
        self._catalog_depth += 1
        try:
            callback(index)
        finally:
            self._catalog_depth -= 1
        if not self._catalog_depth and not self._updating_controls:
            self.on_input_changed("section")

    def on_material_changed(self, index):
        self._catalog_change(super().on_material_changed, index)

    def on_family_changed(self, index):
        self._catalog_change(super().on_family_changed, index)

    def on_size_changed(self, index):
        self._catalog_change(super().on_size_changed, index)

    def _load_edge_properties_to_controls(self, edge_key):
        if not edge_key or edge_key not in self._edge_properties:
            return
        props = self._edge_properties[edge_key]
        previous = self._updating_controls
        self._updating_controls = True
        try:
            if edge_key in self._edge_sections:
                self._restore_section_controls(self._edge_sections[edge_key])
            self.set_rotation(props.get("rotation", 0.0))
            self.set_offset(props.get("offset_x", 0.0), props.get("offset_y", 0.0))
            ax, ay = props.get("anchor", (1, 1))
            self.set_anchor(ax, ay)
            self.form_proxy.cb_mirror_h.setChecked(props.get("mirror_h", False))
            self.form_proxy.cb_mirror_v.setChecked(props.get("mirror_v", False))
            self.form_proxy.cb_pre_extend.setChecked(props.get("pre_extend", True))
        finally:
            self._updating_controls = previous
        self._refresh_alignment()

    def _is_bent(self, key):
        """Whether the piece of the panel key ``key`` is bent: the K-factor is only for those."""
        path, edge = key
        if isinstance(edge, Piece):
            return True
        return path is not None and self._attached(path) and is_circular_arc(path.getSubObject(edge))

    def _bent_profile(self):
        preview = self._objects.get(self._bend_k_key)
        return preview if preview is not None and self._attached(preview) else None

    def _refresh_selection_presentation(self):
        if not hasattr(self, "edge_list_widget") or self._preview_closed:
            return
        keys = [
            key
            for key in self.edge_list_widget.get_selected_edges()
            if key in self._edge_properties and key in self._edge_sections
        ]
        current = self.edge_list_widget.get_selected_edge()
        reference = current if current in keys else (keys[0] if keys else None)
        bent = [key for key in keys if self._is_bent(key)]
        self._bend_k_key = reference if reference in bent else (bent[0] if bent else None)
        self.widget_bend_k.setVisible(bool(bent))
        disabled = bool(self._edge_properties) and not keys
        names = (
            "combo_material",
            "combo_family",
            "combo_size",
            "combo_rotation",
            "sb_offset_x",
            "sb_offset_y",
            "sb_width",
            "sb_height",
            "sb_main_thickness",
            "sb_flange_thickness",
            "sb_radius1",
            "sb_radius2",
            "sb_lip_length",
            "cb_make_fillet",
            "cb_mirror_h",
            "cb_mirror_v",
            "cb_pre_extend",
        )
        previous = self._updating_controls
        self._updating_controls = True
        try:
            if disabled and not self._selection_disabled:
                for name in names:
                    if hasattr(self.form_proxy, name):
                        widget = getattr(self.form_proxy, name)
                        self._selection_disabled[name] = widget.isEnabled()
                        widget.setEnabled(False)
                self.alignment_widget.setEnabled(False)
            elif not disabled and self._selection_disabled:
                for name, enabled in self._selection_disabled.items():
                    getattr(self.form_proxy, name).setEnabled(enabled)
                self._selection_disabled.clear()
                self.alignment_widget.setEnabled(True)
            signature = (tuple(keys), reference)
            if signature != self._presented_selection:
                self._mixed_spin_edits.clear()
            if reference is not None and signature != self._presented_selection:
                self._load_edge_properties_to_controls(reference)
                if bent:
                    k_factor = self._edge_properties[self._bend_k_key].get("bend_k_factor", NOMINAL_K)
                    self.form_proxy.sb_bend_k_factor.setValue(k_factor)
            self._presented_selection = signature
            mixed_text = translate("MaxProFrame", "Mixed values")
            for name in (
                "combo_material",
                "combo_family",
                "combo_size",
                "sb_width",
                "sb_height",
                "sb_main_thickness",
                "sb_flange_thickness",
                "sb_radius1",
                "sb_radius2",
                "sb_lip_length",
            ):
                values = [self._edge_sections[key][name] for key in keys if name in self._edge_sections[key]]
                values = [v.currentText() if name.startswith("combo_") else v.value() for v in values]
                mixed = len(set(values)) > 1
                widget = getattr(self.form_proxy, name, None)
                if widget is not None:
                    if name == "combo_family":
                        widget.setProperty("mixedValues", mixed)
                        widget.update()
                    else:
                        self._mixed_presenters[name].set_mixed(mixed)
            if keys:
                sizes = [self._edge_sections[key]["combo_size"].currentText() for key in keys]
                self.label_profile_name.setText(
                    translate("MaxProFrame", "Profile") + ": " + (mixed_text if len(set(sizes)) > 1 else sizes[0])
                )
            rotations = [self._edge_properties[key]["rotation"] for key in keys]
            self._mixed_presenters["combo_rotation"].set_mixed(len(set(rotations)) > 1)
            offset_mixed = False
            for name, intent in _PLACEMENT_SPINS.items():
                is_k = intent == "bend_k_factor"
                values = [self._edge_properties[key].get(intent, 0.0) for key in (bent if is_k else keys)]
                self._mixed_presenters[name].set_mixed(len(set(values)) > 1)
                offset_mixed = offset_mixed or (not is_k and len(set(values)) > 1)
            # The preview cannot place one edge marker for differing offsets.
            self.alignment_widget.set_offset(None if offset_mixed else self.get_offset())
            for name, caption in (("mirror_h", "Mirror H"), ("mirror_v", "Mirror V"), ("pre_extend", "Extend")):
                button = getattr(self.form_proxy, "cb_" + name)
                values = [self._edge_properties[key][name] for key in keys]
                mixed = len(set(values)) > 1
                button.setProperty("mixedValues", mixed)
                if mixed:
                    button.setChecked(False)
                text = translate("MaxProFrame", caption) + (" — " + mixed_text if mixed else "")
                button.setText(" " + text)
                button.setAccessibleName(text)
                button.setToolTip(text)
            anchors = [self._edge_properties[key]["anchor"] for key in keys]
            if len(set(anchors)) > 1:
                self.alignment_widget.set_state(
                    None,
                    self.get_rotation(),
                    self.form_proxy.cb_mirror_h.isChecked(),
                    self.form_proxy.cb_mirror_v.isChecked(),
                )
            if len(keys) > 1:
                if any(isinstance(edge, Piece) for _obj, edge in keys):
                    text = translate("MaxProFrame", "Editing %s pieces")
                else:
                    text = translate("MaxProFrame", "Editing %s edges")
                self.label_editing_edge.setText(text % len(keys))
            elif reference is not None:
                obj, edge = reference
                self.label_editing_edge.setText(
                    translate("MaxProFrame", "Editing: %s") % f"{_edge_caption(edge)} · {obj.Label}"
                )
            else:
                self.label_editing_edge.setText(
                    translate("MaxProFrame", "No edges selected for editing")
                    if disabled
                    else translate("MaxProFrame", "Default profile settings")
                )
            self.label_editing_edge.show()
            self._refresh_information()
        finally:
            self._updating_controls = previous

    def _restore_preview_highlight(self):
        highlights = self._preview_highlights
        self._preview_highlights = {}
        for obj, appearance in highlights.values():
            try:
                view = obj.ViewObject
                for name, value in appearance.items():
                    setattr(view, name, value)
            except (RuntimeError, ReferenceError):
                # A removed preview no longer owns a live ViewObject.
                continue

    @staticmethod
    def _attached(obj):
        try:
            attached = getattr(obj, "isAttachedToDocument", None)
            return attached() if attached is not None else obj.Document is not None
        except (RuntimeError, ReferenceError):
            return False

    def _prune_dead_previews(self):
        """Forget previews and paths removed outside the panel (Delete, Undo); proceed() rebuilds the previews."""
        for key, preview in list(self._objects.items()):
            if not self._attached(preview):
                del self._objects[key]
        for key in list(self._edge_properties):
            if key[0] is not None and not self._attached(key[0]):
                del self._edge_properties[key]
                self._edge_sections.pop(key, None)

    def _panel_profiles(self):
        return [preview for preview in self._objects.values() if self._attached(preview)]

    def _nothing_to_make(self):
        return not (self._has_path_edges() or self.form_proxy.sb_length.value() > 0)

    def _tell_nothing_to_make(self):
        self._nothing_told = True
        tell(translate("MaxProFrame", "Select Edges or set Length to create a profile"), self.label_errors)

    def _show_failures(self):
        if self._nothing_told and self._nothing_to_make():
            return  # It stays until an edge or a length is given.
        if self._creation_failed:
            return
        self._nothing_told = False
        super()._show_failures()

    def slotRecomputedDocument(self, doc):
        # The panel observes the documents while it is open: a preview may be corrected, or undone, outside it.
        if not self._preview_closed:
            self._show_failures()

    slotUndoDocument = slotRecomputedDocument

    def _refresh_edge_editor(self):
        self._prune_dead_previews()
        self._restore_preview_highlight()
        active = self._active_edge_key
        if hasattr(self, "edge_list_widget") and active not in self.edge_list_widget.get_selected_edges():
            active = None
        if active not in self._edge_properties:
            active = None
        if hasattr(self, "edge_list_widget"):
            for key, props in self._edge_properties.items():
                self.edge_list_widget.update_edge_badge(key, props["rotation"], props["mirror_h"], props["mirror_v"])
        if self._preview_closed or not hasattr(self, "edge_list_widget"):
            return
        self._show_failures()
        self._refresh_calculated_k()
        for key in self.edge_list_widget.get_selected_edges():
            preview = self._objects.get(key)
            if preview is None:
                continue
            try:
                view = getattr(preview, "ViewObject", None)
            except (RuntimeError, ReferenceError):
                # A removed preview no longer owns a live ViewObject.
                continue
            if view is None:
                continue
            appearance = {
                name: getattr(view, name) for name in ("LineColor", "LineWidth", "Transparency", "ShapeColor")
            }
            if hasattr(view, "DiffuseColor"):
                appearance["DiffuseColor"] = list(view.DiffuseColor)
            self._preview_highlights[key] = (preview, appearance)
            color = self.form[0].palette().color(QtGui.QPalette.Highlight)
            view.LineColor = (color.redF(), color.greenF(), color.blueF())
            # A fixed blue remains distinct even when the theme highlight is green.
            view.ShapeColor = (0.2, 0.4, 1.0)
            if "DiffuseColor" in appearance and appearance["DiffuseColor"]:
                view.DiffuseColor = [(0.2, 0.4, 1.0)] * len(appearance["DiffuseColor"])
            view.LineWidth = max(3.0, view.LineWidth)
            view.Transparency = 35

    @_guard_reconciliation
    def update_profile(self, profile, recompute=True):
        """Give the preview ``profile`` the values of the panel; without ``recompute`` the caller recomputes."""
        self._restore_preview_highlight()
        key = next((key for key, obj in self._objects.items() if obj == profile), None)
        with self._section_for_edge(key):
            super().update_profile(profile)
            if key is not None:
                props = self._get_properties_for_edge(*key)
                offset = max(self.form_proxy.sb_width.value(), self.form_proxy.sb_height.value())
                # The ends of a closed piece meet at its joint, as build_profile makes it.
                extends = props["pre_extend"] and not (isinstance(key[1], Piece) and key[1].closed)
                profile.OffsetA = offset if extends else 0.0
                profile.OffsetB = offset if extends else 0.0
                profile.BendKFactor = props.get("bend_k_factor", NOMINAL_K)
                self._sync_profile_label(profile, key[0])
            if recompute:
                profile.Document.recompute()

    def _on_edge_selected(self, edge_key):
        self._active_edge_key = edge_key
        self._refresh_selection_presentation()
        self._refresh_edge_editor()

    def _on_list_selection_changed(self):
        self._refresh_selection_presentation()
        self._refresh_edge_editor()

    @_guard_reconciliation
    def _on_edge_removed(self, edge_key):
        self._pending_removals.pop(edge_key, None)
        self._restore_preview_highlight()
        if self._active_edge_key == edge_key:
            self._active_edge_key = None
        if hasattr(self, "_excluded_edges"):
            self._excluded_edges.update(self._edges_of(edge_key))
        if edge_key in self._edge_properties:
            del self._edge_properties[edge_key]
        self._edge_sections.pop(edge_key, None)
        if edge_key in self._objects:
            o = self._objects.pop(edge_key)
            doc = getattr(o, "Document", None) or getattr(self, "_target_doc", None) or App.ActiveDocument
            if doc and hasattr(doc, "removeObject") and hasattr(o, "Name"):
                try:
                    doc.removeObject(o.Name)
                except Exception:
                    pass
        self._update_placement_guidance()
        if self._creation_failed or any(
            not self._made_as(self._objects.get(key), self._alone.get(key)) for key in self._edge_properties
        ):
            # Without the removed edge others join into one piece, or have no bend to match.
            self.proceed()

    @staticmethod
    def _edges_of(key):
        """The (path, edge name) of each edge of the panel key ``key``."""
        return [(key[0], name) for name in _edge_names(key[1])]

    def _key_of(self, picked):
        """The listed key that holds the ``picked`` (path, edge name): its bent piece, else itself."""
        return next((key for key in self._edge_properties if picked in self._edges_of(key)), picked)

    def _profile_keys(self, obj, edges):
        """(keys, splits, chained): the profiles over the path ``edges`` of ``obj``, one key each.

        Keeps how each edge is attached on its own (``_alone``): to match the bends it is welded to, or like any other.
        ``splits``: where one-piece mode ends pieces though edges meet or nearly do. ``chained``: whether the two modes differ.
        """
        edges = [edge for edge in edges if (obj, edge) not in self._excluded_edges]
        shapes = [(edge, obj.getSubObject(edge)) for edge in edges]
        pieces, splits = [], []
        if any(is_circular_arc(shape) for _edge, shape in shapes):
            pieces, splits = group_edges(shapes)
        chained = any(len(piece.names) > 1 for piece in pieces)
        alone = apart(shapes, pieces) if pieces and not self._one_piece else [Piece((edge,)) for edge in edges]
        self._alone = {**self._alone, **{(obj, *piece.names): piece for piece in alone}}
        if not pieces or not self._one_piece:
            return [(obj, edge) for edge in edges], [], chained
        return [(obj, piece if len(piece.names) > 1 else piece.names[0]) for piece in pieces], splits, chained

    def _get_properties_for_edge(self, sketch, edge):
        key = (sketch, edge)
        if hasattr(self, "_edge_properties") and key in self._edge_properties:
            return self._edge_properties[key]
        return {
            "rotation": self.get_rotation(),
            "anchor": self.get_anchor(),
            "mirror_h": self.form_proxy.cb_mirror_h.isChecked(),
            "mirror_v": self.form_proxy.cb_mirror_v.isChecked(),
            "pre_extend": self.form_proxy.cb_pre_extend.isChecked(),
            "offset_x": self.form_proxy.sb_offset_x.value(),
            "offset_y": self.form_proxy.sb_offset_y.value(),
        }

    def _input_slot(self, intent):
        return lambda *args: self.on_input_changed(intent)

    def _connect_anchor_radio(self, radio):
        # toggled also fires for set_anchor(), so programmatic changes reach the per-edge state.
        radio.toggled.connect(self._on_anchor_toggled)

    def _on_anchor_toggled(self, checked):
        if checked and not getattr(self, "_alignment_click", False):
            self.on_input_changed("anchor")

    def _on_alignment_clicked(self, ax, ay):
        self._alignment_click = True
        try:
            self.set_anchor(ax, ay)
        finally:
            self._alignment_click = False
        self.on_input_changed("anchor")

    def on_cb_make_fillet_changed(self, state):
        self.update_image()
        self.on_input_changed("cb_make_fillet")

    def _on_container_toggled(self, checked):
        # Only the newly checked radio re-places the previews, so OK commits what is shown.
        if (
            not checked
            or getattr(self, "_initializing", False)
            or self._reject_called
            or self._accept_finalizing
            or self._preview_closed
        ):
            return
        self.proceed()
        self._profile_target_document().recompute()

    @_guard_reconciliation
    def on_input_changed(self, intent=None):
        if (
            getattr(self, "_initializing", False)
            or getattr(self, "_rendering_thumbnail", False)
            or getattr(self, "_reject_called", False)
            or getattr(self, "_updating_controls", False)
            or getattr(self, "_catalog_depth", 0)
            or getattr(self, "_accept_finalizing", False)
            or getattr(self, "_preview_closed", False)
        ):
            return
        self._prune_dead_previews()
        self._refresh_alignment()
        had_edge_properties = bool(self._edge_properties)
        keys = self.edge_list_widget.get_selected_edges() if hasattr(self, "edge_list_widget") else []
        placement = {
            "rotation": self.get_rotation(),
            "anchor": self.get_anchor(),
            "mirror_h": self.form_proxy.cb_mirror_h.isChecked(),
            "mirror_v": self.form_proxy.cb_mirror_v.isChecked(),
            "pre_extend": self.form_proxy.cb_pre_extend.isChecked(),
            "offset_x": self.form_proxy.sb_offset_x.value(),
            "offset_y": self.form_proxy.sb_offset_y.value(),
            "bend_k_factor": self.form_proxy.sb_bend_k_factor.value(),
        }
        section = self._snapshot_section()
        documents = []
        for key in keys:
            if key not in self._edge_properties:
                continue
            if intent == "bend_k_factor" and not self._is_bent(key):
                continue
            if intent in placement:
                self._edge_properties[key][intent] = placement[intent]
            elif intent == "section":
                self._edge_sections[key] = dict(section)
            elif intent in section:
                self._edge_sections[key][intent] = section[intent]
            else:
                continue
            if key in self._objects:
                self.update_profile(self._objects[key], recompute=False)
                if self._objects[key].Document not in documents:
                    documents.append(self._objects[key].Document)
        for document in documents:
            document.recompute()
        # Presentation reads snapshots and can reset mixed controls; apply the
        # user's intent before reconciling or repainting the selected rows.
        self._update_placement_guidance()
        if self._creation_failed or not had_edge_properties:
            self.proceed()

        self._refresh_selection_presentation()
        self._refresh_edge_editor()

    def open(self):
        self._session_imported_sketches = set()
        self._target_doc = getattr(App, "ActiveDocument", None)
        self._accept_finalizing = False
        self._reject_called = False
        self._saved_anchor = None
        self._saved_rotation = None
        self._saved_selection = None
        self._saved_form_proxy = None

        App.ActiveDocument.openTransaction("Add Profile")

        self.initialize_ui()

        self.update_selection()
        self.proceed()
        App.addDocumentObserver(self)

    def _stop_observing(self):
        try:
            App.removeDocumentObserver(self)
        except Exception:
            pass

    def reject(self):
        self._reject_called = True
        self._pending_removals.clear()
        self._accept_finalizing = False

        self.clean()

        target_doc = getattr(self, "_target_doc", None) or getattr(App, "ActiveDocument", None)
        if target_doc is not None and (not hasattr(App, "listDocuments") or target_doc.Name in App.listDocuments()):
            try:
                target_doc.abortTransaction()
            except Exception:
                pass

        if hasattr(self, "_session_imported_sketches"):
            for doc_name, sk_name in list(self._session_imported_sketches):
                doc = App.getDocument(doc_name) if hasattr(App, "getDocument") else None
                if doc is None and hasattr(App, "listDocuments") and doc_name in App.listDocuments():
                    doc = App.listDocuments()[doc_name]
                if doc is not None and hasattr(doc, "getObject") and doc.getObject(sk_name) is not None:
                    try:
                        doc.removeObject(sk_name)
                    except Exception:
                        pass
            self._session_imported_sketches.clear()

        self._objects.clear()

        return True

    def apply(self):
        self._flush_pending_removals()
        if self._nothing_to_make():
            self._tell_nothing_to_make()
            return False
        self.proceed()
        return True

    def _needs_first_custom_import(self):
        try:
            material_name = self.form_proxy.combo_material.currentText()
            selected_family = self.form_proxy.combo_family.currentText()
            family_data = (
                self.profiles.get(material_name, {}).get(selected_family)
                if hasattr(self, "profiles") and self.profiles
                else None
            )
            canonical_family = get_canonical_family(selected_family, family_data)
            if canonical_family != "Custom Profile":
                return False

            size_name = self.form_proxy.combo_size.currentText()
            size_data = family_data.get("sizes", {}).get(size_name, {}) if isinstance(family_data, dict) else {}
            folder_root = self.library_manager._get_registered_folder(material_name)
            asset_path = size_data.get("asset_path")
            object_name = size_data.get("object_name", "Section")
            asset_id = size_data.get("asset_id", "")
            if not (folder_root and asset_path):
                return False

            target_doc = getattr(self, "_target_doc", None) or App.ActiveDocument
            if target_doc is None:
                return False

            return find_imported_section_sketch(target_doc, folder_root, asset_path, object_name, asset_id) is None
        except Exception:
            return False

    def _is_active_gui_dialog(self):
        try:
            return bool(hasattr(Gui, "Control") and Gui.Control.activeDialog())
        except Exception:
            return False

    def accept(self, defer=None):
        self._prune_dead_previews()
        self._flush_pending_removals()
        if self._nothing_to_make():
            self._tell_nothing_to_make()
            return False

        if getattr(self, "_accept_finalizing", False):
            return True
        self._accept_finalizing = True

        if defer is None:
            defer = self._is_active_gui_dialog() and self._needs_first_custom_import()

        App.Console.PrintMessage(translate("MaxProFrame", "Accepting CreateProfile\n"))

        param = get_param_group(writable=True)
        param.SetString("Default Profile Material", self.form_proxy.combo_material.currentText())
        param.SetString("Default Profile Family", self.form_proxy.combo_family.currentText())
        param.SetString("Default Profile Size", self.form_proxy.combo_size.currentText())

        param.SetBool("Default Sketch in Name", self.form_proxy.cb_sketch_in_name.isChecked())
        param.SetBool("Default Family in Name", self.form_proxy.cb_family_in_name.isChecked())
        param.SetBool("Default Size in Name", self.form_proxy.cb_size_in_name.isChecked())
        param.SetBool("Default Prefix Profile in Name", self.form_proxy.cb_prefix_profile_in_name.isChecked())

        param.SetBool("Default Make Fillet", self.form_proxy.cb_make_fillet.isChecked())
        param.SetBool("Default Mirror Horizontally", self.form_proxy.cb_mirror_h.isChecked())
        param.SetBool("Default Mirror Vertically", self.form_proxy.cb_mirror_v.isChecked())
        param.SetBool("Default Pre Extend", self.form_proxy.cb_pre_extend.isChecked())
        param.SetBool("Default One Piece", self._one_piece)
        param.SetBool("Default Profiles In Part", self.form_proxy.rb_profiles_in_part.isChecked())

        ax, ay = self.get_anchor()
        param.SetInt("Default AnchorX", ax)
        param.SetInt("Default AnchorY", ay)
        param.SetString("Default RotationAngle", self.form_proxy.combo_rotation.currentText())
        param.SetBool("Default Centered Bevel", self.form_proxy.cb_combined_bevel.isChecked())

        param.RemBool("Default Reverse Attachement")

        if defer:
            self._accept_finalizing = True
            self._saved_anchor = (ax, ay)
            self._saved_rotation = self.get_rotation()
            self._saved_selection = self._path_selections()
            self._saved_form_proxy = _SnapshotFormProxy(self.form_proxy)
            self.clean()
            QtCore.QTimer.singleShot(0, self._finalize_accept)
            return True

        self.clean()
        return self._finalize_accept()

    def _finalize_accept(self):
        if getattr(self, "_reject_called", False):
            self._accept_finalizing = False
            return False

        if hasattr(self, "_saved_form_proxy") and self._saved_form_proxy is not None:
            self.form_proxy = self._saved_form_proxy

        target_doc = getattr(self, "_target_doc", None) or App.ActiveDocument
        if target_doc is None:
            self._accept_finalizing = False
            return False
        if hasattr(App, "listDocuments") and target_doc.Name not in App.listDocuments():
            self._accept_finalizing = False
            return False

        try:
            self._prune_dead_previews()
            self.proceed()

            if hasattr(self, "_session_imported_sketches"):
                self._session_imported_sketches.clear()

            for o in self._objects.values():
                if getattr(o, "ViewObject", None) is not None:
                    o.ViewObject.Transparency = 0
                    o.ViewObject.ShapeColor = PROFILE_COLOR

            target_doc.commitTransaction()
            target_doc.recompute()
            return True
        except Exception as err:
            # FreeCAD has already closed the panel of a deferred OK; otherwise it keeps it open.
            panel_open = self._saved_form_proxy is None
            tell(self._creation_error(err), self.label_errors if panel_open else None)

            if target_doc is not None and (not hasattr(App, "listDocuments") or target_doc.Name in App.listDocuments()):
                try:
                    target_doc.abortTransaction()
                except Exception:
                    pass

            if hasattr(self, "_session_imported_sketches"):
                for doc_name, sk_name in list(self._session_imported_sketches):
                    doc = App.getDocument(doc_name) if hasattr(App, "getDocument") else None
                    if doc is None and hasattr(App, "listDocuments") and doc_name in App.listDocuments():
                        doc = App.listDocuments()[doc_name]
                    if doc is not None and hasattr(doc, "getObject") and doc.getObject(sk_name) is not None:
                        try:
                            doc.removeObject(sk_name)
                        except Exception:
                            pass
                self._session_imported_sketches.clear()

            for o in list(self._objects.values()):
                if o is not None:
                    try:
                        doc = getattr(o, "Document", None) or target_doc
                        if doc is not None and hasattr(doc, "removeObject") and hasattr(o, "Name"):
                            doc.removeObject(o.Name)
                    except Exception:
                        pass
            self._objects.clear()
            if panel_open:
                self._resume(target_doc)
            return False
        finally:
            self._accept_finalizing = False

    @staticmethod
    def _creation_error(err):
        return f"{translate('MaxProFrame', 'Failed to create profile')}: {err}"

    def _resume(self, target_doc):
        """Keep the open panel working after an OK that failed: clean() stopped it, and its transaction is undone."""
        self._creation_failed = True
        self._part_moves.clear()
        self._placed_in_part = False
        self._profile_container = None
        target_doc.openTransaction("Add Profile")
        self._preview_closed = False
        Gui.Selection.addObserver(self)
        App.addDocumentObserver(self)

    def clean(self):
        self._preview_closed = True
        self._stop_observing()
        self._release_layout_item_wrappers()
        self._restore_preview_highlight()
        if hasattr(Gui, "Selection"):
            try:
                Gui.Selection.removeObserver(self)
            except Exception:
                pass
            try:
                Gui.Selection.removeSelectionGate()
            except Exception:
                pass

    def _form_gone(self, *args):
        # Closed without OK or Cancel (another dialog took the task view): stop listening and
        # drop the previews, so they are not committed into the project. Widgets are gone here.
        if self._preview_closed or self._reject_called:
            return
        self._preview_closed = True
        self._stop_observing()
        self._pending_removals.clear()
        self._preview_highlights = {}
        if hasattr(Gui, "Selection"):
            try:
                Gui.Selection.removeObserver(self)
            except Exception:
                pass
        target_doc = getattr(self, "_target_doc", None)
        try:
            # Only the panel's own transaction is rolled back.
            if target_doc.HasPendingTransaction and target_doc.UndoNames[:1] == ["Add Profile"]:
                target_doc.abortTransaction()
        except Exception:
            pass
        self._prune_dead_previews()
        for preview in self._objects.values():
            try:
                preview.Document.removeObject(preview.Name)
            except Exception:
                pass
        self._objects.clear()
        self._clean_unreferenced_session_sources()

    @staticmethod
    def _has_live_referrer(doc, target):
        # Referrers may live in other open documents (cross-document App::Link).
        documents = list(App.listDocuments().values()) if hasattr(App, "listDocuments") else []
        if doc is not None and doc not in documents:
            documents.append(doc)
        live_objects = [obj for document in documents for obj in (getattr(document, "Objects", []) or [])]
        for obj in live_objects:
            if obj is target:
                continue
            try:
                if target in obj.OutList:
                    return True
            except Exception:
                pass
        return False

    def _clean_unreferenced_session_sources(self):
        if not hasattr(self, "_session_imported_sketches") or not self._session_imported_sketches:
            return

        active_referenced_names = set()
        for prof in self._objects.values():
            if prof is None:
                continue
            cp = getattr(prof, "CustomProfile", None)
            if cp is not None and hasattr(cp, "Name"):
                active_referenced_names.add(cp.Name)

        to_remove = []
        for doc_name, sk_name in list(self._session_imported_sketches):
            doc = App.getDocument(doc_name) if hasattr(App, "getDocument") else None
            if doc is None and doc_name in App.listDocuments():
                doc = App.listDocuments()[doc_name]
            if doc is None:
                to_remove.append((doc_name, sk_name))
                continue

            sk_obj = doc.getObject(sk_name)
            if sk_obj is None:
                to_remove.append((doc_name, sk_name))
                continue

            if sk_name in active_referenced_names:
                continue

            # Never read sk_obj.InList: right after a preview removal it can still
            # hold a dangling native pointer and crash FreeCAD. Scan live objects.
            if self._has_live_referrer(doc, sk_obj):
                continue

            try:
                doc.removeObject(sk_name)
            except Exception:
                pass
            to_remove.append((doc_name, sk_name))

        for item in to_remove:
            self._session_imported_sketches.discard(item)

    @_guard_reconciliation
    def proceed(self):
        if getattr(self, "_initializing", False):
            return
        try:
            self._make_previews()
        except Exception as err:
            if self._creation_failed and not self._accept_finalizing:
                self.label_errors.setText(self._creation_error(err))
            raise
        self._creation_failed = False
        if not self._preview_closed:
            self._refresh_edge_editor()

    def _make_previews(self):
        self._prune_dead_previews()
        self._restore_preview_highlight()
        seen_profiles = []

        selection_list = self._path_selections()
        removed_any = self._drop_regrouped_previews(selection_list)

        p_name, _ = self._profile_names(None)

        in_part = self.form_proxy.rb_profiles_in_part.isChecked()
        if not in_part and self._placed_in_part:
            self._place_previews_in_place()

        if len(selection_list):
            # elif self.form_proxy.rb_profiles_in_group.isChecked(): # not working
            #     container = App.activeDocument().addObject('App::DocumentObjectGroup','Group')

            # creates profiles
            for sketch_sel in selection_list:
                edges = self._selection_edges(sketch_sel)
                if not edges:
                    # Ignored selections are neither moved nor profiled.
                    continue
                container = self._part_for_source(sketch_sel.Object) if in_part else None
                # move the sketch (or the Body that owns it) inside the container
                member = self._part_member(sketch_sel.Object)
                if container and member not in container.Group:
                    # Switching back to In place returns the member to this group (None: root).
                    self._part_moves.setdefault(member, member.getParentGroup())
                    container.addObject(member)
                if container:
                    self._placed_in_part = True

                for key in self._profile_keys(sketch_sel.Object, edges)[0]:
                    with self._section_for_edge(key):
                        edge_name, _ = self._profile_names(sketch_sel.Object)
                        k = self.create_or_update_profile(*key, edge_name)
                    if container and self._objects[k] not in container.Group:
                        # Existing previews must follow paths moved into the session Part.
                        container.addObject(self._objects[k])
                        self._objects[k].touch()
                    seen_profiles.append(k)

        elif self.form_proxy.sb_length.value() > 0:
            k = self.create_or_update_profile(None, None, p_name)
            seen_profiles.append(k)

        for k in list(self._objects.keys()):
            if k in seen_profiles:
                preview = self._objects[k]
                if "Touched" in preview.State or not preview.isValid():
                    preview.recompute()
                    if preview.isValid():
                        # Recomputed on its own it stays touched, and each later recompute would make it again.
                        preview.purgeTouched()

            else:
                removed_any = self._remove_preview(k) or removed_any

        if removed_any:
            target_doc = getattr(self, "_target_doc", None) or App.ActiveDocument
            if target_doc is not None and hasattr(target_doc, "recompute"):
                try:
                    target_doc.recompute()
                except Exception:
                    pass

        self._clean_unreferenced_session_sources()

    def _remove_preview(self, key):
        """Delete the preview of ``key``; whether its document let it go."""
        preview = self._objects.pop(key)
        doc = getattr(preview, "Document", None) or getattr(self, "_target_doc", None) or App.ActiveDocument
        try:
            doc.removeObject(preview.Name)
        except Exception:
            return False
        return True

    def _drop_regrouped_previews(self, selections):
        """Delete the previews whose edges now belong to other pieces, before those take their names and numbers, and
        those whose edge is now attached in another way: picking a bend turns the straight edges next to it."""
        keys = [key for item in selections for key in self._profile_keys(item.Object, self._selection_edges(item))[0]]
        taken = {edge for key in keys for edge in self._edges_of(key)}
        stale = [
            key
            for key, preview in self._objects.items()
            if (not self._made_as(preview, self._alone.get(key)) if key in keys else taken & set(self._edges_of(key)))
        ]
        removed = [self._remove_preview(key) for key in stale]
        return any(removed)

    @staticmethod
    def _made_as(preview, piece):
        """Whether there is a ``preview``, attached as ``piece``: that of an edge on its own, or None for several."""
        if preview is None:
            return False
        path = getattr(preview, "BendEdge", None)
        return piece is None or (preview.MapReversed, tuple(path[1]) if path else ()) == (piece.forward, piece.path)

    def _profile_names(self, sketch):
        """Internal Name and Label for a profile on the sketch path, from the current section.

        The Name is permanent in FreeCAD, so it never carries the size; the Label does and follows it.
        """
        proxy = self.form_proxy
        name = "Profile_" if proxy.cb_prefix_profile_in_name.isChecked() else ""
        if sketch is not None and proxy.cb_sketch_in_name.isChecked() and len(self._path_selections()) == 1:
            name += sketch.Name + "_"
        if proxy.cb_family_in_name.isChecked():
            name += proxy.combo_family.currentText().replace(" ", "_") + "_"
        label = name
        if proxy.cb_size_in_name.isChecked():
            label += proxy.combo_size.currentText() + "_"
        return name + "000", label + "000"

    def _sync_profile_label(self, profile, sketch):
        _, label = self._profile_names(sketch)
        # Keep the current number; FreeCAD renumbers a label that is already taken.
        if not self.has_name_prefix(profile.Label, label):
            profile.Label = label

    def has_name_prefix(self, internal_name, target_str):
        pattern = r"\d+$"

        prefix_obj = re.sub(pattern, "", internal_name)
        prefix_target = re.sub(pattern, "", target_str)

        return prefix_obj == prefix_target

    def create_or_update_profile(self, sketch, edge, name):
        key = (sketch, edge)

        if key in self._objects:
            o = self._objects[key]
            if sketch is not None:
                pass  # Existing edge previews already hold their authoritative state.
            elif self.has_name_prefix(o.Name, name):
                self.update_profile(o)

            else:
                # Create the new profile first BEFORE removing the old one!
                # If creating the new profile fails, the old preview object is preserved.
                new_o = self.make_profile(sketch, edge, name)
                doc = getattr(o, "Document", None) or getattr(self, "_target_doc", None) or App.ActiveDocument
                try:
                    doc.removeObject(o.Name)
                except Exception:
                    pass
                self._objects[key] = new_o

        else:
            o = self.make_profile(sketch, edge, name)
            self._objects[key] = o

        self._sync_profile_label(self._objects[key], sketch)
        return key

    def _part_member(self, source):
        """Object a Part must hold to contain the source: the source, or the Body that owns it."""
        parent = source.getParentGeoFeatureGroup() if hasattr(source, "getParentGeoFeatureGroup") else None
        if parent is not None and not parent.isDerivedFrom("App::Part"):
            # Moving a sketch out of its Body empties the Body's shape; move the whole Body instead.
            return parent
        return source

    def _part_for_source(self, source):
        """Part that receives a source and its profiles: the one already holding it, else one per session."""
        member = self._part_member(source)
        parent = member.getParentGeoFeatureGroup() if hasattr(member, "getParentGeoFeatureGroup") else None
        if parent is not None and parent.isDerivedFrom("App::Part"):
            # Later sessions add to the same component instead of splitting it across new Parts.
            return parent
        target_doc = self._profile_target_document()
        container = getattr(self, "_profile_container", None)
        if container is None or target_doc.getObject(container.Name) != container:
            container = target_doc.addObject("App::Part", "Part")
            self._profile_container = container
        return container

    def _place_beside_source(self, profile, source):
        """In place: a profile joins its source's own group, or the nearest enclosing group that accepts it."""
        place_beside_source(profile, source)

    @_guard_reconciliation
    def _place_previews_in_place(self):
        """Undo Create a Part: moved sources return to their groups, previews sit beside their sources."""
        for member, group in self._part_moves.items():
            holder = member.getParentGeoFeatureGroup()
            if holder is not None:
                holder.removeObject(member)
            if group is not None:
                group.addObject(member)
        self._part_moves.clear()
        for (source, _edge), preview in self._objects.items():
            if source is None:
                continue
            holder = preview.getParentGeoFeatureGroup()
            if holder is not None:
                holder.removeObject(preview)
            self._place_beside_source(preview, source)
            preview.touch()
        container = getattr(self, "_profile_container", None)
        target_doc = self._profile_target_document()
        # Only the Part this session created is removed; reused Parts are never deleted.
        if container is not None and target_doc.getObject(container.Name) == container and not container.Group:
            target_doc.removeObject(container.Name)
            self._profile_container = None
        self._placed_in_part = False

    @_guard_reconciliation
    def make_profile(self, sketch, edge, name):
        material_name = self.form_proxy.combo_material.currentText()
        selected_family = self.form_proxy.combo_family.currentText()
        family_data = (
            self.profiles.get(material_name, {}).get(selected_family)
            if hasattr(self, "profiles") and self.profiles
            else None
        )
        canonical_family = get_canonical_family(selected_family, family_data)

        # Validate and resolve/import custom section sketch BEFORE creating profile object
        custom_profile_sketch = None
        if canonical_family == "Custom Profile":
            size_name = self.form_proxy.combo_size.currentText()
            size_data = family_data.get("sizes", {}).get(size_name, {}) if isinstance(family_data, dict) else {}
            folder_root = self.library_manager._get_registered_folder(material_name)
            asset_path = size_data.get("asset_path")
            object_name = size_data.get("object_name", "Section")
            asset_id = size_data.get("asset_id", "")
            if folder_root and asset_path:
                target_doc = self._profile_target_document(sketch)
                pre_sketch_names = {
                    obj.Name
                    for obj in getattr(target_doc, "Objects", [])
                    if hasattr(obj, "isDerivedFrom") and obj.isDerivedFrom("Sketcher::SketchObject")
                }
                custom_profile_sketch = get_or_import_section_sketch(
                    library_root=folder_root,
                    asset_path=asset_path,
                    object_name=object_name,
                    target_doc=target_doc,
                    asset_id=asset_id,
                    profile_code=size_name,
                )
                if custom_profile_sketch is not None and custom_profile_sketch.Name not in pre_sketch_names:
                    if hasattr(self, "_session_imported_sketches"):
                        self._session_imported_sketches.add((target_doc.Name, custom_profile_sketch.Name))

        props = self._get_properties_for_edge(sketch, edge)
        form = self.form_proxy
        dims = {
            "width": form.sb_width.value(),
            "height": form.sb_height.value(),
            "thickness": form.sb_main_thickness.value(),
            "flange_thickness": form.sb_flange_thickness.value(),
            "radius1": form.sb_radius1.value(),
            "radius2": form.sb_radius2.value(),
            "weight": form.sb_weight.value(),
        }
        if canonical_family == "C" and hasattr(form, "sb_lip_length"):
            dims["lip_length"] = form.sb_lip_length.value()

        obj = build_profile(
            self._profile_target_document(sketch),
            name,
            sketch,
            self._alone.get((sketch, edge), edge),
            material=material_name,
            family=canonical_family,
            catalog_family=selected_family,
            size=form.combo_size.currentText(),
            dims=dims,
            make_fillet=form.cb_make_fillet.isChecked(),
            anchor=props.get("anchor", self.get_anchor()),
            rotation=props.get("rotation", self.get_rotation()),
            offset_x=props.get("offset_x", form.sb_offset_x.value()),
            offset_y=props.get("offset_y", form.sb_offset_y.value()),
            mirror_h=props.get("mirror_h", form.cb_mirror_h.isChecked()),
            mirror_v=props.get("mirror_v", form.cb_mirror_v.isChecked()),
            pre_extend=props.get("pre_extend", form.cb_pre_extend.isChecked()),
            bend_k_factor=props.get("bend_k_factor", NOMINAL_K),
            combined_bevel=form.cb_combined_bevel.isChecked(),
            length=form.sb_length.value(),
            unit_price=form.sb_unitprice.value(),
            custom_profile=custom_profile_sketch if canonical_family == "Custom Profile" else None,
        )
        # Previews stay see-through and green until the panel is accepted.
        if getattr(obj, "ViewObject", None) is not None:
            obj.ViewObject.Transparency = 80
            obj.ViewObject.ShapeColor = (0.0, 0.8, 0.0)
        return obj

    def _selection_signature(self):
        if not hasattr(Gui, "Selection"):
            return ()
        return tuple((s.ObjectName, tuple(s.SubElementNames)) for s in Gui.Selection.getSelectionEx())

    def _selection_changed(self):
        if self._pending_removals and not self._mutation_depth:
            return
        if self._mutation_depth:
            self._selection_pending = True
            return
        if (
            getattr(self, "_initializing", False)
            or self._rendering_thumbnail
            or self._reject_called
            or self._accept_finalizing
            or self._preview_closed
        ):
            return
        self.update_selection()
        # Reconcile paths without treating the newly active row as an edit.
        self.proceed()

    def _canvas_pick(self, doc, obj, sub, removed=False):
        if (
            self._mutation_depth
            or self._initializing
            or self._rendering_thumbnail
            or self._reject_called
            or self._accept_finalizing
            or self._preview_closed
        ):
            self._selection_changed()
            return
        document = App.getDocument(doc)
        # Observers receive the object name, but legacy callers pass the object itself.
        source = document.getObject(getattr(obj, "Name", obj)) if document else None
        if source is None:
            self._selection_changed()
            return
        preview_key = next((key for key, preview in self._objects.items() if preview == source), None)
        selection = SimpleNamespace(Object=source, SubElementNames=[sub] if sub else [])
        picked = (
            self._edges_of(preview_key)
            if preview_key is not None
            else [(source, edge) for edge in self._selection_edges(selection)]
        )
        # A click on any edge of a bent piece is a click on the piece.
        keys = list(dict.fromkeys(self._key_of(edge) for edge in picked))
        ctrl = bool(QtWidgets.QApplication.keyboardModifiers() & QtCore.Qt.ControlModifier)
        if ctrl:
            # Never delete a selected object during FreeCAD's observer dispatch.
            token = object()
            for key in keys:
                self._excluded_edges.update(self._edges_of(key))
                self._pending_removals[key] = token
            QtCore.QTimer.singleShot(0, lambda: self._flush_pending_removals(token))
        elif not removed:
            for key in keys:
                self._pending_removals.pop(key, None)
                self._excluded_edges.difference_update(self._edges_of(key))
            self._selection_changed()
            if picked:
                self.edge_list_widget.select_edge(self._key_of(picked[-1]))
        else:
            self._selection_changed()

    def _flush_pending_removals(self, token=None):
        if self._reject_called or self._preview_closed:
            return
        keys = [key for key, pending in self._pending_removals.items() if token is None or pending is token]
        for key in keys:
            self._pending_removals.pop(key, None)
            if key in self._edge_properties:
                self._on_edge_removed(key)
        if keys:
            self._selection_changed()

    def addSelection(self, doc, obj, sub, other):
        self._canvas_pick(doc, obj, sub)

    def removeSelection(self, doc, obj, sub):
        self._canvas_pick(doc, obj, sub, removed=True)

    def clearSelection(self, other):
        self._selection_changed()

    @classmethod
    def _selection_edges(cls, selection):
        """The same path expansion is used by creation and its placement summary; curves other than circular arcs
        are left out."""
        return [edge for edge in cls._picked_edges(selection) if _followable(selection.Object, edge)]

    @classmethod
    def _curved_edges(cls, selection):
        """The picked edges a Profile cannot follow yet: curves other than open circular arcs."""
        return [edge for edge in cls._picked_edges(selection) if not _followable(selection.Object, edge)]

    @staticmethod
    def _picked_edges(selection):
        obj = selection.Object
        if _is_container(obj):
            return []
        shape = getattr(obj, "Shape", None)
        edges = [f"Edge{index + 1}" for index, _edge in enumerate(getattr(shape, "Edges", ()))]
        names = selection.SubElementNames
        if not names:
            # Only path-like objects stand for all their edges; solids need picked edges.
            return edges if _is_path_source(obj) else []
        # A filled sketch's GUI face can be generated for display and need not
        # exist in Shape.Faces. It denotes the entire sketch outline.
        if hasattr(obj, "isDerivedFrom") and obj.isDerivedFrom("Sketcher::SketchObject"):
            if any(re.fullmatch(r"Face[1-9][0-9]*", name) for name in names):
                return edges
        valid = set(edges)
        return list(dict.fromkeys(name for name in names if name in valid))

    def _current_selections(self):
        if self._saved_selection is not None:
            return self._saved_selection
        return Gui.Selection.getSelectionEx() if hasattr(Gui, "Selection") else []

    def _ignored_selections(self):
        """Whole objects that are not paths, such as Parts, Bodies or solids, contribute no edges."""
        previews = list(self._objects.values())
        ignored = [
            selection.Object
            for selection in self._current_selections()
            if not selection.SubElementNames
            and not _is_path_source(selection.Object)
            and not any(selection.Object == preview for preview in previews)
        ]
        return list(dict.fromkeys(ignored))

    def _has_path_edges(self):
        """Whether any selection contributes an edge; ignored containers and solids do not count."""
        return any(selection.SubElementNames for selection in self._path_selections())

    def _path_selections(self):
        """Canvas picks add paths; explicit removal forgets them."""
        selections = self._current_selections()
        paths = {}
        for obj, edge in (picked for key in self._edge_properties for picked in self._edges_of(key)):
            if (obj, edge) not in self._excluded_edges:
                paths.setdefault(obj, []).append(edge)
        for selection in selections:
            # Session previews are editing targets, never new path supports.
            if any(selection.Object == preview for preview in self._objects.values()):
                continue
            # A selected object without edges still counts as a selected path.
            paths.setdefault(selection.Object, [])
            for edge in self._selection_edges(selection):
                key = (selection.Object, edge)
                if key not in self._excluded_edges:
                    edges = paths.setdefault(selection.Object, [])
                    if edge not in edges:
                        edges.append(edge)
        return [SimpleNamespace(Object=obj, ObjectName=obj.Name, SubElementNames=edges) for obj, edges in paths.items()]

    def _update_placement_guidance(self):
        selections = self._path_selections()
        seen = set()
        details = []
        for selection in selections:
            edges = []
            for edge in self._selection_edges(selection):
                key = (selection.Object, edge)
                if key not in seen:
                    seen.add(key)
                    edges.append(edge)
            details.append((selection.ObjectName, edges))
        count = sum(len(edges) for _name, edges in details)
        if selections:
            source = "1 edge selected" if count == 1 else "%s edges selected"
            text = translate("MaxProFrame", source)
            if count != 1:
                text = text % count
            tooltip = "\n".join(f"{name}: {', '.join(edges)}" for name, edges in details)
        else:
            text = translate(
                "MaxProFrame", "Define a length" if self.form_proxy.sb_length.value() <= 0 else "Manual length"
            )
            tooltip = translate(
                "MaxProFrame", "Select edges or a whole object to use its edges, or enter a positive length."
            )
        lbl = getattr(self.form_proxy, "label_attach", None)
        if hasattr(lbl, "widget") and callable(lbl.widget):
            lbl = lbl.widget()
        if lbl is not None and hasattr(lbl, "setText"):
            lbl.setText(text)
        if lbl is not None and hasattr(lbl, "setToolTip"):
            lbl.setToolTip(tooltip)
        pieces = [self._profile_keys(selection.Object, edges) for selection, (_n, edges) in zip(selections, details)]
        if hasattr(self, "widget_piece_mode"):
            self.widget_piece_mode.setVisible(any(chained for _keys, _splits, chained in pieces))
        if hasattr(self, "label_ignored_selection"):
            ignored = self._ignored_selections()
            notice = translate("MaxProFrame", "Ignored %s: select a sketch, wire or specific edges.")
            lines = [notice % obj.Label for obj in ignored]
            curved = [
                f"{selection.Object.Label} {edge}"
                for selection in self._current_selections()
                for edge in self._curved_edges(selection)
            ]
            if curved:
                lines.append(translate("MaxProFrame", "Curved edges are skipped: %s") % ", ".join(curved))
            for kind, text in (
                ("corner", translate("MaxProFrame", "Split into separate pieces at sharp corners: %s")),
                (
                    "fork",
                    translate(
                        "MaxProFrame", "Split into separate pieces where more than one edge continues the path: %s"
                    ),
                ),
                ("near", translate("MaxProFrame", "Separate pieces where edges nearly meet or are nearly tangent: %s")),
            ):
                points = [
                    f"{selection.Object.Label} {' / '.join(split.names)}"
                    for selection, (_keys, splits, _chained) in zip(selections, pieces)
                    for split in splits
                    if split.kind == kind
                ]
                if points:
                    lines.append(text % ", ".join(points))
            self.label_ignored_selection.setText("\n".join(lines))
            self.label_ignored_selection.setVisible(bool(lines))
        self._list_pieces(key for keys, _splits, _chained in pieces for key in keys)

    def _list_pieces(self, keys):
        """Make ``keys`` the rows of the list, with the values and section of each: its own ones, or, when the edges are
        grouped in other pieces now, those of a row that held one of its edges."""
        edges_list = []
        regrouped = False
        listed = list(self._edge_properties)
        for key in keys:
            edges_list.append((key, f"{_edge_caption(key[1])} ({key[0].Label})"))
            if key not in self._edge_properties:
                # Edges that were in other pieces keep their values: those of the row being edited, else of the first
                # row. New ones take those of the row being edited.
                edges = self._edges_of(key)
                sources = [old for old in listed if any(edge in edges for edge in self._edges_of(old))]
                regrouped = regrouped or bool(sources)
                active = self._active_edge_key
                origin = active if active in sources or not sources else sources[0]
                self._edge_sections[key] = (
                    dict(self._edge_sections[origin]) if origin in self._edge_sections else self._snapshot_section()
                )
                self._edge_properties[key] = (
                    dict(self._edge_properties[origin])
                    if origin in self._edge_properties
                    else {
                        "rotation": self.get_rotation(),
                        "anchor": self.get_anchor(),
                        "mirror_h": self.form_proxy.cb_mirror_h.isChecked(),
                        "mirror_v": self.form_proxy.cb_mirror_v.isChecked(),
                        "pre_extend": self.form_proxy.cb_pre_extend.isChecked(),
                        "offset_x": self.form_proxy.sb_offset_x.value(),
                        "offset_y": self.form_proxy.sb_offset_y.value(),
                    }
                )
                if not sources:
                    # Never that of another piece: it would cut this one wrong without a word.
                    self._edge_properties[key]["bend_k_factor"] = NOMINAL_K

        valid_keys = {k for k, _ in edges_list}
        for k in list(self._edge_properties.keys()):
            if k not in valid_keys:
                del self._edge_properties[k]
                self._edge_sections.pop(k, None)

        if hasattr(self, "edge_list_widget"):
            if regrouped:
                # In the order of the rows, which the next refresh reads the paths in.
                self._edge_properties = {key: self._edge_properties[key] for key, _ in edges_list}
                self._relist_rows(edges_list)
            else:
                self.edge_list_widget.set_edges(edges_list)
            if any(isinstance(key[1], Piece) for key in valid_keys):
                self._caption_piece_rows()
            self._active_edge_key = self.edge_list_widget.get_selected_edge()
        self._refresh_selection_presentation()
        self._refresh_edge_editor()

    def _relist_rows(self, edges_list):
        """List the regrouped pieces; the rows with an edge of a selected one stay selected."""
        rows = self.edge_list_widget
        current = rows.get_selected_edge()
        selected = {edge for key in rows.get_selected_edges() for edge in self._edges_of(key)}
        blocked = rows.list_widget.blockSignals(True)
        try:
            # set_edges keeps the rows it has and adds the new ones at the end: emptied first, they take the new order.
            rows.set_edges([])
            rows.set_edges(edges_list)
            if current is not None:
                rows.select_edge(self._key_of(self._edges_of(current)[0]))
            for index in range(rows.list_widget.count()):
                item = rows.list_widget.item(index)
                item.setSelected(not selected.isdisjoint(self._edges_of(item.data(QtCore.Qt.UserRole))))
        finally:
            rows.list_widget.blockSignals(blocked)

    def _caption_piece_rows(self):
        """The list title counts edges, not rows, and the button of a bent piece removes the piece."""
        rows = self.edge_list_widget
        count = sum(len(self._edges_of(key)) for key in self._edge_properties)
        rows.lbl_title.setText(f"{translate('MaxProFrame', 'Selected edges')} ({count}):")
        for index in range(rows.list_widget.count()):
            item = rows.list_widget.item(index)
            if isinstance(item.data(QtCore.Qt.UserRole)[1], Piece):
                button = rows.list_widget.itemWidget(item).btn_remove
                button.setToolTip(translate("MaxProFrame", "Remove piece"))

    def update_selection(self):
        if self._rendering_thumbnail:
            return
        self._prune_dead_previews()
        selection_list = self._path_selections()
        self.form_proxy.sb_length.setEnabled(not selection_list)
        if selection_list:
            updating = self._updating_controls
            self._updating_controls = True
            try:
                self.form_proxy.sb_length.setValue(0.0)
            finally:
                self._updating_controls = updating
        self._update_placement_guidance()


class CreateProfilesCommand:
    """Create Profiles with standards dimensions"""

    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONPATH, "warehouse_profiles.svg"),
            "CmdType": "AlterDoc",
            "MenuText": QT_TRANSLATE_NOOP("MaxProFrame_CreateProfiles", "Create Profile"),
            "Accel": "M, P",
            "ToolTip": QT_TRANSLATE_NOOP(
                "MaxProFrame_CreateProfiles",
                "Create new profiles from edges",
            ),
        }

    def Activated(self):
        """Do something here"""
        panel = CreateProfileTaskPanel()

        Gui.Selection.addObserver(panel)

        Gui.Control.showDialog(panel)

    def IsActive(self):
        """Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional."""
        return App.ActiveDocument is not None


if hasattr(Gui, "addCommand"):
    add_command("MaxProFrame_CreateProfiles", CreateProfilesCommand())
