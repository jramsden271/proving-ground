"""Runs pg_rhino's import and export against a small fake of the RhinoCommon API, so the glue's own logic is
exercised without Rhino: import, export with no edits (files unchanged), then edits made the way Rhino would make
them. It can't prove the real API calls are right; that is what the first run in Rhino is for.
    python3 rhino/tests/test_glue_fake_rhino.py
"""
import json, math, os, shutil, sys, tempfile, types

HERE = os.path.dirname(os.path.abspath(__file__))
RHINO_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(RHINO_DIR)


# ---------------------------------------------------------------- the fake
class Point3d:
    def __init__(self, x, y, z): self.X, self.Y, self.Z = float(x), float(y), float(z)
Point3f = Point3d


class Polyline(list):
    def Add(self, p): self.append(p)


class Curve:
    def IsPolyline(self): return False


class PolylineCurve(Curve):
    def __init__(self, pts): self.pts = list(pts)
    @property
    def PointCount(self): return len(self.pts)
    def Point(self, i): return self.pts[i]


class LineCurve(Curve):
    pass


class Circle:
    def __init__(self, c, r): self.Center, self.Radius = c, r


class Arc:
    def __init__(self, a, b, c):
        self.StartPoint, self.MidPoint, self.EndPoint = a, b, c
        # centre of the circle through three points (XY)
        ax, ay, bx, by, cx, cy = a.X, a.Y, b.X, b.Y, c.X, c.Y
        d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
        uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
        self.Center, self.Radius = Point3d(ux, uy, a.Z), math.hypot(ax - ux, ay - uy)


class ArcCurve(Curve):
    def __init__(self, arc, full):
        self.Arc, self.IsCompleteCircle = arc, full


class Vertices(list):
    def Add(self, x, y, z): self.append(Point3d(x, y, z))
    @property
    def Count(self): return len(self)


class Faces(list):
    def AddFace(self, *v): self.append(v)


class Mesh:
    def __init__(self): self.Vertices, self.Faces, self.Normals = Vertices(), Faces(), types.SimpleNamespace(ComputeNormals=lambda: None)
    def Compact(self): pass


class PointGeo:
    def __init__(self, p): self.Location = p


class NVC(dict):
    @property
    def AllKeys(self): return list(self.keys())
    def Get(self, k): return self[k]


class ObjectAttributes:
    def __init__(self): self.LayerIndex, self.Name, self.us = 0, None, NVC()
    def SetUserString(self, k, v): self.us[k] = v
    def GetUserString(self, k): return self.us.get(k)
    def GetUserStrings(self): return NVC(self.us)
    def Duplicate(self):
        a = ObjectAttributes(); a.LayerIndex, a.Name, a.us = self.LayerIndex, self.Name, NVC(self.us); return a


class RhinoObject:
    n = 0
    def __init__(self, g, a):
        RhinoObject.n += 1
        self.Id, self.Geometry, self.Attributes = RhinoObject.n, g, a


class Layer:
    def __init__(self): self.Name, self.ParentLayerId, self.IsLocked, self.IsDeleted, self.Color, self.Id = '', None, False, False, None, None


class Layers(list):
    def FindByFullPath(self, path, d):
        for i, l in enumerate(self):
            if l.FullPath == path: return i
        return d
    def Add(self, l):
        l.Id = 'L%d' % len(self)
        parent = next((x for x in self if x.Id == l.ParentLayerId), None)
        l.FullPath = (parent.FullPath + '::' if parent else '') + l.Name
        self.append(l); return len(self) - 1


class Objects(list):
    def _add(self, g, a): self.append(RhinoObject(g, a)); return self[-1].Id
    def AddPolyline(self, pl, a): return self._add(PolylineCurve(pl), a)
    def AddPoint(self, p, a): return self._add(PointGeo(p), a)
    def AddCircle(self, c, a): return self._add(ArcCurve(types.SimpleNamespace(Center=c.Center, Radius=c.Radius), True), a)
    def AddArc(self, arc, a): return self._add(ArcCurve(arc, False), a)
    def AddMesh(self, m, a): return self._add(m, a)
    def Delete(self, i, q): self[:] = [o for o in self if o.Id != i]; return True
    def GetObjectList(self, s): return list(self)
    def ModifyAttributes(self, o, a, q): o.Attributes = a


class Strings(dict):
    def SetString(self, k, v): self[k] = v
    def GetValue(self, k): return self.get(k)


doc = types.SimpleNamespace(Layers=Layers(), Objects=Objects(), Strings=Strings(), ModelUnitSystem='m',
                            Views=types.SimpleNamespace(RedrawEnabled=True, Redraw=lambda: None))
G = types.ModuleType('Rhino.Geometry')
for k, v in dict(Point3d=Point3d, Polyline=Polyline, Circle=Circle, Arc=Arc, Mesh=Mesh, Curve=Curve, ArcCurve=ArcCurve,
                 PolylineCurve=PolylineCurve, LineCurve=LineCurve, Point=PointGeo, Brep=type('Brep', (), {}),
                 Extrusion=type('Extrusion', (), {}), Surface=type('Surface', (), {}), SubD=type('SubD', (), {})).items():
    setattr(G, k, v)
Rhino = types.ModuleType('Rhino')
Rhino.Geometry = G
Rhino.UnitSystem = types.SimpleNamespace(Meters='m')
Rhino.DocObjects = types.SimpleNamespace(Layer=Layer, ObjectAttributes=ObjectAttributes, ObjectEnumeratorSettings=types.SimpleNamespace)
System = types.ModuleType('System')
System.Guid = types.SimpleNamespace(Empty=None)
System.Drawing = types.SimpleNamespace(Color=types.SimpleNamespace(FromArgb=lambda *a: a))
messages = []
rs = types.ModuleType('rhinoscriptsyntax')
rs.MessageBox = lambda msg, *a: messages.append(msg) or 6
rs.BrowseForFolder = lambda **k: None
sys.modules.update({'Rhino': Rhino, 'Rhino.Geometry': G, 'System': System, 'rhinoscriptsyntax': rs,
                    'scriptcontext': types.SimpleNamespace(doc=doc, sticky={})})

# ---------------------------------------------------------------- the test, on a copy of the repo's map folder
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, 'rhino'))
shutil.copytree(os.path.join(REPO, 'map'), os.path.join(tmp, 'map'))
sys.path.insert(0, RHINO_DIR)
import pg_map as pg
import pg_rhino
here = os.path.join(tmp, 'rhino')
read = lambda f: open(os.path.join(tmp, 'map', f), encoding='utf-8').read()
orig_map, orig_t = read('map.json'), read('terrain.json')

fails = 0
def check(cond, msg):
    global fails
    print(('ok    ' if cond else 'FAIL  ') + msg)
    fails += 0 if cond else 1

pg_rhino.do_import(here)
check(len(doc.Objects) > 100, 'import made %d objects' % len(doc.Objects))
check(doc.Layers[doc.Layers.FindByFullPath(pg.L_PREVIEW, -1)].IsLocked, 'preview layer is locked')
pg_rhino.do_export(here)
check(read('map.json') == orig_map and read('terrain.json') == orig_t, 'export with no edits leaves both files unchanged')

# edit like a user: move a street vertex, raise the ground, draw a new lane and a new place
path = lambda o: doc.Layers[o.Attributes.LayerIndex].FullPath
byid = {o.Attributes.GetUserString('pg_id'): o for o in doc.Objects if o.Attributes.GetUserString('pg_id')}
byid['road-bell-alley'].Geometry.pts[1] = Point3d(105, -225, 0)
mesh = byid['terrain'].Geometry
mesh.Vertices[2000].Z += 3.0
a = ObjectAttributes(); a.LayerIndex = doc.Layers.FindByFullPath(pg.L_STREETS + '::lane', -1); a.Name = 'Tanners Lane'
doc.Objects.AddPolyline([Point3d(-100, -100, 0), Point3d(-60, -100, 0)], a)
a = ObjectAttributes(); a.LayerIndex = doc.Layers.FindByFullPath(pg.L_PLACES, -1); a.Name = 'the tannery'
doc.Objects.AddPoint(Point3d(-80, -110, 0), a)
pg_rhino.do_export(here)
m = json.loads(read('map.json'))
roads = {r['id']: r for r in m['roads']}
check(roads['road-bell-alley']['pts'][1] == [105, 225], 'moved vertex exported')
check(roads.get('road-tanners-lane', {}).get('pts') == [[-100, 100], [-60, 100]] and m['roads'][-1]['id'] == 'road-tanners-lane', 'new lane exported at the end')
check(m['places'][-1]['name'] == 'the tannery', 'new place exported')
t = json.loads(read('terrain.json'))
check(abs(pg.Ground(t).h[2000] - pg.Ground(json.loads(orig_t)).h[2000] - 3) < 1e-5, 'terrain edit exported')
check(any(o.Attributes.GetUserString('pg_id') == 'road-tanners-lane' for o in doc.Objects), 'new lane got its id written back')
# a second export with no further edits changes nothing
before = read('map.json'), read('terrain.json')
pg_rhino.do_export(here)
check((read('map.json'), read('terrain.json')) == before, 'exporting again changes nothing')
# meanwhile Claude edits map.json on disk; the next Rhino export keeps that edit
mm = json.loads(read('map.json')); mm['places'].append({'id': 'place-quay', 'name': 'the quay', 'x': 0, 'z': -430})
open(os.path.join(tmp, 'map', 'map.json'), 'w', encoding='utf-8').write(pg.format_json(mm) + '\n')
byid['road-bell-alley'].Geometry.pts[1] = Point3d(105, -228, 0)
pg_rhino.do_export(here)
m = json.loads(read('map.json'))
check(m['places'][-1]['id'] == 'place-quay' and {r['id']: r for r in m['roads']}['road-bell-alley']['pts'][1] == [105, 228],
      'disk edit made meanwhile is kept alongside the Rhino edit')
print(messages[-1] if messages else '')
shutil.rmtree(tmp)
print('\n%d failed' % fails)
sys.exit(1 if fails else 0)
