# State outline data

`site/data/us-states.geojson` is the state boundary layer used for the map background. Its current checked-in bytes are 173,261 bytes with SHA-256 `06f717b37d88f071e55e543e11f1c3f324919cde93c81f12f9ae0bb6681e44b8`.

## Source and terms

- Source package: [`us-atlas` 3.0.1](https://github.com/topojson/us-atlas), file `states-10m.json`.
- Source package npm archive integrity: `sha512-wEIZCq0ImPvGblTd8gZMqNNCPkQshugMUG/8nkSWXb02+XqNFREg9atHOKP9w6prLZTpqcLhSvdBW81MkV3/0Q==` (also pinned in `scripts/boundaries/package-lock.json`). The archive integrity binds the source file to the package release; use the lockfile rather than a floating CDN URL.
- Conversion library: `topojson-client` 3.1.0, also locked with its npm archive integrity.
- `us-atlas` redistributes 2017 U.S. Census cartographic boundaries. Its package is under the ISC license; preserve the copyright and permission notice when redistributing. The underlying U.S. government boundary data is public domain. The full notice is in the package at `node_modules/us-atlas/LICENSE` after installation.

## Exact conversion method

The recipe converts `us.objects.states` from TopoJSON to GeoJSON with `topojson-client.feature`, keeps the lower 48 states and the District of Columbia (FIPS IDs other than `02`, `15`, `60`, `66`, `69`, `72`, and `78`), preserves the source feature order, retains the `id` and `name`, rounds longitude and latitude to three decimal places, and writes compact UTF-8 GeoJSON with one trailing newline. It does not dissolve boundaries or alter ring topology.

Run the pinned recipe from the repository root:

```bash
cd scripts/boundaries
npm ci
npm run generate
cd ../..
shasum -a 256 site/data/us-states.geojson
```

The recipe has been run against the pinned source: it reproduces the checked-in 173,261-byte file byte-for-byte with SHA-256 `06f717b37d88f071e55e543e11f1c3f324919cde93c81f12f9ae0bb6681e44b8`. For a reviewed source update, compare the generator's digest, state IDs, and browser rendering, then update this record with the new byte count and checksum. Routine CI does not download the source package or regenerate this static geography.
