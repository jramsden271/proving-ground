"""Rhino 8 side of the Proving Ground round trip: turns pg_map's objects into Rhino geometry and back.
Run it through PG_Import.py and PG_Export.py, not directly."""

import base64
import hashlib
import json
import os

import Rhino
import Rhino.Geometry as G
import scriptcontext as sc
import System
import rhinoscriptsyntax as rs

import pg_map as pg

BASE_MAP = 'pg_base_map'          # document strings: map.json and terrain.json as they were at import,
BASE_TERRAIN = 'pg_base_terrain'  # so the export can merge with anything changed on disk since
BASE_DIR = 'pg_map_folder'


def P(p):
    return G.Point3d(p[0], p[1], p[2] if len(p) > 2 else 0.0)


def map_folder(here):
    folder = os.path.normpath(os.path.join(here, '..', 'map'))
    if os.path.isfile(os.path.join(folder, 'map.json')):
        return folder
    folder = rs.BrowseForFolder(message='Select the proving-ground "map" folder (it holds map.json)')
    if folder and os.path.isfile(os.path.join(folder, 'map.json')):
        return folder
    return None


def read(folder):
    with open(os.path.join(folder, 'map.json'), encoding='utf-8') as f:
        map_text = f.read()
    with open(os.path.join(folder, 'terrain.json'), encoding='utf-8') as f:
        terrain_text = f.read()
    return map_text, terrain_text


def metres_ok():
    if sc.doc.ModelUnitSystem != Rhino.UnitSystem.Meters:
        rs.MessageBox('This document is not in metres. Use a new document with Meters as its units '
                      '(File > Properties > Units), then run this again.', 48, 'Proving Ground')
        return False
    return True


# ---------------------------------------------------------------- layers

def layer_index(path, colour=None, locked=False):
    idx = sc.doc.Layers.FindByFullPath(path, -1)
    if idx >= 0:
        return idx
    parent_id = System.Guid.Empty
    if '::' in path:
        parent_id = sc.doc.Layers[layer_index(path.rsplit('::', 1)[0])].Id
    layer = Rhino.DocObjects.Layer()
    layer.Name = path.rsplit('::', 1)[-1]
    layer.ParentLayerId = parent_id
    if colour:
        layer.Color = System.Drawing.Color.FromArgb(*colour)
    layer.IsLocked = locked
    return sc.doc.Layers.Add(layer)


def colour_for(path):
    if path.startswith(pg.L_STREETS + '::'):
        return pg.STREET_COLOURS.get(path.split('::')[-1], pg.COLOURS[pg.L_STREETS])
    if path.startswith(pg.L_COUNTRY + '::'):
        return (150, 150, 150) if path.endswith('Asphalt') else (170, 120, 60)
    return pg.COLOURS.get(path)


def pg_layers():
    return [l for l in sc.doc.Layers if not l.IsDeleted and (l.FullPath == pg.ROOT or l.FullPath.startswith(pg.ROOT + '::'))]


def all_pg_objects():
    s = Rhino.DocObjects.ObjectEnumeratorSettings()
    s.HiddenObjects = True
    s.LockedObjects = True
    s.NormalObjects = True
    s.IncludeLights = False
    s.IncludeGrips = False
    s.ReferenceObjects = False
    out = []
    for o in sc.doc.Objects.GetObjectList(s):
        path = sc.doc.Layers[o.Attributes.LayerIndex].FullPath
        if path == pg.ROOT or path.startswith(pg.ROOT + '::'):
            out.append((o, path))
    return out


# ---------------------------------------------------------------- import

def add(o):
    path = o['layer']
    idx = layer_index(path, colour_for(path), locked=(path == pg.L_PREVIEW))
    attr = Rhino.DocObjects.ObjectAttributes()
    attr.LayerIndex = idx
    if o.get('name'):
        attr.Name = o['name']
    if o.get('id'):
        attr.SetUserString('pg_id', o['id'])
    for k, v in o['text'].items():
        attr.SetUserString(k, pg.encode_text(v))
    kind = o['kind']
    if kind == 'polyline':
        pl = G.Polyline()
        for p in o['points']:
            pl.Add(P(p))
        return sc.doc.Objects.AddPolyline(pl, attr)
    if kind == 'point':
        return sc.doc.Objects.AddPoint(P(o['points'][0]), attr)
    if kind == 'circle':
        return sc.doc.Objects.AddCircle(G.Circle(P(o['center']), o['radius']), attr)
    if kind == 'arc':
        return sc.doc.Objects.AddArc(G.Arc(P(o['points'][0]), P(o['points'][1]), P(o['points'][2])), attr)
    if kind == 'grid':
        return sc.doc.Objects.AddMesh(grid_mesh(o), attr)
    raise ValueError('unknown kind ' + kind)


def grid_mesh(o):
    """The terrain grid as a mesh: vertex (i, j) is index i*(nz+1)+j, as in terrain.json."""
    m = G.Mesh()
    nx, nz, W = o['nx'], o['nz'], o['nz'] + 1
    h = o['heights']
    for i in range(nx + 1):
        x = o['x0'] + i * o['step']
        for j in range(nz + 1):
            m.Vertices.Add(x, -(o['z0'] + j * o['step']), h[i * W + j])
    for i in range(nx):
        for j in range(nz):
            a = i * W + j
            m.Faces.AddFace(a, a + 1, a + W + 1, a + W)  # wound so the faces point up
    m.Normals.ComputeNormals()
    m.Compact()
    return m


def do_import(here):
    if not metres_ok():
        return
    folder = map_folder(here)
    if not folder:
        print('Proving Ground: no map folder chosen')
        return
    existing = all_pg_objects()
    if existing:
        answer = rs.MessageBox('This document already has %d objects on the PG layers. Replace them with the map from\n%s?\n\n'
                               'Anything not exported yet will be lost.' % (len(existing), folder), 4 | 48, 'Proving Ground import')
        if answer != 6:
            return
        for l in pg_layers():
            l.IsLocked = False
        for o, _ in existing:
            sc.doc.Objects.Delete(o.Id, True)
    map_text, terrain_text = read(folder)
    m, t = json.loads(map_text), json.loads(terrain_text)
    sc.doc.Views.RedrawEnabled = False
    try:
        objs = pg.map_to_objects(m, t)
        for o in objs:
            add(o)
        sc.doc.Layers[layer_index(pg.L_PREVIEW)].IsLocked = True
    finally:
        sc.doc.Views.RedrawEnabled = True
    sc.doc.Strings.SetString(BASE_MAP, map_text)
    sc.doc.Strings.SetString(BASE_TERRAIN, terrain_text)
    sc.doc.Strings.SetString(BASE_DIR, folder)
    sc.doc.Views.Redraw()
    print('Proving Ground: imported %d objects from %s' % (len([o for o in objs if o['layer'] != pg.L_PREVIEW]), folder))


# ---------------------------------------------------------------- export

def curve_object(c):
    """A Rhino curve -> pg_map object geometry."""
    if isinstance(c, G.ArcCurve):
        arc = c.Arc
        if c.IsCompleteCircle:
            return {'kind': 'circle', 'center': pt(arc.Center), 'radius': arc.Radius}
        return {'kind': 'arc', 'center': pt(arc.Center), 'radius': arc.Radius,
                'points': [pt(arc.StartPoint), pt(arc.MidPoint), pt(arc.EndPoint)]}
    if isinstance(c, G.PolylineCurve):
        return {'kind': 'polyline', 'points': [pt(c.Point(i)) for i in range(c.PointCount)]}
    if isinstance(c, G.LineCurve):
        return {'kind': 'polyline', 'points': [pt(c.PointAtStart), pt(c.PointAtEnd)]}
    if c.IsPolyline():
        n = c.ToNurbsCurve()
        return {'kind': 'polyline', 'points': [pt(n.Points[i].Location) for i in range(n.Points.Count)]}
    # free-form: points along it every ~10 m (the game draws a smooth curve through them)
    ts = list(c.DivideByLength(10.0, True) or [])
    pts = [pt(c.PointAt(t)) for t in ts]
    end = pt(c.PointAtEnd)
    if not pts or (abs(pts[-1][0] - end[0]) + abs(pts[-1][1] - end[1])) > 1.0:
        pts.append(end)
    return {'kind': 'curve', 'points': pts}


def pt(p):
    return (p.X, p.Y, p.Z)


def terrain_heights(rhino_objs, base_t):
    """Heights on the terrain grid from whatever is on the Terrain layer: read straight from the imported grid mesh
    if its vertices are still on the grid, otherwise sampled by dropping a line onto the meshes and surfaces there."""
    xy = pg.grid_xy(base_t)
    meshes = []
    for o in rhino_objs:
        g = o.Geometry
        if isinstance(g, G.Mesh):
            meshes.append(g)
        elif isinstance(g, (G.Brep, G.Extrusion, G.Surface)):
            b = g if isinstance(g, G.Brep) else g.ToBrep()
            meshes.extend(G.Mesh.CreateFromBrep(b, G.MeshingParameters.QualityRenderMesh) or [])
        elif isinstance(g, G.SubD):
            meshes.append(G.Mesh.CreateFromSubD(g, 4))
    if len(meshes) == 1 and meshes[0].Vertices.Count == len(xy):
        v = meshes[0].Vertices
        if all(abs(v[k].X - xy[k][0]) < 1e-3 and abs(v[k].Y - xy[k][1]) < 1e-3 for k in range(len(xy))):
            return [v[k].Z for k in range(len(xy))], 'read from the grid mesh'
    if not meshes:
        return None, 'nothing on the Terrain layer'
    whole = G.Mesh()
    for m in meshes:
        whole.Append(m)
    old = pg.Ground(base_t).h
    out, missed = [], 0
    for k, (x, y) in enumerate(xy):
        t = Rhino.Geometry.Intersect.Intersection.MeshRay(whole, G.Ray3d(G.Point3d(x, y, 1000.0), G.Vector3d(0, 0, -1)))
        if t >= 0:
            out.append(1000.0 - t)
        else:
            out.append(old[k])
            missed += 1
    return out, 'sampled on the grid' + (' (%d points missed it and kept their old height)' % missed if missed else '')


def do_export(here):
    if not metres_ok():
        return
    folder = sc.doc.Strings.GetValue(BASE_DIR) or map_folder(here)
    if not folder or not os.path.isfile(os.path.join(folder, 'map.json')):
        folder = map_folder(here)
    if not folder:
        print('Proving Ground: no map folder chosen')
        return
    disk_map_text, disk_terrain_text = read(folder)
    base_map_text = sc.doc.Strings.GetValue(BASE_MAP) or disk_map_text
    base_terrain_text = sc.doc.Strings.GetValue(BASE_TERRAIN) or disk_terrain_text
    base_m, base_t = json.loads(base_map_text), json.loads(base_terrain_text)

    objs, terrain_objs = [], []
    for o, path in all_pg_objects():
        if path == pg.L_PREVIEW:
            continue
        a = o.Attributes
        text = {}
        nvc = a.GetUserStrings()
        for k in nvc.AllKeys:
            text[k] = nvc.Get(k)
        rec = {'layer': path, 'id': text.pop('pg_id', None) or None, 'name': a.Name or None, 'text': text}
        g = o.Geometry
        if path == pg.L_TERRAIN:
            terrain_objs.append(o)
            continue
        if isinstance(g, G.Point):
            rec.update(kind='point', points=[pt(g.Location)])
        elif isinstance(g, G.Curve):
            rec.update(curve_object(g))
        else:
            print('Proving Ground: skipped a %s on %s (only points and curves are read there)' % (g.GetType().Name, path))
            continue
        objs.append(rec)

    heights, how = terrain_heights(terrain_objs, base_t)
    if heights is not None:
        objs.append({'layer': pg.L_TERRAIN, 'kind': 'heights', 'id': 'terrain', 'name': None, 'text': {}, 'heights': heights})

    report = pg.Report()
    new_m, new_t, report = pg.objects_to_map(objs, base_m, base_t, report)
    if heights is not None:
        report.lines[-1] += ' (%s)' % how
    disk_m, disk_t = json.loads(disk_map_text), json.loads(disk_terrain_text)
    new_m, new_t = pg.merge3(base_m, new_m, disk_m, base_t, new_t, disk_t, report)
    pg.check_paths(new_m, report)

    map_text = pg.format_json(new_m) + '\n'
    terrain_text = pg.format_terrain(new_t) + '\n'
    if map_text == disk_map_text and terrain_text == disk_terrain_text:
        print('Proving Ground: nothing to export, the map files already match this model')
        print(report.text())
        return
    with open(os.path.join(folder, 'map.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(map_text)
    with open(os.path.join(folder, 'terrain.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(terrain_text)
    # what's on disk is now what this model holds, so the next export merges against it
    sc.doc.Strings.SetString(BASE_MAP, map_text)
    sc.doc.Strings.SetString(BASE_TERRAIN, terrain_text)
    # give new objects the ids they were given, so the next export knows them
    assign_new_ids(new_m)
    print('Proving Ground: exported to %s' % folder)
    print(report.text())
    rs.MessageBox(report.text() + '\n\nWritten to ' + folder + '. Commit and push it, then tell Claude.', 64, 'Proving Ground export')


def assign_new_ids(m):
    """Write the ids of newly drawn objects back onto them (matched by layer, name and position)."""
    items = {}
    for r in m['roads']:
        items.setdefault((pg.L_STREETS + '::' + r['cls'], r['name']), []).append(r['id'])
    for r in m['countryRoads']:
        items.setdefault((pg.L_COUNTRY + '::' + r['type'].capitalize(), r['name']), []).append(r['id'])
    for r in m['places']:
        items.setdefault((pg.L_PLACES, r['name']), []).append(r['id'])
    for r in m['railway']['stations']:
        items.setdefault((pg.L_STATIONS, r['name']), []).append(r['id'])
    for r in m['ramps']:
        items.setdefault((pg.L_RAMPS, r.get('stunt') or r['id']), []).append(r['id'])
    taken = set()
    for o, path in all_pg_objects():
        if o.Attributes.GetUserString('pg_id'):
            taken.add(o.Attributes.GetUserString('pg_id'))
    for o, path in all_pg_objects():
        a = o.Attributes
        if a.GetUserString('pg_id'):
            continue
        for i in items.get((path, a.Name), []):
            if i not in taken:
                a2 = a.Duplicate()
                a2.SetUserString('pg_id', i)
                sc.doc.Objects.ModifyAttributes(o, a2, True)
                taken.add(i)
                break
