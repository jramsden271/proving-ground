"""Round trip without Rhino: map -> Rhino objects -> map must give back the same files, byte for byte,
and edits made to the objects must come back as the matching map changes.
    python3 rhino/tests/test_roundtrip.py
"""
import copy, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import pg_map as pg

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
map_text = open(os.path.join(ROOT, 'map', 'map.json'), encoding='utf-8').read()
terrain_text = open(os.path.join(ROOT, 'map', 'terrain.json'), encoding='utf-8').read()
M, T = json.loads(map_text), json.loads(terrain_text)


def as_read_back(objs):
    """What pg_rhino reads back from the objects pg_rhino creates (the terrain mesh comes back as heights)."""
    out = []
    for o in objs:
        if o['layer'] == pg.L_PREVIEW:
            continue
        o = copy.deepcopy(o)
        o['text'] = {k: pg.encode_text(v) for k, v in o['text'].items()}
        if o['kind'] == 'grid':
            o = dict(o, kind='heights')
        out.append(o)
    return out


def run(objs):
    return pg.objects_to_map(objs, M, T)


fails = 0
def check(cond, msg):
    global fails
    print(('ok    ' if cond else 'FAIL  ') + msg)
    fails += 0 if cond else 1

# formatting matches the JS writers
check(pg.format_json(M) + '\n' == map_text, 'format_json reproduces map.json exactly')
check(pg.format_terrain(T) + '\n' == terrain_text, 'format_terrain reproduces terrain.json exactly')

objs = pg.map_to_objects(M, T)
check(len([o for o in objs if o['layer'] == pg.L_PREVIEW]) > 0, 'previews are made')
m2, t2, rep = run(as_read_back(objs))
check(pg.format_json(m2) + '\n' == map_text, 'no-edit round trip: map.json identical')
check(pg.format_terrain(t2) + '\n' == terrain_text, 'no-edit round trip: terrain.json identical')
check(not rep.warnings, 'no warnings on a clean round trip' + ('' if not rep.warnings else ': ' + '; '.join(rep.warnings)))
check(all(l.endswith('no change') for l in rep.lines), 'report says nothing changed')

# edits
objs = as_read_back(pg.map_to_objects(M, T))
by = {o['id']: o for o in objs if o.get('id')}
by['road-bell-alley']['points'][1] = (105, -220, 0)                    # move a vertex (Rhino Y = -z)
by['road-bell-alley']['layer'] = pg.L_STREETS + '::lane'              # reclassify
objs.remove(by['place-the-lighthouse'])                                 # delete
objs.append(pg.obj(pg.L_PLACES, 'point', None, 'The Old Mill', points=[(300, -100, 0)]))   # add, no id
dup = copy.deepcopy(by['road-central-avenue']); dup['points'] = [(30, 0, 0), (30, -50, 0)]; objs.append(dup)  # a copy
by['brimleyPark']['points'] = [(p[0] + 10, p[1], 0) for p in by['brimleyPark']['points']]  # move a site
ring = by['road-crown-circus']; ring['center'] = (5, -3, 0)            # move the roundabout
r = by['ramp-brimley-hop']; r['points'] = [(p[0], p[1] - 4, p[2]) for p in r['points']]
r['text']['h'] = '3'
g = next(o for o in objs if o['kind'] == 'heights'); g['heights'] = list(g['heights']); g['heights'][100] += 2.5
m3, t3, rep = run(objs)
roads = {x['id']: x for x in m3['roads']}
check(roads['road-bell-alley']['pts'][1] == [105, 220] and roads['road-bell-alley']['cls'] == 'lane', 'moved and reclassified street')
check('place-the-lighthouse' not in [p['id'] for p in m3['places']], 'deleted place is gone')
check(m3['places'][-1]['id'] == 'place-the-old-mill' and m3['places'][-1]['x'] == 300 and m3['places'][-1]['z'] == 100, 'new place gets an id and position')
check(roads['road-central-avenue']['pts'] == M['roads'][0]['pts'] and m3['roads'][-1]['id'] == 'road-central-avenue-3', 'copied street becomes a new item, original keeps its id')
check(m3['sites']['brimleyPark'] == {'x1': 86, 'z1': 9, 'x2': 204, 'z2': 64}, 'moved site')
check(m3['roundabout']['x'] == 5 and m3['roundabout']['z'] == 3 and roads['road-crown-circus']['arc']['x'] == 5, 'moved roundabout moves its arc too')
rp = {x['id']: x for x in m3['ramps']}['ramp-brimley-hop']
check(rp['z'] == 26 and rp['a'] == 0 and rp['l'] == 12 and rp['h'] == 3, 'moved ramp, changed its height')
check(abs(pg.Ground(t3).h[100] - pg.Ground(T).h[100] - 2.5) < 1e-5 and 'Terrain: 1 of' in rep.text(), 'terrain edit')
order = [x['id'] for x in m3['roads']]
check(order[:5] == [x['id'] for x in M['roads']][:5], 'street order kept')
check(any('shared the id' in w for w in rep.warnings), 'copy is reported')
print(rep.text())

# a new free-form curve and a new arc
objs = as_read_back(pg.map_to_objects(M, T))
objs.append(pg.obj(pg.L_STREETS + '::street', 'curve', None, 'New Road', points=[(0, 0, 0), (10, -5, 0), (20, -20, 0)]))
c = (100.0, -100.0, 0.0)
objs.append(pg.obj(pg.L_STREETS + '::lane', 'arc', None, 'New Crescent', center=c, radius=10,
                   points=[(110, -100, 0), (100 + 10 * math.cos(math.radians(-45)), -100 + 10 * math.sin(math.radians(-45)), 0), (100, -110, 0)]))
m4, _, rep = run(objs)
nr = {x['name']: x for x in m4['roads']}
check('spline' in nr['New Road'] and nr['New Road']['spline']['ctrl'][2] == [20, 20], 'free-form curve -> spline')
a = nr['New Crescent']['arc']
end = pg.arc_pts(a['x'], a['z'], a['r'], a['from'], a['to'])[-1]
check(abs(end[0] - 100) < 1e-6 and abs(end[1] - 110) < 1e-6 and abs(a['to'] - a['from']) == 90, 'new arc keeps its ends and sweep')

# three-way merge: Rhino moves Bell Alley; meanwhile map.json on disk got a new place and a moved ramp
objs = as_read_back(pg.map_to_objects(M, T))
by = {o['id']: o for o in objs if o.get('id')}
by['road-bell-alley']['points'][1] = (105, -230, 0)
mine, mine_t, rep = run(objs)
theirs = copy.deepcopy(M)
theirs['places'].append({'id': 'place-new-pub', 'name': 'the new pub', 'x': 1, 'z': 2})
next(r for r in theirs['ramps'] if r['id'] == 'ramp-brimley-hop')['x'] = 150
out, out_t = pg.merge3(M, mine, theirs, T, mine_t, T, rep)
roads = {x['id']: x for x in out['roads']}
check(roads['road-bell-alley']['pts'][1] == [105, 230], 'merge keeps the Rhino edit')
check(out['places'][-1]['id'] == 'place-new-pub' and next(r for r in out['ramps'] if r['id'] == 'ramp-brimley-hop')['x'] == 150, 'merge keeps the disk edits')
check(not rep.warnings, 'no clash reported when edits do not overlap')
theirs2 = copy.deepcopy(M); next(r for r in theirs2['roads'] if r['id'] == 'road-bell-alley')['cls'] = 'lane'
_, _, rep2 = run(objs); out2, _ = pg.merge3(M, mine, theirs2, T, mine_t, T, rep2)
check(any('road-bell-alley' in w for w in rep2.warnings) and {x['id']: x for x in out2['roads']}['road-bell-alley']['pts'][1] == [105, 230], 'clash reported, Rhino wins')
th = pg.Ground(T).h; tt = list(th); tt[5] += 1
theirs_t = pg.terrain_from_heights(T, tt, rep)
g = next(o for o in objs if o['kind'] == 'heights'); g['heights'] = list(g['heights']); g['heights'][7] -= 1
mine3, mine3_t, rep3 = run(objs)
_, out3_t = pg.merge3(M, mine3, M, T, mine3_t, theirs_t, rep3)
oh = pg.Ground(out3_t).h
check(abs(oh[5] - th[5] - 1) < 1e-5 and abs(oh[7] - th[7] + 1) < 1e-5, 'terrain merges point by point')

print('\n%d failed' % fails)
sys.exit(1 if fails else 0)
