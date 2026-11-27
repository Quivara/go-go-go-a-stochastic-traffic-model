"""Integration checks for mapping live-service data to the tested model."""
import unittest
from unittest.mock import patch

import adapters
from models import route_finder, traffic_model
from models.traffic_controls import TrafficControl, TrafficControlError, TrafficControlResults

START = {"label": "Start", "lat": 14.4, "lon": 120.9}
END = {"label": "End", "lat": 14.5, "lon": 121.0}
ROUTE = route_finder.DrivingRoute(10, ((120.9, 14.4), (121.0, 14.5)), ("Main Road",),
                                  (100, 200), 20)
SETTINGS = {"trips": 4, "mode": "basic", "light_table": [], "stop_table": [],
            "fixed_light_s": 30, "fixed_stop_s": 10, "seed": 42}


class AdapterTests(unittest.TestCase):
    @patch("adapters.route_finder.search_locations")
    def test_search_maps_location_and_service_failure(self, search):
        search.return_value = [route_finder.Location("One", 14.4, 120.9)]
        self.assertEqual(adapters.search_locations("One"), [{"label": "One", "lat": 14.4, "lon": 120.9}])
        search.side_effect = route_finder.RouteFinderError("Offline")
        with self.assertRaises(adapters.ServiceUnavailable):
            adapters.search_locations("One")

    @patch("adapters.traffic_controls_offline.find_traffic_controls")
    @patch("adapters.route_finder.find_routes")
    def test_route_coordinates_and_controls(self, find, controls):
        find.return_value = [ROUTE]
        controls.return_value = TrafficControlResults((
            TrafficControl(100, "traffic_light", 14.4, 120.9, None, None),), 2)
        result = adapters.find_routes(START, END)[0]
        self.assertEqual(result["geometry"], [(14.4, 120.9), (14.5, 121.0)])
        self.assertEqual((result["lights"], result["stops"]), (1, 0))
        self.assertEqual(result["marker_status"], "available")

    @patch("adapters.traffic_controls_offline.find_traffic_controls")
    @patch("adapters.route_finder.find_routes", return_value=[ROUTE])
    def test_unavailable_lookup_distinct_from_zero(self, find, controls):
        controls.side_effect = TrafficControlError("Missing database")
        result = adapters.find_routes(START, END)[0]
        self.assertEqual(result["marker_status"], "unavailable")
        self.assertEqual(result["marker_error"], "Missing database")
        self.assertEqual(result["markers"], [])

    def test_simulation_calls_real_model_for_basic_and_stochastic(self):
        route = {"id": "r1", "name": "Route A", "distance_km": 10,
                 "speed_kph": 60, "lights": 1, "stops": 1}
        basic = adapters.run_simulation([route], SETTINGS)["r1"]
        self.assertEqual(basic.tolist(), [10 + 40 / 60] * 4)
        stochastic = dict(SETTINGS, mode="stochastic", light_table=[(0, 50), (60, 50)],
                          stop_table=[(0, 100)])
        actual = adapters.run_simulation([route], stochastic)["r1"]
        expected = traffic_model.simulate_route(
            traffic_model.Route("Route A", (traffic_model.RoadSegment(10, 60),), 1, 1),
            traffic_model.SimulationSettings(runs=4, seed=42,
                light_delays=traffic_model.DelayTable(((0, 50), (60, 50))),
                stop_delays=traffic_model.DelayTable(((0, 100),))))
        self.assertEqual(actual.tolist(), list(expected.trip_minutes))


if __name__ == "__main__":
    unittest.main()
