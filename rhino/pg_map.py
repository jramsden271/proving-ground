"""Proving Ground map <-> Rhino objects, in plain Python (no Rhino needed, so it can be tested anywhere).

The Rhino scripts (pg_rhino.py) turn the objects described here into real Rhino geometry and back. This module
holds the rules: which layer each kind of map item lives on, which settings ride along as User Text, how game
coordinates map to Rhino's, and how an export is merged back into map.json and terrain.json.

Coordinates: the game is Y-up with the ground in x and z; Rhino is Z-up. A game point (x, z) at height y is the
Rhino point (x, -z, y). That keeps the map the right way round (not mirrored) when seen from Rhino's Top view.
"""

import base64
import copy
import json
import math
import re
import struct
from decimal import Decimal, ROUND_HALF_UP

ROOT = 'PG'
L_STREETS = 'PG::Streets'
L_CANAL = 'PG::Canal'
L_RAIL = 'PG::Railway'
L_STATIONS = 'PG::Railway stations'
L_SITES = 'PG::Sites'
L_COUNTRY = 'PG::Country roads'
L_RAMPS = 'PG::Ramps'
L_PLACES = 'PG::Places'
L_START = 'PG::Start points'
L_TERRAIN = 'PG::Terrain'
L_PREVIEW = 'PG::_Preview (not exported)'
COUNTRY_TYPES = {'Asphalt': 'asphalt', 'Dirt': 'dirt'}

# layer colours (r, g, b)
COLOURS = {
    L_STREETS: (60, 60, 60), L_CANAL: (40, 110, 200), L_RAIL: (150, 70, 40), L_STATIONS: (150, 70, 40),
    L_SITES: (60, 150, 70), L_COUNTRY: (120, 90, 50), L_RAMPS: (230, 110, 30), L_PLACES: (170, 60, 160),
    L_START: (230, 40, 40), L_TERRAIN: (140, 160, 110), L_PREVIEW: (190, 190, 190),
}
STREET_COLOURS = {'boulevard': (20, 20, 20), 'avenue': (60, 60, 60), 'street': (95, 95, 95), 'rise': (120, 105, 90),
                  'lane': (130, 130, 130), 'alley': (160, 140, 110), 'ring': (20, 20, 20)}

# key order of each kind of item in map.json, so exports diff cleanly
ORDER = {
    'street': ['id', 'name', 'cls', 'pts', 'spline', 'arc', 'oneway', 'ring', 'bulb'],
    'country': ['id', 'name', 'type', 'hw', 'ctrl', 'minor', 'city', 'bulb', 'joinStart', 'joinEnd'],
    'ramp': ['id', 'x', 'z', 'a', 'w', 'l', 'h', 'country', 'stunt', 'need', 'water'],
    'place': ['id', 'name', 'x', 'z'],
    'station': ['id', 'name', 'x'],
}
# settings stored as User Text on each kind of object (everything else comes from the geometry, layer or name)
TEXT = {
    'street': ['oneway', 'ring', 'bulb'],
    'country': ['hw', 'minor', 'city', 'bulb', 'joinStart', 'joinEnd'],
    'ramp': ['w', 'h', 'country', 'stunt', 'need', 'water'],
}
SITE_RECTS = ['brimleyPark', 'marketSquare', 'shorelineFuel', 'multiStorey', 'stMarys', 'kettleHillRec', 'recDrive',
              'ropeWalkWarehouses', 'orchardVale']
SITE_CIRCLES = ['hawthornGardens']
GATE_ID = 'ropeWalkWarehouses.gate'
MISSIONS = ['coins', 'race', 'taxi']


# ---------------------------------------------------------------- coordinates and numbers

def to_rhino(x, z, y=0.0):
    return (float(x), -float(z), float(y))


def to_game(p):
    """Rhino point -> game (x, z)."""
    return (num(p[0]), num(-p[1]))


def num(v):
    """Round to the micrometre, as map.json stores numbers; whole numbers become ints."""
    r = round(float(v) * 1e6) / 1e6
    if r == 0:
        return 0
    return int(r) if r == int(r) and abs(r) < 1e15 else r


def js_number(v):
    """A number written the way JavaScript's JSON.stringify writes it."""
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, int):
        return str(v)
    if v != v or v in (float('inf'), float('-inf')):
        return 'null'
    if v == int(v) and abs(v) < 1e21:
        return str(int(v))
    a = abs(v)
    if 1e-6 <= a < 1e21:
        return format(Decimal(repr(v)), 'f')
    m, e = repr(v).split('e')
    return '%se%s%d' % (m, '-' if int(e) < 0 else '+', abs(int(e)))


def to_fixed(v, places):
    """JavaScript's Number.prototype.toFixed, then back to a number (as +x.toFixed(3) does)."""
    d = Decimal(v).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    f = float(d)
    return int(f) if f == int(f) else f


def js_string(s):
    return json.dumps(s, ensure_ascii=False)


def format_json(v, indent=''):
    """Python port of tools/format-json.js: the same text for the same data."""
    inner = indent + '  '

    def is_num(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)

    def is_point(x):
        return isinstance(x, list) and len(x) <= 4 and all(is_num(y) for y in x)

    def flat_list(xs):
        return '[' + ', '.join(js_number(x) for x in xs) + ']'

    if isinstance(v, list):
        if not v:
            return '[]'
        if all(is_num(x) for x in v):
            return flat_list(v)
        if all(is_point(x) for x in v):
            parts = [flat_list(p) for p in v]
            lines, line = [], ''
            for p in parts:
                if line and len(line) + len(p) + 2 > 110:
                    lines.append(line + ',')
                    line = ''
                line += (', ' if line else '') + p
            lines.append(line)
            if len(lines) == 1:
                return '[' + lines[0] + ']'
            return '[\n' + '\n'.join(inner + l for l in lines) + '\n' + indent + ']'
        return '[\n' + ',\n'.join(inner + format_json(x, inner) for x in v) + '\n' + indent + ']'
    if isinstance(v, dict):
        if not v:
            return '{}'
        flat = all(x is None or not isinstance(x, (dict, list)) or is_point(x)
                   or (isinstance(x, list) and all(is_point(y) for y in x)) for x in v.values())
        one = '{ ' + ', '.join(js_string(k) + ': ' + format_json(x, inner) for k, x in v.items()) + ' }'
        if flat and len(one) + len(indent) <= 120:
            return one
        return '{\n' + ',\n'.join(inner + js_string(k) + ': ' + format_json(x, inner) for k, x in v.items()) + '\n' + indent + '}'
    if v is None:
        return 'null'
    if isinstance(v, str):
        return js_string(v)
    return js_number(v)


def format_terrain(t):
    """terrain.json as JSON.stringify(t, null, 1) writes it."""
    lines = []
    for k, x in t.items():
        lines.append(' ' + js_string(k) + ': ' + (js_string(x) if isinstance(x, str) else js_number(x)))
    return '{\n' + ',\n'.join(lines) + '\n}'


def encode_text(v):
    return v if isinstance(v, str) else json.dumps(v)


def decode_text(s):
    try:
        return json.loads(s)
    except (ValueError, TypeError):
        return s


def ordered(item, kind):
    keys = ORDER[kind]
    out = {k: item[k] for k in keys if k in item}
    for k in item:
        if k not in out:
            out[k] = item[k]
    return out


# ---------------------------------------------------------------- curves (the game's own, for previews and placing)

def catmull(pts, step):
    """Same as the game's catmull(): Catmull-Rom through pts, pieces about step long."""
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, len(pts) - 1)]
        m = max(2, math.ceil(math.hypot(p2[0] - p1[0], p2[1] - p1[1]) / step))
        for k in range(m):
            t = k / m
            t2, t3 = t * t, t * t * t
            out.append([0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                               + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)])
    out.append(list(pts[-1]))
    return out


def arc_pts(cx, cz, r, a0, a1, step=4):
    n = max(2, math.ceil(abs(a1 - a0) * math.pi / 180 * r / step))
    return [[cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))]
            for i in range(n + 1)]


def path_pts(o):
    if 'arc' in o:
        a = o['arc']
        return arc_pts(a['x'], a['z'], a['r'], a['from'], a['to'], a.get('step', 4))
    if 'spline' in o:
        return catmull(o['spline']['ctrl'], o['spline']['step'])
    return o['pts']


class Ground:
    """The natural ground from terrain.json, sampled the way the game samples it."""

    def __init__(self, terrain):
        self.t = terrain
        raw = base64.b64decode(terrain['heights'])
        self.h = struct.unpack('<%df' % (len(raw) // 4), raw)

    def at(self, x, z):
        t = self.t
        W = t['nz'] + 1
        fx = min(max((x - t['x0']) / t['step'], 0), t['nx'])
        fz = min(max((z - t['z0']) / t['step'], 0), t['nz'])
        i, j = min(int(math.floor(fx)), t['nx'] - 1), min(int(math.floor(fz)), t['nz'] - 1)
        tx, tz = fx - i, fz - j
        h = self.h
        a = h[i * W + j] + (h[(i + 1) * W + j] - h[i * W + j]) * tx
        b = h[i * W + j + 1] + (h[(i + 1) * W + j + 1] - h[i * W + j + 1]) * tx
        return a + (b - a) * tz


def x_on_path(pts, x):
    """Where a path crosses x (for placing a station on the line); the nearest point if it never does."""
    best = None
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        if (ax - x) * (bx - x) <= 0 and ax != bx:
            return [x, az + (bz - az) * (x - ax) / (bx - ax)]
        for px, pz in ((ax, az), (bx, bz)):
            if best is None or abs(px - x) < abs(best[0] - x):
                best = [px, pz]
    return best


# ---------------------------------------------------------------- map -> objects

def obj(layer, kind, item_id, name=None, text=None, **geo):
    o = {'layer': layer, 'kind': kind, 'id': item_id, 'name': name, 'text': dict(text or {})}
    o.update(geo)
    return o


def path_object(layer, item_id, name, path, height, text):
    """A path as a Rhino object: arcs as arcs/circles, splines as a polyline through their control points."""
    text = dict(text)
    if 'arc' in path:
        a = path['arc']
        text.update({'pg_path': 'arc', 'from': a['from'], 'to': a['to'], 'step': a.get('step', 4)})
        c = to_rhino(a['x'], a['z'], height)
        if abs(abs(a['to'] - a['from']) - 360) < 1e-9:
            return obj(layer, 'circle', item_id, name, text, center=c, radius=a['r'])
        p = arc_pts(a['x'], a['z'], a['r'], a['from'], a['to'], 1)
        mid = arc_pts(a['x'], a['z'], a['r'], (a['from'] + a['to']) / 2, (a['from'] + a['to']) / 2, 1)[0]
        return obj(layer, 'arc', item_id, name, text, center=c, radius=a['r'],
                   points=[to_rhino(*p[0], y=height), to_rhino(*mid, y=height), to_rhino(*p[-1], y=height)])
    if 'spline' in path:
        text.update({'pg_path': 'spline', 'step': path['spline']['step']})
        return obj(layer, 'polyline', item_id, name, text, points=[to_rhino(x, z, height) for x, z in path['spline']['ctrl']])
    return obj(layer, 'polyline', item_id, name, text, points=[to_rhino(x, z, height) for x, z in path['pts']])


def map_to_objects(m, terrain):
    """Everything in the map as Rhino objects to create, previews last."""
    ground = Ground(terrain)
    out, preview = [], []

    def prev(pts, y, label):
        if isinstance(y, (int, float)):
            pts3 = [to_rhino(x, z, y) for x, z in pts]
        else:
            pts3 = [to_rhino(x, z, y(x, z)) for x, z in pts]
        preview.append(obj(L_PREVIEW, 'polyline', None, label, points=pts3))

    for r in m['roads']:
        text = {k: r[k] for k in TEXT['street'] if k in r}
        out.append(path_object(L_STREETS + '::' + r['cls'], r['id'], r['name'], r, 0.0, text))
        if 'pts' not in r:
            prev(path_pts(r), 0.0, r['name'])
    c = m['canal']
    out.append(path_object(L_CANAL, 'canal', c['name'], c, 0.0, {'halfWidth': c['halfWidth']}))
    prev(path_pts(c), 0.0, c['name'])
    rw = m['railway']
    out.append(path_object(L_RAIL, 'railway', 'Railway', rw, rw['deckTop'], {'deckTop': rw['deckTop']}))
    rail_pts = path_pts(rw)
    prev(rail_pts, rw['deckTop'], 'Railway')
    for st in rw['stations']:
        x, z = x_on_path(rail_pts, st['x'])
        out.append(obj(L_STATIONS, 'point', st['id'], st['name'], points=[to_rhino(x, z, rw['deckTop'])]))
    for key, s in m['sites'].items():
        if 'r' in s:
            out.append(obj(L_SITES, 'circle', key, key, center=to_rhino(s['x'], s['z']), radius=s['r']))
        else:
            out.append(obj(L_SITES, 'polyline', key, key, points=[to_rhino(x, z) for x, z in
                       ((s['x1'], s['z1']), (s['x2'], s['z1']), (s['x2'], s['z2']), (s['x1'], s['z2']), (s['x1'], s['z1']))]))
        if 'gate' in s:
            out.append(obj(L_SITES, 'point', key + '.gate', key + ' gate', points=[to_rhino(s['gate']['x'], s['gate']['z'])]))
    for rb in m['countryRoads']:
        text = {k: rb[k] for k in TEXT['country'] if k in rb}
        layer = L_COUNTRY + '::' + {v: k for k, v in COUNTRY_TYPES.items()}[rb['type']]
        out.append(obj(layer, 'polyline', rb['id'], rb['name'], text, points=[to_rhino(x, z, ground.at(x, z)) for x, z in rb['ctrl']]))
        prev(catmull(rb['ctrl'], 2), lambda x, z: ground.at(x, z) + 0.3, rb['name'])
    for rp in m['ramps']:
        text = {k: rp[k] for k in TEXT['ramp'] if k in rp}
        dx, dz = math.sin(rp['a']) * rp['l'] / 2, math.cos(rp['a']) * rp['l'] / 2
        y = ground.at(rp['x'], rp['z']) if rp.get('country') else 0.0
        out.append(obj(L_RAMPS, 'polyline', rp['id'], rp.get('stunt') or rp['id'], text,
                       points=[to_rhino(rp['x'] - dx, rp['z'] - dz, y), to_rhino(rp['x'] + dx, rp['z'] + dz, y)]))
    for p in m['places']:
        out.append(obj(L_PLACES, 'point', p['id'], p['name'], points=[to_rhino(p['x'], p['z'])]))
    e = m['estate']
    out.append(obj(L_START, 'point', 'estate', e['name'], points=[to_rhino(e['x'], e['z'], e['ground'])]))
    out.append(obj(L_START, 'point', 'spawn', 'Car start', {'h': m['spawn']['h']}, points=[to_rhino(m['spawn']['x'], m['spawn']['z'])]))
    out.append(obj(L_START, 'point', 'raceStart', 'Island Loop start', {'h': m['raceStart']['h']},
                   points=[to_rhino(m['raceStart']['x'], m['raceStart']['z'])]))
    for k, mk in m['missionMarkers'].items():
        out.append(obj(L_START, 'point', k, mk['name'], points=[to_rhino(mk['x'], mk['z'])]))
    t = terrain
    out.append(obj(L_TERRAIN, 'grid', 'terrain', 'Natural ground', {'note': 'Move vertices up and down, or replace with any mesh or surface; export samples it on the grid'},
                   x0=t['x0'], z0=t['z0'], step=t['step'], nx=t['nx'], nz=t['nz'], heights=list(ground.h)))
    return out + preview


def grid_xy(terrain):
    """Rhino XY of each terrain grid point, in the grid's index order."""
    t = terrain
    return [(t['x0'] + i * t['step'], -(t['z0'] + j * t['step'])) for i in range(t['nx'] + 1) for j in range(t['nz'] + 1)]


# ---------------------------------------------------------------- objects -> map

class Report:
    def __init__(self):
        self.lines, self.warnings = [], []

    def warn(self, s):
        self.warnings.append(s)

    def text(self):
        out = list(self.lines)
        if self.warnings:
            out += ['', 'Warnings:'] + ['  ' + w for w in self.warnings]
        return '\n'.join(out)


def slug(s):
    s = re.sub(r"['’]", '', str(s).lower())
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


ID_PREFIX = {'street': 'road', 'country': 'country', 'ramp': 'ramp', 'place': 'place', 'station': 'station'}


def new_id(kind, name, used):
    base = '%s-%s' % (ID_PREFIX.get(kind, kind), slug(name) or 'new')
    i, n = base, 2
    while i in used:
        i, n = '%s-%d' % (base, n), n + 1
    used.add(i)
    return i


def read_path(o, report, label):
    """A Rhino curve object -> a map path ({pts}, {spline} or {arc})."""
    text = o['text']
    kind = o['kind']
    if kind in ('arc', 'circle'):
        cx, cz = to_game(o['center'])
        if text.get('pg_path') == 'arc' and 'from' in text:
            a0, a1 = decode_text(text['from']), decode_text(text['to'])
        elif kind == 'circle':
            a0, a1 = 180, -180
        else:  # a new arc: work its angles out from its ends
            s, e = to_game(o['points'][0]), to_game(o['points'][-1])
            m = to_game(o['points'][1])
            a0 = math.degrees(math.atan2(s[1] - cz, s[0] - cx))
            a1 = math.degrees(math.atan2(e[1] - cz, e[0] - cx))
            am = math.degrees(math.atan2(m[1] - cz, m[0] - cx))
            # go the way that passes through the middle point
            sweep = (a1 - a0) % 360
            if (am - a0) % 360 > sweep:
                sweep -= 360
            a0, a1 = num(a0), num(a0 + sweep)
        return {'arc': {'x': cx, 'z': cz, 'r': num(o['radius']), 'from': num(a0), 'to': num(a1),
                        'step': decode_text(text.get('step', '4'))}}
    pts = [list(to_game(p)) for p in o['points']]
    if kind == 'curve':  # a free-form curve: becomes a spline through points along it
        return {'spline': {'step': decode_text(text.get('step', '4')), 'ctrl': pts}}
    if text.get('pg_path') == 'spline':
        return {'spline': {'step': decode_text(text.get('step', '4')), 'ctrl': pts}}
    return {'pts': pts}


def settings(o, keys):
    out = {}
    for k in keys:
        if k in o['text'] and o['text'][k] != '':
            out[k] = decode_text(o['text'][k])
    return out


def merge_list(kind, old, found, build, report, used, name_of):
    """Rebuild a list of items: existing ids in their old order, new ones after; report what changed."""
    old_by_id = {x['id']: x for x in old}
    seen, out = set(), []
    # objects carrying an id we already handed out (a copy-pasted object): the one nearest the old item keeps it
    by_id = {}
    for o in found:
        if o.get('id'):
            by_id.setdefault(o['id'], []).append(o)
    for i, group in by_id.items():
        if len(group) > 1:
            ref = old_by_id.get(i)
            keep = min(group, key=lambda o: 0 if ref is None else _distance(o, ref, build))
            for o in group:
                if o is not keep:
                    o['id'] = None
            report.warn('%d objects shared the id %s (copies?): one keeps it, the others are new items' % (len(group), i))
    items = {}
    for o in found:
        if o.get('id') and o['id'] in old_by_id:
            item = build(o, old_by_id[o['id']])
            item['id'] = o['id']
            items[o['id']] = item
    new = []
    for o in found:
        if not (o.get('id') and o['id'] in old_by_id):
            item = build(o, None)
            item['id'] = o['id'] if o.get('id') and o['id'] not in used else new_id(kind, name_of(item, o), used)
            used.add(item['id'])
            new.append(item)
    for x in old:
        if x['id'] in items:
            out.append(ordered(items[x['id']], kind))
            seen.add(x['id'])
    out += [ordered(x, kind) for x in new]
    added = [x['id'] for x in new]
    removed = [x['id'] for x in old if x['id'] not in seen]
    changed = [x['id'] for x in out if x['id'] in old_by_id and x != ordered(old_by_id[x['id']], kind)]
    return out, added, removed, changed


def _distance(o, ref, build):
    try:
        a = json.dumps(build(copy.deepcopy(o), ref))
        return 0 if a == json.dumps(ref) else 1
    except Exception:
        return 1


def objects_to_map(objects, old_map, old_terrain, report=None):
    """Objects read back from Rhino -> (map, terrain). Non-geometric settings (seed, road classes, district styles...)
    are kept from old_map; Claude edits those in map.json directly."""
    report = report or Report()
    m = copy.deepcopy(old_map)
    used = set()
    for lst in (old_map['roads'], old_map['countryRoads'], old_map['ramps'], old_map['places'], old_map['railway']['stations']):
        used.update(x['id'] for x in lst)
    on = lambda layer: [o for o in objects if o['layer'] == layer]
    under = lambda prefix: [o for o in objects if o['layer'].startswith(prefix + '::')]
    summary = []

    def note(section, added, removed, changed):
        bits = []
        if added:
            bits.append('added ' + ', '.join(added))
        if removed:
            bits.append('removed ' + ', '.join(removed))
        if changed:
            bits.append('changed ' + ', '.join(changed))
        summary.append('%s: %s' % (section, '; '.join(bits) if bits else 'no change'))

    known = {L_CANAL, L_RAIL, L_STATIONS, L_SITES, L_RAMPS, L_PLACES, L_START, L_TERRAIN}
    for o in objects:
        lay = o['layer']
        if lay in known or lay.startswith(L_STREETS + '::') or lay.startswith(L_COUNTRY + '::') or lay == L_PREVIEW:
            continue
        report.warn('ignored an object on %s: only the PG sublayers are read' % lay)

    # ---- streets
    streets = []
    for o in under(L_STREETS):
        cls = o['layer'].split('::')[-1]
        if cls not in m['roadClasses']:
            report.warn('%s is on %s, which is not a road class: skipped' % (o.get('name') or o.get('id'), o['layer']))
            continue
        if o['kind'] == 'point':
            continue
        streets.append(o)

    def build_street(o, old):
        item = {'name': o.get('name') or (old or {}).get('name') or 'Unnamed street', 'cls': o['layer'].split('::')[-1]}
        item.update(read_path(o, report, item['name']))
        item.update({k: v for k, v in settings(o, TEXT['street']).items() if v})
        return item
    m['roads'], *ch = merge_list('street', old_map['roads'], streets, build_street, report, used, lambda it, o: it['name'])
    note('Streets', *ch)
    ring = [r for r in m['roads'] if r.get('ring') and 'arc' in r]
    if ring:
        a = ring[0]['arc']
        m['roundabout'] = dict(m['roundabout'], x=a['x'], z=a['z'], r=a['r'])

    # ---- canal, railway, stations
    canal = on(L_CANAL)
    if len(canal) != 1:
        report.warn('expected one canal curve on %s, found %d: canal unchanged' % (L_CANAL, len(canal)))
    else:
        c = canal[0]
        nc = {'name': c.get('name') or old_map['canal']['name'], 'halfWidth': decode_text(c['text'].get('halfWidth', str(old_map['canal']['halfWidth'])))}
        nc.update(read_path(c, report, 'canal'))
        m['canal'] = nc
    note('Canal', [], [], [] if m['canal'] == old_map['canal'] else ['canal'])
    rail = on(L_RAIL)
    if len(rail) != 1:
        report.warn('expected one railway curve on %s, found %d: railway line unchanged' % (L_RAIL, len(rail)))
    else:
        r = rail[0]
        nr = {'deckTop': decode_text(r['text'].get('deckTop', str(old_map['railway']['deckTop'])))}
        nr.update(read_path(r, report, 'railway'))
        nr['stations'] = old_map['railway']['stations']
        m['railway'] = nr
    stations = [o for o in on(L_STATIONS) if o['kind'] == 'point']

    def build_station(o, old):
        return {'name': o.get('name') or (old or {}).get('name') or 'Station', 'x': to_game(o['points'][0])[0]}
    m['railway']['stations'], *ch = merge_list('station', old_map['railway']['stations'], stations, build_station, report, used, lambda it, o: it['name'])
    rail_changed = {k: v for k, v in m['railway'].items() if k != 'stations'} != {k: v for k, v in old_map['railway'].items() if k != 'stations'}
    note('Railway', ch[0], ch[1], (['line'] if rail_changed else []) + ch[2])

    # ---- sites
    sites = {o['id']: o for o in on(L_SITES) if o.get('id')}
    changed = []
    for key, old in old_map['sites'].items():
        o = sites.get(key)
        if o is None:
            report.warn('site %s is missing from %s: kept as it was (the game needs it)' % (key, L_SITES))
            continue
        if 'r' in old:
            if o['kind'] != 'circle':
                report.warn('site %s should be a circle: kept as it was' % key)
                continue
            x, z = to_game(o['center'])
            new = {'x': x, 'z': z, 'r': num(o['radius'])}
        else:
            xs = [p[0] for p in o.get('points', [])]
            ys = [p[1] for p in o.get('points', [])]
            if not xs:
                report.warn('site %s should be a rectangle: kept as it was' % key)
                continue
            new = {'x1': num(min(xs)), 'z1': num(-max(ys)), 'x2': num(max(xs)), 'z2': num(-min(ys))}
            if len(set((round(p[0], 3), round(p[1], 3)) for p in o['points'])) > 4:
                report.warn('site %s is not a plain rectangle: its bounding box is used' % key)
            if 'gate' in old:
                g = sites.get(key + '.gate')
                if g is None:
                    report.warn('the %s gate point is missing: kept as it was' % key)
                    new['gate'] = old['gate']
                else:
                    gx, gz = to_game(g['points'][0])
                    new['gate'] = {'x': gx, 'z': gz}
        m['sites'][key] = new
        if new != old:
            changed.append(key)
    for key in sites:
        if key not in old_map['sites'] and not key.endswith('.gate'):
            report.warn('site %s is new: sites need a landmark in the code, so ask Claude to add it' % key)
    note('Sites', [], [], changed)

    # ---- country roads
    country = []
    for o in under(L_COUNTRY):
        if o['layer'].split('::')[-1] not in COUNTRY_TYPES:
            report.warn('%s is on %s: country roads go on Asphalt or Dirt' % (o.get('name') or o.get('id'), o['layer']))
            continue
        if o['kind'] == 'point':
            continue
        country.append(o)

    def build_country(o, old):
        item = {'name': o.get('name') or (old or {}).get('name') or 'Unnamed road', 'type': COUNTRY_TYPES[o['layer'].split('::')[-1]]}
        s = settings(o, TEXT['country'])
        item['hw'] = s.pop('hw', (old or {}).get('hw', 3.6))
        path = read_path(o, report, item['name'])
        item['ctrl'] = path['spline']['ctrl'] if 'spline' in path else path.get('pts')
        if item['ctrl'] is None:
            report.warn('%s: country roads must be polylines or curves, not arcs' % item['name'])
            item['ctrl'] = (old or {}).get('ctrl', [])
        item.update({k: v for k, v in s.items() if v not in (False, None, '')})
        return item
    m['countryRoads'], *ch = merge_list('country', old_map['countryRoads'], country, build_country, report, used, lambda it, o: it['name'])
    note('Country roads', *ch)
    ids = {r['id'] for r in m['countryRoads']}
    for r in m['countryRoads']:
        for k in ('joinStart', 'joinEnd'):
            if k in r and r[k] not in ids:
                report.warn('%s: %s points at %s, which no longer exists: dropped' % (r['id'], k, r[k]))
                del r[k]
    if [r['id'] for r in m['countryRoads'][:2]] != [r['id'] for r in old_map['countryRoads'][:2]]:
        report.warn('the first two country roads must stay the Coast Road and the Estate Track')

    # ---- ramps
    def build_ramp(o, old):
        (x1, z1), (x2, z2) = to_game(o['points'][0]), to_game(o['points'][-1])
        a = math.atan2(x2 - x1, z2 - z1)
        if old:  # keep the old angle's winding (pi, not -pi), and the old value itself if the ramp wasn't turned
            d = (a - old['a'] + math.pi) % (2 * math.pi) - math.pi
            a = old['a'] if abs(d) < 1e-5 else old['a'] + d
        item = {'x': num((x1 + x2) / 2), 'z': num((z1 + z2) / 2), 'a': num(a), 'l': num(math.hypot(x2 - x1, z2 - z1))}
        s = settings(o, TEXT['ramp'])
        item['w'] = s.pop('w', (old or {}).get('w', 8))
        item['h'] = s.pop('h', (old or {}).get('h', 2.5))
        item.update({k: v for k, v in s.items() if v not in (False, None, '')})
        return item
    ramps = [o for o in on(L_RAMPS) if o['kind'] in ('polyline', 'curve') and len(o.get('points', [])) >= 2]
    m['ramps'], *ch = merge_list('ramp', old_map['ramps'], ramps, build_ramp, report, used,
                                 lambda it, o: it.get('stunt') or o.get('name') or 'ramp')
    note('Ramps', *ch)

    # ---- places
    def build_place(o, old):
        x, z = to_game(o['points'][0])
        return {'name': o.get('name') or (old or {}).get('name') or 'Somewhere', 'x': x, 'z': z}
    places = [o for o in on(L_PLACES) if o['kind'] == 'point']
    m['places'], *ch = merge_list('place', old_map['places'], places, build_place, report, used, lambda it, o: it['name'])
    note('Places', *ch)

    # ---- start points, estate, mission markers
    starts = {o['id']: o for o in on(L_START) if o['kind'] == 'point' and o.get('id')}
    changed = []

    def point(key):
        o = starts.get(key)
        if o is None:
            report.warn('%s is missing from %s: kept as it was' % (key, L_START))
        return o
    o = point('estate')
    if o:
        x, z = to_game(o['points'][0])
        new = {'name': o.get('name') or old_map['estate']['name'], 'x': x, 'z': z, 'ground': num(o['points'][0][2])}
        if new != old_map['estate']:
            changed.append('estate')
        m['estate'] = new
    for key in ('spawn', 'raceStart'):
        o = point(key)
        if o:
            x, z = to_game(o['points'][0])
            new = {'x': x, 'z': z, 'h': decode_text(o['text'].get('h', str(old_map[key]['h'])))}
            if new != old_map[key]:
                changed.append(key)
            m[key] = new
    for key in MISSIONS:
        o = point(key)
        if o:
            x, z = to_game(o['points'][0])
            new = {'name': o.get('name') or old_map['missionMarkers'][key]['name'], 'x': x, 'z': z}
            if new != old_map['missionMarkers'][key]:
                changed.append(key)
            m['missionMarkers'][key] = new
    note('Start points', [], [], changed)

    # ---- terrain
    terrain = old_terrain
    tt = [o for o in on(L_TERRAIN) if o['kind'] == 'heights']
    if len(tt) == 1:
        terrain = terrain_from_heights(old_terrain, tt[0]['heights'], report)
    elif tt:
        report.warn('%d terrain objects found: terrain unchanged' % len(tt))
    else:
        report.warn('no terrain found on %s: terrain unchanged' % L_TERRAIN)
    old_h = Ground(old_terrain).h
    new_h = Ground(terrain).h
    diffs = [abs(a - b) for a, b in zip(old_h, new_h) if a != b]
    summary.append('Terrain: ' + ('%d of %d grid points moved, by up to %.2f m' % (len(diffs), len(new_h), max(diffs)) if diffs else 'no change'))

    report.lines = summary
    return m, terrain, report


def terrain_from_heights(old, heights, report):
    t = dict(old)
    n = (t['nx'] + 1) * (t['nz'] + 1)
    if len(heights) != n:
        report.warn('terrain sample count %d does not match the grid (%d): terrain unchanged' % (len(heights), n))
        return old
    hs = [float(struct.unpack('<f', struct.pack('<f', h))[0]) for h in heights]
    t['min'] = to_fixed(min(hs), 3)
    t['max'] = to_fixed(max(hs), 3)
    t['heights'] = base64.b64encode(struct.pack('<%df' % n, *hs)).decode('ascii')
    return t


def check_paths(m, report):
    """Basic checks the exporter runs before writing."""
    for r in m['roads']:
        pts = path_pts(r)
        if len(pts) < 2:
            report.warn('%s has fewer than two points' % r['id'])
    for rb in m['countryRoads']:
        if len(rb['ctrl']) < 2:
            report.warn('%s has fewer than two points' % rb['id'])


# ---------------------------------------------------------------- three-way merge (Rhino edits + map.json edits made meanwhile)

LIST_SECTIONS = [('roads', 'street'), ('countryRoads', 'country'), ('ramps', 'ramp'), ('places', 'place')]
WHOLE_SECTIONS = ['roundabout', 'canal', 'estate', 'spawn', 'raceStart']


def merge3(base, mine, theirs, base_t, mine_t, theirs_t, report):
    """base: map.json when it was imported into Rhino; mine: what Rhino exports; theirs: map.json on disk now.
    Each item takes whichever side changed it. Where both sides changed the same item, Rhino's version wins and
    the clash is reported. Settings Rhino never touches (seed, road classes, district styles...) come from disk."""
    if base == theirs and base_t == theirs_t:
        return mine, mine_t
    out = copy.deepcopy(theirs)
    clashes = []

    def pick(label, b, m, t):
        if m == b:
            return t
        if t != b and t != m:
            clashes.append(label)
        return m

    for sec, kind in LIST_SECTIONS:
        out[sec] = merge_items(sec, base[sec], mine[sec], theirs[sec], kind, clashes)
    rb, rm, rt = base['railway'], mine['railway'], theirs['railway']
    line = lambda r: {k: v for k, v in r.items() if k != 'stations'}
    out['railway'] = dict(pick('railway line', line(rb), line(rm), line(rt)))
    out['railway']['stations'] = merge_items('stations', rb['stations'], rm['stations'], rt['stations'], 'station', clashes)
    for sec in WHOLE_SECTIONS:
        out[sec] = pick(sec, base[sec], mine[sec], theirs[sec])
    for sec in ('sites', 'missionMarkers'):
        out[sec] = {k: pick('%s.%s' % (sec, k), base[sec].get(k), mine[sec].get(k), theirs[sec].get(k)) for k in theirs[sec]}

    # terrain, point by point
    terrain = theirs_t
    if mine_t != base_t:
        if theirs_t == base_t:
            terrain = mine_t
        elif all(base_t[k] == theirs_t[k] for k in ('x0', 'z0', 'step', 'nx', 'nz')) and all(base_t[k] == mine_t[k] for k in ('x0', 'z0', 'step', 'nx', 'nz')):
            hb, hm, ht = Ground(base_t).h, Ground(mine_t).h, Ground(theirs_t).h
            both = sum(1 for b, m, t in zip(hb, hm, ht) if m != b and t != b and m != t)
            if both:
                clashes.append('terrain (%d grid points)' % both)
            terrain = terrain_from_heights(theirs_t, [m if m != b else t for b, m, t in zip(hb, hm, ht)], report)
        else:
            clashes.append('terrain (grid changed)')
            terrain = mine_t
    if clashes:
        report.warn('changed in Rhino and in map.json since the import; Rhino\'s version kept: ' + ', '.join(clashes))
    report.lines.append('Merged with changes made to map.json since the import')
    return out, terrain


def merge_items(label, base, mine, theirs, kind, clashes):
    b = {x['id']: x for x in base}
    m = {x['id']: x for x in mine}
    t = {x['id']: x for x in theirs}
    out = []
    for i, tx in t.items():  # disk order
        if i in b and i not in m:  # deleted in Rhino
            if tx != b[i]:
                clashes.append('%s (deleted in Rhino, edited on disk: kept)' % i)
                out.append(tx)
            continue
        if i in m:
            if m[i] == b.get(i):
                out.append(tx)
            else:
                if i in b and tx != b[i] and tx != m[i]:
                    clashes.append(i)
                out.append(m[i])
        else:
            out.append(tx)  # added on disk, or deleted on disk and absent from Rhino
    for i, mx in m.items():  # added in Rhino
        if i not in t and i not in b:
            out.append(mx)
        elif i not in t and i in b and mx != b[i]:
            clashes.append('%s (deleted on disk, edited in Rhino: kept)' % i)
            out.append(mx)
    return [ordered(x, kind) for x in out]
