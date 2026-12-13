import math
import os
import re
from collections import Counter, defaultdict

import FreeCAD as App

from freecad.maxproframe._utils import (
    check_choice,
    get_profile_from_extrudedcutout,
    get_profile_from_trimmedbody,
    is_extrudedcutout,
    is_foldedbar,
    is_pattern_link,
    is_trimmedbody,
    resolve_object,
)
from freecad.maxproframe.ff_tools import ICONPATH, PROFILEIMAGES_PATH, PROFILESPATH, UIPATH, translate
from freecad.maxproframe.version import __version__ as ff_version

# The optional count populate_ids appends to an ID: "12 x3".
COUNT_SUFFIX = re.compile(r" x[1-9][0-9]*\Z")
# Relative tolerance on the measures of two finished solids that are the same piece. Float noise between copies
# of one piece, moved or turned, is about 1e-14; a hole moved 0.05 mm along a 400 mm tube changes them by 1e-6.
SHAPE_TOLERANCE = 1e-6
# Numbering mode of the profiles and of the links for each numbering type.
NUMBERING_MODES = {
    "all_numbers": ("number", "number"),
    "all_letters": ("letter", "letter"),
    "number_for_profiles_letters_for_links": ("number", "letter"),
    "letters_for_profiles_number_for_links": ("letter", "number"),
}
# Numbering schemes, in the order of the Populate IDs panel, and the IdGenerator strategy of each.
NUMBERING_SCHEMES = {
    "fill_selection": "fill_gaps",
    "fill_document": "fill_gaps",
    "continue_document": "continue",
    "start_at": "start_at",
}


def ambiguous_prefix(prefix, mode):
    """True when ``prefix`` ends in a character of the ``mode`` numbering: "P" + "A" reads back as "PA"."""
    return bool(re.search(r"[A-Za-z]\Z" if mode == "letter" else r"[0-9]\Z", prefix))


def count_like_prefix(prefix, mode):
    """True when ``prefix`` + a number reads back as a count: "P x" + "3" is P with COUNT_SUFFIX " x3"."""
    return mode == "number" and bool(COUNT_SUFFIX.search(prefix + "1"))


def letters_to_int(s: str) -> int:
    """
    'A' -> 1
    'Z' -> 26
    'AA' -> 27
    """
    s = s.strip().upper()
    value = 0
    for c in s:
        if not ("A" <= c <= "Z"):
            raise ValueError(f"Invalid letter ID: {s}")
        value = value * 26 + (ord(c) - ord("A") + 1)
    return value


def int_to_letters(n: int) -> str:
    """
    1 -> 'A'
    26 -> 'Z'
    27 -> 'AA'
    """
    if n <= 0:
        raise ValueError("Letter IDs must be >= 1")

    result = []
    while n > 0:
        n -= 1
        n, r = divmod(n, 26)
        result.append(chr(ord("A") + r))
    return "".join(reversed(result))


def number_str_to_int(s: str) -> int:
    return int(s)


def int_to_number_str(n: int) -> str:
    if n <= 0:
        raise ValueError("Numeric IDs must be >= 1")
    return str(n)


class IdGenerator:
    def __init__(self, used_ids: set[str], mode: str, strategy: str, start_value: str | None = None, prefix: str = ""):
        """
        mode: "number" or "letter"
        strategy: "start_at", "continue", "fill_gaps"
        start_value: string, e.g. "1" or "A"
        prefix: put before every ID; only the used IDs that carry it are reserved
        """
        self.mode = mode
        self.strategy = strategy
        self.prefix = prefix

        # Choose converters
        if mode == "number":
            self.to_int = number_str_to_int
            self.from_int = int_to_number_str
        elif mode == "letter":
            self.to_int = letters_to_int
            self.from_int = int_to_letters
        else:
            raise ValueError("mode must be 'number' or 'letter'")

        # Convert used ids to ints
        self.used = set()
        for s in used_ids:
            # Reserve the ID, not the optional count appended by populate_ids.
            s = COUNT_SUFFIX.sub("", s)
            if not s.startswith(prefix):
                continue  # another prefix: another numbering
            try:
                self.used.add(self.to_int(s[len(prefix) :]))
            except Exception:
                pass  # ignore invalid IDs if needed

        # Initialize cursor
        if strategy == "start_at":
            if start_value is None:
                raise ValueError("start_value required for start_at")
            self.cursor = self.to_int(start_value)

        elif strategy == "continue":
            self.cursor = max(self.used) + 1 if self.used else 1

        elif strategy == "fill_gaps":
            self.cursor = 1

        else:
            raise ValueError("Unknown strategy")

    def next(self) -> str:
        n = self.cursor

        if self.strategy == "fill_gaps":
            while n in self.used:
                n += 1
        else:
            while n in self.used:
                n += 1

        # Reserve it
        self.used.add(n)

        # Move cursor forward for next call
        self.cursor = n + 1

        return self.prefix + self.from_int(n)


def profile_source(profile):
    """The profile a trim or cutout is made from, which holds its ID; a profile is its own source.

    A Profile Pattern copy has the source of the piece it copies.
    """
    if is_pattern_link(profile) and profile.LinkedObject is not None:
        return profile_source(profile.LinkedObject)
    if is_trimmedbody(profile):
        return get_profile_from_trimmedbody(profile)
    if is_extrudedcutout(profile):
        return get_profile_from_extrudedcutout(profile)
    return profile


def set_profile_pid(profile, pid):
    if is_pattern_link(profile) and profile.LinkedObject is not None:
        # A Profile Pattern copy carries the ID of the piece it copies.
        profile = profile.LinkedObject
    source = profile_source(profile)
    source.PID = pid
    # Keep the selected object's BOM data current without waiting for recompute.
    if source is not profile:
        profile.PID = pid
    sync_copies(source)


def pattern_copies(source):
    """The Profile Pattern copies of the profile ``source``, or of a trim or cutout of it."""
    return [
        obj for obj in getattr(source, "InListRecursive", ()) if is_pattern_link(obj) and profile_source(obj) is source
    ]


def sync_copies(source):
    """Give the Profile Pattern copies of ``source``, or of a trim or cutout of it, the ID of what they copy."""
    for obj in pattern_copies(source):
        if obj.PID != obj.LinkedObject.PID:
            obj.PID = obj.LinkedObject.PID


def originals(pieces):
    """``pieces`` with the Profile Pattern copies left out, and the pieces they copy added once when missing."""
    seen = {id(obj) for obj in pieces if not is_pattern_link(obj)}
    found = []
    for obj in pieces:
        if is_pattern_link(obj):
            obj = obj.LinkedObject
            if obj is None or id(obj) in seen:
                continue
            seen.add(id(obj))
        found.append(obj)
    return found


def set_piece_pid(source, pid):
    """Write ``pid`` on a profile and on the trims and cutouts made from it, as their recompute copies it.

    Their Profile Pattern copies follow; a copy itself takes it from its profile.
    """
    if is_pattern_link(source):
        return
    for obj in (source, *getattr(source, "InListRecursive", ())):
        if obj is not source and not (is_trimmedbody(obj) or is_extrudedcutout(obj)):
            continue
        if getattr(obj, "PID", pid) != pid and profile_source(obj) is source:
            obj.PID = pid
    sync_copies(source)


def profile_family(obj):
    """The custom profile label, or the family."""
    custom = getattr(obj, "CustomProfile", None)
    if custom:
        return getattr(getattr(custom, "LinkedObject", custom), "Label", "CustomProfile")
    return getattr(obj, "Family", "N/A")


def shape_measures(obj):
    """Measures of the finished solid that its placement does not change, or None when it has no solid.

    Faces, volume, area and principal moments of inertia of each solid: the same piece moved, rotated or turned
    end for end has the same measures. A piece and its mirror image have the same measures too.
    """
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull() or not shape.Solids:
        return None
    return sorted(
        (len(solid.Faces), solid.Volume, solid.Area, *sorted(solid.PrincipalProperties["Moments"]))
        for solid in shape.Solids
    )


def same_measures(a, b):
    return len(a) == len(b) and all(
        x[0] == y[0] and all(math.isclose(u, v, rel_tol=SHAPE_TOLERANCE) for u, v in zip(x[1:], y[1:]))
        for x, y in zip(a, b)
    )


def group_identical_profiles(profiles):
    """Profiles of the same material, family and size whose finished solids are the same shape, wherever placed.

    Objects without a solid are grouped by their length, cutting angles and cutout flag, as before.
    """
    groups = []
    for obj in profiles:
        measures = shape_measures(obj)
        if measures is None and is_foldedbar(obj):
            # A Folded Bar has no cutting angles: its developed length tells it apart.
            key = (profile_family(obj), round(float(obj.DevelopedLength.Value), 1), obj.Material, obj.SizeName)
        elif measures is None:
            key = (
                profile_family(obj), round(float(obj.Length.Value), 1), obj.Material, obj.SizeName,
                obj.CuttingAngleA, obj.CuttingAngleB, obj.Cutout,
            )  # fmt: skip
        else:
            key = (profile_family(obj), obj.Material, obj.SizeName)
        for group_key, group_measures, members in groups:
            if measures and group_measures:
                same_shape = same_measures(measures, group_measures)
            else:
                same_shape = measures is group_measures
            if group_key == key and same_shape:
                members.append(obj)
                break
        else:
            groups.append((key, measures, [obj]))
    return [members for _, _, members in groups]


def update_counts(pieces, assigned, vacated, write):
    """Give every piece left with an ID numbered here the count of the document pieces that carry it.

    ``vacated``: IDs the selection carried before; only the pieces that show a count get it updated.
    """
    unique = list({id(p): p for p in pieces}.values())
    counts = Counter(COUNT_SUFFIX.sub("", getattr(p, "PID", "")) for p in unique)
    for piece in unique:
        pid = getattr(piece, "PID", "")
        base = COUNT_SUFFIX.sub("", pid)
        if base and (base in assigned or base in vacated and pid != base):
            write(piece, f"{base} x{counts[base]}")


def set_link_pid(link, pid):
    if link.PID != pid:
        link.PID = pid


def check_prefix(prefix, mode, kind):
    """ValueError when IDs of ``mode`` with ``prefix`` read back as other IDs; ``kind``: "profiles" or "links"."""
    if ambiguous_prefix(prefix, mode):
        raise ValueError(
            f"The {kind} prefix '{prefix}' cannot end in a {'letter' if mode == 'letter' else 'digit'} "
            f"when its IDs use {mode}s."
        )
    if count_like_prefix(prefix, mode):
        raise ValueError(
            f'The {kind} prefix \'{prefix}\' cannot end in " x" when its IDs use numbers: "{prefix}" + "3" reads back '
            f"as {prefix[:-2]} with a count of 3."
        )


def check_start(value, mode):
    """ValueError naming the valid form when ``value`` cannot be the first ID of the ``mode`` numbering.

    A number is a whole number from 1 ("1" or 1); a letter is letters A-Z in either case ("A", "aa").
    """
    if mode == "number":
        text = str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""
        if not re.fullmatch("[0-9]+", text) or int(text) < 1:
            raise ValueError(f"start number must be a whole number ≥ 1, got {value!r}")
    elif not isinstance(value, str) or not re.fullmatch("[A-Za-z]+", value.strip()):
        raise ValueError(f"start letter must be letters A-Z, such as A or AA, got {value!r}")


def add_link_properties(link: "App.DocumentObject") -> None:
    """Give a link the ``PID`` and ``MaxProFrameVersion`` of a MaxProFrame Link when it lacks them.

    Links have no specific proxy: call it on a link made outside MaxProFrame before ``populate_ids`` numbers it (an
    App::Link without its own ``PID`` reads the one of what it links).
    """
    if not hasattr(link, "PID"):
        link.addProperty(
            "App::PropertyString",
            "PID",
            "MaxProFrame",
            "Profile ID",
        ).PID = ""

    if not hasattr(link, "MaxProFrameVersion"):
        link.addProperty(
            "App::PropertyString",
            "MaxProFrameVersion",
            "MaxProFrame",
            "MaxProFrame version used to create the object",
        ).MaxProFrameVersion = ff_version


def populate_ids(
    sel_profiles: "list[App.DocumentObject | str]",
    sel_links: "list[App.DocumentObject | str]",
    doc_profiles: "list[App.DocumentObject]",
    doc_links: "list[App.DocumentObject]",
    numbering_type: str,
    allow_duplicated: bool,
    group_ids_for_identical: bool,
    include_part_count_in_pid: bool,
    keep_existing: bool,
    numbering_scheme: str,
    start_number: str = "1",
    start_letter: str = "A",
    profiles_prefix: str = "",
    links_prefix: str = "",
    *,
    doc: "App.Document | None" = None,
) -> None:
    """Write the ``PID`` of the pieces ``sel_profiles`` and of the links ``sel_links``, as Populate IDs does.

    ``sel_profiles``: profiles, trims, cutouts, Folded Bars and Profile Pattern copies (a copy is numbered through
    the piece it copies); ``sel_links``: other App::Link objects with a ``PID`` (``add_link_properties``). Each is
    an object or its Name in ``doc`` (by default the active document); expand groups, Parts and fusions first with
    ``get_profiles_and_links_from_object``. ``doc_profiles`` and ``doc_links``: the pieces and links of the whole
    document whose IDs are taken already (``get_profiles_and_links_from_document``).

    ``numbering_type``: a key of ``NUMBERING_MODES``; ``numbering_scheme``: a key of ``NUMBERING_SCHEMES``.
    ``start_number`` ("1") and ``start_letter`` ("A") start the "start_at" scheme; only the value of a kind that
    gets IDs is read (with numbers for profiles and letters for links, the start letter of a call numbering only
    profiles is ignored). A prefix goes before every ID of its kind. ``group_ids_for_identical`` gives identical
    pieces one ID, ``include_part_count_in_pid`` appends their count (" x3"), ``keep_existing`` numbers only the
    pieces without an ID.

    ValueError, before anything is written, for: a Name in no object; an unknown numbering type or scheme; a
    prefix ending in a letter when its IDs use letters ("P" + "A" reads back as "PA"), in a digit when they use
    numbers, or in " x" when they use numbers ("P x" + "3" reads back as a count); with "start_at", a start number
    that is not a whole number from 1 or a start letter that is not letters A-Z. No transaction, no recompute.
    """
    sel_profiles = [resolve_object(obj, doc) for obj in sel_profiles]
    sel_links = [resolve_object(obj, doc) for obj in sel_links]
    profiles_mode, links_mode = NUMBERING_MODES[check_choice(numbering_type, list(NUMBERING_MODES), "numbering type")]
    strategy = NUMBERING_SCHEMES[check_choice(numbering_scheme, list(NUMBERING_SCHEMES), "numbering scheme")]
    check_prefix(profiles_prefix, profiles_mode, "profiles")
    check_prefix(links_prefix, links_mode, "links")
    start_values = {"number": start_number, "letter": start_letter}

    # A Profile Pattern copy is numbered through the piece it copies: it takes that ID.
    sel_profiles = originals(sel_profiles)

    if keep_existing:
        # Pieces that already have an ID keep it: only the others are numbered.
        kept_profiles = {getattr(o, "PID", "") for o in sel_profiles if getattr(o, "PID", "")}
        kept_links = {getattr(o, "PID", "") for o in sel_links if getattr(o, "PID", "")}
        sel_profiles = [o for o in sel_profiles if not getattr(o, "PID", "")]
        sel_links = [o for o in sel_links if not getattr(o, "PID", "")]

    # A kind with nothing to number reads no first value: its numbering is never started.
    shared = (links_mode, links_prefix) == (profiles_mode, profiles_prefix)
    profiles_numbered = bool(sel_profiles) or (shared and bool(sel_links))
    links_numbered = bool(sel_links) and not shared
    if strategy == "start_at":
        # A first number or letter that is no ID raises ValueError here, before anything is written.
        for mode, numbered in ((profiles_mode, profiles_numbered), (links_mode, links_numbered)):
            if numbered:
                check_start(start_values[mode], mode)

    if allow_duplicated:
        profiles_used = set()
        links_used = set()

    else:
        if numbering_scheme == "fill_selection":
            # The selection is numbered again from the start: the rest of the document is ignored,
            # only the IDs kept in the selection are reserved.
            profiles_used = kept_profiles if keep_existing else set()
            links_used = kept_links if keep_existing else set()
        else:
            profiles_used = {getattr(o, "PID", "") for o in doc_profiles if getattr(o, "PID", "")}
            links_used = {getattr(o, "PID", "") for o in doc_links if getattr(o, "PID", "")}
            if not keep_existing:
                # The selection is numbered again: its own IDs are free.
                profiles_used -= {getattr(o, "PID", "") for o in sel_profiles if getattr(o, "PID", "")}
                links_used -= {getattr(o, "PID", "") for o in sel_links if getattr(o, "PID", "")}

    if profiles_mode == links_mode:
        # One numbering for both kinds: an ID is unique among the profiles and links that carry its prefix.
        profiles_used = links_used = profiles_used | links_used
    gen_profiles = gen_links = None
    if profiles_numbered:
        gen_profiles = IdGenerator(
            profiles_used, profiles_mode, strategy, start_values[profiles_mode], prefix=profiles_prefix
        )
    if shared:
        gen_links = gen_profiles
    elif links_numbered:
        # Each numbering reserves only the IDs that carry its prefix: "P-1" and "L-1" do not clash.
        gen_links = IdGenerator(links_used, links_mode, strategy, start_values[links_mode], prefix=links_prefix)

    # group profiles / links if needed
    if group_ids_for_identical:
        group_links_key_func = lambda obj: (
            # obj.Parent, # ???
            obj.LinkedObject.Label,
            getattr(obj.LinkedObject, "Price", "N/A"),
        )

        links_grouped = defaultdict(list)
        # IDs the selection leaves: the pieces still carrying them get their count updated.
        vacated_profiles = {COUNT_SUFFIX.sub("", getattr(o, "PID", "")) for o in sel_profiles}
        vacated_links = {COUNT_SUFFIX.sub("", getattr(o, "PID", "")) for o in sel_links}
        assigned_profiles, assigned_links = set(), set()

        for group in group_identical_profiles(sel_profiles):
            pid = gen_profiles.next()
            assigned_profiles.add(pid)
            for p in group:
                set_profile_pid(p, pid)

        for sl in sel_links:
            links_grouped[group_links_key_func(sl)].append(sl)

        for _, group in links_grouped.items():
            pid = gen_links.next()
            assigned_links.add(pid)
            for l in group:
                l.PID = pid

        if include_part_count_in_pid:
            # The count covers every piece of the document left with the ID, selected or not.
            sources = [s for s in map(profile_source, sel_profiles) if s is not None]
            update_counts([*sources, *doc_profiles], assigned_profiles, vacated_profiles, set_piece_pid)
            update_counts([*sel_links, *doc_links], assigned_links, vacated_links, set_link_pid)

    else:
        for sp in sel_profiles:
            set_profile_pid(sp, gen_profiles.next())
        for sl in sel_links:
            sl.PID = gen_links.next()


def own_pid(obj):
    """The PID property of ``obj`` itself, else "".

    A link Populate IDs never numbered has none, and an App::Link reads the PID of what it links.
    """
    return obj.PID if "PID" in obj.PropertiesList else ""


def ids_to_clear(profiles, links):
    """The objects Reset IDs changes, with their current ID: a trim or cutout and its source profile both.

    A Profile Pattern copy is reset through the piece it copies (see set_profile_pid): that piece, its profile and
    the copies left showing an ID cleared are changed too.
    """
    written, candidates = set(), []
    for obj in profiles:
        piece = obj.LinkedObject if is_pattern_link(obj) and obj.LinkedObject is not None else obj
        source = profile_source(piece)
        written.update((piece.Name, source.Name))
        candidates += [obj, piece, source, *pattern_copies(source)]

    def changed(obj):
        if obj.Name in written:
            return True
        # A copy takes the ID of the piece it copies once that is cleared.
        linked = obj.LinkedObject if is_pattern_link(obj) else None
        return linked is not None and (linked.Name in written or not own_pid(linked))

    cleared, seen = [], set()
    for obj in [o for o in candidates if changed(o)] + list(links):
        pid = own_pid(obj)
        if pid and obj.Name not in seen:
            seen.add(obj.Name)
            cleared.append((obj, pid))
    return cleared


def reset_ids(
    profiles: "list[App.DocumentObject | str]",
    links: "list[App.DocumentObject | str]",
    *,
    doc: "App.Document | None" = None,
) -> "list[tuple[App.DocumentObject, str]]":
    """Clear the IDs of the pieces ``profiles`` and of the links ``links``, as Reset IDs does.

    Each is an object or its Name in ``doc`` (by default the active document); expand groups, Parts and fusions
    first with ``get_profiles_and_links_from_object``. A trim or cutout is cleared on its source profile too, a
    Profile Pattern copy through the piece it copies. Returns ``ids_to_clear``: each object changed with the ID it
    had. ValueError, before anything is cleared, for a Name in no object. No transaction, no recompute.
    """
    profiles = [resolve_object(obj, doc) for obj in profiles]
    links = [resolve_object(obj, doc) for obj in links]
    cleared = ids_to_clear(profiles, links)
    # A trim or cutout copies its ID from the source profile: clear it there too.
    for obj in profiles:
        set_profile_pid(obj, "")
    for obj in links:
        if own_pid(obj):
            obj.PID = ""
    return cleared
