"""Decide, without FreeCAD, whether a library section .FCStd may be opened.

A section asset may come from anyone (a shared folder library). Opening it with App.openDocument restores every
object it declares, and a Python object or proxy runs code of installed modules (CVE-2026-34789 and its follow-ups).
MaxProFrame captures one native sketch per asset, so only that is allowed: every object a Sketcher::SketchObject, no
Python element, Python property, extension or view-provider proxy, no link to another document, no XML namespace.
The one exception is the sketch view provider's own TempoVis property that FreeCAD writes into GuiDocument.xml: saved
outside edit mode it holds JSON null, with no module or class to import, and restores no object. Document.xml and
GuiDocument.xml are parsed with safe_xml, and the archive keeps library_archive's ZIP limits; no member is read whole
beyond MAX_MEMBER_BYTES.

FreeCAD reads the ZIP local headers in order (the first entry is the document, whatever its name) while Python's zipfile
reads the central directory, so FreeCAD never opens the library file: it opens the copy repacked_section_asset writes
into a private temporary directory, holding only the members validated here, Document.xml first. Ambiguous archives
(another first entry, data before it, a local name differing from the directory, names equal but for case) are refused.
"""

import base64
import binascii
import contextlib
import io
import os
import shutil
import struct
import tempfile
import zipfile
import zlib
from xml.parsers import expat

from freecad.maxproframe import library_archive, safe_xml

MAX_MEMBERS = library_archive.MAX_MEMBERS
MAX_MEMBER_BYTES = library_archive.MAX_MEMBER_BYTES
MAX_EXPANDED_BYTES = library_archive.MAX_EXPANDED_BYTES
SKETCH_TYPE = "Sketcher::SketchObject"
_MIB = 1024 * 1024


def translate(context, text):
    """FreeCAD's translation when FreeCAD runs; the source text otherwise (the guard also runs without it)."""
    try:
        import FreeCAD
    except ImportError:
        return text
    return FreeCAD.Qt.translate(context, text)


class SectionAssetRefused(ValueError):
    """A section asset that must not be opened; the message names the asset (file name only) and the reason."""

    def __init__(self, asset, reason):
        self.asset = asset
        self.reason = reason
        message = translate("MaxProFrame", "Section asset '{asset}' was refused: {reason}.")
        super().__init__(message.format(asset=asset, reason=reason))


def _mib(limit):
    return f"{limit / _MIB:g}"


def _members(archive, asset):
    """{name: ZipInfo} of the archive once its member count, sizes and kinds are within the limits."""
    infos = archive.infolist()
    if len(infos) > MAX_MEMBERS:
        raise SectionAssetRefused(
            asset, translate("MaxProFrame", "more than {count} archive members").format(count=MAX_MEMBERS)
        )
    members = {}
    folded = set()
    total = 0
    for info in infos:
        if (
            info.filename.casefold() in folded
            or info.flag_bits & 1
            or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
        ):
            raise SectionAssetRefused(
                asset,
                translate(
                    "MaxProFrame", "member {member} is duplicated, encrypted or uses an unsupported compression"
                ).format(member=info.filename),
            )
        if info.file_size > MAX_MEMBER_BYTES:
            raise _too_large(info, asset)
        total += info.file_size
        if total > MAX_EXPANDED_BYTES:
            raise SectionAssetRefused(
                asset,
                translate("MaxProFrame", "archive expands to more than {limit} MiB").format(
                    limit=_mib(MAX_EXPANDED_BYTES)
                ),
            )
        members[info.filename] = info
        folded.add(info.filename.casefold())
    return members


def _check_local_headers(path, infos, asset):
    """Refuse a member whose local header, the one FreeCAD reads, names another file than the central directory."""
    with open(path, "rb") as raw:
        for info in infos:
            raw.seek(info.header_offset)
            header = raw.read(zipfile.sizeFileHeader)
            fields = struct.unpack(zipfile.structFileHeader, header) if len(header) == zipfile.sizeFileHeader else None
            name = raw.read(fields[zipfile._FH_FILENAME_LENGTH]) if fields else b""
            expected = info.orig_filename.encode("utf-8" if info.flag_bits & 0x800 else "cp437")
            if not fields or fields[zipfile._FH_SIGNATURE] != zipfile.stringFileHeader or name != expected:
                raise SectionAssetRefused(
                    asset,
                    translate("MaxProFrame", "member {member} has another name in its local header").format(
                        member=info.filename
                    ),
                )


def _too_large(info, asset):
    return SectionAssetRefused(
        asset,
        translate("MaxProFrame", "member {member} is larger than {limit} MiB").format(
            member=info.filename, limit=_mib(MAX_MEMBER_BYTES)
        ),
    )


def _read_member(archive, info, asset):
    """The bytes of one archive member, refused when its declared or actual size exceeds MAX_MEMBER_BYTES."""
    if info.file_size > MAX_MEMBER_BYTES:
        raise _too_large(info, asset)
    data = io.BytesIO()
    try:
        with archive.open(info) as source:
            # _stream counts the bytes actually inflated, whatever the header declares.
            library_archive._stream(source, data, [0], MAX_MEMBER_BYTES, MAX_MEMBER_BYTES)
    except ValueError:
        raise _too_large(info, asset) from None
    return data.getvalue()


def _refuse_namespaces(data, member, asset):
    """FreeCAD matches bare element names: 'n:Object' is an Object to it, '{urn:x}Object' to ElementTree."""

    def start(name, attributes):
        if ":" in name or any(":" in key or key == "xmlns" for key in attributes):
            raise SectionAssetRefused(
                asset, translate("MaxProFrame", "{member} uses XML namespaces").format(member=member)
            )

    scanner = expat.ParserCreate()  # no namespace processing: prefixes and xmlns stay visible
    scanner.StartElementHandler = start
    scanner.Parse(data, True)


def _parse(archive, info, asset):
    """(raw bytes, root) of an XML member read through safe_xml, without namespaces."""
    data = _read_member(archive, info, asset)
    try:
        root = safe_xml.fromstring(data)
        _refuse_namespaces(data, info.filename, asset)
    except SectionAssetRefused:
        raise
    except (ValueError, expat.ExpatError):
        raise SectionAssetRefused(
            asset,
            translate("MaxProFrame", "{member} is malformed or declares a DTD or entities").format(
                member=info.filename
            ),
        ) from None
    return data, root


def _empty_tempovis(prop):
    """True for the sketch view provider's TempoVis saved empty: one <Python> holding JSON null, no module or class."""
    payload = list(prop)
    if (
        prop.get("name") != "TempoVis"
        or prop.get("type") != "App::PropertyPythonObject"
        or len(payload) != 1
        or payload[0].tag != "Python"
        or len(payload[0])
        or set(payload[0].attrib) - {"value", "encoded", "json"}
    ):
        return False
    value = payload[0].get("value", "")
    if payload[0].get("encoded") == "yes":
        try:
            value = base64.b64decode(value, validate=True).decode("ascii")
        except (binascii.Error, UnicodeDecodeError):
            return False
    return value.strip() == "null"


def _holds_python(root, view_providers=False):
    """True when the tree has a <Python> element or a Python type (property, feature, extension, proxy).

    In GuiDocument.xml (``view_providers``) an empty TempoVis property is not counted.
    """
    inert = set()
    if view_providers:
        inert = {id(element) for prop in root.iter("Property") if _empty_tempovis(prop) for element in prop.iter()}
    return any(
        id(element) not in inert and (element.tag == "Python" or "Python" in element.get("type", ""))
        for element in root.iter()
    )


def _links_elsewhere(root):
    """True for an XLink property or the XLinks an expression engine keeps: restoring them opens other documents."""
    return any(
        "XLink" in element.get("type", "") or element.tag in ("XLink", "XLinks", "DocMap") for element in root.iter()
    )


class SectionAsset:
    """A section asset the guard accepted: its Document.xml root and the members kept, in order, Document.xml first."""

    def __init__(self, name, document, members):
        self.name = name
        self.document = document
        self.members = members

    def member(self, name):
        """The bytes of a kept member, or None."""
        return next((data for member, data in self.members if member == name), None)


def read_section_asset(path, asset_name=None):
    """The SectionAsset of the .FCStd at ``path``, or SectionAssetRefused. Runs without FreeCAD.

    ``asset_name`` is the name a refusal shows (default: the file name of ``path``). Kept are Document.xml,
    GuiDocument.xml and the members either references with a ``file`` attribute (shapes, element maps, colours).
    """
    asset = asset_name or os.path.basename(path)
    try:
        with zipfile.ZipFile(path) as archive:
            members = _members(archive, asset)
            _check_local_headers(path, members.values(), asset)
            if "Document.xml" not in members:
                raise SectionAssetRefused(asset, translate("MaxProFrame", "no Document.xml"))
            ordered = sorted(members.values(), key=lambda info: info.header_offset)
            if ordered[0].header_offset != 0:
                raise SectionAssetRefused(asset, translate("MaxProFrame", "data precedes the first archive member"))
            if ordered[0].filename != "Document.xml":
                raise SectionAssetRefused(
                    asset, translate("MaxProFrame", "Document.xml is not the first archive member")
                )
            xml = {
                name: _parse(archive, members[name], asset)
                for name in ("Document.xml", "GuiDocument.xml")
                if name in members
            }
            document = xml["Document.xml"][1]
            _check_document(document, xml.get("GuiDocument.xml", (None, None))[1], asset)
            referenced = {element.get("file") for _data, root in xml.values() for element in root.iter()}
            kept = [
                (info.filename, xml[info.filename][0] if info.filename in xml else _read_member(archive, info, asset))
                for info in ordered
                if info.filename in xml or info.filename in referenced
            ]
    except SectionAssetRefused:
        raise
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        zlib.error,
        EOFError,
        NotImplementedError,
        OSError,
        ValueError,
        struct.error,
    ):
        raise SectionAssetRefused(asset, translate("MaxProFrame", "not a valid FCStd archive")) from None
    return SectionAsset(asset, document, kept)


def check_section_asset(path, asset_name=None):
    """The parsed Document.xml root of the section asset at ``path``, or SectionAssetRefused."""
    return read_section_asset(path, asset_name).document


def write_section_asset(asset, target_path):
    """Write the kept members of ``asset`` as a new .FCStd at ``target_path`` (never an existing file)."""
    with open(target_path, "xb") as handle, zipfile.ZipFile(handle, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in asset.members:
            archive.writestr(name, data)


def repack_section_asset(path, target_path, asset_name=None):
    """Check the asset at ``path`` and write its validated copy to ``target_path``; the SectionAsset."""
    asset = read_section_asset(path, asset_name)
    write_section_asset(asset, target_path)
    return asset


@contextlib.contextmanager
def repacked_section_asset(path, asset_name=None):
    """The path of a validated copy of the asset at ``path``, in a private temporary directory removed on exit.

    The copy keeps the file name of ``path`` (FreeCAD names the document after it). This is the file to open.
    """
    directory = tempfile.mkdtemp(prefix="mpf-section-asset-")
    try:
        target = os.path.join(directory, os.path.basename(path))
        repack_section_asset(path, target, asset_name)
        yield target
    finally:
        shutil.rmtree(directory, ignore_errors=True)


def _check_document(document, gui, asset):
    # FreeCAD creates the objects declared under Objects; a type anywhere else is refused as well.
    declared = document.findall("./Objects/Object")
    for element in [*declared, *document.iter("Object")]:
        kind = element.get("type")
        if kind != SKETCH_TYPE and (kind is not None or element in declared):
            raise SectionAssetRefused(
                asset, translate("MaxProFrame", "contains a {type} object").format(type=kind or "?")
            )
    if not declared:
        raise SectionAssetRefused(asset, translate("MaxProFrame", "contains no sketch"))
    if _holds_python(document) or (gui is not None and _holds_python(gui, view_providers=True)):
        raise SectionAssetRefused(asset, translate("MaxProFrame", "contains Python objects"))
    if _links_elsewhere(document) or (gui is not None and _links_elsewhere(gui)):
        raise SectionAssetRefused(asset, translate("MaxProFrame", "links to other documents"))
