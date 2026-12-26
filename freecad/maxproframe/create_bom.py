import itertools
import math
import re
from collections import defaultdict
from itertools import groupby

import Assembly
import FreeCAD
import Part
from PySide import QtCore

from freecad.maxproframe._utils import (
    folded_into_bar,
    is_extrudedcutout,
    is_foldedbar,
    is_fusion,
    is_group,
    is_link,
    is_part,
    is_part_or_part_design,
    is_pattern_link,
    is_profile,
    is_trimmedbody,
    is_unfoldedbar,
    resolve_object,
)
from freecad.maxproframe.best_fit import CutPart, best_fit_decreasing
from freecad.maxproframe.cut_ends import ONE_SQUARE, PARALLELOGRAM, TRAPEZOID, cut_ends
from freecad.maxproframe.ff_tools import QT_TRANSLATE_NOOP, translate
from freecad.maxproframe.populate_ids import (
    bent_shape,
    int_to_letters,
    letters_to_int,
    same_bends,
    warn_if_in_error,
)

# The marks the angle and Ends columns print, with what they mean (translated when written).
LEGEND = (
    (
        "<",
        QT_TRANSLATE_NOOP(
            "MaxProFrame", "45.0 <80: the angle is seen on the 80 mm faces of the profile (the cut runs across the 80)"
        ),
    ),
    ("+", QT_TRANSLATE_NOOP("MaxProFrame", "Compound cut: the angle seen on each face")),
    (
        TRAPEZOID,
        QT_TRANSLATE_NOOP("MaxProFrame", "Ends: both ends tilted on the same face in opposite directions (trapezoid)"),
    ),
    (
        PARALLELOGRAM,
        QT_TRANSLATE_NOOP("MaxProFrame", "Ends: both ends tilted on the same face the same way (parallelogram)"),
    ),
    (ONE_SQUARE, QT_TRANSLATE_NOOP("MaxProFrame", "Ends: one end square, the other tilted on one face")),
    (
        "@",
        QT_TRANSLATE_NOOP(
            "MaxProFrame",
            "Angle of a TrimmedProfile whose end is not one flat cut -> check length, angles and cut direction",
        ),
    ),
    ("P", QT_TRANSLATE_NOOP("MaxProFrame", "Perfect Cut, you have to notch it !")),
    (
        "*",
        QT_TRANSLATE_NOOP(
            "MaxProFrame", "Angles 1 and 2 are rotated 90° along the edge (end that is not one flat cut)"
        ),
    ),
    ("?", QT_TRANSLATE_NOOP("MaxProFrame", "Can't compute the angle, do it yourself !")),
)
# The column of a list with bent pieces, after the last one, and its mark in the legend.
BENDS = QT_TRANSLATE_NOOP("MaxProFrame", "Bends")
BENDS_LEGEND = (
    "R",
    QT_TRANSLATE_NOOP(
        "MaxProFrame", "Bends: radius on the neutral axis (mm) and angle of each bend, from one end to the other"
    ),
)
BOM_BENDS, CUT_LIST_BENDS = "O", "I"
# A cell of that column (``bends_text``), with the decimal separator of any language.
BENDS_TEXT = re.compile(r"R\d+\D\d \d+\D\d°( / R\d+\D\d \d+\D\d°)*")
# Sort value of an angle without a number ("@ P", "?"): above every negated number, so it comes last.
NO_NUMBER = math.inf


def bends_text(shape):
    """The bends of a piece of ``bent_shape`` ``shape``, in order: ``R100.0 90.0° / R150.0 45.0°``.

    Empty when it is not bent; those of its last valid recompute when it is in error.
    """
    bends = () if shape is None else shape.bends
    return " / ".join(f"R{radius:.1f} {angle:.1f}°" for radius, angle in bends)


def traverse_assembly(profiles_data, links_data, obj, parent="", full_parent_path=False):
    p = {}
    if is_fusion(obj):
        for child in obj.Shapes:
            traverse_assembly(
                profiles_data,
                links_data,
                child,
                parent=(f"{parent} / " if full_parent_path else "") + obj.Label,
                full_parent_path=full_parent_path,
            )

    elif is_group(obj):
        for child in obj.Group:
            traverse_assembly(
                profiles_data,
                links_data,
                child,
                parent=(f"{parent} / " if full_parent_path else "") + obj.Label,
                full_parent_path=full_parent_path,
            )

    elif is_part(obj):
        for child in obj.Group:
            # TODO: Fix this ugly way to find children
            # I didn't find another way when into a Part
            # It makes it mandatory to have visible object when generating BOM
            if child.getParentGroup() in (obj, None) and child.Visibility:
                traverse_assembly(
                    profiles_data,
                    links_data,
                    child,
                    parent=(f"{parent} / " if full_parent_path else "") + obj.Label,
                    full_parent_path=full_parent_path,
                )

    elif is_pattern_link(obj):
        # A Profile Pattern copy: one more piece of what it copies, with its ID, under its own name.
        if obj.LinkedObject is not None:
            start = len(profiles_data)
            traverse_assembly(profiles_data, links_data, obj.LinkedObject, parent, full_parent_path)
            for row in profiles_data[start:]:
                row["label"] = obj.Label

    elif is_unfoldedbar(obj) or folded_into_bar(obj):
        # The straight bar and the pieces folded into a bar are that bar.
        pass

    elif is_foldedbar(obj):
        # One piece of its developed length, laser cut: no saw angles, its notches are its cutouts.
        from freecad.maxproframe.folded_bar import warn_if_longer_than_stock

        warn_if_longer_than_stock(obj)
        cat_fam = getattr(obj, "CatalogFamily", None)
        p["parent"] = parent
        p["ID"] = obj.PID
        p["label"] = obj.Label
        p["family"] = cat_fam if cat_fam else obj.Family
        p["size_name"] = obj.SizeName
        p["material"] = obj.Material
        p["length"] = f"{obj.DevelopedLength.Value:.1f}"
        p["cut_angle_1"], p["cut_angle_2"], p["ends"] = "", "", ""
        p["bent_shape"] = bent_shape(obj)
        warn_if_in_error(obj, p["bent_shape"])
        p["cutout"] = translate("MaxProFrame", "Yes")
        p["approx_weight"] = str(obj.ApproxWeight)
        p["price"] = str(obj.Price)
        p["quantity"] = "1"

        profiles_data.append(p)

    elif is_profile(obj) or is_trimmedbody(obj) or is_extrudedcutout(obj):
        p["parent"] = parent
        p["ID"] = obj.PID
        p["label"] = obj.Label
        if obj.CustomProfile:
            family_name = getattr(
                getattr(obj.CustomProfile, "LinkedObject", obj.CustomProfile), "Label", "CustomProfile"
            )
        else:
            cat_fam = getattr(obj, "CatalogFamily", None)
            family_name = cat_fam if cat_fam else getattr(obj, "Family", "N/A")
        p["family"] = family_name
        p["size_name"] = obj.SizeName
        p["material"] = obj.Material
        p["length"] = f"{obj.Length.Value:.1f}"
        p["cut_angle_1"], p["cut_angle_2"], p["ends"] = cut_ends(obj)
        p["bent_shape"] = bent_shape(obj)
        p["bends"] = bends_text(p["bent_shape"])
        warn_if_in_error(obj, p["bent_shape"])
        p["cutout"] = translate("MaxProFrame", "Yes") if obj.Cutout else ""
        p["approx_weight"] = str(obj.ApproxWeight)
        p["price"] = str(obj.Price)
        p["quantity"] = "1"

        profiles_data.append(p)

    elif is_link(obj):
        links_data.append(
            {
                "parent": parent,
                "ID": obj.PID,
                "label": obj.Label,
                "part": obj.LinkedObject.Label,
                "quantity": "1",
                "price": getattr(obj.LinkedObject, "Price", "N/A"),
            }
        )

    elif is_part_or_part_design(obj):
        links_data.append(
            {
                "parent": parent,
                "label": obj.Label,
                "part": obj.Label,
                "quantity": "1",
                "price": getattr(obj, "Price", "N/A"),
            }
        )


def bend_keys(profiles_data):
    """{id(row): (length, number)} of the rows ``profiles_data``: equal for the pieces bent alike (``same_bends``).

    The length is that of the first of them; a straight piece has its own, and number -1.
    """
    firsts, keys = [], {}
    for row in profiles_data:
        shape = row.get("bent_shape")
        if shape is None:
            keys[id(row)] = (row["length"], -1)
            continue
        number = next((i for i, first in enumerate(firsts) if same_bends(first["bent_shape"], shape)), len(firsts))
        if number == len(firsts):
            firsts.append(row)
        keys[id(row)] = (firsts[number]["length"], number)
    return keys


def group_profiles(profiles_data):
    bends = bend_keys(profiles_data)
    key_func = lambda x: (
        x["parent"],
        x["family"],
        round(float(bends[id(x)][0]), 1),
        x["material"],
        x["size_name"],
        # round(float(x["price"]), 1), # TODO: Workaround for Lenght problem
        x["cut_angle_1"],
        x["cut_angle_2"],
        x["ends"],
        x["cutout"],
        bends[id(x)][1],
    )

    profiles_data_sorted = sorted(profiles_data, key=key_func)

    profiles_data_grouped = []

    for _k, group in groupby(profiles_data_sorted, key=key_func):
        group = list(group)
        g = group[0]
        d = {}

        d["parent"] = g["parent"]
        d["ID"] = ", ".join(dict.fromkeys(g["ID"] for g in group))
        d["label"] = ", ".join([g["label"] for g in group])
        d["family"] = g["family"]
        d["size_name"] = g["size_name"]
        d["material"] = g["material"]
        d["length"] = g["length"]
        d["cut_angle_1"] = g["cut_angle_1"]
        d["cut_angle_2"] = g["cut_angle_2"]
        d["ends"] = g["ends"]
        d["bends"] = g.get("bends", "")
        d["cutout"] = g["cutout"]
        d["approx_weight"] = g["approx_weight"]
        d["price"] = g["price"]
        d["quantity"] = len(group)

        profiles_data_grouped.append(d)

    return profiles_data_grouped


def group_links(links_data):
    out_list = []
    links_data_grouped = defaultdict(list)

    for lnk in links_data:
        key = (lnk["parent"], lnk["part"], lnk["price"])
        links_data_grouped[key].append(lnk)

    for k, group in links_data_grouped.items():
        ol = {}
        ol["parent"] = k[0]
        ol["ID"] = ", ".join(dict.fromkeys(g.get("ID", "") for g in group))
        ol["label"] = ", ".join([g["label"] for g in group])
        ol["part"] = k[1]
        ol["price"] = k[2]
        ol["quantity"] = len(group)

        out_list.append(ol)

    return out_list


def bends_column(spreadsheet, first, title_row):
    """The column of ``spreadsheet`` for the bends of a list: ``first``, or the next one the user left free.

    What a list written there before left is cleared: its bends with their title, and their legend row. They are told
    by what they are, whatever the language: another cell the user wrote is kept.
    """
    cells = defaultdict(list)
    for address in spreadsheet.getNonEmptyCells():
        letters, row = re.fullmatch(r"([A-Z]+)([0-9]+)", address).groups()
        cells[letters].append(int(row))

    def text(column, row):
        return spreadsheet.getContents(f"{column}{row}").removeprefix("'")

    for row in cells["A"]:
        if text("A", row) == BENDS_LEGEND[0] and text("A", row - 1) == LEGEND[-1][0]:
            spreadsheet.clear(f"A{row}")
            spreadsheet.clear(f"B{row}")
    first = letters_to_int(first)
    for column in cells:
        old = [row for row in cells[column] if BENDS_TEXT.fullmatch(text(column, row))]
        if letters_to_int(column) >= first and old:
            for row in (title_row, *old):
                spreadsheet.clear(f"{column}{row}")
            return column
    return next(column for column in map(int_to_letters, itertools.count(first)) if not cells[column])


def write_bends(spreadsheet, column, title_row, rows):
    """Write the bends of a list, the ``rows`` ({row number: bends}), under their title; nothing when none has any."""
    if any(rows.values()):
        spreadsheet.set(f"{column}{title_row}", translate("MaxProFrame", BENDS))
        for row, bends in rows.items():
            if bends:
                spreadsheet.set(f"{column}{row}", "'" + localized(bends))


def make_bom(
    profiles_data: "list[dict]",
    links_data: "list[dict]",
    bom_name: str = "BOM",
    spreadsheet: "FreeCAD.DocumentObject | str | None" = None,
    *,
    doc: "FreeCAD.Document | None" = None,
) -> "FreeCAD.DocumentObject":
    """Write the BOM rows of ``profiles_data`` and ``links_data`` (``traverse_assembly``, maybe grouped) and the legend.

    Into ``spreadsheet`` (a Spreadsheet::Sheet or its Name, rewritten from A1), else into a new sheet named
    ``bom_name`` in ``doc`` (by default the active document). Lengths are in mm, angles in degrees. Returns the sheet.
    No transaction, no recompute.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument

    if spreadsheet is None:
        spreadsheet = doc.addObject("Spreadsheet::Sheet", bom_name)
    else:
        spreadsheet = resolve_object(spreadsheet, doc)

    spreadsheet.set("A1", translate("MaxProFrame", "Profiles"))

    spreadsheet.set("A2", translate("MaxProFrame", "Parent"))
    spreadsheet.set("B2", translate("MaxProFrame", "ID"))
    spreadsheet.set("C2", translate("MaxProFrame", "Family"))
    spreadsheet.set("D2", translate("MaxProFrame", "SizeName"))
    spreadsheet.set("E2", translate("MaxProFrame", "Length"))
    spreadsheet.set("F2", translate("MaxProFrame", "CutAngle1"))
    spreadsheet.set("G2", translate("MaxProFrame", "CutAngle2"))
    spreadsheet.set("H2", translate("MaxProFrame", "Ends"))
    spreadsheet.set("I2", translate("MaxProFrame", "Drill/Cutout"))
    spreadsheet.set("J2", translate("MaxProFrame", "Quantity"))
    spreadsheet.set("K2", translate("MaxProFrame", "Material"))
    spreadsheet.set("L2", translate("MaxProFrame", "ApproxWeight"))
    spreadsheet.set("M2", translate("MaxProFrame", "Price/U"))
    spreadsheet.set("N2", translate("MaxProFrame", "Name"))

    row = 3
    bends = bends_column(spreadsheet, BOM_BENDS, 2)
    write_bends(spreadsheet, bends, 2, {row + i: prof.get("bends", "") for i, prof in enumerate(profiles_data)})

    for prof in profiles_data:
        spreadsheet.set("A" + str(row), prof["parent"])
        spreadsheet.set("B" + str(row), prof["ID"])
        spreadsheet.set("C" + str(row), prof["family"])
        spreadsheet.set("D" + str(row), prof["size_name"])
        spreadsheet.set("E" + str(row), prof["length"])
        spreadsheet.set("F" + str(row), "'" + localized(prof["cut_angle_1"]))
        spreadsheet.set("G" + str(row), "'" + localized(prof["cut_angle_2"]))
        spreadsheet.set("H" + str(row), "'" + prof["ends"])
        spreadsheet.set("I" + str(row), "'" + str(prof["cutout"]))
        spreadsheet.set("J" + str(row), str(prof["quantity"]))
        spreadsheet.set("K" + str(row), prof["material"])
        spreadsheet.set("L" + str(row), prof["approx_weight"])
        spreadsheet.set("M" + str(row), prof["price"])
        spreadsheet.set("N" + str(row), prof["label"])

        row += 1

    if len(links_data) > 0:
        row += 1
        spreadsheet.set("A" + str(row), translate("MaxProFrame", "Parts"))
        row += 1
        spreadsheet.set("A" + str(row), translate("MaxProFrame", "Parent"))
        spreadsheet.set("B" + str(row), translate("MaxProFrame", "ID"))
        spreadsheet.set("C" + str(row), translate("MaxProFrame", "Part/Type"))
        spreadsheet.set("D" + str(row), translate("MaxProFrame", "Price/U"))
        spreadsheet.set("E" + str(row), translate("MaxProFrame", "Quantity"))
        spreadsheet.set("F" + str(row), translate("MaxProFrame", "Name"))
        row += 1

        for lnk in links_data:
            spreadsheet.set("A" + str(row), lnk["parent"])
            # A Part or PartDesign object has no ID.
            spreadsheet.set("B" + str(row), lnk.get("ID", ""))
            spreadsheet.set("C" + str(row), lnk["part"])
            spreadsheet.set("D" + str(row), str(lnk["price"]))
            spreadsheet.set("E" + str(row), str(lnk["quantity"]))
            spreadsheet.set("F" + str(row), lnk["label"])

            row += 1

    write_legend(spreadsheet, row + 2, any(prof.get("bends") for prof in profiles_data))
    return spreadsheet


def decimal_text(value):
    """``value`` with one decimal and the decimal separator of the FreeCAD language: 1442.0 or 1442,0."""
    locale = QtCore.QLocale()
    locale.setNumberOptions(QtCore.QLocale.OmitGroupSeparator)
    return locale.toString(float(value), "f", 1)


def localized(text):
    """``text`` with the decimal separator of the FreeCAD language in each number: 45.0 <80 or 45,0 <80."""
    point = QtCore.QLocale().decimalPoint()
    return re.sub(r"(?<=\d)\.(?=\d)", lambda _: point, str(text))


def larger_angle_first(prof):
    """Both cut angles of ``prof``, ordered by their leading number, larger first.

    An angle without number ("@ P", "?") goes last; equal numbers keep string order.
    """

    def key(angle):
        number = re.search(r"\d+(?:\.\d+)?", str(angle))
        return (-float(number.group()) if number else NO_NUMBER, str(angle))

    return tuple(sorted((prof["cut_angle_1"], prof["cut_angle_2"]), key=key))


def group_stock_parts(stock, bends):
    """(piece, quantity) of each set of identical pieces (ID, length, angles, ends, bends) of ``stock``.

    First seen first. A piece turned end for end is the same piece: angles are compared larger first.
    ``bends``: the ``bend_keys`` of its pieces.
    A piece without ID keeps its own row: nothing tells it is the same piece as another of its length and angles.
    """
    groups = {}
    for index, cut_part in enumerate(stock.parts):
        prof = cut_part.obj
        key = (prof["ID"] or index, *bends[id(prof)], *larger_angle_first(prof), prof["ends"])
        groups.setdefault(key, [prof, 0])[1] += 1
    return [tuple(group) for group in groups.values()]


def identical_bars(stocks):
    """(bar indexes, grouped pieces) of each cutting plan of ``stocks``, first seen first.

    Bars whose grouped pieces (ID, length, angles, ends, bends, quantity) are the same, in any order, share one plan.
    """
    bends = bend_keys([part.obj for stock in stocks for part in stock.parts])
    plans = {}
    for index, stock in enumerate(stocks):
        parts = group_stock_parts(stock, bends)
        rows = [(prof["ID"], *bends[id(prof)], *larger_angle_first(prof), prof["ends"], qty) for prof, qty in parts]
        plans.setdefault(tuple(sorted(rows)), ([], parts))[0].append(index)
    return list(plans.values())


def write_legend(spreadsheet, row, bent):
    """The Legend title at ``row``, then one row per mark; that of the bends when the list has ``bent`` pieces."""
    spreadsheet.set("A" + str(row), translate("MaxProFrame", "Legend"))
    for offset, (mark, text) in enumerate((*LEGEND, BENDS_LEGEND) if bent else LEGEND, start=1):
        spreadsheet.set("A" + str(row + offset), "'" + mark)
        spreadsheet.set("B" + str(row + offset), translate("MaxProFrame", text))


def make_cut_list(
    sorted_stocks: "dict[str, list]",
    cutlist_name: str = "CutList",
    spreadsheet: "FreeCAD.DocumentObject | str | None" = None,
    *,
    doc: "FreeCAD.Document | None" = None,
) -> "FreeCAD.DocumentObject":
    """Write the cutting plan ``sorted_stocks`` ({"<material>_<family>_<size>": bars of ``best_fit_decreasing``}).

    Into ``spreadsheet`` (a Spreadsheet::Sheet or its Name, rewritten from A1), else into a new sheet named
    ``cutlist_name`` in ``doc`` (by default the active document). Lengths are in mm, angles in degrees. Returns the
    sheet. No transaction, no recompute.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument

    if spreadsheet is None:
        spreadsheet = doc.addObject("Spreadsheet::Sheet", cutlist_name)
    else:
        spreadsheet = resolve_object(spreadsheet, doc)

    spreadsheet.set("A1", translate("MaxProFrame", "Material"))
    spreadsheet.set("B1", translate("MaxProFrame", "Stock"))
    spreadsheet.set("C1", translate("MaxProFrame", "CutPart ID"))
    spreadsheet.set("D1", translate("MaxProFrame", "Length"))
    spreadsheet.set("E1", translate("MaxProFrame", "CutAngle1"))
    spreadsheet.set("F1", translate("MaxProFrame", "CutAngle2"))
    spreadsheet.set("G1", translate("MaxProFrame", "Ends"))
    spreadsheet.set("H1", translate("MaxProFrame", "Quantity"))

    row = 2
    column, bends = bends_column(spreadsheet, CUT_LIST_BENDS, 1), {}

    for material, stocks in sorted_stocks.items():
        # Bars cut alike take one block, its title with the number of bars, Stock with their indexes.
        for bars, parts in identical_bars(stocks):
            stock = stocks[bars[0]]
            title = translate("MaxProFrame", "{} / used = {}, left = {}").format(
                material, decimal_text(stock.used), decimal_text(stock.left)
            )
            if len(bars) > 1:
                title += " " + translate("MaxProFrame", "×{} bars").format(len(bars))
            spreadsheet.set("A" + str(row), title)

            for prof, quantity in parts:
                cut_angle_1, cut_angle_2 = larger_angle_first(prof)
                spreadsheet.set("B" + str(row), ", ".join(map(str, bars)))
                spreadsheet.set("C" + str(row), prof["ID"])
                spreadsheet.set("D" + str(row), str(prof["length"]))
                spreadsheet.set("E" + str(row), "'" + localized(cut_angle_1))
                spreadsheet.set("F" + str(row), "'" + localized(cut_angle_2))
                spreadsheet.set("G" + str(row), "'" + prof["ends"])
                spreadsheet.set("H" + str(row), str(quantity))
                bends[row] = prof.get("bends", "")

                row += 1

        row += 1

    row += 1
    spreadsheet.set("A" + str(row), translate("MaxProFrame", "Stock statistics"))
    spreadsheet.set("B" + str(row), translate("MaxProFrame", "Length Used"))
    spreadsheet.set("C" + str(row), translate("MaxProFrame", "Stock Used"))
    spreadsheet.set("D" + str(row), translate("MaxProFrame", "Stock Count"))
    row += 1
    for stocks in sorted_stocks:
        spreadsheet.set("A" + str(row), stocks)
        spreadsheet.set("B" + str(row), f"{sum([s.used for s in sorted_stocks[stocks]])}")
        spreadsheet.set("C" + str(row), f"{sum([s.length for s in sorted_stocks[stocks]])}")
        spreadsheet.set("D" + str(row), f"{len(sorted_stocks[stocks])}")

        row += 1

    write_bends(spreadsheet, column, 1, bends)
    write_legend(spreadsheet, row + 1, any(bends.values()))
    return spreadsheet


def is_bom_source(obj):
    """Whether a BOM lists ``obj``: a piece or a link, or a group, Part or fusion holding them."""
    return (
        is_fusion(obj)
        or is_part(obj)
        or is_group(obj)
        or is_profile(obj)
        or is_trimmedbody(obj)
        or is_extrudedcutout(obj)
        or is_foldedbar(obj)
        or is_link(obj)
    )


def make_bom_from_objects(
    objects: "list[FreeCAD.DocumentObject | str]",
    *,
    name: "str | None" = None,
    full_parent_path: bool = False,
    include_links: bool = False,
    group: bool = False,
    cut_list: bool = False,
    stock_length: float = 6000.0,
    kerf: float = 1.0,
    bom_spreadsheet: "FreeCAD.DocumentObject | str | None" = None,
    cutlist_spreadsheet: "FreeCAD.DocumentObject | str | None" = None,
    doc: "FreeCAD.Document | None" = None,
) -> "tuple[FreeCAD.DocumentObject, FreeCAD.DocumentObject | None]":
    """The BOM of ``objects``, and their cut list when ``cut_list``, as the Create BOM command makes them.

    ``objects``: pieces (profiles, trims, cutouts, Folded Bars), links, and groups, Parts or fusions holding them;
    each an object or its Name in ``doc`` (by default the active document). ``name``: the BOM sheet name, by default
    "<label>_BOM" for one object, else "BOM"; the cut list is "<name>_CutList". ``full_parent_path``: the Parent
    column names every level. ``include_links``: list the links too. ``group``: one row per identical piece or link.
    ``stock_length`` and ``kerf`` (mm): the bars the cut list fits pieces in, and the saw cut. ``bom_spreadsheet`` and
    ``cutlist_spreadsheet``: existing sheets (or their Names) to rewrite instead of new ones.

    Returns (BOM sheet, cut list sheet or None). ValueError, before anything is written, for a Name in no object or an
    object a BOM cannot list. No transaction, no recompute.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument
    objects = [resolve_object(obj, doc) for obj in objects]
    wrong = [obj.Name for obj in objects if not is_bom_source(obj)]
    if wrong:
        raise ValueError(
            "Not a piece, group, Part or fusion: {}. A BOM lists profiles, trims, cutouts, Folded Bars and links, "
            "alone or in groups, Parts or fusions.".format(", ".join(wrong))
        )
    if bom_spreadsheet is not None:
        bom_spreadsheet = resolve_object(bom_spreadsheet, doc)
    if cutlist_spreadsheet is not None:
        cutlist_spreadsheet = resolve_object(cutlist_spreadsheet, doc)
    if not name:
        name = f"{objects[0].Label}_BOM" if len(objects) == 1 else "BOM"

    profiles_data = []
    links_data = []
    for obj in objects:
        traverse_assembly(profiles_data, links_data, obj, full_parent_path=full_parent_path)

    if group:
        bom_data = group_profiles(profiles_data)
        links_data = group_links(links_data)
    else:
        bom_data = profiles_data

    if not include_links:
        links_data = []

    bom = make_bom(bom_data, links_data, bom_name=name, spreadsheet=bom_spreadsheet, doc=doc)
    if not cut_list:
        return bom, None

    grouped_profiles = defaultdict(list)
    for p in profiles_data:
        grouped_profiles[(p["family"], p["material"], p["size_name"])].append(p)

    sorted_stocks = {}
    for k, members in grouped_profiles.items():
        parts = [CutPart(p["label"], float(p["length"]), kerf, p) for p in members]
        sorted_stocks[f"{k[1]}_{k[0]}_{k[2]}"] = best_fit_decreasing(stock_length, parts)

    return bom, make_cut_list(sorted_stocks, cutlist_name=name + "_CutList", spreadsheet=cutlist_spreadsheet, doc=doc)
