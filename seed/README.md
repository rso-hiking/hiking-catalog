# Seed data

`trails.geojson`: a few Slovenian trails for local development, loaded with

```bash
uv run python -m app.adapters.db.seed            # default: seed/trails.geojson
```

| Field | Meaning |
|---|---|
| `geometry` | `LineString` of the trail, coordinates are `[longitude, latitude]` (GeoJSON order!) in WGS 84; the first point is stored as the start point |
| `source`, `sourceId` | where the trail comes from and its id there; together they are unique, so loading the file again updates instead of duplicating |
| `lengthKm`, `ascentM`, `descentM`, `durationMin` | one way, start to destination |
| `difficulty` | `easy`, `moderate` or `hard` |

## Adding a trail from a GPX file

`scripts/gpx_to_geojson.py` converts a GPX track into a feature of `trails.geojson`. Length,
ascent, descent and walking time are computed from the points (walking time by the DIN 33466
rule: 4 km/h flat, 300 m/h up, 500 m/h down); name, region, difficulty and source are options.

```bash
uv run python -m scripts.gpx_to_geojson ~/Downloads/triglav.gpx \
    --source manual --name "Triglav from Rudno polje" \
    --region "Julijske Alpe" --difficulty hard        # --source-id defaults to the file name
uv run python -m app.adapters.db.seed                 # then load it into the DB
```

- Run it again with the same `--source` + `--source-id` to replace the trail (no duplicates).
- Only tracks (`<trk>`) are read; several segments are joined into one line. Elevation is used
  for ascent/descent but not stored (the track column is 2D). Without `<ele>` in the GPX,
  ascent/descent are 0: fill them in by hand.
- The numbers describe the GPX as it is: a round trip GPX gives round-trip numbers, while the
  fields above are meant one way.
- `--source` must say where the GPX really comes from, and we must be allowed to use it.

**Source and licence:** `source: "manual"` = drawn by hand by the team (own work). The tracks are
**simplified (4 to 6 points) and the numbers approximate**: good enough to develop and test with,
not for navigation. When we replace them with real tracks, e.g. hiking routes exported from
OpenStreetMap, set `source: "osm"`, `sourceId` to the OSM relation id, and credit
"© OpenStreetMap contributors" (ODbL licence) in the UI and the report.
