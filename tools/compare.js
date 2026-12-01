// Compares two fingerprints from tools/fingerprint.js and says what changed, and by how much.
//   node tools/compare.js before.json after.json

const fs = require('fs');
const [a, b] = process.argv.slice(2).map(f => JSON.parse(fs.readFileSync(f, 'utf8')));

const same = [], changed = [];
const sect = (name, A, B) => { for (const k of Object.keys({ ...A, ...B })) (A[k] === B[k] ? same : changed).push(`${name}.${k}`); };
sect('geometry', a.geometry, b.geometry);
sect('counts', a.counts, b.counts);
sect('hashes', a.hashes, b.hashes);
(a.seedAfterBuild === b.seedAfterBuild ? same : changed).push('random sequence');

console.log(`Unchanged (${same.length}): ${same.join(', ')}`);
console.log(`Changed (${changed.length}): ${changed.join(', ') || 'nothing'}`);
for (const k of Object.keys(a.counts)) if (a.counts[k] !== b.counts[k]) console.log(`  count ${k}: ${a.counts[k]} -> ${b.counts[k]}`);

// how far apart the raw values are
const flat = v => (Array.isArray(v) ? v.flat(Infinity) : [v]);
console.log('\nLargest differences in raw values:');
for (const k of Object.keys(a.raw)) {
  const x = flat(a.raw[k]), y = flat(b.raw[k]);
  if (x.length !== y.length) { console.log(`  ${k}: ${x.length} vs ${y.length} values (different shape)`); continue; }
  let max = 0, at = -1, n = 0;
  for (let i = 0; i < x.length; i++) { const d = Math.abs(x[i] - y[i]); if (d > 0) n++; if (d > max) { max = d; at = i; } }
  console.log(`  ${k.padEnd(11)} ${String(x.length).padStart(6)} values, ${String(n).padStart(6)} differ, max ${max.toExponential(2)}${at >= 0 && max > 0 ? ` (item ${at})` : ''}`);
}
