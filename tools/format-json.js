// JSON that stays readable for map data: objects one key per line, number lists and points kept on one line,
// long point lists wrapped a few points to a line. Numbers are written exactly as JSON.stringify writes them.

function formatJSON(v, indent = '') {
  const inner = indent + '  ';
  const isNum = x => typeof x === 'number';
  const isPoint = x => Array.isArray(x) && x.length <= 4 && x.every(isNum);
  if (Array.isArray(v)) {
    if (!v.length) return '[]';
    if (v.every(isNum)) return JSON.stringify(v).replace(/,/g, ', ');
    if (v.every(isPoint)) {
      const parts = v.map(p => JSON.stringify(p).replace(/,/g, ', '));
      const lines = [];
      let line = '';
      for (const p of parts) {
        if (line && line.length + p.length + 2 > 110) { lines.push(line + ','); line = ''; }
        line += (line ? ', ' : '') + p;
      }
      lines.push(line);
      return lines.length === 1 ? `[${lines[0]}]` : `[\n${lines.map(l => inner + l).join('\n')}\n${indent}]`;
    }
    return `[\n${v.map(x => inner + formatJSON(x, inner)).join(',\n')}\n${indent}]`;
  }
  if (v && typeof v === 'object') {
    const keys = Object.keys(v);
    if (!keys.length) return '{}';
    const flat = keys.every(k => v[k] === null || typeof v[k] !== 'object' || isPoint(v[k]) || (Array.isArray(v[k]) && v[k].every(isPoint)));
    const one = `{ ${keys.map(k => `${JSON.stringify(k)}: ${formatJSON(v[k], inner)}`).join(', ')} }`;
    if (flat && one.length + indent.length <= 120) return one;
    return `{\n${keys.map(k => `${inner}${JSON.stringify(k)}: ${formatJSON(v[k], inner)}`).join(',\n')}\n${indent}}`;
  }
  return JSON.stringify(v);
}

module.exports = { formatJSON };
