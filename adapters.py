"""Convert search, route, control and model APIs into the page's data format."""

import secrets
from math import cos, radians

from shapely.geometry import LineString

import numpy as np

from models import route_finder, traffic_controls_offline, traffic_model
from models.traffic_controls import TrafficControlError

MODE = "real"
DEFAULT_SPEED_KPH = 30.0  # An editable assumption, never a measured road speed.


class ServiceUnavailable(Exception):
    """The online location or route service could not complete a request."""


def search_locations(query):
    try:
        places = route_finder.search_locations(query)
    except route_finder.RouteFinderError as exc:
        raise ServiceUnavailable(str(exc)) from exc
    return [{"label": p.label, "lat": p.latitude, "lon": p.longitude} for p in places]


def different_paths(first, second):
    """Ignore tiny offsets and extra vertices introduced by waypoint snapping."""
    lat0, lon0 = first[0]
    east_scale = 111320 * cos(radians(lat0))

    def line(points):
        return LineString([((lon - lon0) * east_scale, (lat - lat0) * 111320)
                           for lat, lon in points])

    a, b = line(first), line(second)
    return (b.difference(a.buffer(8)).length >= 20 or
            a.difference(b.buffer(8)).length >= 20)


def find_routes(start, end, via=None):
    origin = route_finder.Location(start["label"], start["lat"], start["lon"])
    destination = route_finder.Location(end["label"], end["lat"], end["lon"])
    try:
        if via is None:
            found = route_finder.find_routes(origin, destination)
        else:
            waypoint = route_finder.Location("Pass-through point", via["lat"], via["lng"])
            found = route_finder.find_routes(origin, destination, waypoint)
    except route_finder.RouteFinderError as exc:
        raise ServiceUnavailable(str(exc)) from exc

    routes = []
    for route in found:
        geometry = [(lat, lon) for lon, lat in route.geometry]
        if routes and not different_paths(routes[0]["geometry"], geometry):
            continue
        i = len(routes)
        status, reason, markers, lights, stops = "available", None, [], 0, 0
        try:
            controls = traffic_controls_offline.find_traffic_controls(route)
            markers = [{"kind": "light" if marker.kind == "traffic_light" else "stop",
                        "lat": marker.latitude, "lon": marker.longitude}
                       for marker in controls.markers]
            lights, stops = controls.traffic_light_count, controls.stop_count
        except TrafficControlError as exc:
            status, reason = "unavailable", str(exc)
            lights = stops = None
        routes.append({
            "id": f"r{i + 1}", "name": f"Route {'AB'[i]}",
            "distance_km": route.distance_km,
            "speed_kph": DEFAULT_SPEED_KPH,
            "lights": lights, "stops": stops,
            # GeoJSON/OSRM uses (lon, lat); Folium uses (lat, lon).
            "geometry": geometry,
            "markers": markers, "marker_status": status, "marker_error": reason,
            "source": "route service", "road_names": route.road_names,
        })
        if len(routes) == 2:
            break
    return routes


def run_simulation(routes, settings):
    """Return sampled travel times in minutes, indexed by page route ID."""
    if not 1 <= len(routes) <= 2:
        raise ValueError("Add one or two routes before simulating.")
    seed = settings.get("seed")
    if seed is None:
        seed = secrets.randbits(32)
    mode = settings["mode"]
    model_settings = traffic_model.SimulationSettings(
        mode=mode, runs=int(settings["trips"]), seed=int(seed),
        stop_delays=(traffic_model.DelayTable(tuple(settings["stop_table"]))
                     if mode == "stochastic" else traffic_model.DEFAULT_STOP_DELAYS),
        light_delays=(traffic_model.DelayTable(tuple(settings["light_table"]))
                      if mode == "stochastic" else traffic_model.DEFAULT_LIGHT_DELAYS),
        fixed_stop_seconds=settings["fixed_stop_s"] if mode == "basic" else None,
        fixed_light_seconds=settings["fixed_light_s"] if mode == "basic" else None,
    )
    model_routes = [traffic_model.Route(
        r["name"], (traffic_model.RoadSegment(float(r["distance_km"]), float(r["speed_kph"])),),
        stop_signs=int(r["stops"]), traffic_lights=int(r["lights"]),
    ) for r in routes]
    if len(model_routes) == 2:
        model_results = traffic_model.compare_routes(*model_routes, model_settings)
    else:
        model_results = (traffic_model.simulate_route(model_routes[0], model_settings),)
    return {r["id"]: np.asarray(result.trip_minutes)
            for r, result in zip(routes, model_results)}
