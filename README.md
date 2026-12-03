# Proving Ground

A browser driving game in three.js (WebGPU, with a WebGL 2 fallback): a chunked island of about
1.4 × 0.9 km with a city, a hilly countryside, AI traffic, stunt jumps, walking on foot and three
missions (Coin Rush, Island Loop and Fare Game).

## Layout

| Path | What it is |
| --- | --- |
| `src/index.html` | The game: rendering, physics, traffic, missions, and the code that builds the world from the map |
| `map/` | The map package, the authored island as data. See [map/README.md](map/README.md). |
| `build.js` | Inlines the map into the page, giving one self-contained `dist/index.html` |
| `rhino/` | Import and export scripts for Rhino 8. See [rhino/README.md](rhino/README.md). |
| `tools/` | Checks: build the world in Node and fingerprint it, compare two builds, tidy map.json |

## Building and running

```
node build.js        # writes dist/index.html
```

Open `dist/index.html` from any static server in a current Chrome or Edge. three.js and the fonts load
from CDNs. For Cloudflare Pages, the build command is `node build.js` and the output folder is `dist`.

## Checking a change to the map or the world-building code

```
node build.js && node tools/fingerprint.js dist/index.html after.json
node tools/compare.js before.json after.json
```

`fingerprint.js` builds the whole world in Node, with three.js stubbed out, and hashes everything it produces:
the road graph, buildings, colliders, terrain, trees, every number handed to three.js, and the random
sequence. `compare.js` lists what changed between two builds and by how much. A build that should look the
same must come out unchanged apart from the differences you expect.

## Plan

1. **Map as data (done).** The island's layout is in `map/`, and the game builds from it.
2. **Rhino round trip (built, awaiting its first run in Rhino).** Import and export scripts, a stable `pg_id` on every object, three-way merges, and
   procedural fill seeded per area so edits stay local.
3. **Compiler work.** Roads draped on the terrain, the traffic graph built from the road curves, automatic
   vertical layering, previews and checks.
4. **Live editing in Rhino (optional).**

## History

The first commit is the published artifact exactly as downloaded. `tools/extract-baseline.js` is the one-off
script that pulled the map out of that version's code: `node tools/extract-baseline.js <baseline.html>`.
