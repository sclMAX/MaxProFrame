"""MaxProFrame translates its own texts under one context, MaxProFrame, and every one of them is in the catalogs.

Addons#220 L3: the texts were split between frameforge, FrameForge and MaxProFrame. The command texts keep their
FreeCAD contexts (MaxProFrame_<Command>), property tooltips App::Property, and toolbar and menu names Workbench,
the context FreeCAD translates them with.
"""

import ast
import pathlib
import unittest
import xml.etree.ElementTree as ET  # nosec B405 - parses the catalogs of this repository

ROOT = pathlib.Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "freecad" / "maxproframe"
TRANSLATIONS = PACKAGE / "resources" / "translations"
MARKERS = {"translate", "QT_TRANSLATE_NOOP", "QT_TR_NOOP"}
LEGACY_CONTEXTS = {"frameforge", "FrameForge"}


def literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def marked_texts(path):
    """(context, source, disambiguation, line) of every translate()/QT_TRANSLATE_NOOP() call with a literal context.

    The source is None when the code passes a variable, the disambiguation when it gives none.
    """
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call) or len(node.args) < 2:
            continue
        name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", None)
        context = literal(node.args[0])
        if name in MARKERS and context is not None:
            disambiguation = literal(node.args[2]) if len(node.args) > 2 else None
            yield context, literal(node.args[1]), disambiguation, node.lineno


def code_texts():
    """{(context, source, disambiguation): [module:line, ...]} of the texts the package marks for translation."""
    texts = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        for context, source, disambiguation, line in marked_texts(path):
            texts.setdefault((context, source, disambiguation), []).append(f"{path.relative_to(PACKAGE)}:{line}")
    return texts


def catalog(name):
    """{(context, source, disambiguation): finished} of the messages of a catalog still in use."""
    messages = {}
    for context in ET.parse(TRANSLATIONS / name).getroot().iter("context"):  # nosec B314
        for message in context.iter("message"):
            translation = message.find("translation")
            kind = translation.get("type") if translation is not None else "unfinished"
            if kind in ("vanished", "obsolete"):
                continue
            key = (context.findtext("name"), message.findtext("source"), message.findtext("comment"))
            messages[key] = kind is None and bool(translation.text)
    return messages


def unchecked_calls(path):
    """translate()/QT_TRANSLATE_NOOP() calls the checks below cannot read: a context that is not a literal, or a
    disambiguation passed by keyword. ``obj.translate(vector)`` (geometry) is not a translation call."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id not in MARKERS:
            continue
        if not node.args or literal(node.args[0]) is None or node.keywords:
            yield f"{path.relative_to(PACKAGE)}:{node.lineno}"


class TranslationContextTest(unittest.TestCase):
    def test_every_translation_call_has_a_literal_context(self):
        self.assertEqual([place for path in sorted(PACKAGE.rglob("*.py")) for place in unchecked_calls(path)], [])

    def test_no_module_translates_under_the_frameforge_contexts(self):
        legacy = sorted(
            place for (context, _, _), places in code_texts().items() if context in LEGACY_CONTEXTS for place in places
        )
        self.assertEqual(legacy, [])

    def test_every_maxproframe_and_workbench_text_has_a_spanish_message(self):
        spanish = catalog("maxproframe_es.ts")
        missing = sorted(
            (context, source, disambiguation or "", places[0])
            for (context, source, disambiguation), places in code_texts().items()
            if context in ("MaxProFrame", "Workbench")
            and source is not None
            and not spanish.get((context, source, disambiguation))
        )
        self.assertEqual(missing, [])

    def test_the_catalogs_have_no_frameforge_context(self):
        for name in ("maxproframe_es.ts", "maxproframe_ru.ts"):
            with self.subTest(catalog=name):
                self.assertEqual(sorted(key for key in catalog(name) if key[0] in LEGACY_CONTEXTS), [])
