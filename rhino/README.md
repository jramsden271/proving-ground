# Editing the map in Rhino 8

Two scripts move the map between the repo and a Rhino document:

- `PG_Import.py` builds the map in the document.
- `PG_Export.py` writes your changes back to `map/map.json` and `map/terrain.json`.

Neither needs a template or a plug-in. Use any new document whose units are **metres**.

## Running them

Run them from the **ScriptEditor** (Tools > Script > Edit, open the file, press Run). You can also run them from the command line:

```
_-RunPythonScript "C:\github\jramsden271\proving-ground\rhino\PG_Import.py"
```

For a one-word command, make an alias such as `PGImport` and `PGExport` (Options > Aliases) containing that line. The scripts find the
repo from where they're saved. If Rhino can't tell, they ask you for the folder once.

## The loop

1. **Get the latest version.** Run `git pull` in `C:\github\jramsden271\proving-ground`.
2. **Import.** Run PG_Import in a metres document. Everything appears on layers under **PG**.
3. **Edit.** Follow the rules below.
4. **Export.** Run PG_Export. A summary lists what changed, item by item, plus any warnings.
5. **Hand it back.** Commit and push `map/` (or just tell Claude the files are ready). Claude checks the build and publishes it.

Save the .3dm wherever you like. It remembers the map as it was when you imported it. If Claude changes `map.json`
while you're working, your export merges the two: each item takes whichever side changed it. Where you both
changed the same item, your Rhino version wins and the export says so.

## Layers and rules

The map is seen from Rhino's Top view: Rhino X is the game's x, and Rhino Y is the game's z, flipped. Heights are Z.

| Layer | What's on it | You can |
| --- | --- | --- |
| `PG::Streets::<class>` | City streets as curves, one sublayer per road class (boulevard, avenue, street, rise, lane, alley, ring) | Move points, draw new streets, move one to another class's layer, delete. Curves that cross or touch become junctions. |
| `PG::Canal` | Mill Cut's centreline | Reshape it. Its half-width is User Text. |
| `PG::Railway` | The elevated line, drawn at deck height | Reshape it. The deck height is User Text. |
| `PG::Railway stations` | Station points | Move them. Only their X counts, because the game places each station where the line crosses that X. |
| `PG::Sites` | The areas with hand-built landmarks: rectangles, one circle, and the Rope Walk gate point | Move or resize them. They stay axis-aligned rectangles. New sites need code, so ask Claude. |
| `PG::Country roads::Asphalt` / `Dirt` | Roads over the terrain, drawn at ground height | Move points, draw new ones, change their surface by changing layer |
| `PG::Ramps` | Each ramp as a line in its direction of travel, as long as the ramp | Move, turn, lengthen. Width and height are User Text. |
| `PG::Places` | Fare Game destinations | Move, add (the object's Name is the place's name), delete |
| `PG::Start points` | Car start, Island Loop start, the three mission markers, Halcyon House | Move them. Halcyon House's Z is the height of its level hilltop. |
| `PG::Terrain` | The natural ground, as a grid mesh | Move vertices up and down (for example with gumball or soft move). You can also replace it with any meshes, surfaces or SubDs: the export samples them on the 4 m grid. |
| `PG::_Preview (not exported)` | Locked: the smooth paths the game draws through curved streets, the canal, the railway and country roads | Look only. It's rebuilt on the next import. |

**Names and settings.** An object's **Name** is the item's name in the game, and its **User Text** holds its other
settings (Properties > Attribute User Text):

- streets: `oneway`, `bulb`
- country roads: `hw`, `minor`, `joinStart`, `joinEnd`
- ramps: `w`, `h`, `stunt`, `need`

**`pg_id` is how the export recognises each item. Don't edit it.** A copied object carries its original's
`pg_id`. The export notices this, keeps the id on the copy closest to the original, and treats the others as new.
New objects get their ids written onto them during the export.

**Shapes.** Streets drawn as polylines stay polylines. A street with `pg_path = spline` is drawn as the polyline through
its control points, and the game draws a smooth curve through them (see the preview layer). A free-form curve you draw
becomes a smooth curve through points along it, about 10 m apart. Arcs and circles stay arcs. The Crown Circus circle
also moves the roundabout when you move it.

**Order.** Streets keep their order in the file, and new ones go at the end. The procedural buildings are seeded by
street, so an edit only reshuffles buildings near it.

## Tests (no Rhino needed)

```
python rhino/tests/test_roundtrip.py
python rhino/tests/test_glue_fake_rhino.py
```

The first test runs the map through the conversion and back, and checks the files come out identical. It also checks
that edits, copies, new items and three-way merges come out right. The second runs the Rhino scripts against a small
fake of Rhino's API, which checks the scripts' own logic. It can't check the real Rhino calls; your first real run
does that.
