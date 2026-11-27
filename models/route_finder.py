"""Location search and driving routes using OpenStreetMap-based services.

Photon and FOSSGIS provide public services for modest use, without a paid API key.
Please credit OpenStreetMap contributors and the service operators in the app.
This module does not determine intersection counts or measured moving speeds.
"""
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import os
import time
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PHOTON_URL = os.environ.get("TRAFFIC_GEOCODER_URL", "https://photon.komoot.io/api/").rstrip("/") + "/"
ROUTING_URL = os.environ.get("TRAFFIC_ROUTER_URL", "https://routing.openstreetmap.de/routed-car/route/v1/driving").rstrip("/")
USER_AGENT = "AcademicTrafficSimulation/1.0 (educational route comparison)"
ATTRIBUTION = "Map data © OpenStreetMap contributors (https://www.openstreetmap.org/copyright); search by Photon/Komoot; routing by FOSSGIS."
FIX_MAP_URL = "https://www.openstreetmap.org/"
_lock = Lock()
_last_request = 0.0

class RouteFinderError(Exception):
    """A service is unreachable, returned an error, or sent an invalid response."""

@dataclass(frozen=True)
class Location:
    label: str
    latitude: float
    longitude: float

    def __post_init__(self):
        for value, low, high, name in ((self.latitude,-90,90,"latitude"),(self.longitude,-180,180,"longitude")):
            if isinstance(value, bool) or not isinstance(value, (int,float)) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"Invalid {name}")

@dataclass(frozen=True)
class DrivingRoute:
    distance_km: float
    # (longitude, latitude), as used by GeoJSON and OSRM.
    geometry: tuple[tuple[float,float], ...]
    road_names: tuple[str, ...]
    osm_node_ids: tuple[int, ...]
    # For reference only. May include junction delays; not simulation moving time.
    routing_estimate_minutes: float

def _fetch_json(url):
    global _last_request
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    # Respect FOSSGIS's one-request-per-second limit within this process.
    with _lock:
        delay = 1.1 - (time.monotonic() - _last_request)
        if delay > 0:
            time.sleep(delay)
        _last_request = time.monotonic()
        try:
            with urlopen(request, timeout=15) as response:
                return json.load(response)
        except HTTPError as exc:
            raise RouteFinderError(f"Map service returned HTTP {exc.code}; please try again later.") from exc
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise RouteFinderError("Could not reach the map service or read its response. Check your connection and try again.") from exc

@lru_cache(maxsize=128)
def _search_cached(query, limit):
    data = _fetch_json(PHOTON_URL + "?" + urlencode({"q":query, "limit":limit, "lang":"en"}))
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise RouteFinderError("The location service returned an unexpected response.")
    locations = []
    for feature in data["features"]:
        try:
            props = feature["properties"]
            lon, lat = feature["geometry"]["coordinates"][:2]
            parts = []
            for key in ("name", "street", "city", "state", "country"):
                value = props.get(key)
                if value and value not in parts:
                    parts.append(str(value))
            label = ", ".join(parts) or "Unnamed location"
            locations.append(Location(label, float(lat), float(lon)))
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return tuple(locations)

def search_locations(query, limit=5):
    """Return matching locations; caller must let the user choose the correct one.

    Call only after the user submits a complete search. Empty results are valid.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Enter a location to search for.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10:
        raise ValueError("Search limit must be an integer from 1 to 10.")
    return list(_search_cached(query.strip(), limit))

@lru_cache(maxsize=64)
def _routes_cached(start_lon,start_lat,end_lon,end_lat,via=None):
    points = [(start_lon, start_lat), (end_lon, end_lat)]
    if via is not None:
        points.insert(1, via)
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in points)
    query = urlencode({**({"radiuses": "unlimited;50;unlimited"} if via else {}), "alternatives":"false" if via else "true", "steps":"true", "geometries":"geojson", "overview":"full", "annotations":"nodes"})
    data = _fetch_json(f"{ROUTING_URL}/{coords}?{query}")
    if not isinstance(data, dict):
        raise RouteFinderError("The routing service returned an unexpected response.")
    if data.get("code") in ("NoRoute", "NoSegment"):
        return ()
    if data.get("code") != "Ok" or not isinstance(data.get("routes"),list):
        raise RouteFinderError("The routing service could not find routes for these locations.")
    routes = []
    for route in data["routes"]:
        try:
            distance, duration = float(route["distance"]), float(route["duration"])
            points = tuple((float(p[0]),float(p[1])) for p in route["geometry"]["coordinates"])
            if not math.isfinite(distance) or not math.isfinite(duration) or distance <= 0 or duration < 0 or len(points) < 2:
                raise ValueError("Invalid route data")
            names, nodes = [], []
            for leg in route.get("legs",[]):
                for step in leg.get("steps",[]):
                    name = step.get("name", "").strip()
                    if name and (not names or names[-1] != name):
                        names.append(name)
                for node in leg.get("annotation",{}).get("nodes",[]):
                    if isinstance(node, int):
                        nodes.append(node)
            routes.append(DrivingRoute(distance / 1000, points, tuple(names), tuple(nodes), duration / 60))
        except (KeyError,TypeError,ValueError,IndexError) as exc:
            raise RouteFinderError("The routing service returned incomplete route data.") from exc
    return tuple(routes)

def find_routes(origin, destination, via=None):
    """Return zero, one, or more driving routes; never fabricate an alternative."""
    if not isinstance(origin, Location) or not isinstance(destination, Location):
        raise ValueError("Select a valid origin and destination.")
    if (origin.latitude,origin.longitude)==(destination.latitude,destination.longitude):
        raise ValueError("Choose different starting and destination locations.")
    waypoint = (via.longitude, via.latitude) if via else None
    return list(_routes_cached(origin.longitude, origin.latitude, destination.longitude, destination.latitude, waypoint))
