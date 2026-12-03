// Tidies map/map.json in place: gives every item a stable id (kept from then on, whatever it is renamed to),
// rounds coordinates to the micrometre, and rewrites the file in the house format.
//   node tools/map-tidy.js [map/map.json]
// The Rhino exporter writes files that are already tidy, so a round trip with no edits changes nothing.

const fs = require('fs');
const path = require('path');
const { formatJSON } = require('./format-json');

const file = process.argv[2] || path.join(__dirname, '..', 'map', 'map.json');
const map = JSON.parse(fs.readFileSync(file, 'utf8'));

const round = v => {
  if (typeof v === 'number') { const r = Math.round(v * 1e6) / 1e6; return Object.is(r, -0) ? 0 : r; }
  if (Array.isArray(v)) return v.map(round);
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, round(x)]));
  return v;
};
const slug = s => String(s).toLowerCase().replace(/['’]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

// ids: <kind>-<name>, numbered when a name repeats; an item that already has one keeps it
function giveIds(list, kind, nameOf) {
  const used = new Set(list.map(o => o.id).filter(Boolean));
  for (const [i, o] of list.entries()) {
    if (o.id) continue;
    const base = `${kind}-${slug(nameOf(o, i)) || i + 1}`;
    let id = base;
    for (let n = 2; used.has(id); n++) id = `${base}-${n}`;
    used.add(id);
    // put the id first, so it reads as the item's label in the file
    const copy = { ...o }; for (const k of Object.keys(o)) delete o[k]; Object.assign(o, { id }, copy);
  }
}
giveIds(map.roads, 'road', o => o.name);
giveIds(map.countryRoads, 'country', o => o.name);
giveIds(map.ramps, 'ramp', (o, i) => o.stunt || `${i + 1}`);
giveIds(map.places, 'place', o => o.name);
giveIds(map.railway.stations, 'station', o => o.name);

// country roads join each other by id, not by name
const byName = Object.fromEntries(map.countryRoads.map(r => [r.name, r.id]));
const ids = new Set(map.countryRoads.map(r => r.id));
for (const r of map.countryRoads) for (const k of ['joinStart', 'joinEnd']) {
  if (r[k] == null || ids.has(r[k])) continue;
  if (!byName[r[k]]) throw new Error(`${r.id}: ${k} names no country road: ${r[k]}`);
  r[k] = byName[r[k]];
}

const out = round(map);
const unique = new Set();
for (const list of [out.roads, out.countryRoads, out.ramps, out.places, out.railway.stations]) for (const o of list) {
  if (unique.has(o.id)) throw new Error('duplicate id ' + o.id);
  unique.add(o.id);
}
fs.writeFileSync(file, formatJSON(out) + '\n');
console.log(`Tidied ${path.relative(process.cwd(), file)}: ${unique.size} items with ids`);
