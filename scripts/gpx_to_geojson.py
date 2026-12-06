"""Convert a GPX track into a trail and add it to seed/trails.geojson.

Length, ascent, descent and walking time are computed from the GPX points, so they always match
the track. Name, region, difficulty and source are not in a GPX file: pass them as options.
Running it again with the same source + source id replaces that trail instead of adding a copy.

Usage (from the repo root):
    uv run python -m scripts.gpx_to_geojson path/to/trail.gpx \\
        --source manual --name "Šmarna gora from Tacen" \\
        --region Osrednjeslovenska --difficulty easy
Then load it into the database:
    uv run python -m app.adapters.db.seed
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import gpxpy
import gpxpy.geo

from app.domain.entities import Difficulty

DEFAULT_OUT = Path("seed/trails.geojson")


def walking_time_min(length_km: float, ascent_m: float, descent_m: float) -> int:
    """Walking time by the DIN 33466 hiking rule: 4 km/h on the flat, 300 m/h up, 500 m/h down.

    You move forward while you climb, so the two times overlap: the rule takes the larger one
    plus half of the smaller one.
    """
    horizontal_h = length_km / 4
    vertical_h = ascent_m / 300 + descent_m / 500
    hours = max(horizontal_h, vertical_h) + min(horizontal_h, vertical_h) / 2
    return round(hours * 60)


def gpx_to_feature(
    gpx_path: Path,
    source: str,
    source_id: str,
    name: str,
    region: str,
    difficulty: Difficulty,
) -> dict[str, Any]:
    """Read a GPX file and return one GeoJSON Feature in the format of seed/trails.geojson."""
    gpx = gpxpy.parse(gpx_path.read_text(encoding="utf-8"))

    # All points of all tracks (<trk>), in order. Several segments are joined into one line,
    # because the database stores a trail as a single LINESTRING.
    points = [
        point
        for track in gpx.tracks
        for segment in track.segments
        for point in segment.points
    ]
    if len(points) < 2:
        sys.exit(f"{gpx_path}: no track (<trk>) with at least 2 points found.")
    if all(point.elevation is None for point in points):
        print(
            "Warning: the GPX has no elevation (<ele>), so ascentM and descentM are 0. "
            "Fix them by hand in the output file.",
            file=sys.stderr,
        )

    # Computed from the joined points (not per segment with gpx.length_2d()), so the gap
    # between two segments is counted too, exactly like in the line we store.
    # length_2d: meters along the ground, using only lat/lon.
    length_km = gpxpy.geo.length_2d(points) / 1000
    # Points without elevation are skipped. The elevations are smoothed a little first,
    # so GPS noise doesn't add fake climbing.
    ascent_m, descent_m = gpxpy.geo.calculate_uphill_downhill(
        [point.elevation for point in points]
    )

    return {
        "type": "Feature",
        "properties": {
            "source": source,
            "sourceId": source_id,
            "name": name,
            "region": region,
            "lengthKm": round(length_km, 1),
            "ascentM": round(ascent_m),
            "descentM": round(descent_m),
            "difficulty": difficulty.value,
            "durationMin": walking_time_min(length_km, ascent_m, descent_m),
        },
        "geometry": {
            "type": "LineString",
            # GeoJSON order is [longitude, latitude]; GPX writes lat first, so don't mix them up.
            # Elevation is left out because the track column is 2D. 6 decimals is about 10 cm.
            "coordinates": [
                [round(point.longitude, 6), round(point.latitude, 6)]
                for point in points
            ],
        },
    }


def add_feature(out_path: Path, feature: dict[str, Any]) -> None:
    """Add the feature to the FeatureCollection, replacing a trail with the same source + sourceId."""
    collection = json.loads(out_path.read_text(encoding="utf-8"))

    def key(f: dict[str, Any]) -> tuple[str, str]:
        return f["properties"]["source"], f["properties"]["sourceId"]

    collection["features"] = [
        f for f in collection["features"] if key(f) != key(feature)
    ]
    collection["features"].append(feature)

    text = json.dumps(collection, ensure_ascii=False, indent=2)
    # indent=2 puts every number on its own line. Put each [lon, lat] pair back on one line,
    # otherwise a track with 2000 points becomes 8000 lines.
    text = re.sub(r"\[\s+(-?[\d.]+),\s+(-?[\d.]+)\s+\]", r"[\1, \2]", text)
    out_path.write_text(text + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add a GPX track to the seed trails file."
    )
    parser.add_argument("gpx", type=Path, help="the GPX file to convert")
    parser.add_argument(
        "--source",
        required=True,
        help='where the track comes from, e.g. "manual" or "osm"',
    )
    parser.add_argument(
        "--source-id", help="id of the trail at the source (default: file name)"
    )
    parser.add_argument("--name", required=True, help="trail name shown in the UI")
    parser.add_argument("--region", required=True)
    parser.add_argument(
        "--difficulty", required=True, type=Difficulty, choices=list(Difficulty)
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="GeoJSON file to update"
    )
    args = parser.parse_args()

    feature = gpx_to_feature(
        args.gpx,
        source=args.source,
        source_id=args.source_id or args.gpx.stem,  # "triglav.gpx" -> "triglav"
        name=args.name,
        region=args.region,
        difficulty=args.difficulty,
    )
    add_feature(args.out, feature)

    props = feature["properties"]
    print(
        f"Saved '{props['name']}' ({props['source']}/{props['sourceId']}) to {args.out}: "
        f"{props['lengthKm']} km, +{props['ascentM']} m / -{props['descentM']} m, "
        f"{props['durationMin']} min, {len(feature['geometry']['coordinates'])} points"
    )


if __name__ == "__main__":
    main()
