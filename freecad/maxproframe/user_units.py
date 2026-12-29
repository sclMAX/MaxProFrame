"""The units the lists and the libraries show to the user, by FreeCAD's unit schema; what is stored is in mm and kg."""

from collections import namedtuple

import FreeCAD as App

# The unit of the lengths with its size in mm and its decimals, that of the weights with its size in kg, and that of
# the weight of a length with its size in kg/m.
ListUnits = namedtuple("ListUnits", "length mm decimals weight kg linear kg_m")
POUND = 0.45359237
IMPERIAL = ("lb", POUND, "lb/ft", POUND / 0.3048)
METRIC = ("kg", 1.0, "kg/m", 1.0)
INCHES = ListUnits("in", 25.4, 4, *IMPERIAL)
FEET = ListUnits("ft", 304.8, 5, *IMPERIAL)
CENTIMETERS = ListUnits("cm", 10.0, 2, *METRIC)
METERS = ListUnits("m", 1000.0, 4, *METRIC)
# By unit schema of FreeCAD; the others show mm. One unit and decimals, also for feet and fractions: a list adds up.
SCHEMA_UNITS = {2: INCHES, 3: INCHES, 4: CENTIMETERS, 5: INCHES, 7: FEET, 9: METERS}


def user_list_units():
    """The ListUnits of the unit schema of the user; None where it shows mm."""
    return SCHEMA_UNITS.get(App.Units.getSchema())


def _plain(value, decimals):
    text = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def shown_number(text, size, decimals=4):
    """The stored number ``text`` (mm or kg/m) in a unit of ``size``; as it is when it is no number."""
    try:
        return _plain(float(text) / size, decimals)
    except ValueError:
        return text


def stored_number(text, size):
    """The number ``text`` the user wrote in a unit of ``size``, or a length with its own unit, as it is stored."""
    try:
        return _plain(float(text.replace(",", ".")) * size, 6)
    except ValueError:
        pass
    try:
        quantity = App.Units.Quantity(text)
    except ValueError:
        return text
    return _plain(quantity.Value, 6) if quantity.Unit == App.Units.Length else text


def linear_weight_text(weight):
    """``weight`` in kg/m as the user reads it: 2.5 kg/m or 1.6799 lb/ft."""
    units = user_list_units()
    if units is None or units.kg_m == 1.0:
        return f"{weight} kg/m"
    return f"{shown_number(str(weight), units.kg_m)} {units.linear}"
