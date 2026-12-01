// Runs a Proving Ground page's script in Node with three.js, the DOM and the post-processing nodes replaced by a
// catch-all stub, so the world is built but nothing is drawn. Used by fingerprint.js and the one-off extraction.
//   runPage(html, { edit(js) -> js, hooks: { name: fn }, onCall(args) }) resolves once hooks.done has been called.

const IS_PROXY = Symbol('proxy');

function runPage(html, { edit = js => js, hooks = {}, onCall = null } = {}) {
  const dataBlocks = {};
  for (const m of html.matchAll(/<script type="application\/json" id="([^"]+)">([\s\S]*?)<\/script>/g)) dataBlocks[m[1]] = m[2];
  let js = html.match(/<script type="module">([\s\S]*?)<\/script>/)[1];
  js = edit(js.replace(/^import .*$/gm, ''));

  function P() {
    const f = function () {};
    return new Proxy(f, {
      get(t, k) {
        if (k === IS_PROXY) return true;
        if (k === Symbol.toPrimitive) return hint => (hint === 'string' ? '' : 0);
        if (k === Symbol.iterator) return function* () {};
        if (k === 'then') return undefined;
        return P();
      },
      set() { return true; },
      has() { return true; },
      apply(t, self, args) { if (onCall) onCall(args); return P(); },
      construct(t, args) { if (onCall) onCall(args); return P(); },
    });
  }

  // deterministic Math.random, so textures and traffic are repeatable too
  let ms = 12345;
  Math.random = () => (ms = (ms * 48271) % 2147483647) / 2147483647;
  const stub = P();
  global.window = stub; global.localStorage = stub; global.location = { search: '' };
  global.requestAnimationFrame = () => 0;
  global.atob = s => Buffer.from(s, 'base64').toString('binary');
  global.document = new Proxy({}, {
    get(t, k) {
      if (k === 'getElementById') return id => (id in dataBlocks ? { textContent: dataBlocks[id] } : P());
      return P();
    },
  });
  const realSetTimeout = setTimeout;
  global.setTimeout = () => 0;

  return new Promise((resolve, reject) => {
    let finished = false;
    global.__hook = new Proxy(hooks, {
      get(t, k) {
        if (k === 'done') return (...a) => { const r = hooks.done ? hooks.done(...a) : undefined; finished = true; resolve(r); };
        return t[k] || (() => {});
      },
    });
    process.on('unhandledRejection', e => reject(e));
    const run = new Function('THREE', 'pass', 'mrt', 'output', 'emissive', 'normalView', 'renderOutput', 'bloom', 'ao', 'fxaa', 'smaa', js);
    run(P(), P(), P(), P(), P(), P(), P(), P(), P(), P(), P());
    let waited = 0;
    const tick = () => { if (finished) return; if ((waited += 10) > 5000) reject(new Error('the build never reached the done hook')); else realSetTimeout(tick, 10); };
    tick();
  });
}

module.exports = { runPage, IS_PROXY };
