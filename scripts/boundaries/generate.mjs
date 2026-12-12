import { writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import path from "node:path";
import us from "us-atlas/states-10m.json" with { type: "json" };
import { feature } from "topojson-client";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const output = process.argv[2] ? path.resolve(process.argv[2]) : path.join(root, "site/data/us-states.geojson");
const excludedFips = new Set(["02", "15", "60", "66", "69", "72", "78"]);

function roundCoordinates(value) {
  if (Array.isArray(value)) return value.map(roundCoordinates);
  if (typeof value === "number") return Math.round(value * 1000) / 1000;
  return value;
}

const states = feature(us, us.objects.states).features
  .filter((state) => !excludedFips.has(String(state.id).padStart(2, "0")))
  .map((state) => ({
    type: "Feature",
    id: String(state.id).padStart(2, "0"),
    properties: { name: state.properties.name },
    geometry: {
      type: state.geometry.type,
      coordinates: roundCoordinates(state.geometry.coordinates),
    },
  }));

if (states.length !== 49) throw new Error(`Expected 49 lower-48/DC states, got ${states.length}`);
const bytes = Buffer.from(JSON.stringify({ type: "FeatureCollection", features: states }), "utf8");
const digest = createHash("sha256").update(bytes).digest("hex");
await writeFile(output, bytes);
console.log(`Wrote ${states.length} state outlines to ${path.relative(root, output)} (${bytes.length} bytes, sha256 ${digest})`);
