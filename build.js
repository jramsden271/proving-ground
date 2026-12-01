// Builds the game as one self-contained page: src/index.html with the map package inlined.
//   node build.js            writes dist/index.html
//   node build.js out.html   writes it somewhere else
// Each {{path}} in the page (relative to the repo root) is replaced by that file's contents. The map files are JSON;
// "</" is escaped as "<\/" (the same string in JSON) so nothing in them can close the <script> they sit in.

const fs = require('fs');
const path = require('path');

const root = __dirname;
const out = path.resolve(process.argv[2] || path.join(root, 'dist', 'index.html'));
let html = fs.readFileSync(path.join(root, 'src', 'index.html'), 'utf8');

html = html.replace(/\{\{([\w./-]+)\}\}/g, (_, f) => {
  const text = fs.readFileSync(path.join(root, f), 'utf8').trim();
  if (f.endsWith('.json')) JSON.parse(text); // fail the build on a broken map file, not the game
  return text.replace(/<\//g, '<\\/');
});

// The overlays (pause menu, mission cards, toasts) are shown and hidden with the hidden attribute, and their own
// display rules would override the browser's default for it. Without this rule they all show at once and block input.
if (!html.includes('[hidden]') || !/\[hidden\][^{]*\{\s*display:\s*none\s*!important/.test(html)) {
  throw new Error('src/index.html needs a [hidden] { display: none !important } rule');
}

fs.mkdirSync(path.dirname(out), { recursive: true });
fs.writeFileSync(out, html);
console.log(`Wrote ${path.relative(process.cwd(), out)} (${(fs.statSync(out).size / 1024).toFixed(0)} KB)`);
