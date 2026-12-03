# The map package

Everything authored about the island lives in this folder. The game builds the world from these files when
it loads, and `build.js` inlines them into the page.

| File | What it holds |
| --- | --- |
| `map.json` | Streets, the canal, the railway, sites, ramps, country roads, district styles, places and start points |
| `terrain.json` | The natural ground of the countryside, as a height grid |

## Coordinates

These are the game's own coordinates, in metres:

- **x** runs west to east across the island. The city runs from `world.cityWest` to `world.cityEast`, and the
  countryside from there to `world.islandEast`.
- **z** runs from one long side of the island to the other, with land up to `world.halfDepth` either side of 0.
- **y** is height. The city is flat at 0, and the countryside follows the terrain.

Phase 2 maps these to Rhino's Z-up axes. The conversion is the exporter's job, so in Rhino you just model normally.

## Ids

Every item in a list (streets, country roads, ramps, places, stations) has an `id`. Ids never change once given,
even when the item is renamed. The Rhino exporter matches objects to items by id, and `tools/map-tidy.js` gives ids to
items that lack one. Sites, start points and mission markers are identified by their key.

## Paths

Streets, the canal and the railway are paths. Each is given in one of three forms:

- `pts`: a polyline through the points, `[[x, z], ...]`.
- `spline`: `{ "step": metres, "ctrl": [[x, z], ...] }`, a Catmull-Rom curve through the control points, split
  into pieces about `step` long.
- `arc`: `{ "x", "z", "r", "from", "to", "step" }`, an arc round a centre, with the angles in degrees.

Numbers are stored to the micrometre (six decimal places).

## map.json

| Key | Meaning |
| --- | --- |
| `seed` | Starting value for the random numbers behind the procedural fill (buildings, gardens, containers). Each area (a street frontage, a garden plot, a tree) draws its own sequence from this plus its own key, so editing one place only reshuffles the fill near it. |
| `world` | Island extents |
| `roadClasses` | For each class: half-width `hw`, and traffic lane offsets to the right of travel |
| `roundabout` | Crown Circus: centre, radius of the carriageway centreline, radius of the island |
| `canal` | Mill Cut: `halfWidth` and its centreline path |
| `roads` | City streets, in order: `id`, `name`, `cls` (a road class) and a path. Optional flags are `oneway`, `ring` (part of the roundabout) and `bulb` (a close ending in a turning circle). Streets that cross or touch become junctions automatically. Order matters: it fixes junction and street numbering, which the procedural fill depends on. |
| `railway` | The elevated line's path, `deckTop` height and stations, each placed at an `x` along the line |
| `sites` | Areas kept free of ordinary buildings, as rectangles (`x1, z1, x2, z2`) or a circle (`x, z, r`). Each has a hand-built landmark in the code. |
| `estate` | Halcyon House's position and the level `ground` height of its hilltop |
| `ramps` | Jumps: position, direction `a` (radians), size `w`, `l`, `h`; stunt jumps add `stunt` (name) and `need` (metres to clear); `country` ramps sit on the terrain; `water` means a splash landing counts |
| `countryRoads` | Roads laid over the terrain: `type` (`asphalt` or `dirt`), half-width `hw`, `ctrl` points (a Catmull-Rom curve). `joinStart`/`joinEnd` give the id of a road this one starts or ends on. The first is the Coast Road loop, the second the Estate Track up to the house, and the rest are Orchard Vale's streets. |
| `terrain` | The terrain file's name |
| `districtStyles` | Building rules per district: frontage widths `w`, depths `d`, heights `h`, setback `set`, gaps, facade kinds, colours |
| `places` | Named destinations for Fare Game passengers |
| `spawn`, `raceStart`, `missionMarkers` | Where the car starts, where Island Loop starts, and where the three mission markers stand |

## terrain.json

This is the natural ground before roads are cut in. The game levels each country road and turning circle into it as it
builds.

The grid points are at `x0 + i*step` and `z0 + j*step`, for `i` from 0 to `nx` and `j` from 0 to `nz`. `heights`
holds 32-bit floats (little-endian, base64), with x outer and z inner, so point `(i, j)` is at index
`i*(nz+1) + j`. Between grid points the ground is interpolated. Anything outside the grid is open sea.

## Still in code

These are generated rather than authored, so they stay in the code:

- **Procedural fill:** buildings along every street (from `districtStyles` and `seed`), Orchard Vale's houses,
  trees and forests, street furniture and containers.
- **Landmarks:** the hand-built landmarks on each site.
- **District boundaries:** a few rules in `districtAt()`.
