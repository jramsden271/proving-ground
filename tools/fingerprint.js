// Builds the world from a Proving Ground page in Node, without a browser, and fingerprints what it made.
//   node tools/fingerprint.js <page.html> [out.json]
// Every number the build hands to three.js (geometry arrays, positions, matrices) is hashed, along with the road
// graph, colliders, terrain, trees and the random-number state. Two builds of the same map give identical
// fingerprints; tools/compare.js shows where two fingerprints differ.

const fs = require('fs');
const { runPage, IS_PROXY } = require('./stub-run');

const [file, out] = process.argv.slice(2);
const html = fs.readFileSync(file, 'utf8');

const buf = new DataView(new ArrayBuffer(8));
class Hash {
  constructor() { this.h = 0x811c9dc5 >>> 0; this.n = 0; }
  num(v) {
    buf.setFloat64(0, Object.is(v, -0) ? 0 : v);
    for (let i = 0; i < 8; i++) { this.h ^= buf.getUint8(i); this.h = Math.imul(this.h, 0x01000193) >>> 0; }
    this.n++;
  }
  any(v, depth = 0) {
    if (typeof v === 'number') this.num(v);
    else if (typeof v === 'string') { for (let i = 0; i < v.length; i++) this.num(v.charCodeAt(i)); }
    else if (typeof v === 'boolean') this.num(v ? 1 : 0);
    else if (v && depth < 6 && (Array.isArray(v) || ArrayBuffer.isView(v))) { this.num(v.length); for (const x of v) this.any(x, depth + 1); }
    else if (v && depth < 6 && typeof v === 'object' && !v[IS_PROXY]) for (const k of Object.keys(v).sort()) { this.any(k); this.any(v[k], depth + 1); }
  }
  get hex() { return this.h.toString(16).padStart(8, '0') + ':' + this.n; }
}
const calls = new Hash();
let hashing = true;
const result = {};

const GEO = '  // ---------- Turn every chunk\'s builders into meshes ----------';
const DONE = 'renderer.setAnimationLoop(frame);';
const edit = js => {
  if (!js.includes(GEO) || !js.includes(DONE)) throw new Error('hook points not found');
  return js.replace(GEO, '  __hook.geo(chunks);\n' + GEO).replace(DONE, `__hook.done({ NODES, EDGES, footprints, TH, treeSpots, ruralTrees, kerbs, seed, cHash,
    propSpots, bridges, TURBINES, containerSpots, recBays, gates, triCount, RIBBONS, ramps, shelters, STATIONS, RAIL, CANAL, PLATEAU, landmarkKerbs, ROUTE });`);
};
const hooks = {
  geo(chunks) { // the merged chunk geometry, by material, before it is handed to three.js
    const byKind = {};
    for (const k of [...chunks.keys()].sort((a, b) => a - b)) {
      const c = chunks.get(k);
      for (const kind of Object.keys(c.b).sort()) {
        const B = c.b[kind]; if (!B) continue;
        (byKind[kind] = byKind[kind] || new Hash());
        byKind[kind].num(k); for (const v of B.p) byKind[kind].num(v);
      }
    }
    result.geometry = Object.fromEntries(Object.entries(byKind).map(([k, h]) => [k, h.hex]));
  },
  done(w) {
    const H = v => { const h = new Hash(); h.any(v); return h.hex; };
    const colliders = new Set(); for (const l of w.cHash.values()) for (const c of l) colliders.add(c);
    const col = new Hash(); for (const c of colliders) col.any([c.cx, c.cz, c.ux, c.uz, c.hu, c.hv, c.top]);
    Object.assign(result, {
      seedAfterBuild: w.seed,
      counts: {
        nodes: w.NODES.length, edges: w.EDGES.length, footprints: w.footprints.length, colliders: colliders.size,
        treeSpots: w.treeSpots.length, ruralTrees: w.ruralTrees.length, kerbs: w.kerbs.length, lamps: w.propSpots.lamp.length,
        bins: w.propSpots.bin.length, bridges: w.bridges.length, turbines: w.TURBINES.length, containers: w.containerSpots.length,
        gates: w.gates.length, triangles: w.triCount, shelters: w.shelters.length,
      },
      hashes: {
        roads: H(w.EDGES.map(e => [e.a, e.b, e.pts, e.name, e.cls, e.hw])),
        nodes: H(w.NODES.map(n => [n.x, n.z, n.deg, n.disc])),
        rail: H([w.RAIL, w.STATIONS]), canal: H(w.CANAL), bridges: H(w.bridges.map(b => [b.x, b.z, b.span])),
        ribbonPaths: H(w.RIBBONS.map(r => r.pts)), ribbonProfiles: H(w.RIBBONS.map(r => r.h)), terrain: H(w.TH), plateau: H(w.PLATEAU),
        footprints: H(w.footprints), colliders: col.hex,
        cityTrees: H(w.treeSpots), ruralTrees: H(w.ruralTrees), kerbs: H(w.kerbs.map(k => [k.x, k.z, k.y, k.name || ''])),
        props: H(w.propSpots), ramps: H(w.ramps.map(r => [r.x, r.z, r.y, r.a])), turbines: H(w.TURBINES.map(t => [t.x, t.z, t.y])),
        gates: H(w.gates), route: H(w.ROUTE), containers: H(w.containerSpots), landmarks: H(w.landmarkKerbs.map(k => k.name || '')),
      },
      threeCalls: calls.hex,
    });
    hashing = false;
    result.raw = { // raw values, for working out where two builds differ
      terrain: Array.from(w.TH), plateau: w.PLATEAU, ribbonH: w.RIBBONS.map(r => r.h),
      footprints: w.footprints.map(f => (Array.isArray(f) ? f.slice(0, 4) : f.pts.flat())),
      ruralTrees: w.ruralTrees.map(t => t.slice(0, 3)), cityTrees: w.treeSpots.map(t => t.slice(0, 3)),
      kerbs: w.kerbs.map(k => [k.x, k.z, k.y]), turbines: w.TURBINES.map(t => [t.x, t.z, t.y]), ramps: w.ramps.map(r => [r.x, r.z, r.y]),
    };
  },
};

runPage(html, { edit, hooks, onCall: args => { if (hashing) for (const a of args) calls.any(a); } }).then(() => {
  const { raw, ...summary } = result;
  if (out) fs.writeFileSync(out, JSON.stringify(result));
  console.log(JSON.stringify(summary, null, 1));
  process.exit(0);
}, e => { console.error(e); process.exit(1); });
