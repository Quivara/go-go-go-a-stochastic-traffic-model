"""Find traffic-control nodes that are part of an OSRM driving route.

Results are map markers to review, not verified intersection counts. This
module only checks OSM route-node IDs, so it can miss separately mapped signs,
route endpoints, and data changed since the router last updated its map.
"""
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

OVERPASS_URL = os.environ.get("TRAFFIC_OVERPASS_URL", "https://overpass-api.de/api/interpreter")
USER_AGENT = "AcademicTrafficSimulation/1.0 (educational route comparison)"

class TrafficControlError(Exception):
    """Map data cannot be fetched or is incomplete."""

@dataclass(frozen=True)
class TrafficControl:
    osm_node_id: int
    kind: str  # 'traffic_light' or 'stop'
    latitude: float
    longitude: float
    direction: str | None
    stop_type: str | None

@dataclass(frozen=True)
class TrafficControlResults:
    markers: tuple[TrafficControl, ...]
    checked_route_nodes: int

    @property
    def traffic_light_count(self):
        return sum(marker.kind == "traffic_light" for marker in self.markers)

    @property
    def stop_count(self):
        return sum(marker.kind == "stop" for marker in self.markers)


def _request(query):
    body = urlencode({"data": query}).encode("utf-8")
    request = Request(OVERPASS_URL, data=body, headers={
        "User-Agent": USER_AGENT,
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=40) as response:
            return json.load(response)
    except HTTPError as exc:
        raise TrafficControlError(f"The map-data service returned HTTP {exc.code}. Try again later or enter counts manually.") from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise TrafficControlError("Could not load traffic controls. Check your connection or enter counts manually.") from exc

@lru_cache(maxsize=32)
def _lookup(node_ids):
    # Filter a limited set of exact route nodes, not a broad geographic area.
    joined = ','.join(str(node_id) for node_id in node_ids)
    query = f'[out:json][timeout:25];node(id:{joined})["highway"~"^(traffic_signals|stop)$"];out body;'
    data = _request(query)
    if not isinstance(data, dict) or not isinstance(data.get("elements"), list) or data.get("remark"):
        raise TrafficControlError("The map-data service returned an incomplete response. Please retry or enter counts manually.")
    by_id = {}
    for item in data["elements"]:
        try:
            node_id = item["id"]
            tags = item["tags"]
            lat, lon = float(item["lat"]), float(item["lon"])
            if node_id not in node_ids or not math.isfinite(lat) or not math.isfinite(lon) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Invalid coordinates or node")
            highway = tags.get("highway")
            if highway not in ("traffic_signals", "stop"):
                continue
            kind = "traffic_light" if highway == "traffic_signals" else "stop"
            direction = tags.get("traffic_signals:direction" if kind == "traffic_light" else "stop:direction") or tags.get("direction")
            by_id[node_id] = TrafficControl(node_id, kind, lat, lon, direction, tags.get("stop"))
        except (KeyError, TypeError, ValueError) as exc:
            raise TrafficControlError("The map-data service returned invalid marker data. Please retry or enter counts manually.") from exc
    return TrafficControlResults(tuple(by_id[node_id] for node_id in node_ids if node_id in by_id), len(node_ids))

def find_traffic_controls(route):
    """Return tagged route nodes in route order; all markers require user review.

    `route` is a DrivingRoute from route_finder.py and must include OSM node IDs.
    An empty set of IDs means lookup is unavailable, not that there are no signs.
    No direction, duplicate-junction, or four-way-stop inference is attempted.
    """
    try:
        raw_ids = tuple(route.osm_node_ids)
    except (AttributeError, TypeError) as exc:
        raise ValueError("A route with OpenStreetMap node IDs is required.") from exc
    if not raw_ids:
        raise TrafficControlError("This route has no map-node information; counts are unavailable. Enter them manually.")
    if any(isinstance(node_id, bool) or not isinstance(node_id, int) or node_id <= 0 for node_id in raw_ids):
        raise ValueError("Route node IDs must be positive whole numbers.")
    node_ids = tuple(dict.fromkeys(raw_ids))
    if len(node_ids) > 5000:
        raise TrafficControlError("This route is too long for one lookup. Please use manual counts.")
    return _lookup(node_ids)
