"""Compare route travel times using only the Python standard library."""

import math
import random
from dataclasses import dataclass
from statistics import fmean, median, quantiles
from typing import Literal


Mode = Literal["stochastic", "basic"]


def _nonnegative_number(value: float, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{label} must be finite and nonnegative")


def _check_count(value: int, label: str, minimum: int = 0) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{label} must be a whole number of at least {minimum}")


@dataclass(frozen=True)
class RoadSegment:
    distance_km: float
    speed_kmh: float

    def __post_init__(self) -> None:
        _nonnegative_number(self.distance_km, "Distance")
        _nonnegative_number(self.speed_kmh, "Speed")
        if self.speed_kmh == 0:
            raise ValueError("Speed must be greater than zero")


@dataclass(frozen=True)
class Route:
    name: str
    segments: tuple[RoadSegment, ...]
    stop_signs: int = 0
    traffic_lights: int = 0

    def __post_init__(self) -> None:
        segments = tuple(self.segments)
        if not segments or any(not isinstance(segment, RoadSegment) for segment in segments):
            raise ValueError("A route must have one or more road segments")
        object.__setattr__(self, "segments", segments)
        _check_count(self.stop_signs, "Stop sign count")
        _check_count(self.traffic_lights, "Traffic light count")


@dataclass(frozen=True)
class DelayTable:
    """Pairs of (delay in seconds, probability in percent)."""

    outcomes: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        outcomes = tuple((delay, probability) for delay, probability in self.outcomes)
        for delay, probability in outcomes:
            _nonnegative_number(delay, "Delay")
            _nonnegative_number(probability, "Probability")
            if probability > 100:
                raise ValueError("Each probability must be at most 100%")
        if not math.isclose(math.fsum(probability for _, probability in outcomes),
                            100, rel_tol=0, abs_tol=1e-9):
            raise ValueError("Probabilities must add up to 100%")
        object.__setattr__(self, "outcomes", outcomes)

    @property
    def mean_seconds(self) -> float:
        total = math.fsum(probability for _, probability in self.outcomes)
        return math.fsum(delay * (probability / total) for delay, probability in self.outcomes)


# EXAMPLE ASSUMPTIONS only. These delays and probabilities are not real observations.
DEFAULT_STOP_DELAYS = DelayTable(((10, 25), (30, 50), (60, 25)))
DEFAULT_LIGHT_DELAYS = DelayTable(((10, 25), (45, 50), (90, 25)))


@dataclass(frozen=True)
class SimulationSettings:
    mode: Mode = "stochastic"
    runs: int = 1_000
    seed: int = 42
    stop_delays: DelayTable = DEFAULT_STOP_DELAYS
    light_delays: DelayTable = DEFAULT_LIGHT_DELAYS
    fixed_stop_seconds: float | None = None
    fixed_light_seconds: float | None = None

    def __post_init__(self) -> None:
        if self.mode not in ("stochastic", "basic"):
            raise ValueError("Mode must be 'stochastic' or 'basic'")
        _check_count(self.runs, "Simulation runs", minimum=1)
        if self.fixed_stop_seconds is not None:
            _nonnegative_number(self.fixed_stop_seconds, "Fixed stop sign delay")
        if self.fixed_light_seconds is not None:
            _nonnegative_number(self.fixed_light_seconds, "Fixed traffic light delay")


@dataclass(frozen=True)
class SimulationResult:
    route_name: str
    trip_minutes: tuple[float, ...]
    average_minutes: float
    median_minutes: float
    shortest_minutes: float
    longest_minutes: float
    percentile_90_minutes: float


def simulate_route(route: Route, settings: SimulationSettings = SimulationSettings()) -> SimulationResult:
    """Simulate one route using a fresh random generator initialized with the seed."""
    return _simulate(route, settings, random.Random(settings.seed))


def compare_routes(
    first: Route, second: Route, settings: SimulationSettings = SimulationSettings()
) -> tuple[SimulationResult, SimulationResult]:
    """Return results in route order, drawing both routes from one seeded generator."""
    rng = random.Random(settings.seed)
    return _simulate(first, settings, rng), _simulate(second, settings, rng)


def _simulate(route: Route, settings: SimulationSettings, rng: random.Random) -> SimulationResult:
    moving_minutes = math.fsum(60 * (s.distance_km / s.speed_kmh) for s in route.segments)
    if settings.mode == "basic":
        stop_seconds = settings.fixed_stop_seconds
        if stop_seconds is None:
            stop_seconds = settings.stop_delays.mean_seconds
        light_seconds = settings.fixed_light_seconds
        if light_seconds is None:
            light_seconds = settings.light_delays.mean_seconds
        delay_seconds = route.stop_signs * stop_seconds + route.traffic_lights * light_seconds
        trips = (moving_minutes + delay_seconds / 60,) * settings.runs
    else:
        stop_values, stop_weights = zip(*settings.stop_delays.outcomes)
        light_values, light_weights = zip(*settings.light_delays.outcomes)
        trips = tuple(
            moving_minutes + (
                sum(rng.choices(stop_values, weights=stop_weights, k=route.stop_signs))
                + sum(rng.choices(light_values, weights=light_weights, k=route.traffic_lights))
            ) / 60
            for _ in range(settings.runs)
        )

    # The inclusive percentile interpolates between ranked trips and stays within their range.
    percentile_90 = trips[0] if len(trips) == 1 else quantiles(trips, n=10, method="inclusive")[8]
    return SimulationResult(
        route_name=route.name,
        trip_minutes=trips,
        average_minutes=fmean(trips),
        median_minutes=median(trips),
        shortest_minutes=min(trips),
        longest_minutes=max(trips),
        percentile_90_minutes=percentile_90,
    )
