"""Parse XML that comes from files a user picks, which anyone may have crafted.

defusedxml is used when it is installed; FreeCAD does not ship it, so otherwise any DTD or entity declaration is
refused before the stdlib parser sees the data (no entity expansion, no external entities). Documents FreeCAD
writes have neither.
"""

import re
import xml.etree.ElementTree as ElementTree

_DECLARATION = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)


def fromstring(data):
    """The root element of ``data`` (bytes or str). ValueError when it declares a DTD or entities."""
    try:
        from defusedxml.ElementTree import fromstring as defused_fromstring
    except ImportError:
        defused_fromstring = None
    if defused_fromstring is not None:
        # defusedxml raises its DefusedXmlException, a ValueError, on DTDs and entities.
        return defused_fromstring(data, forbid_dtd=True)
    raw = data.encode("utf-8") if isinstance(data, str) else data
    if _DECLARATION.search(raw):
        raise ValueError("XML with a DTD or entity declarations is not read")
    return ElementTree.fromstring(data)
