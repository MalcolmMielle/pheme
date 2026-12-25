/**
 * Diagnostic: list the POI classes/subclasses present in the Tuiles en
 * Liberté planet.pmtiles (OpenMapTiles schema) for a couple of city tiles.
 *
 * Used to curate the POI type catalog (app/places/poi_types.py): the tile
 * `class` is sometimes a broad group ("shop", "lodging", "bus") with the
 * specific OSM value in `subclass` ("clothes", "hotel", "bus_stop"), and
 * sometimes 1:1 ("restaurant", "bicycle_parking"). Display filters must
 * match on the (class, subclass) pair — see docs/poi-types.md.
 *
 * Run: node react-app/scripts/poi-classes.mjs
 * (reads public tiles over the network; no credentials needed)
 */
import zlib from "zlib";
import { PbfReader } from "/home/malcolm/Projects/federated-reviews/react-app/node_modules/pbf/index.js";
import { VectorTile } from "/home/malcolm/Projects/federated-reviews/react-app/node_modules/@mapbox/vector-tile/index.js";
import { PMTiles } from "/home/malcolm/Projects/federated-reviews/react-app/node_modules/pmtiles/dist/esm/index.js";

const p = new PMTiles("https://tuiles.enliberte.fr/planet.pmtiles");

function tileXY(lon, lat, z) {
  const n = 2 ** z;
  const x = Math.floor(((lon + 180) / 360) * n);
  const rad = (lat * Math.PI) / 180;
  const y = Math.floor(((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * n);
  return [x, y];
}

// The pmtiles archive's maxzoom is 14 — deeper zooms are overzoomed client-side.
const CITIES = [
  ["Paris", 2.35, 48.857],
  ["Lyon", 4.835, 45.76],
  ["Morges", 6.4965, 46.5167],
];

const allPairs = new Map();
const allClasses = new Map();

for (const [city, lon, lat] of CITIES) {
  const z = 14;
  const [x, y] = tileXY(lon, lat, z);
  const resp = await p.getZxy(z, x, y);
  let bytes = resp ? (resp.data ?? resp) : undefined;
  console.log(`\n=== ${city} z${z} tile ${x}/${y} ===`, bytes ? "got data" : "MISSING");
  if (!bytes) continue;
  if (bytes[0] === 0x1f && bytes[1] === 0x8b) bytes = zlib.gunzipSync(bytes);
  const tile = new VectorTile(new PbfReader(bytes));
  const layer = tile.layers["poi"];
  if (!layer) { console.log("no poi layer; layers:", Object.keys(tile.layers).join(", ")); continue; }
  const classes = new Map();
  const pairs = new Map();
  let named = 0, noSubclass = 0;
  for (let i = 0; i < layer.length; i++) {
    const props = layer.feature(i).properties;
    const cls = props.class ?? "(none)";
    const sub = props.subclass ?? "(none)";
    classes.set(cls, (classes.get(cls) || 0) + 1);
    const key = `${cls} / ${sub}`;
    pairs.set(key, (pairs.get(key) || 0) + 1);
    allPairs.set(key, (allPairs.get(key) || 0) + 1);
    allClasses.set(cls, (allClasses.get(cls) || 0) + 1);
    if (props.name) named++;
    if (!props.subclass) noSubclass++;
  }
  console.log(`poi features: ${layer.length}, named: ${named}, without subclass: ${noSubclass}`);
  console.log("classes:", JSON.stringify([...classes.entries()].sort((a, b) => b[1] - a[1])));
  console.log("pairs (class / subclass):");
  for (const [key, n] of [...pairs.entries()].sort((a, b) => b[1] - a[1])) {
    console.log(`  ${n}\t${key}`);
  }
}

console.log("\n=== combined pairs across cities ===");
for (const [key, n] of [...allPairs.entries()].sort((a, b) => b[1] - a[1])) {
  console.log(`${n}\t${key}`);
}
