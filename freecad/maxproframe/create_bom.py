import math
import re
from collections import defaultdict, namedtuple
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
    PieceInError,
    bent_shape,
    int_to_letters,
    is_lost_link,
    letters_to_int,
    own_pid,
    same_bends,
    warn_if_in_error,
    warn_lost_link,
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
# Sort value of an angle without a number ("@ P", "?"): above every negated number, so it comes last.
NO_NUMBER = math.inf


# The units of a list: that of its lengths with its size in mm and its decimals, that of its weights with its size in kg.
ListUnits = namedtuple("ListUnits", "length mm decimals weight kg")
INCHES = ListUnits("in", 25.4, 4, "lb", 0.45359237)
FEET = ListUnits("ft", 304.8, 5, "lb", 0.45359237)
CENTIMETERS = ListUnits("cm", 10.0, 2, "kg", 1.0)
METERS = ListUnits("m", 1000.0, 4, "kg", 1.0)
# By unit schema of FreeCAD; the others show mm. One unit and decimals, also for feet and fractions: a list adds up.
SCHEMA_UNITS = {2: INCHES, 3: INCHES, 4: CENTIMETERS, 5: INCHES, 7: FEET, 9: METERS}


def user_list_units():
    """The ListUnits of the unit schema of the user; None where it shows mm."""
    return SCHEMA_UNITS.get(FreeCAD.Units.getSchema())


def length_number(value, units):
    """``value`` in mm as a list writes it in ``units`` (None: mm), with a decimal point."""
    return f"{value:.1f}" if units is None else f"{value / units.mm:.{units.decimals}f}"


def weight_number(text, units):
    """The weight ``text`` of a row, in kg, as a list writes it in ``units``."""
    return text if units is None or units.kg == 1.0 else f"{float(text) / units.kg:.3f}"


def titled(title, unit):
    """A column ``title`` with its ``unit``, when it has one."""
    return f"{title} ({unit})" if unit else title


def row_length(prof):
    """The length in mm of the row ``prof``: that of its piece, not the one rounded to group."""
    return prof.get("exact_length", float(prof["length"]))


# The hidden property of a sheet with the list written in it: {address: content}, as the sheet gives it back.
WRITTEN = "WrittenList"


def cell_position(address):
    """(row, column) of ``address``, from 1: (3, 2) for B3."""
    letters, row = re.fullmatch(r"([A-Z]+)([0-9]+)", address).groups()
    return int(row), letters_to_int(letters)


def joined_cells(sheet):
    """The addresses of ``sheet`` in merged cells or bound to other cells: they do not hold what is written in them."""
    ranges = []
    # Only the saved form of the cells tells the merged ones.
    for first, rows, columns in re.findall(
        r'<Cell address="([A-Z]+[0-9]+)"[^<]* rowSpan="([0-9]+)" colSpan="([0-9]+)"', sheet.cells.Content
    ):
        if (rows, columns) != ("1", "1"):
            row, column = cell_position(first)
            ranges.append(((row, column), (row + int(rows) - 1, column + int(columns) - 1)))
    for path, _ in sheet.ExpressionEngine:
        bound = re.fullmatch(r"\.?cells\.Bind\w*\.([A-Z]+[0-9]+)\.([A-Z]+[0-9]+)", path)
        if bound:
            ranges.append(tuple(map(cell_position, bound.groups())))
    return {
        f"{int_to_letters(column)}{row}"
        for (first_row, first_column), (last_row, last_column) in ranges
        for row in range(first_row, last_row + 1)
        for column in range(first_column, last_column + 1)
    }


def why_not_replaced(sheet, cells):
    """Why the list ``cells`` cannot go on ``sheet`` in the place of the one written there; None when it can."""
    contents = {address: sheet.getContents(address) for address in sheet.getNonEmptyCells()}
    # A sheet the user emptied has nothing to lose, whatever it remembers.
    written = getattr(sheet, WRITTEN, {}) if contents else {}
    if contents and WRITTEN not in sheet.PropertiesList:
        return translate("MaxProFrame", "it has cells and no record of a list made by MaxProFrame")
    for address in sorted(written, key=cell_position):
        if contents.get(address) != written[address]:
            return translate("MaxProFrame", "cell {} of its list was changed").format(address)
    joined = joined_cells(sheet)
    for address in sorted({*cells, *written}, key=cell_position):
        if address in joined:
            return translate("MaxProFrame", "cell {} is merged or bound to other cells").format(address)
        if address in contents and address not in written:
            return translate("MaxProFrame", "you wrote in cell {}, which the new list needs").format(address)
    return None


def write_list(sheet, cells, name):
    """Write the list ``cells`` ({address: text}) in the place of the one ``sheet`` has; returns the sheet written.

    ``cells`` has the blank ones too (text ""): what the user wrote there would read as data of a piece.

    A sheet remembers the list written in it. That list is replaced only while it is as it was written and nothing of
    the user is where the new one goes (``why_not_replaced``): its cells keep their format and alias, and every other
    cell stays. Else ``sheet`` is left as it is and the list goes to a new sheet called ``name``, with a warning.
    """
    reason = why_not_replaced(sheet, cells)
    cells = {address: text for address, text in cells.items() if text not in ("", "'")}
    if reason:
        kept = sheet
        sheet = kept.Document.addObject("Spreadsheet::Sheet", name)
        message = translate("MaxProFrame", "{} was kept as it is: {}. The new list is in {}.")
        FreeCAD.Console.PrintWarning(message.format(kept.Label, reason, sheet.Label) + "\n")
    if WRITTEN not in sheet.PropertiesList:
        sheet.addProperty(
            "App::PropertyMap", WRITTEN, "MaxProFrame", "The list as MaxProFrame wrote it", 0, False, True
        )
    for address in getattr(sheet, WRITTEN):
        if address not in cells:
            # The quote alone empties a cell and keeps its format and alias; an empty text or clear() lose them.
            sheet.set(address, "'")
    for address, text in cells.items():
        sheet.set(address, text)
    setattr(sheet, WRITTEN, {address: sheet.getContents(address) for address in cells})
    return sheet


def bends_text(shape, units=None):
    """The bends of a piece of ``bent_shape`` ``shape``, in order: ``R100.0 90.0° / R150.0 45.0°``.

    The radius in ``units`` (None: mm). Empty when it is not bent; those of its last valid recompute when it is in error.
    """
    bends = () if shape is None else shape.bends
    return " / ".join(f"R{length_number(radius, units)} {angle:.1f}°" for radius, angle in bends)


def listed(obj, rows):
    """Whether one of ``rows`` is that of ``obj``, or of a Profile Pattern copy of it: it was named then."""
    return any(row.get("piece") == obj for row in rows)


def traverse_assembly(profiles_data, links_data, obj, parent="", full_parent_path=False):
    p = {}
    if is_lost_link(obj):
        # Also a Profile Pattern copy whose piece was deleted: nothing tells its length any more.
        if not listed(obj, links_data):
            warn_lost_link(obj)
        links_data.append(
            {
                "parent": parent,
                "ID": own_pid(obj),
                "label": obj.Label,
                "part": "",
                "quantity": "1",
                "price": "N/A",
                "piece": obj,
            }
        )

    elif is_fusion(obj):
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
        p["exact_length"] = obj.DevelopedLength.Value
        p["cut_angle_1"], p["cut_angle_2"], p["ends"] = "", "", ""
        p["piece"], p["bent_shape"] = obj, bent_shape(obj)
        if isinstance(p["bent_shape"], PieceInError) and not listed(obj, profiles_data):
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
        p["exact_length"] = obj.Length.Value
        p["cut_angle_1"], p["cut_angle_2"], p["ends"] = cut_ends(obj)
        p["piece"], p["bent_shape"] = obj, bent_shape(obj)
        p["bends"] = bends_text(p["bent_shape"])
        if isinstance(p["bent_shape"], PieceInError) and not listed(obj, profiles_data):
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
    """{id(row): (row, number)} of the rows ``profiles_data``: equal for the pieces bent alike (``same_bends``).

    The row is that of the first of them, whose length and cuts are those of all, also turned end for end; a straight
    piece has its own, and number -1.
    """
    firsts, keys = [], {}
    for row in profiles_data:
        shape = row.get("bent_shape")
        if shape is None:
            keys[id(row)] = (row, -1)
            continue
        number = next((i for i, first in enumerate(firsts) if same_bends(first["bent_shape"], shape)), len(firsts))
        if number == len(firsts):
            firsts.append(row)
        keys[id(row)] = (firsts[number], number)
    return keys


def group_profiles(profiles_data):
    bends = bend_keys(profiles_data)
    key_func = lambda x: (
        x["parent"],
        x["family"],
        round(float(bends[id(x)][0]["length"]), 1),
        x["material"],
        x["size_name"],
        # round(float(x["price"]), 1), # TODO: Workaround for Lenght problem
        *(bends[id(x)][0][name] for name in ("cut_angle_1", "cut_angle_2", "ends")),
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
        d["exact_length"] = row_length(g)
        d["cut_angle_1"] = g["cut_angle_1"]
        d["cut_angle_2"] = g["cut_angle_2"]
        d["ends"] = g["ends"]
        d["bends"], d["bent_shape"] = g.get("bends", ""), g.get("bent_shape")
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
        # A link that lost what it shows has its "piece": nothing tells it is the same as another.
        key = (lnk["parent"], lnk["part"], lnk["price"], lnk.get("piece"))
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


def bends_of(prof, units):
    """The bends of the row ``prof`` in ``units``."""
    text = prof.get("bends", "")
    return bends_text(prof["bent_shape"], units) if text and units else text


def write_bends(cells, column, title_row, rows):
    """Add to ``cells`` the bends of a list, the ``rows`` ({row number: bends}), under their title; nothing when none
    has any."""
    if any(rows.values()):
        cells[f"{column}{title_row}"] = translate("MaxProFrame", BENDS)
        cells.update({f"{column}{row}": "'" + localized(bends) for row, bends in rows.items()})


def make_bom(
    profiles_data: "list[dict]",
    links_data: "list[dict]",
    bom_name: str = "BOM",
    spreadsheet: "FreeCAD.DocumentObject | str | None" = None,
    *,
    doc: "FreeCAD.Document | None" = None,
    user_units: bool = False,
) -> "FreeCAD.DocumentObject":
    """Write the BOM rows of ``profiles_data`` and ``links_data`` (``traverse_assembly``, maybe grouped) and the legend.

    Into ``spreadsheet`` (a Spreadsheet::Sheet or its Name), in the place of the list it has. Without it, or when that
    could lose something of the user (``write_list``), into a new sheet named ``bom_name`` in ``doc`` (by default the
    active document). Lengths are in mm, weights in kg and angles in degrees; with ``user_units`` lengths and weights
    are in the units of the user (``user_list_units``), named in the titles. Returns the sheet written.
    No transaction, no recompute.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument

    if spreadsheet is None:
        spreadsheet = doc.addObject("Spreadsheet::Sheet", bom_name)
    else:
        spreadsheet = resolve_object(spreadsheet, doc)

    units = user_list_units() if user_units else None
    cells = {"A1": translate("MaxProFrame", "Profiles")}

    cells["A2"] = translate("MaxProFrame", "Parent")
    cells["B2"] = translate("MaxProFrame", "ID")
    cells["C2"] = translate("MaxProFrame", "Family")
    cells["D2"] = translate("MaxProFrame", "SizeName")
    cells["E2"] = titled(translate("MaxProFrame", "Length"), units and units.length)
    cells["F2"] = translate("MaxProFrame", "CutAngle1")
    cells["G2"] = translate("MaxProFrame", "CutAngle2")
    cells["H2"] = translate("MaxProFrame", "Ends")
    cells["I2"] = translate("MaxProFrame", "Drill/Cutout")
    cells["J2"] = translate("MaxProFrame", "Quantity")
    cells["K2"] = translate("MaxProFrame", "Material")
    cells["L2"] = titled(translate("MaxProFrame", "ApproxWeight"), units and units.weight)
    cells["M2"] = translate("MaxProFrame", "Price/U")
    cells["N2"] = translate("MaxProFrame", "Name")

    row = 3
    write_bends(cells, BOM_BENDS, 2, {row + i: bends_of(prof, units) for i, prof in enumerate(profiles_data)})

    for prof in profiles_data:
        cells["A" + str(row)] = prof["parent"]
        cells["B" + str(row)] = prof["ID"]
        cells["C" + str(row)] = prof["family"]
        cells["D" + str(row)] = prof["size_name"]
        cells["E" + str(row)] = prof["length"] if units is None else length_number(row_length(prof), units)
        cells["F" + str(row)] = "'" + localized(prof["cut_angle_1"])
        cells["G" + str(row)] = "'" + localized(prof["cut_angle_2"])
        cells["H" + str(row)] = "'" + prof["ends"]
        cells["I" + str(row)] = "'" + str(prof["cutout"])
        cells["J" + str(row)] = str(prof["quantity"])
        cells["K" + str(row)] = prof["material"]
        cells["L" + str(row)] = weight_number(prof["approx_weight"], units)
        cells["M" + str(row)] = prof["price"]
        cells["N" + str(row)] = prof["label"]

        row += 1

    if len(links_data) > 0:
        row += 1
        cells["A" + str(row)] = translate("MaxProFrame", "Parts")
        row += 1
        cells["A" + str(row)] = translate("MaxProFrame", "Parent")
        cells["B" + str(row)] = translate("MaxProFrame", "ID")
        cells["C" + str(row)] = translate("MaxProFrame", "Part/Type")
        cells["D" + str(row)] = translate("MaxProFrame", "Price/U")
        cells["E" + str(row)] = translate("MaxProFrame", "Quantity")
        cells["F" + str(row)] = translate("MaxProFrame", "Name")
        row += 1

        for lnk in links_data:
            cells["A" + str(row)] = lnk["parent"]
            # A Part or PartDesign object has no ID.
            cells["B" + str(row)] = lnk.get("ID", "")
            cells["C" + str(row)] = lnk["part"]
            cells["D" + str(row)] = str(lnk["price"])
            cells["E" + str(row)] = str(lnk["quantity"])
            cells["F" + str(row)] = lnk["label"]

            row += 1

    write_legend(cells, row + 2, any(prof.get("bends") for prof in profiles_data), units)
    return write_list(spreadsheet, cells, bom_name)


def decimal_text(value, units=None):
    """``value`` in mm with the decimal separator of the FreeCAD language: 1442.0 or 1442,0; in ``units`` with theirs."""
    locale = QtCore.QLocale()
    locale.setNumberOptions(QtCore.QLocale.OmitGroupSeparator)
    if units is not None:
        return locale.toString(value / units.mm, "f", units.decimals)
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


def cuts_key(prof, bends):
    """What tells ``prof`` from the pieces of its ID in the cut list, with ``bends`` the ``bend_keys`` of all: length,
    bends, angles and ends."""
    first, number = bends[id(prof)]
    return first["length"], number, *larger_angle_first(first), first["ends"]


def group_stock_parts(stock, bends):
    """(piece, quantity) of each set of identical pieces (ID, length, angles, ends, bends) of ``stock``.

    First seen first. A piece turned end for end is the same piece: angles are compared larger first.
    ``bends``: the ``bend_keys`` of its pieces.
    A piece without ID keeps its own row: nothing tells it is the same piece as another of its length and angles.
    """
    groups = {}
    for index, cut_part in enumerate(stock.parts):
        prof = cut_part.obj
        key = (prof["ID"] or index, *cuts_key(prof, bends))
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
        rows = [(prof["ID"], *cuts_key(prof, bends), qty) for prof, qty in parts]
        plans.setdefault(tuple(sorted(rows)), ([], parts))[0].append(index)
    return list(plans.values())


def write_legend(cells, row, bent, units=None):
    """Add to ``cells`` the Legend title at ``row``, then one row per mark; that of the bends when there are ``bent``
    pieces, whose radius is in ``units``."""
    cells["A" + str(row)] = translate("MaxProFrame", "Legend")
    for offset, (mark, text) in enumerate((*LEGEND, BENDS_LEGEND) if bent else LEGEND, start=1):
        cells["A" + str(row + offset)] = "'" + mark
        text = translate("MaxProFrame", text)
        cells["B" + str(row + offset)] = text.replace("(mm)", f"({units.length})") if units else text


def make_cut_list(
    sorted_stocks: "dict[str, list]",
    cutlist_name: str = "CutList",
    spreadsheet: "FreeCAD.DocumentObject | str | None" = None,
    *,
    doc: "FreeCAD.Document | None" = None,
    user_units: bool = False,
) -> "FreeCAD.DocumentObject":
    """Write the cutting plan ``sorted_stocks`` ({"<material>_<family>_<size>": bars of ``best_fit_decreasing``}).

    Into ``spreadsheet`` (a Spreadsheet::Sheet or its Name), in the place of the list it has. Without it, or when that
    could lose something of the user (``write_list``), into a new sheet named ``cutlist_name`` in ``doc`` (by default
    the active document). Lengths are in mm, or with ``user_units`` in the unit of the user, named in the titles; angles
    in degrees. Returns the sheet written. No transaction, no recompute.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument

    if spreadsheet is None:
        spreadsheet = doc.addObject("Spreadsheet::Sheet", cutlist_name)
    else:
        spreadsheet = resolve_object(spreadsheet, doc)

    units = user_list_units() if user_units else None
    unit = units and units.length
    cells = {"A1": translate("MaxProFrame", "Material")}
    cells["B1"] = translate("MaxProFrame", "Stock")
    cells["C1"] = translate("MaxProFrame", "CutPart ID")
    cells["D1"] = titled(translate("MaxProFrame", "Length"), unit)
    cells["E1"] = translate("MaxProFrame", "CutAngle1")
    cells["F1"] = translate("MaxProFrame", "CutAngle2")
    cells["G1"] = translate("MaxProFrame", "Ends")
    cells["H1"] = translate("MaxProFrame", "Quantity")

    row = 2
    bends = {}

    for material, stocks in sorted_stocks.items():
        # Bars cut alike take one block, its title with the number of bars, Stock with their indexes.
        for bars, parts in identical_bars(stocks):
            stock = stocks[bars[0]]
            title = translate("MaxProFrame", "{} / used = {}, left = {}").format(
                material, decimal_text(stock.used, units), decimal_text(stock.left, units)
            )
            if len(bars) > 1:
                title += " " + translate("MaxProFrame", "×{} bars").format(len(bars))
            cells["A" + str(row)] = title

            for prof, quantity in parts:
                cut_angle_1, cut_angle_2 = larger_angle_first(prof)
                cells["B" + str(row)] = ", ".join(map(str, bars))
                cells["C" + str(row)] = prof["ID"]
                cells["D" + str(row)] = str(prof["length"]) if units is None else length_number(row_length(prof), units)
                cells["E" + str(row)] = "'" + localized(cut_angle_1)
                cells["F" + str(row)] = "'" + localized(cut_angle_2)
                cells["G" + str(row)] = "'" + prof["ends"]
                cells["H" + str(row)] = str(quantity)
                bends[row] = bends_of(prof, units)

                row += 1

        row += 1

    row += 1
    cells["A" + str(row)] = translate("MaxProFrame", "Stock statistics")
    cells["B" + str(row)] = titled(translate("MaxProFrame", "Length Used"), unit)
    cells["C" + str(row)] = titled(translate("MaxProFrame", "Stock Used"), unit)
    cells["D" + str(row)] = translate("MaxProFrame", "Stock Count")
    row += 1
    for stocks in sorted_stocks:
        cells["A" + str(row)] = stocks
        used, length = (sum(getattr(s, name) for s in sorted_stocks[stocks]) for name in ("used", "length"))
        cells["B" + str(row)] = f"{used}" if units is None else length_number(used, units)
        cells["C" + str(row)] = f"{length}" if units is None else length_number(length, units)
        cells["D" + str(row)] = f"{len(sorted_stocks[stocks])}"

        row += 1

    write_bends(cells, CUT_LIST_BENDS, 1, bends)
    write_legend(cells, row + 1, any(bends.values()), units)
    return write_list(spreadsheet, cells, cutlist_name)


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
        or is_lost_link(obj)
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
    user_units: bool = False,
) -> "tuple[FreeCAD.DocumentObject, FreeCAD.DocumentObject | None]":
    """The BOM of ``objects``, and their cut list when ``cut_list``, as the Create BOM command makes them.

    ``objects``: pieces (profiles, trims, cutouts, Folded Bars), links, and groups, Parts or fusions holding them;
    each an object or its Name in ``doc`` (by default the active document). ``name``: the BOM sheet name, by default
    "<label>_BOM" for one object, else "BOM"; the cut list is "<name>_CutList". ``full_parent_path``: the Parent
    column names every level. ``include_links``: list the links too. ``group``: one row per identical piece or link.
    ``stock_length`` and ``kerf`` (mm): the bars the cut list fits pieces in, and the saw cut. ``bom_spreadsheet`` and
    ``cutlist_spreadsheet``: existing sheets (or their Names) whose list is replaced, instead of new ones.
    A sheet where that could lose something of the user is left as it is, and its list goes to a new one with a
    warning in the Report view (``write_list``). ``user_units``: write lengths and weights in the units of the user,
    named in the titles, instead of mm and kg.

    Returns the sheets written (BOM, cut list or None). ValueError, before anything is written, for a Name in no object,
    an object a BOM cannot list, or one sheet given for both lists. No transaction, no recompute.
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
    if cut_list and bom_spreadsheet is not None and bom_spreadsheet == cutlist_spreadsheet:
        raise ValueError(
            f"The sheet '{bom_spreadsheet.Name}' is given for both lists: the cut list would replace the BOM. "
            "Give each its own sheet."
        )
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

    bom = make_bom(bom_data, links_data, bom_name=name, spreadsheet=bom_spreadsheet, doc=doc, user_units=user_units)
    if not cut_list:
        return bom, None

    grouped_profiles = defaultdict(list)
    for p in profiles_data:
        grouped_profiles[(p["family"], p["material"], p["size_name"])].append(p)

    # In mm the pieces are packed by the length written in the list.
    length = row_length if user_units and user_list_units() else lambda p: float(p["length"])
    sorted_stocks = {}
    for k, members in grouped_profiles.items():
        parts = [CutPart(p["label"], length(p), kerf, p) for p in members]
        sorted_stocks[f"{k[1]}_{k[0]}_{k[2]}"] = best_fit_decreasing(stock_length, parts)

    cuts = make_cut_list(
        sorted_stocks,
        cutlist_name=name + "_CutList",
        spreadsheet=cutlist_spreadsheet,
        doc=doc,
        user_units=user_units,
    )
    return bom, cuts
