# Proving Ground

A browser driving game in three.js (WebGPU, with a WebGL 2 fallback): a chunked island of about
1.4 × 0.9 km with a city, a hilly countryside, AI traffic, stunt jumps, walking on foot and three
missions (Coin Rush, Island Loop and Fare Game).

## Running it

`index.html` is the whole game in one file. Serve the folder over HTTP (any static server) and
open it in a current Chrome or Edge. three.js and the fonts load from CDNs.

## Where this is going

The map is currently generated in code. The plan is to move it into data that both Claude and
Rhino 8 can edit:

1. **Phase 1:** pull the map out of the code into a map package (`map.json`, a terrain height grid
   and landmarks), with the game loading it and looking the same. Plots stay procedural, with seeds.
2. **Phase 2:** the Rhino round trip. A template `.3dm` with layers, plus import and export, with a
   stable `pg_id` on every object.
3. **Phase 3:** compiler work. Roads draped on the terrain, the traffic graph built from the
   road curves, automatic vertical layering, previews and checks.
4. **Phase 4 (optional):** live editing in Rhino.

## Baseline

The first commit is the published artifact exactly as downloaded, including the wrapper styles
the artifact host adds on its first line.
