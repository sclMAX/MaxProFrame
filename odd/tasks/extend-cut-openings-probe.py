import collections
import os
import random
import sys

from test_extend_cut_side import *

from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

SEED = int(os.environ.get("ZSEED", "@S@"))
N = 110


class TestWide(TestOpenings):
    def one(self, rnd):
        fam = rnd.choice(
            (
                ("Square Hollow", "50x2.0"),
                ("Square Hollow", "50x2.0"),
                ("Rectangular Hollow", None),
                ("UPN", "100"),
                ("IPE", "100"),
                ("Equal Leg Angles", "50x50x6"),
                ("Flat Sections", None),
            )
        )
        at = rnd.choice((100, 180, 200, 200, 220, rnd.uniform(80, 320)))
        up = rnd.choice((0, 0, 0, rnd.uniform(-15, 15)))
        rot = rnd.choice((0, 0, 90, 180, 270, 45, rnd.uniform(0, 90)))
        lean = rnd.choice((0, 0, 0, 60, -100))
        line = self.doc.addObject("Part::Feature", "Line")
        line.Shape = Part.makeLine(V(at - lean, -300, up), V(at + lean, 300, up))
        kw = dict(family=fam[0], rotation=rot)
        if fam[1]:
            kw["size"] = fam[1]
        elif fam[0] == "Flat Sections":
            kw["dims"] = dict(width=60, height=10)
        else:
            kw["dims"] = dict(width=80, height=40, thickness=3, radius1=4, radius2=2)
        (bare,) = make_profile([(line, ["Edge1"])], **kw)
        self.doc.recompute()
        info = [fam[0], f"at {at:.0f} up {up:.0f} rot {rot:.0f} lean {lean}"]
        d = V(lean, 300, 0).normalize()
        kind = rnd.choice(("recta", "recta", "recta", "curva"))
        body = self.profile(0, rnd.choice((400, 400, 50))) if kind == "recta" else self.bent(rnd.choice((45, 90, 135)))
        w = rnd.choice((50, 50, 10, 20)) if kind == "recta" else 40
        if kind == "recta" and w != 50:
            body.ProfileWidth = body.ProfileHeight = w
        self.doc.recompute()
        o = bare
        hits = sorted(bare.Shape.common(Part.makeLine(V(-300, 0, 0), V(900, 0, 0))).Vertexes, key=lambda v: v.X)
        if not hits:
            return None
        big = rnd.choice((12, 20, 20, 30))
        for p in ([hits[0].Point], [hits[-1].Point], [hits[0].Point, hits[-1].Point], [hits[0].Point + d * 90])[
            rnd.randrange(4)
        ]:
            name = next(
                (
                    f"Face{i}"
                    for i, f in enumerate(o.Shape.Faces, 1)
                    if isinstance(f.Surface, Part.Plane)
                    and f.distToShape(Part.Vertex(p))[0] < 1e-6
                    and abs(f.normalAt(0, 0).dot(d)) < 1e-6
                    and f.Area > 2000
                ),
                None,
            )
            if name is None:
                continue
            n = o.Shape.getElement(name).normalAt(0, 0)
            s = self.doc.addObject("Sketcher::SketchObject", "S")
            s.Placement = App.Placement(p, App.Rotation(d, n.cross(d), n, "ZXY"))
            q = [V(x * big / 2, y * big / 2, 0) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            [s.addGeometry(Part.LineSegment(a, b)) for a, b in zip(q, q[1:] + q[:1])]
            self.doc.recompute()
            c = make_extruded_cutout(s, (o, [name]))
            c.CutType = rnd.choice(("One wall", "One wall", "Through All"))
            self.doc.recompute()
            if c.isValid():
                o = c
        if o is bare:
            return None
        over = rnd.choice(("", "", "corte", "notch", "inglete"))
        if over:
            y = rnd.choice((15, 60, 150))
            wall = self.make_profile(
                self.make_sketch(
                    ((-600, y, 0), (900, y, 0))
                    if over != "inglete"
                    else (tuple(V(at + lean, 300, up)), (at + lean + rnd.choice((-500, 500)), 300, up))
                ),
                "Edge1",
                **CENTER,
            )
            made = []
            for x in (bare, o):
                m = (
                    (make_extend_cut_profile if over == "corte" else make_notch_profile)(x, (wall, ()))
                    if over == "corte"
                    else make_notch_profile(x, wall) if over == "notch" else make_end_miter_profile(x, [(wall, ())])
                )
                self.doc.recompute()
                made.append(m)
            if not all(m.getStatusString() == "Valid" for m in made):
                return None
            bare2, o = made
        else:
            bare2 = bare
        info += [kind, f"cuerpo {w}", f"abertura {big}", over]
        a, b = self.extend_cut(body, o), self.extend_cut(body, bare2)
        res = []
        for keep in ("Auto", "Start", "End"):
            for gap in (0, 3, 70):
                for t in (a, b):
                    t.KeepEnd, t.TrimGap = keep, gap
                self.doc.recompute()
                sa, sb = (
                    t.getStatusString().replace(x.Label, "@").replace(t.Label, "T").replace(body.Label, "B")
                    for t, x in ((a, o), (b, bare2))
                )
                if sa == sb == "Valid":
                    k = "igual" if a.Shape.cut(b.Shape).Volume + b.Shape.cut(a.Shape).Volume < 0.5 else "DISTINTO"
                elif sa == sb:
                    k = "igual error"
                else:
                    k = f"{sa[:48]} | sin: {sb[:48]}"
                res.append(
                    (
                        k,
                        keep,
                        gap,
                        a.Shape.BoundBox.XMax if sa == "Valid" else None,
                        b.Shape.BoundBox.XMax if sb == "Valid" else None,
                    )
                )
        return info, res

    def test_wide(self):
        rnd = random.Random(SEED)
        r = collections.Counter()
        ex = {}
        done = skipped = 0
        first = self.doc
        for i in range(N):
            self.doc = App.newDocument(f"w{i}")
            try:
                got = self.one(rnd)
            except Exception as e:
                got = None
                r["excepcion " + repr(e)[:70]] += 1
            App.closeDocument(self.doc.Name)
            if got is None:
                skipped += 1
                continue
            done += 1
            for k, *rest in got[1]:
                r[k] += 1
                if not k.startswith("igual"):
                    ex.setdefault(k, []).append((i, *got[0], *rest))
        self.doc = first
        print(
            "ZZ semilla",
            SEED,
            "armados",
            done,
            "saltados",
            skipped,
            "cortes",
            sum(v for k, v in r.items() if "excep" not in k),
            file=sys.stderr,
        )
        for k, n in r.most_common():
            print("ZZ  ", n, k, file=sys.stderr)
            [print("ZZ       ", e, file=sys.stderr) for e in ex.get(k, [])[:: max(1, len(ex.get(k, [])) // 5)][:5]]


V = App.Vector
del TestOpenings, TestRoundedEdge, SideCase, TargetCase
