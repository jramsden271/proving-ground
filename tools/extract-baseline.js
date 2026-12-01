// One-off: pulls the map out of the original, all-in-code game (the baseline commit) into map/map.json and
// map/terrain.json. Kept for the record of how the data was made; the map files are the source of truth now.
//   node tools/extract-baseline.js <baseline page.html>
// It runs the old page with a few hooks, so every value is exactly what the old code computed: spline and arc
// roads keep their control points, the natural ground is sampled on the same 4 m grid the game triangulates.

const fs = require('fs');
const path = require('path');
const { runPage } = require('./stub-run');
const { formatJSON } = require('./format-json');

const html = fs.readFileSync(process.argv[2], 'utf8');
const src = html.match(/<script type="module">([\s\S]*?)<\/script>/)[1];
const literal = re => { const m = src.match(re); if (!m) throw new Error('not found: ' + re); return Function(`return (${m[1]})`)(); };

const copy = v => JSON.parse(JSON.stringify(v));
const pathOf = pts => (pts.__arc ? { arc: { ...pts.__arc } } : pts.__ctrl ? { spline: { step: pts.__step, ctrl: copy(pts.__ctrl) } } : { pts: copy(pts) });
const cap = {};

const swaps = [
  ['function catmull(pts, step) {', 'function catmull(p, s) { const o = catmull0(p, s); o.__ctrl = p.map(q => q.slice()); o.__step = s; return o; }\n  function catmull0(pts, step) {'],
  ['function arcPts(cx, cz, r, a0, a1, step = 4) {', 'function arcPts(cx, cz, r, a0, a1, step = 4) { const o = arcPts0(cx, cz, r, a0, a1, step); o.__arc = { x: cx, z: cz, r, from: a0, to: a1, step }; return o; }\n  function arcPts0(cx, cz, r, a0, a1, step = 4) {'],
  ["  road('Back Lane', 'alley', [[-110, 214], [-108, 300], [-60, 300]]);", "  road('Back Lane', 'alley', [[-110, 214], [-108, 300], [-60, 300]]);\n  __hook.roads({ ROADS, RC, RING, CANAL, CANAL_HW });"],
  ['  const RB_CELL = 16, ribBuckets = new Map();', '  __hook.ribbons(RIBBONS);\n  const RB_CELL = 16, ribBuckets = new Map();'],
  ['  for (const r of ramps) { r.y = 0;', '  __hook.ramps(ramps);\n  for (const r of ramps) { r.y = 0;'],
  ['renderer.setAnimationLoop(frame);', `__hook.done({ naturalH, TX0, TZ0, TS, TNX, TNZ, PLATEAU, PARK, PLAZA, PETROL, CARPARK, CHURCH, GARDENS, REC, REC_LANE,
    DOCKBLK, DOCK_GATE, SUBURB, MX, MZ, W_EDGE, Z_EDGE, E_EDGE, ISLE_E, STYLE, RAIL, RAIL_TOP, MISSIONS, SPAWN, RACE_START });`],
];
const edit = js => { for (const [a, b] of swaps) { if (!js.includes(a)) throw new Error('hook point not found: ' + a); js = js.replace(a, b); } return js; };

const hooks = {
  roads({ ROADS, RC, RING, CANAL, CANAL_HW }) {
    cap.roads = ROADS.map(r => {
      const o = { name: r.name, cls: r.cls, ...pathOf(r.pts) };
      for (const f of ['oneway', 'ring', 'bulb']) if (r[f]) o[f] = true;
      return o;
    });
    cap.roadClasses = copy(RC); cap.ring = copy(RING);
    cap.canal = { name: 'Mill Cut', halfWidth: CANAL_HW, ...pathOf(CANAL) };
  },
  ribbons(RIBBONS) {
    cap.countryRoads = RIBBONS.map(rb => {
      const o = { name: rb.name, type: rb.type, hw: rb.hw, ctrl: copy(rb.ctrl) };
      for (const f of ['minor', 'city', 'bulb']) if (rb[f]) o[f] = true;
      if (rb.joinStart != null) o.joinStart = RIBBONS[rb.joinStart].name;
      if (rb.joinEnd != null) o.joinEnd = RIBBONS[rb.joinEnd].name;
      return o;
    });
  },
  ramps(ramps) { cap.ramps = copy(ramps); },
  done(w) {
    // natural ground (before roads are cut in), on the game's own terrain grid; x index outer, z inner
    const n = (w.TNX + 1) * (w.TNZ + 1), f = new Float32Array(n);
    for (let i = 0; i <= w.TNX; i++) for (let j = 0; j <= w.TNZ; j++) f[i * (w.TNZ + 1) + j] = w.naturalH(w.TX0 + i * w.TS, w.TZ0 + j * w.TS);
    let lo = Infinity, hi = -Infinity; for (const v of f) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    cap.terrain = {
      format: 'proving-ground-terrain', version: 1,
      note: 'Natural ground height in metres, before roads and turning circles are cut in. Grid points at x0 + i*step, z0 + j*step; stored with x outer, z inner (index i*(nz+1)+j). Beyond the grid is open sea.',
      x0: w.TX0, z0: w.TZ0, step: w.TS, nx: w.TNX, nz: w.TNZ, min: +lo.toFixed(3), max: +hi.toFixed(3),
      encoding: 'float32-le-base64', heights: Buffer.from(f.buffer).toString('base64'),
    };
    const rect = R => ({ x1: R.x1, z1: R.z1, x2: R.x2, z2: R.z2 });
    cap.rest = {
      seed: literal(/let seed = (\d+);/),
      world: { cityWest: w.W_EDGE, cityEast: w.E_EDGE, halfDepth: w.Z_EDGE, islandEast: w.ISLE_E },
      railway: {
        deckTop: w.RAIL_TOP, ...pathOf(w.RAIL),
        stations: [...src.match(/const STATIONS = \[([^\n]*)\];/)[1].matchAll(/name: '([^']+)', s: railS\((-?[\d.]+)\)/g)].map(m => ({ name: m[1], x: +m[2] })),
      },
      sites: {
        brimleyPark: rect(w.PARK), marketSquare: rect(w.PLAZA), shorelineFuel: rect(w.PETROL), multiStorey: rect(w.CARPARK),
        stMarys: rect(w.CHURCH), hawthornGardens: { ...w.GARDENS }, kettleHillRec: rect(w.REC), recDrive: rect(w.REC_LANE),
        ropeWalkWarehouses: { ...rect(w.DOCKBLK), gate: { ...w.DOCK_GATE } }, orchardVale: rect(w.SUBURB),
      },
      estate: { name: 'Halcyon House', x: w.MX, z: w.MZ, ground: w.PLATEAU },
      districtStyles: copy(w.STYLE),
      places: literal(/const LM = (\[[\s\S]*?\]);\n/).map(([name, x, z]) => ({ name, x, z })),
      spawn: { ...w.SPAWN }, raceStart: { ...w.RACE_START },
      missionMarkers: Object.fromEntries(Object.entries(w.MISSIONS).map(([k, M]) => [k, { name: M.name, x: M.marker.x, z: M.marker.z }])),
    };
    if (cap.rest.railway.stations.length !== 3) throw new Error('station parse mismatch');
  },
};

runPage(html, { edit, hooks }).then(() => {
  const R = cap.rest;
  const map = {
    format: 'proving-ground-map', version: 1,
    note: 'Ground coordinates are the game\'s: x across the island (west to east), z north-south, metres; heights are y. See map/README.md.',
    seed: R.seed, world: R.world, roadClasses: cap.roadClasses, roundabout: cap.ring, canal: cap.canal,
    roads: cap.roads, railway: R.railway, sites: R.sites, estate: R.estate, ramps: cap.ramps, countryRoads: cap.countryRoads,
    terrain: 'terrain.json', districtStyles: R.districtStyles, places: R.places,
    spawn: R.spawn, raceStart: R.raceStart, missionMarkers: R.missionMarkers,
  };
  const dir = path.join(__dirname, '..', 'map');
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, 'map.json'), formatJSON(map) + '\n');
  fs.writeFileSync(path.join(dir, 'terrain.json'), JSON.stringify(cap.terrain, null, 1) + '\n');
  console.log(`map.json: ${map.roads.length} streets, ${map.countryRoads.length} country roads, ${map.ramps.length} ramps, ${map.places.length} places`);
  process.exit(0);
}, e => { console.error(e); process.exit(1); });
