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

**Source and licence:** `source: "manual"` = drawn by hand by the team (own work). The tracks are
**simplified (4 to 6 points) and the numbers approximate**: good enough to develop and test with,
not for navigation. When we replace them with real tracks, e.g. hiking routes exported from
OpenStreetMap, set `source: "osm"`, `sourceId` to the OSM relation id, and credit
"© OpenStreetMap contributors" (ODbL licence) in the UI and the report.
