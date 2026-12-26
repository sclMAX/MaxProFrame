import glob
import math
import os
import re
from collections import defaultdict
from difflib import SequenceMatcher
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
from freecad.maxproframe.ff_tools import QT_TRANSLATE_NOOP, TRANSLATIONSPATH, translate
from freecad.maxproframe.populate_ids import int_to_letters, letters_to_int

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
# Sort value of an angle without a number ("@ P", "?"): above every negated number, so it comes last.
NO_NUMBER = math.inf


# The hidden property of a sheet with the list written in it: {address: content}, as the sheet gives it back.
WRITTEN = "WrittenList"
# What tells a list in a sheet without that property (made before it existed): the first titles of each list, the
# titles above a section, the columns with a whole number and with a number in every row, the marks of older legends.
FIRST_TITLES = (("Parent", "ID", "Family"), ("Material", "Stock", "CutPart ID"), ("ID", "Piece", "Quantity"))
LIST_TITLES = ("Profiles", "Parts", "Legend")
COUNT_TITLES = ("Quantity", "Stock Count")
NUMBER_TITLES = ("Length", "Length Used", "Stock Used")
OTHER_TITLES = (
    "SizeName",
    "CutAngle1",
    "CutAngle2",
    "Ends",
    "Drill/Cutout",
    "ApproxWeight",
    "Price/U",
    "Name",
    "Part/Type",
)
STATISTICS_TITLES = ("Stock statistics", "Length Used", "Stock Used", "Stock Count")
OLD_MARKS = ("-", "~")


def cell_position(address):
    """(row, column) of ``address``, from 1: (3, 2) for B3."""
    letters, row = re.fullmatch(r"([A-Z]+)([0-9]+)", address).groups()
    return int(row), letters_to_int(letters)


def cell_address(row, column):
    return f"{int_to_letters(column)}{row}"


def cell_contents(sheet):
    """{address: content} of the cells of ``sheet`` that are not empty."""
    return {address: sheet.getContents(address) for address in sheet.getNonEmptyCells()}


def lines_now(before, now):
    """{line: line} from the lines ``before`` (1, 2...) to where they are ``now``, after some were inserted or removed.

    Nothing moved while the last line is in its place, whatever was edited before it or copied after it.
    """
    if before[-1:] == now[len(before) - 1 : len(before)]:
        return {line: line for line in range(1, len(before) + 1)}
    moved = {}
    for _, first, end, first_now, end_now in SequenceMatcher(None, before, now, autojunk=False).get_opcodes():
        moved.update(zip(range(first + 1, end + 1), range(first_now + 1, end_now + 1)))
    return moved


def follow_list(written, contents):
    """The list ``written`` with the addresses it has now in the sheet of ``contents``.

    The user may have inserted or removed rows and columns in it: a column is told by its title, a row by its cells.
    """
    before, now = ({cell_position(a): text for a, text in cells.items()} for cells in (written, contents))
    if not before:
        return {}

    def titles(cells):
        first = {column: text for (_, column), text in sorted(cells.items(), reverse=True)}
        return [first.get(column) for column in range(1, max(first, default=0) + 1)]

    def rows(cells, columns):
        last = max((row for row, _ in cells), default=0)
        return [tuple(cells.get((row, column)) for column in columns) for row in range(1, last + 1)]

    columns = lines_now(titles(before), titles(now))
    moved = lines_now(rows(before, columns), rows(now, columns.values()))
    return {
        cell_address(moved[row], columns[column]): text
        for (row, column), text in before.items()
        if row in moved and column in columns
    }


def list_words():
    """[{text: source}] of the titles and legend texts of the lists, in English and in each language shipped."""
    sources = {
        *LIST_TITLES,
        *COUNT_TITLES,
        *NUMBER_TITLES,
        *OTHER_TITLES,
        *STATISTICS_TITLES,
        *(text for _, text in LEGEND),
    }
    sources.update(title for titles in FIRST_TITLES for title in titles)
    words = [{source: source for source in sources}]
    for path in sorted(glob.glob(os.path.join(TRANSLATIONSPATH, "*.qm"))):
        translator = QtCore.QTranslator()
        if translator.load(path):
            words.append({translator.translate("MaxProFrame", source): source for source in sources})
    return words


def recognised_list(contents):
    """The cells of the list in the sheet of ``contents`` that has no record of it, {address: content}.

    Also the rows a longer list left below a shorter one, in the releases that did not clear them. Taken: the titles,
    the legend, and the rows with numbers where the titles want them. Anything else is left out, as the user's: a
    formula, a row of another kind, what is beside the list or below its legend.
    """
    if not contents:
        return {}
    words = list_words()
    legends = {source for _, source in LEGEND}
    marks = {mark for mark, _ in LEGEND}.union(OLD_MARKS)
    rows = defaultdict(dict)
    for address, content in contents.items():
        row, column = cell_position(address)
        rows[row][column] = content.removeprefix("'")

    def sources(row):
        """{column: source} of the titles in ``row``, in the language that knows most of them."""
        found = [{c: known[text] for c, text in rows[row].items() if text in known} for known in words]
        return max(found, key=len)

    titles = {row: sources(row) for row in range(1, max(rows) + 1)}
    starts = [row for row, found in titles.items() if tuple(map(found.get, (1, 2, 3))) in FIRST_TITLES]
    if not starts:
        return {}
    # A second list further down is a copy the user made.
    stop = starts[1] - 1 if len(starts) > 1 else max(rows)
    width = max(titles[starts[0]])
    legend = []
    for row in range(starts[0], stop + 1):
        under = titles.get(row - 1, {}).get(1) == "Legend" or row - 1 in legend
        if rows[row].get(1) in marks and (under or titles[row].get(2) in legends):
            legend.append(row)

    def is_row_of(header, row):
        """Whether ``row`` has the numbers of a list with the titles ``header``, but where a later list wrote over."""
        for column, title in header.items():
            text = rows[row].get(column, "")
            if title in COUNT_TITLES and not text.isdecimal():
                return False
            if title in NUMBER_TITLES and not (row in legend and column < 3) and column not in titles[row]:
                if text and not re.fullmatch(r"[\d.,]+(e[-+]?\d+)?", text):
                    return False
        return any(title in COUNT_TITLES for title in header.values())

    taken, headers = set(), []
    if titles[starts[0]][1] == "Material":
        # A longer list may have written over the titles of old statistics, and not over their rows.
        headers.append(dict(enumerate(STATISTICS_TITLES, start=1)))
    if titles.get(starts[0] - 1, {}).get(1) == "Profiles":
        taken.add((starts[0] - 1, 1))
    for row in range(starts[0], stop + 1):
        found = {c: title for c, title in titles[row].items() if c <= width and (c > 2 or row not in legend)}
        cells = set()
        if len(found) > 1:
            headers.append(found)
            cells.update(found)
        if row in legend:
            cells.update((1, 2))
        if found.get(1) in LIST_TITLES:
            cells.add(1)
        for header in headers:
            if is_row_of(header, row):
                cells.update(range(1, max(header) + 1))
        if not cells and row > max(legend, default=0):
            break
        taken.update((row, column) for column in cells)
    addresses = [cell_address(*position) for position in sorted(taken)]
    return {a: contents[a] for a in addresses if a in contents and not is_formula(contents[a])}


def is_formula(content):
    """Whether ``content`` calculates something: an amount with its unit (=1.2 kg) does not."""
    return content.startswith("=") and not re.fullmatch(r"=[-\d.]+(e[-+]?\d+)? [^\W\d]+", content)


def make_room(sheet, written, cells):
    """Insert rows and columns after the list ``written`` on ``sheet`` where the new ``cells`` would reach the user's.

    What is below goes down, what is beside goes right, with its format, alias and the formulas that use it.
    """
    for axis, insert in enumerate((sheet.insertRows, sheet.insertColumns)):
        end = max((cell_position(address)[axis] for address in written), default=0)
        after = [address for address in sheet.getNonEmptyCells() if cell_position(address)[axis] > end]
        if any(address in cells for address in after):
            first = min(cell_position(address)[axis] for address in after)
            new_end = max(cell_position(address)[axis] for address in cells)
            insert(int_to_letters(first) if axis else str(first), new_end - end)


def move_alias(sheet, address, target):
    """Give ``target`` the alias of ``address``; the formulas and expressions that use the alias keep doing so."""
    alias = sheet.getAlias(address)
    contents = cell_contents(sheet)
    expressions = {obj: obj.ExpressionEngine for obj in sheet.Document.Objects}
    # Removing the alias turns it into the address in all of them.
    sheet.setAlias(address, None)
    sheet.setAlias(target, alias)
    sheet.recompute()
    for changed, content in contents.items():
        if sheet.getContents(changed) != content:
            sheet.set(changed, content)
    for obj, before in expressions.items():
        now = dict(obj.ExpressionEngine)
        for path, expression in before:
            if now.get(path) != expression:
                obj.setExpression(path, expression)


def move_beside(sheet, address, content, of_list):
    """Put ``content``, the user's, where the list wrote at ``address``, in the same row past every column used.

    Its format goes with it, and its alias unless the cell was ``of_list``. Returns the new address.
    """
    row, _ = cell_position(address)
    target = cell_address(row, max(cell_position(used)[1] for used in sheet.getUsedCells()) + 1)
    sheet.set(target, content)
    for name in ("Alignment", "Background", "DisplayUnit", "Foreground", "Style"):
        value = getattr(sheet, f"get{name}")(address)
        if value:
            getattr(sheet, f"set{name}")(target, value)
    if sheet.getAlias(address) and not of_list:
        move_alias(sheet, address, target)
    return target


def write_list(sheet, cells):
    """Write the list ``cells`` ({address: text}) on ``sheet`` in the place of the one written there before.

    The sheet remembers what was written: only the cells that still have it are replaced or emptied, and they keep
    their format and alias. The rest is the user's and stays; what is in the way goes down or right (``make_room``)
    or, inside the list, past the last column with a warning (``move_beside``).
    """
    # A cell set to an empty text loses its format and alias; the quote alone empties it and keeps them.
    cells = {address: text for address, text in cells.items() if text not in ("", "'")}
    contents = cell_contents(sheet)
    if WRITTEN in sheet.PropertiesList:
        written = follow_list(getattr(sheet, WRITTEN), contents)
    else:
        written = recognised_list(contents)
        sheet.addProperty(
            "App::PropertyMap", WRITTEN, "MaxProFrame", "The list as MaxProFrame wrote it", 0, False, True
        )
    if contents:
        make_room(sheet, written, cells)
        contents = cell_contents(sheet)

    for address, content in contents.items():
        if address not in cells and content == written.get(address):
            sheet.set(address, "'")
    for address, text in cells.items():
        sheet.set(address, text)
    setattr(sheet, WRITTEN, {address: sheet.getContents(address) for address in cells})

    moved = [
        f"{address} -> {move_beside(sheet, address, contents[address], address in written)}"
        for address in cells
        if address in contents and contents[address] not in (written.get(address), sheet.getContents(address))
    ]
    if moved:
        message = translate("MaxProFrame", "{}: cells you wrote in the place of the list were moved: {}.")
        FreeCAD.Console.PrintWarning(message.format(sheet.Label, ", ".join(moved)) + "\n")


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


def group_profiles(profiles_data):
    key_func = lambda x: (
        x["parent"],
        x["family"],
        round(float(x["length"]), 1),
        x["material"],
        x["size_name"],
        # round(float(x["price"]), 1), # TODO: Workaround for Lenght problem
        x["cut_angle_1"],
        x["cut_angle_2"],
        x["ends"],
        x["cutout"],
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


def make_bom(
    profiles_data: "list[dict]",
    links_data: "list[dict]",
    bom_name: str = "BOM",
    spreadsheet: "FreeCAD.DocumentObject | str | None" = None,
    *,
    doc: "FreeCAD.Document | None" = None,
) -> "FreeCAD.DocumentObject":
    """Write the BOM rows of ``profiles_data`` and ``links_data`` (``traverse_assembly``, maybe grouped) and the legend.

    Into ``spreadsheet`` (a Spreadsheet::Sheet or its Name), in the place of the list it has (``write_list``), else
    into a new sheet named ``bom_name`` in ``doc`` (by default the active document). Lengths are in mm, angles in
    degrees. Returns the sheet.
    No transaction, no recompute.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument

    if spreadsheet is None:
        spreadsheet = doc.addObject("Spreadsheet::Sheet", bom_name)
    else:
        spreadsheet = resolve_object(spreadsheet, doc)

    cells = {"A1": translate("MaxProFrame", "Profiles")}

    cells["A2"] = translate("MaxProFrame", "Parent")
    cells["B2"] = translate("MaxProFrame", "ID")
    cells["C2"] = translate("MaxProFrame", "Family")
    cells["D2"] = translate("MaxProFrame", "SizeName")
    cells["E2"] = translate("MaxProFrame", "Length")
    cells["F2"] = translate("MaxProFrame", "CutAngle1")
    cells["G2"] = translate("MaxProFrame", "CutAngle2")
    cells["H2"] = translate("MaxProFrame", "Ends")
    cells["I2"] = translate("MaxProFrame", "Drill/Cutout")
    cells["J2"] = translate("MaxProFrame", "Quantity")
    cells["K2"] = translate("MaxProFrame", "Material")
    cells["L2"] = translate("MaxProFrame", "ApproxWeight")
    cells["M2"] = translate("MaxProFrame", "Price/U")
    cells["N2"] = translate("MaxProFrame", "Name")

    row = 3

    for prof in profiles_data:
        cells["A" + str(row)] = prof["parent"]
        cells["B" + str(row)] = prof["ID"]
        cells["C" + str(row)] = prof["family"]
        cells["D" + str(row)] = prof["size_name"]
        cells["E" + str(row)] = prof["length"]
        cells["F" + str(row)] = "'" + localized(prof["cut_angle_1"])
        cells["G" + str(row)] = "'" + localized(prof["cut_angle_2"])
        cells["H" + str(row)] = "'" + prof["ends"]
        cells["I" + str(row)] = "'" + str(prof["cutout"])
        cells["J" + str(row)] = str(prof["quantity"])
        cells["K" + str(row)] = prof["material"]
        cells["L" + str(row)] = prof["approx_weight"]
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

    write_legend(cells, row + 2)
    write_list(spreadsheet, cells)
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


def group_stock_parts(stock):
    """(piece, quantity) of each set of identical pieces (ID, length, angles, ends) of ``stock``, first seen first.

    A piece turned end for end is the same piece: angles are compared larger first.
    A piece without ID keeps its own row: nothing tells it is the same piece as another of its length and angles.
    """
    groups = {}
    for index, cut_part in enumerate(stock.parts):
        prof = cut_part.obj
        key = (prof["ID"] or index, prof["length"], *larger_angle_first(prof), prof["ends"])
        groups.setdefault(key, [prof, 0])[1] += 1
    return [tuple(group) for group in groups.values()]


def identical_bars(stocks):
    """(bar indexes, grouped pieces) of each cutting plan of ``stocks``, first seen first.

    Bars whose grouped pieces (ID, length, angles, ends, quantity) are the same, in any order, share one plan.
    """
    plans = {}
    for index, stock in enumerate(stocks):
        parts = group_stock_parts(stock)
        rows = [(prof["ID"], prof["length"], *larger_angle_first(prof), prof["ends"], qty) for prof, qty in parts]
        plans.setdefault(tuple(sorted(rows)), ([], parts))[0].append(index)
    return list(plans.values())


def write_legend(cells, row):
    """Add to ``cells`` the Legend title at ``row``, then one row per mark."""
    cells["A" + str(row)] = translate("MaxProFrame", "Legend")
    for offset, (mark, text) in enumerate(LEGEND, start=1):
        cells["A" + str(row + offset)] = "'" + mark
        cells["B" + str(row + offset)] = translate("MaxProFrame", text)


def make_cut_list(
    sorted_stocks: "dict[str, list]",
    cutlist_name: str = "CutList",
    spreadsheet: "FreeCAD.DocumentObject | str | None" = None,
    *,
    doc: "FreeCAD.Document | None" = None,
) -> "FreeCAD.DocumentObject":
    """Write the cutting plan ``sorted_stocks`` ({"<material>_<family>_<size>": bars of ``best_fit_decreasing``}).

    Into ``spreadsheet`` (a Spreadsheet::Sheet or its Name), in the place of the list it has (``write_list``), else
    into a new sheet named ``cutlist_name`` in ``doc`` (by default the active document). Lengths are in mm, angles in
    degrees. Returns the sheet. No transaction, no recompute.
    """
    doc = doc if doc is not None else FreeCAD.ActiveDocument

    if spreadsheet is None:
        spreadsheet = doc.addObject("Spreadsheet::Sheet", cutlist_name)
    else:
        spreadsheet = resolve_object(spreadsheet, doc)

    cells = {"A1": translate("MaxProFrame", "Material")}
    cells["B1"] = translate("MaxProFrame", "Stock")
    cells["C1"] = translate("MaxProFrame", "CutPart ID")
    cells["D1"] = translate("MaxProFrame", "Length")
    cells["E1"] = translate("MaxProFrame", "CutAngle1")
    cells["F1"] = translate("MaxProFrame", "CutAngle2")
    cells["G1"] = translate("MaxProFrame", "Ends")
    cells["H1"] = translate("MaxProFrame", "Quantity")

    row = 2

    for material, stocks in sorted_stocks.items():
        # Bars cut alike take one block, its title with the number of bars, Stock with their indexes.
        for bars, parts in identical_bars(stocks):
            stock = stocks[bars[0]]
            title = translate("MaxProFrame", "{} / used = {}, left = {}").format(
                material, decimal_text(stock.used), decimal_text(stock.left)
            )
            if len(bars) > 1:
                title += " " + translate("MaxProFrame", "×{} bars").format(len(bars))
            cells["A" + str(row)] = title

            for prof, quantity in parts:
                cut_angle_1, cut_angle_2 = larger_angle_first(prof)
                cells["B" + str(row)] = ", ".join(map(str, bars))
                cells["C" + str(row)] = prof["ID"]
                cells["D" + str(row)] = str(prof["length"])
                cells["E" + str(row)] = "'" + localized(cut_angle_1)
                cells["F" + str(row)] = "'" + localized(cut_angle_2)
                cells["G" + str(row)] = "'" + prof["ends"]
                cells["H" + str(row)] = str(quantity)

                row += 1

        row += 1

    row += 1
    cells["A" + str(row)] = translate("MaxProFrame", "Stock statistics")
    cells["B" + str(row)] = translate("MaxProFrame", "Length Used")
    cells["C" + str(row)] = translate("MaxProFrame", "Stock Used")
    cells["D" + str(row)] = translate("MaxProFrame", "Stock Count")
    row += 1
    for stocks in sorted_stocks:
        cells["A" + str(row)] = stocks
        cells["B" + str(row)] = f"{sum([s.used for s in sorted_stocks[stocks]])}"
        cells["C" + str(row)] = f"{sum([s.length for s in sorted_stocks[stocks]])}"
        cells["D" + str(row)] = f"{len(sorted_stocks[stocks])}"

        row += 1

    write_legend(cells, row + 1)
    write_list(spreadsheet, cells)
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
    ``cutlist_spreadsheet``: existing sheets (or their Names) whose list is replaced, instead of new ones;
    what the user added to them stays.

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
