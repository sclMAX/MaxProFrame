"""MaxProFrame's AGENT_API v1 adapter, freecad/maxproframe/agent_tools.py (odd/tasks/headless-factories.md, T6: S8 as
lifted by L15; contract: MaxFCAgent docs/adr/0001-agent-api-v1.md).

The structural tests check the module as the core's discovery does. The headless tests run in a freecadcmd child: the
skill's worked example and the refused params go through the TOOLS entries as the core calls them, fn(**params) plus
doc= and warnings= when the function takes them, then a recompute after a mutating tool.
"""

import importlib
import inspect
import json
import os
import re
import sys
import unittest

from test_headless_import import REPO, run_in_freecadcmd

PACKAGE = "freecad.maxproframe"
ID = re.compile(r"^[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*$")
ENTRY_KEYS = {"id", "doc", "input", "fn", "mutating", "example"}
# Names a tool's params may not take: the ADR's, which is canonical (L27: "params" is not reserved).
RESERVED = {"document", "doc", "warnings"}
SCHEMA_KEYS = {"type", "properties", "required", "items", "enum", "minimum", "maximum", "additionalProperties"}
TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "null": lambda v: v is None,
}
READ_ONLY = {"find_profiles"}
# The schema properties whose description names a factory default, and the factory function that owns it.
STATED_DEFAULTS = {
    ("make_profile", "alignment"): "profile_factory:make_profile",
    ("make_profile", "one_piece"): "profile_factory:make_profile",
    ("end_miter", "extend"): "create_end_miter_tool:make_end_miter_profile",
    ("make_bom", "stock_length"): "create_bom:make_bom_from_objects",
    ("make_bom", "kerf"): "create_bom:make_bom_from_objects",
}
STATED_DEFAULT = re.compile(r"the factory default \(currently ([^)]*)\)")
# The core's describe tool, which hands MaxProFrame objects to agent_tools.describe (MaxFCAgent tools/describe.py).
CORE_DESCRIBE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["object"],
    "properties": {"object": {"type": "string"}, "sub": {"type": "string"}},
}
JSON_BLOCK = re.compile(r"^```json\n(.*?)^```", re.S | re.M)


def schema_errors(schema, value, path="params"):
    """Errors of ``value`` against the ADR's schema subset, as MaxFCAgent's schema.validate finds them."""
    names = schema.get("type", list(TYPES))
    names = names if isinstance(names, list) else [names]
    if not any(TYPES[name](value) for name in names):
        return [f"{path}: expected {names}, got {value!r}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{path}: {value!r} is not one of {schema['enum']}"]
    errors = []
    if TYPES["number"](value) and not schema.get("minimum", value) <= value <= schema.get("maximum", value):
        errors.append(f"{path}: {value} out of range")
    if isinstance(value, dict):
        properties, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
        errors += [f"{path}.{name}: is required" for name in schema.get("required", []) if name not in value]
        for name, item in value.items():
            if name in properties:
                errors += schema_errors(properties[name], item, f"{path}.{name}")
            elif extra is False:
                errors.append(f"{path}.{name}: unknown field")
            elif isinstance(extra, dict):
                errors += schema_errors(extra, item, f"{path}.{name}")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            errors += schema_errors(schema["items"], item, f"{path}[{index}]")
    return errors


def schema_nodes(schema, path="input"):
    """(path, node) of ``schema`` and of every schema inside it."""
    yield path, schema
    for name, sub in schema.get("properties", {}).items():
        yield from schema_nodes(sub, f"{path}.properties.{name}")
    if "items" in schema:
        yield from schema_nodes(schema["items"], f"{path}.items")
    if isinstance(schema.get("additionalProperties"), dict):
        yield from schema_nodes(schema["additionalProperties"], f"{path}.additionalProperties")


def stated(default):
    """``default`` as a schema description writes it."""
    if isinstance(default, bool):
        return json.dumps(default)
    if isinstance(default, tuple):
        return ", ".join(default)
    return f"{default:g} mm"


def column(letter):
    """Index in a row of ``agent_tools.make_bom`` of the cell of column ``letter``."""
    return ord(letter) - ord("A")


def factory(path):
    """The factory function of ``path`` ("module:function" in the package)."""
    module, name = path.split(":")
    return getattr(importlib.import_module(f"{PACKAGE}.{module}"), name)


def skill_text(module):
    with open(os.path.join(os.path.dirname(module.__file__), module.SKILL), encoding="utf-8") as handle:
        return handle.read()


class AdapterStructureTest(unittest.TestCase):
    """The rules MaxFCAgent's discovery validates, plus the signatures the core calls with fn(**params)."""

    @classmethod
    def setUpClass(cls):
        cls.module = importlib.import_module(PACKAGE + ".agent_tools")
        cls.tools = {entry.get("id"): entry for entry in cls.module.TOOLS}

    def test_module_contract(self):
        self.assertIs(type(self.module.AGENT_API), int)
        self.assertEqual(1, self.module.AGENT_API)
        self.assertIsInstance(self.module.TOOLS, list)
        self.assertEqual(len(self.module.TOOLS), len(self.tools), "tool ids are unique")
        parameters = inspect.signature(self.module.describe).parameters
        self.assertEqual(["obj", "sub", "doc"], list(parameters))
        self.assertEqual(None, parameters["sub"].default)
        self.assertEqual(inspect.Parameter.KEYWORD_ONLY, parameters["doc"].kind)
        summary = next(line for line in skill_text(self.module).splitlines() if line.strip() and line[0] != "#")
        self.assertTrue(summary.endswith("."), summary)

    def test_every_entry_follows_the_adr(self):
        self.assertEqual(
            {"find_profiles", "make_profile", "end_miter", "notch", "extend_cut", "make_bom"},
            set(self.tools),
        )
        for tool_id, entry in self.tools.items():
            with self.subTest(tool=tool_id):
                self.assertLessEqual(set(entry), ENTRY_KEYS)
                self.assertLessEqual({"id", "doc", "input", "fn"}, set(entry))
                self.assertRegex(tool_id, ID)
                self.assertTrue(isinstance(entry["doc"], str) and entry["doc"].strip())
                schema = entry["input"]
                self.assertEqual("object", schema["type"])
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(set(), RESERVED & set(schema["properties"]))
                for path, node in schema_nodes(schema):
                    self.assertLessEqual(set(node) - {"description"}, SCHEMA_KEYS, path)
                    names = node.get("type", [])
                    self.assertLessEqual(set(names if isinstance(names, list) else [names]), set(TYPES), path)
                self.assertEqual(tool_id not in READ_ONLY, entry.get("mutating", True))
                self.assertIsInstance(entry.get("mutating", True), bool)
                self.assertEqual([], schema_errors(schema, entry["example"]))

    def test_every_fn_takes_the_schema_params(self):
        for tool_id, entry in self.tools.items():
            with self.subTest(tool=tool_id):
                module, name = entry["fn"].split(":")
                self.assertEqual("agent_tools", module, "tool functions live in agent_tools (ADR: discovery cost)")
                function = getattr(importlib.import_module(f"{PACKAGE}.{module}"), name)
                parameters = inspect.signature(function).parameters
                kinds = {param.kind for param in parameters.values()}
                self.assertFalse(kinds & {inspect.Parameter.VAR_KEYWORD, inspect.Parameter.VAR_POSITIONAL})
                params = {key: param for key, param in parameters.items() if key not in RESERVED}
                schema = entry["input"]
                self.assertEqual(set(schema["properties"]), set(params))
                required = {key for key, param in params.items() if param.default is inspect.Parameter.empty}
                self.assertEqual(required, set(schema.get("required", [])))

    def test_params_left_out_are_left_to_the_factory(self):
        from unittest import mock

        sheet = mock.Mock(getNonEmptyCells=mock.Mock(return_value=[]))
        # tool: (factory, the required params, the factory call they make); every factory mocked returns (sheet, None).
        calls = {
            "make_profile": (
                "profile_factory:make_profile",
                {"edges": [{"name": "Path"}], "family": "Square Hollow"},
                mock.call([("Path", [])], "Square Hollow", doc=None, warnings=None),
            ),
            "end_miter": (
                "create_end_miter_tool:make_end_miter_profile",
                {"trimmed_body": "Bottom", "trimming_boundary": [{"name": "Right"}]},
                mock.call("Bottom", [("Right", "")], doc=None),
            ),
            "notch": (
                "create_notch_tool:make_notch_profile",
                {"body": "Bottom", "target": "Right"},
                mock.call("Bottom", "Right", doc=None),
            ),
            "extend_cut": (
                "create_extend_cut_tool:make_extend_cut_profile",
                {"body": "Bottom", "target": {"name": "Right"}},
                mock.call("Bottom", ("Right", ()), doc=None),
            ),
            "make_bom": ("create_bom:make_bom_from_objects", {"objects": ["Bottom"]}, mock.call(["Bottom"], doc=None)),
        }
        self.assertEqual(set(self.tools) - READ_ONLY, set(calls))
        for tool_id, (path, params, expected) in calls.items():
            with self.subTest(tool=tool_id):
                module, name = path.split(":")
                with mock.patch(f"{PACKAGE}.{module}.{name}", return_value=(sheet, None)) as made:
                    getattr(self.module, tool_id)(**params)
                self.assertEqual([expected], made.call_args_list)

    def test_make_profile_tells_and_passes_the_mode_of_a_bent_path(self):
        from unittest import mock

        entry = self.tools["make_profile"]
        self.assertEqual("boolean", entry["input"]["properties"]["one_piece"]["type"])
        self.assertIn("one bent piece", entry["doc"])
        self.assertNotIn("one profile per edge", entry["input"]["properties"]["edges"]["description"])
        self.assertIn("one_piece", skill_text(self.module))
        with mock.patch(f"{PACKAGE}.profile_factory.make_profile", return_value=[]) as made:
            self.module.make_profile([{"name": "Path"}], "Square Hollow", one_piece=False)
        made.assert_called_once_with([("Path", [])], "Square Hollow", doc=None, warnings=None, one_piece=False)

    def test_stated_defaults_are_the_factory_defaults(self):
        # Pinning (R2-adapter-duplicated-defaults): a default a description names is the factory's.
        found = {}
        for tool_id, entry in self.tools.items():
            for name, node in entry["input"]["properties"].items():
                match = STATED_DEFAULT.search(node.get("description", ""))
                if match:
                    found[(tool_id, name)] = match[1]
        self.assertEqual(set(STATED_DEFAULTS), set(found))
        for (tool_id, name), path in STATED_DEFAULTS.items():
            with self.subTest(tool=tool_id, param=name):
                default = inspect.signature(factory(path)).parameters[name].default
                self.assertEqual(stated(default), found[(tool_id, name)])

    def test_find_profiles_limit_is_said_not_to_cap_the_family_list(self):
        limit = self.tools["find_profiles"]["input"]["properties"]["limit"]["description"]
        self.assertIn("not the family list", limit)

    def test_alignment_names_are_the_profile_anchors(self):
        from freecad.maxproframe.profile import ANCHOR_X, ANCHOR_Y

        alignment = self.tools["make_profile"]["input"]["properties"]["alignment"]["properties"]
        self.assertEqual(list(ANCHOR_X), alignment["x"]["enum"])
        self.assertEqual(list(ANCHOR_Y), alignment["y"]["enum"])

    def test_find_profiles_limit_defaults_to_50(self):
        limit = self.tools["find_profiles"]["input"]["properties"]["limit"]
        self.assertEqual(("integer", 1), (limit["type"], limit["minimum"]))
        self.assertEqual(50, inspect.signature(self.module.find_profiles).parameters["limit"].default)

    def test_skill_example_steps_are_valid_tool_calls(self):
        path_block, frame_block = [json.loads(block) for block in JSON_BLOCK.findall(skill_text(self.module))]
        self.assertEqual(["batch", "batch"], [path_block["command"], frame_block["command"]])
        body, sketch = path_block["params"]["steps"]
        self.assertEqual(["partdesign.body", "sketch.create"], [body["command"], sketch["command"]])
        self.assertEqual(["rectangle"], [item["type"] for item in sketch["params"]["geometry"]])
        for index, step in enumerate(frame_block["params"]["steps"]):
            with self.subTest(step=index):
                if step["command"] == "describe":
                    self.assertEqual([], schema_errors(CORE_DESCRIBE, step["params"]))
                    continue
                prefix, _, tool_id = step["command"].partition(".")
                self.assertEqual("maxproframe", prefix)
                self.assertEqual([], schema_errors(self.tools[tool_id]["input"], step["params"]))


SCENARIOS = r"""
import importlib
import inspect
import json
import math
import os
import re
import sys
import traceback

import FreeCAD as App
import Part

import freecad.maxproframe.agent_tools as agent_tools

results = {
    "gui_up": bool(App.GuiUp),
    "loaded": sorted(name for name in sys.modules if name.startswith("freecad.maxproframe")),
}
TOOLS = {"maxproframe." + entry["id"]: entry for entry in agent_tools.TOOLS}


def scenario(function):
    try:
        results[function.__name__] = function()
    except BaseException as error:
        results[function.__name__] = {
            "error": "%s: %s" % (type(error).__name__, error), "trace": traceback.format_exc()[-3000:]
        }
    return function


def to_json(value):
    # The result conversions of the ADR; anything else is not JSON.
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise TypeError("a key is not a string: %r" % list(value))
        return {key: to_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(item) for item in value]
    if isinstance(value, App.DocumentObject):
        return {"name": value.Name, "label": value.Label}
    if isinstance(value, App.Vector):
        return [value.x, value.y, value.z]
    if isinstance(value, App.Placement):
        rotation = value.Rotation
        return {"position": to_json(value.Base), "axis": to_json(rotation.Axis), "angle": math.degrees(rotation.Angle)}
    if isinstance(value, App.Units.Quantity):
        return value.Value
    raise TypeError("%s is not JSON and has no conversion" % type(value).__name__)


def core_describe(params, doc):
    # The core's describe: the adapter whose package holds the object's Proxy answers, through its describe hook.
    obj = doc.getObject(params["object"])
    if not type(getattr(obj, "Proxy", None)).__module__.startswith("freecad.maxproframe."):
        raise TypeError("%s is not a MaxProFrame object: the core would describe it" % params["object"])
    args = (obj,) if params.get("sub") is None else (obj, params["sub"])
    result = to_json(agent_tools.describe(*args, doc=doc))
    json.dumps(result, allow_nan=False)
    return dict(result, describer="maxproframe")


def call(command, params, doc):
    # One tool call as the core makes it; the core's transaction is left out, its recompute is not.
    if command == "describe":
        return core_describe(params, doc)
    entry = TOOLS[command]
    module, name = entry["fn"].split(":")
    function = getattr(importlib.import_module("freecad.maxproframe." + module), name)
    accepted = inspect.signature(function).parameters
    kwargs = dict(params)
    if "doc" in accepted:
        kwargs["doc"] = doc
    warnings = []
    if "warnings" in accepted:
        kwargs["warnings"] = warnings
    result = to_json(function(**kwargs))
    if not isinstance(result, dict):
        result = {"result": result}
    if warnings:
        result["warnings"] = [str(warning) for warning in warnings]
    json.dumps(result, allow_nan=False)
    if entry.get("mutating", True):
        doc.recompute()
    return result


def refused(command, params, doc):
    before = sorted(obj.Name for obj in doc.Objects)
    try:
        call(command, params, doc)
    except Exception as error:
        message = str(error)
        return {"type": type(error).__name__, "message": message, "unchanged": sorted(o.Name for o in doc.Objects) == before}
    return {"type": None, "message": None, "unchanged": sorted(o.Name for o in doc.Objects) == before}


def skill_blocks():
    path = os.path.join(os.path.dirname(agent_tools.__file__), agent_tools.SKILL)
    with open(path, encoding="utf-8") as handle:
        return [json.loads(block) for block in re.findall(r"^```json\n(.*?)^```", handle.read(), re.S | re.M)]


@scenario
def worked_example():
    path_block, frame_block = skill_blocks()
    doc = App.newDocument("FrameSkill")
    # The first block is MaxFCAgent's partdesign.body and sketch.create: the Body and the rectangle they make.
    (rectangle,) = path_block["params"]["steps"][1]["params"]["geometry"]
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = ([f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0], [""])
    sketch.MapMode = "FlatFace"
    (x, y), w, h = rectangle["corner"], rectangle["width"], rectangle["height"]
    corners = [App.Vector(x, y, 0), App.Vector(x + w, y, 0), App.Vector(x + w, y + h, 0), App.Vector(x, y + h, 0)]
    for index in range(4):
        sketch.addGeometry(Part.LineSegment(corners[index], corners[(index + 1) % 4]), False)
    doc.recompute()
    steps = [
        {"command": step["command"], "result": call(step["command"], step["params"], doc)}
        for step in frame_block["params"]["steps"]
    ]
    invalid = [obj.Name for obj in doc.Objects if not obj.isValid()]
    def profile(**params):
        defaults = {"edges": [{"name": "Sketch"}], "family": "Square Hollow", "size": "40x3.0"}
        return refused("maxproframe.make_profile", dict(defaults, **params), doc)

    def miter(body, boundary):
        return refused("maxproframe.end_miter", {"trimmed_body": body, "trimming_boundary": [boundary]}, doc)

    refusals = {
        "family": profile(family="Square Holow"),
        "size": profile(size="40x3"),
        "edge": profile(edges=[{"name": "Sketch", "sub": "Edge9"}]),
        "path": profile(edges=[{"name": "Skecth"}]),
        "parent": profile(parent="Sketch"),
        "body": miter("Profile_00", {"name": "Profile_001"}),
        "boundary": miter("Profile_000", {"name": "Profile_001", "sub": "Face999"}),
        "catalog": refused("maxproframe.find_profiles", {"family": "Square Holow"}, doc),
        "describe": refused("describe", {"object": "Profile_000_Mt", "sub": "Face999"}, doc),
        "bom": refused("maxproframe.make_bom", {"objects": ["Profile_000_MT"]}, doc),
    }
    return {"steps": steps, "invalid": invalid, "refusals": refusals}


@scenario
def placed_profile_and_miter_options():
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

    doc = App.newDocument("PlacedSkill")
    path = doc.addObject("Sketcher::SketchObject", "Path")
    path.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(300, 0, 0)))
    path.addGeometry(Part.LineSegment(App.Vector(300, 0, 0), App.Vector(300, 200, 0)))
    doc.recompute()
    placed = {
        "edges": [{"name": "Path", "sub": "Edge1"}],
        "family": "Square Hollow",
        "size": "Shop 40x30",
        "dims": {"width": 40, "height": 30, "thickness": 3, "radius1": 6, "radius2": 3, "weight": 3.3},
        "alignment": {"x": "Left", "y": "Top"},
        "offset_x": 5.0,
        "offset_y": -2.5,
        "rotation": 90.0,
        "mirror_h": True,
        "mirror_v": True,
        "make_fillet": True,
        "pre_extend": True,
    }
    (profile,) = call("maxproframe.make_profile", placed, doc)["profiles"]
    plain = {"edges": [{"name": "Path", "sub": "Edge2"}], "family": "Square Hollow", "size": "40x3.0"}
    (other,) = call("maxproframe.make_profile", plain, doc)["profiles"]
    miters = [
        call("maxproframe.end_miter", params, doc)["miter"]
        for params in (
            {"trimmed_body": profile["name"], "trimming_boundary": [{"name": other["name"]}], "extend": False,
             "gap": 2.0},
            {"trimmed_body": other["name"], "trimming_boundary": [{"name": profile["name"]}]},
        )
    ]
    obj = doc.getObject(profile["name"])
    defaults = inspect.signature(make_end_miter_profile).parameters
    return {
        "status": obj.getStatusString(),
        "section": [obj.Family, obj.SizeName, obj.Material],
        "dims": [obj.ProfileWidth, obj.ProfileHeight, obj.Thickness, obj.RadiusLarge, obj.RadiusSmall],
        "weight": obj.LinearWeight,
        "fillet": obj.MakeFillet,
        "anchor": [obj.AnchorX, obj.AnchorY],
        "offset": [obj.OffsetX.Value, obj.OffsetY.Value],
        "rotation": obj.RotationAngle,
        "mirror": [obj.MirrorH, obj.MirrorV],
        "extended": [obj.OffsetA, obj.OffsetB],
        "miters": [[o.MiterExtend, o.MiterGap.Value] for o in (doc.getObject(m["name"]) for m in miters)],
        "factory": [defaults["extend"].default, defaults["gap"].default],
    }


@scenario
def notch_and_extend_cut():
    doc = App.newDocument("TrimSkill")
    path = doc.addObject("Sketcher::SketchObject", "Path")
    path.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(300, 0, 0)))
    path.addGeometry(Part.LineSegment(App.Vector(300, 0, 0), App.Vector(300, 200, 0)))
    doc.recompute()
    made = call("maxproframe.make_profile", {"edges": [{"name": "Path"}], "family": "Square Hollow", "size": "40x3.0"}, doc)
    bottom, right = (ref["name"] for ref in made["profiles"])
    faces = [
        call("describe", {"object": right, "sub": "Face%d" % index}, doc)["subelement"]
        for index in range(1, len(doc.getObject(right).Shape.Faces) + 1)
    ]
    left = next(f for f in faces if (f.get("role"), f.get("side"), f.get("layer")) == ("side", "left", "outer"))
    # The face as describe gives it, label included, goes back unchanged.
    target = dict(left["owner"], sub=left["sub"])
    cut = call("maxproframe.extend_cut", {"body": bottom, "target": target}, doc)["extend_cut"]
    # A Label goes in where a Name does (L20): the notch target by its Label.
    label = made["profiles"][0]["label"]
    notch = call("maxproframe.notch", {"body": right, "target": label, "gap": 1.0}, doc)["notch"]
    objects = [doc.getObject(ref["name"]) for ref in (cut, notch)]
    t = "maxproframe."
    return {
        "names": [bottom, right],
        "label": label,
        "face": left["sub"],
        "status": [obj.getStatusString() for obj in objects],
        "type": [obj.TrimmedProfileType for obj in objects],
        "body": [obj.TrimmedBody.Name for obj in objects],
        "boundary": [[[link[0].Name, list(link[1])] for link in obj.TrimmingBoundary] for obj in objects],
        "gap": objects[1].TrimGap.Value,
        "refusals": {
            "face": refused(t + "extend_cut", {"body": bottom, "target": {"name": right, "sub": "Edge1"}}, doc),
            "target": refused(t + "notch", {"body": right, "target": "Botom"}, doc),
        },
    }


@scenario
def catalog_shapes():
    from freecad.maxproframe.profile_factory import find_profiles

    every = find_profiles()
    families = {}
    for entry in every:
        families.setdefault(entry["family"], []).append(entry["material"])
    return {
        "catalog": {family: [len(materials), sorted(set(materials))] for family, materials in families.items()},
        "sizes": len(every),
        "hollow": len(find_profiles("Square Hollow")),
        "matches": len(find_profiles(query="40x3.0")),
        "no_filter": call("maxproframe.find_profiles", {}, None),
        "family": call("maxproframe.find_profiles", {"family": "Square Hollow", "limit": 3}, None),
        "query": call("maxproframe.find_profiles", {"query": "40x3.0", "limit": 1000}, None),
    }


print("HEADLESS-RESULT " + json.dumps(results))
"""

# Valid options in the messages of _utils.resolve_object, check_subelement and check_choice.
NO_OBJECT = r"No object named or labelled '{}' in document '\w+'\. (Valid|Closest): .*\b{}\b"
NOT_A_FACE = r"'{}' is not a face of {} \('[^']+'\)\. Valid: Face1\.\.Face\d+$"


class HeadlessAgentToolsTest(unittest.TestCase):
    """The adapter imports, and its tools run, without the GUI."""

    @classmethod
    def setUpClass(cls):
        cls.module = importlib.import_module(PACKAGE + ".agent_tools")
        prelude = f"import freecad\nfreecad.__path__.insert(0, {str(REPO / 'freecad')!r})\n"
        cls.results = run_in_freecadcmd(prelude + SCENARIOS, timeout=600)

    def scenario(self, name):
        self.assertFalse(self.results["gui_up"], "freecadcmd must run without the GUI")
        result = self.results[name]
        self.assertNotIn("error", result, result.get("trace"))
        return result

    def assertRefused(self, refusal, pattern):
        """``refusal`` is a ValueError (the core's invalid_params) matching ``pattern`` that changed nothing."""
        self.assertEqual("ValueError", refusal["type"], refusal["message"])
        self.assertRegex(refusal["message"], pattern)
        self.assertTrue(refusal["unchanged"], refusal["message"])

    def test_discovery_imports_no_factory(self):
        self.assertFalse(self.results["gui_up"])
        loaded = set(self.results["loaded"]) - {PACKAGE, PACKAGE + ".version"}
        self.assertEqual({PACKAGE + ".agent_tools"}, loaded)

    def test_worked_example_builds_a_mitered_frame_and_its_cut_list(self):
        result = self.scenario("worked_example")
        steps = result["steps"]
        commands = [step["command"].removeprefix("maxproframe.") for step in steps]
        self.assertEqual(
            ["find_profiles", "make_profile"] + ["end_miter"] * 4 + ["describe"] * 4 + ["make_bom"], commands
        )
        self.assertEqual([], result["invalid"])
        sizes = steps[0]["result"]["profiles"]
        self.assertEqual((len(sizes), False), (steps[0]["result"]["total"], steps[0]["result"]["truncated"]))
        self.assertIn("40x3.0", [entry["size"] for entry in sizes])
        self.assertEqual({"Square Hollow"}, {entry["family"] for entry in sizes})
        profiles = [ref["name"] for ref in steps[1]["result"]["profiles"]]
        self.assertEqual(4, len(profiles))
        miters = [step["result"]["miter"] for step in steps[2:6]]
        described = [step["result"] for step in steps[6:10]]
        self.assertEqual([ref["name"] for ref in miters], [piece["name"] for piece in described])
        for piece in described:
            self.assertEqual(("EndMiter", "global", "maxproframe"), (piece["type"], piece["frame"], piece["describer"]))
            self.assertEqual([], piece["unresolved_treatments"])
            for end in "AB":
                (treatment,) = piece["ends"][end]
                self.assertEqual("miter", treatment["type"], (piece["name"], end))
                self.assertAlmostEqual(45.0, treatment["angle"], places=3, msg=(piece["name"], end))
        bom = steps[10]["result"]
        # The cells make_bom's doc names, under their titles.
        first = self.module.BOM_FIRST_PIECE_ROW - 1
        length, name = (column(self.module.BOM_COLUMNS[title]) for title in ("Length", "Name"))
        self.assertEqual(["Length", "Name"], [bom["bom_rows"][first - 1][index] for index in (length, name)])
        bom_lengths = {row[name]: float(row[length]) for row in bom["bom_rows"][first : first + 4]}
        self.assertEqual({piece["label"]: round(piece["length"], 1) for piece in described}, bom_lengths)
        # Cut list rows of pieces, under the titles of row 1.
        length, quantity = (column(self.module.CUT_LIST_COLUMNS[title]) for title in ("Length", "Quantity"))
        self.assertEqual(["Length", "Quantity"], [bom["cut_list_rows"][0][index] for index in (length, quantity)])
        cut_rows = [row for row in bom["cut_list_rows"][1:] if len(row) > quantity and row[quantity]]
        cut_lengths = sorted(float(row[length]) for row in cut_rows for _ in range(int(row[quantity])))
        self.assertEqual(sorted(round(piece["length"], 1) for piece in described), cut_lengths)
        self.assertEqual(bom["cut_list"]["name"], bom["bom"]["name"] + "_CutList")

    def test_refused_params_name_the_valid_options(self):
        refusals = self.scenario("worked_example")["refusals"]
        self.assertRefused(refusals["family"], r"Unknown family 'Square Holow'\. (Valid|Closest): .*Square Hollow")
        self.assertRefused(refusals["size"], r"Unknown Square Hollow size '40x3'\. (Valid|Closest): .*40x3\.0")
        self.assertRefused(refusals["edge"], r"'Edge9' is not an edge of Sketch\. Valid: Edge1\.\.Edge4$")
        self.assertRefused(refusals["path"], NO_OBJECT.format("Skecth", "Sketch"))
        self.assertRefused(refusals["parent"], r"parent 'Sketch' is not a Part or group")
        self.assertRefused(refusals["body"], NO_OBJECT.format("Profile_00", "Profile_000"))
        self.assertRefused(refusals["boundary"], r"'Face999' is not a sub-element of Profile_001 .*Valid: Face1\.\.")
        self.assertRefused(refusals["catalog"], r"Unknown family 'Square Holow'\. (Valid|Closest): .*Square Hollow")
        self.assertRefused(refusals["describe"], r"'Face999' is not a sub-element of Profile_000_Mt .*Valid: Face1\.\.")
        self.assertRefused(refusals["bom"], NO_OBJECT.format("Profile_000_MT", "Profile_000_Mt"))

    def test_find_profiles_lists_families_without_a_filter_and_caps_sizes(self):
        result = self.scenario("catalog_shapes")
        no_filter = result["no_filter"]
        self.assertEqual({"families", "total"}, set(no_filter))
        self.assertEqual(len(no_filter["families"]), no_filter["total"])
        counts = {entry["family"]: [entry["sizes"], sorted(entry["materials"])] for entry in no_filter["families"]}
        self.assertEqual(result["catalog"], counts)
        self.assertEqual(result["sizes"], sum(count for count, _ in counts.values()))

        family = result["family"]
        self.assertGreater(result["hollow"], 3)
        self.assertEqual((result["hollow"], True), (family["total"], family["truncated"]))
        self.assertEqual(["Square Hollow"] * 3, [entry["family"] for entry in family["profiles"]])

        query = result["query"]
        self.assertEqual((result["matches"], False), (query["total"], query["truncated"]))
        self.assertEqual(result["matches"], len(query["profiles"]))
        self.assertEqual({"40x3.0"}, {entry["size"] for entry in query["profiles"]} & {"40x3.0"})

    def test_make_profile_places_the_section_as_given(self):
        # Pinning (R3-agent-alignment-unproved): every placement param reaches the Profile.
        result = self.scenario("placed_profile_and_miter_options")
        self.assertEqual("Valid", result["status"])
        self.assertEqual(["Square Hollow", "Shop 40x30", ""], result["section"])
        self.assertEqual([40.0, 30.0, 3.0, 6.0, 3.0], result["dims"])
        self.assertEqual(3.3, result["weight"])
        self.assertTrue(result["fillet"])
        self.assertEqual(["Left", "Top"], result["anchor"])
        self.assertEqual([5.0, -2.5], result["offset"])
        self.assertEqual(90.0, result["rotation"])
        self.assertEqual([True, True], result["mirror"])
        self.assertEqual([40.0, 40.0], result["extended"], "pre_extend: max(width, height) at both ends")

    def test_end_miter_takes_extend_and_gap_and_leaves_them_to_the_factory(self):
        # Pinning (R3-end-miter-positional-args).
        result = self.scenario("placed_profile_and_miter_options")
        given, left_out = result["miters"]
        self.assertEqual([False, 2.0], given)
        self.assertEqual(result["factory"], left_out)

    def test_notch_and_extend_cut_take_described_references(self):
        result = self.scenario("notch_and_extend_cut")
        bottom, right = result["names"]
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertEqual(["Extend Cut", "Notch"], result["type"])
        self.assertEqual([bottom, right], result["body"])
        self.assertNotEqual(bottom, result["label"])
        self.assertEqual([[[right, [result["face"]]]], [[bottom, [""]]]], result["boundary"])
        self.assertEqual(1.0, result["gap"])
        self.assertRefused(result["refusals"]["face"], NOT_A_FACE.format("Edge1", right))
        self.assertRefused(result["refusals"]["target"], NO_OBJECT.format("Botom", bottom))


DISCOVERY = r"""
import json
import sys

import freecad

freecad.__path__.insert(0, {package!r})
freecad.__path__.append({agent!r})
def shape_of(result):
    # What this test reads of discover(): (adapters, skipped), each adapter with its name and (tool id, ...) tools.
    found, skipped = result
    return {{
        "loaded": {{a.name: sorted(tool[0] for tool in a.tools) for a in found}},
        "skipped": [entry for entry in skipped if entry["name"] == "maxproframe"],
    }}


try:
    from freecad.maxfcagent import adapters
except Exception as error:
    print("HEADLESS-RESULT " + json.dumps({{"skip": "does not import: %s: %s" % (type(error).__name__, error)}}))
else:
    if not callable(getattr(adapters, "discover", None)):
        result = {{"skip": "its adapters module has no discover()"}}
    else:
        found = adapters.discover()
        try:
            result = shape_of(found)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
            result = {{"skip": "its discover() API differs: %s: %s" % (type(error).__name__, error)}}
    print("HEADLESS-RESULT " + json.dumps(result))
"""


class MaxFCAgentDiscoveryTest(unittest.TestCase):
    """Optional: MaxFCAgent's own discovery loads the adapter, from a checkout beside this one (MAXFCAGENT_CHECKOUT).

    MaxProFrame does not depend on MaxFCAgent: without the checkout, when it does not import here, or when its
    ``adapters.discover`` is not the API this test reads (the checkout is not pinned), this is skipped with the reason.
    """

    def test_maxfcagent_loads_the_adapter(self):
        checkout = os.environ.get("MAXFCAGENT_CHECKOUT", str(REPO.parent / "MaxFCAgent"))
        if not os.path.isfile(os.path.join(checkout, "freecad", "maxfcagent", "adapters.py")):
            self.skipTest(f"no MaxFCAgent checkout at {checkout}")
        script = DISCOVERY.format(package=str(REPO / "freecad"), agent=os.path.join(checkout, "freecad"))
        result = run_in_freecadcmd(script)
        if "skip" in result:
            self.skipTest(f"MaxFCAgent at {checkout}: {result['skip']}")
        from freecad.maxproframe.agent_tools import TOOLS

        self.assertEqual([], result["skipped"])
        self.assertEqual(sorted("maxproframe." + entry["id"] for entry in TOOLS), result["loaded"]["maxproframe"])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
