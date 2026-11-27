import unittest

from models.traffic_model import (
    DelayTable,
    RoadSegment,
    Route,
    SimulationSettings,
    compare_routes,
    simulate_route,
)


class TrafficModelTests(unittest.TestCase):
    def setUp(self):
        self.segment = RoadSegment(10, 60)

    def test_ten_kilometers_at_sixty_with_no_delays(self):
        result = simulate_route(Route("Direct", (self.segment,)))
        self.assertEqual(result.trip_minutes, (10.0,) * 1_000)
        self.assertEqual(result.average_minutes, 10.0)

    def test_one_fixed_thirty_second_delay(self):
        route = Route("One stop", (self.segment,), stop_signs=1)
        settings = SimulationSettings(mode="basic", runs=1, fixed_stop_seconds=30)
        result = simulate_route(route, settings)
        self.assertEqual(result.trip_minutes, (10.5,))
        self.assertEqual(result.percentile_90_minutes, 10.5)

    def test_invalid_probabilities(self):
        for outcomes in ((), ((10, 25), (30, 50)), ((10, -10), (30, 110)),
                         ((10, float("nan")), (30, 100)), ((10, 25), (30, 80))):
            with self.subTest(outcomes=outcomes), self.assertRaises(ValueError):
                DelayTable(outcomes)

    def test_same_seed_reproduces_both_routes(self):
        first = Route("First", (self.segment,), stop_signs=2, traffic_lights=1)
        second = Route("Second", (self.segment,), traffic_lights=3)
        settings = SimulationSettings(runs=100, seed=7)
        results = compare_routes(first, second, settings)
        self.assertEqual(results, compare_routes(first, second, settings))
        self.assertEqual(results[0], simulate_route(first, settings))
        self.assertEqual(results[1].route_name, "Second")
        self.assertTrue(all(len(set(result.trip_minutes)) > 1 for result in results))
        self.assertNotEqual(results, compare_routes(first, second, SimulationSettings(runs=100, seed=8)))

    def test_basic_uses_weighted_means_for_each_intersection_type(self):
        route = Route("Two segments", (self.segment, RoadSegment(6, 30)), 2, 1)
        settings = SimulationSettings(
            mode="basic", runs=3, stop_delays=DelayTable(((0, 75), (60, 25)))
        )
        result = simulate_route(route, settings)
        # Moving time is 22 minutes. Two stops add 30 seconds and one light adds 47.5.
        self.assertEqual(result.trip_minutes, (22 + 77.5 / 60,) * 3)

    def test_stochastic_summary_statistics(self):
        route = Route("One stop", (self.segment,), stop_signs=1)
        settings = SimulationSettings(runs=4, seed=42, stop_delays=DelayTable(((0, 50), (60, 50))))
        result = simulate_route(route, settings)
        self.assertEqual(result.trip_minutes, (11, 10, 10, 10))
        self.assertEqual(result.average_minutes, 10.25)
        self.assertEqual(result.median_minutes, 10)
        self.assertEqual(result.shortest_minutes, 10)
        self.assertEqual(result.longest_minutes, 11)
        self.assertAlmostEqual(result.percentile_90_minutes, 10.7)

    def test_invalid_inputs(self):
        invalid_calls = (
            lambda: RoadSegment(-1, 60),
            lambda: RoadSegment(10, 0),
            lambda: RoadSegment(10, -1),
            lambda: Route("Empty", ()),
            lambda: Route("Negative count", (self.segment,), stop_signs=-1),
            lambda: Route("Fractional count", (self.segment,), traffic_lights=1.5),
            lambda: DelayTable(((-1, 100),)),
            lambda: SimulationSettings(fixed_light_seconds=-1),
            lambda: SimulationSettings(runs=0),
            lambda: SimulationSettings(runs=2.5),
        )
        for invalid_call in invalid_calls:
            with self.subTest(call=invalid_call), self.assertRaises(ValueError):
                invalid_call()


if __name__ == "__main__":
    unittest.main()
