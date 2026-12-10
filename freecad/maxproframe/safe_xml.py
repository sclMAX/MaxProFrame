"""Parse XML that comes from files a user picks, which anyone may have crafted.

defusedxml is used when it is installed; FreeCAD does not ship it, so otherwise the data is first read by expat with
handlers that refuse any DTD or entity declaration, whatever its encoding (UTF-8, UTF-16...), before the stdlib
parser builds the tree: no entity expansion, no external entities. Documents FreeCAD writes have neither.
"""

import xml.etree.ElementTree as ElementTree
from xml.parsers import expat


def _refuse(*_args):
    raise ValueError("XML with a DTD or entity declarations is not read")


def _refuse_declarations(data):
    """ValueError when ``data`` declares a DTD or entities, or expat cannot read it."""
    scanner = expat.ParserCreate()
    scanner.StartDoctypeDeclHandler = _refuse
    scanner.EntityDeclHandler = _refuse
    scanner.UnparsedEntityDeclHandler = _refuse
    scanner.ExternalEntityRefHandler = _refuse
    try:
        scanner.Parse(data, True)
    except expat.ExpatError as error:
        raise ValueError(f"XML not read: {error}") from error


def fromstring(data):
    """The root element of ``data`` (bytes or str).

    ValueError when it declares a DTD or entities, or is not well-formed XML, with or without defusedxml.
    """
    try:
        from defusedxml.ElementTree import fromstring as defused_fromstring
    except ImportError:
        defused_fromstring = None
    if defused_fromstring is not None:
        # defusedxml raises its DefusedXmlException, a ValueError, on DTDs and entities; a malformed document
        # raises ParseError, turned into the same ValueError as without defusedxml.
        try:
            return defused_fromstring(data, forbid_dtd=True)
        except ElementTree.ParseError as error:
            raise ValueError(f"XML not read: {error}") from error
    _refuse_declarations(data)
    # Declarations refused just above: no DTD, no entities.
    return ElementTree.fromstring(data)  # nosec B314
