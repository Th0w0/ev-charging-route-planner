from __future__ import annotations

import unittest
from typing import Any, Dict, List

from src.ev_route_planner import (
    BatteryState,
    Charger,
    ChargingCostTool,
    ChargingTimeTool,
    EVTripPlanner,
    EnergyConsumptionTool,
    PlannerPolicy,
    Vehicle,
)


class FakeRouteProvider:
    def __init__(
        self,
        coordinates: Dict[str, tuple[float, float]],
        routes: Dict[tuple[tuple[float, float], tuple[float, float]], tuple[float, float]],
    ) -> None:
        self.coordinates = coordinates
        self.routes = routes

    def geocode(self, location_name: str) -> tuple[float, float]:
        return self.coordinates[location_name]

    def get_route_summary(self, origin: Any, destination: Any) -> Dict[str, float]:
        start = self._coordinates(origin)
        end = self._coordinates(destination)
        distance_km, drive_time_min = self.routes[(start, end)]
        return {"distance_km": distance_km, "drive_time_min": drive_time_min}

    def get_route_detail(self, origin: Any, destination: Any) -> Dict[str, Any]:
        summary = self.get_route_summary(origin, destination)
        return {**summary, "geometry": [], "legs": []}

    def _coordinates(self, value: Any) -> tuple[float, float]:
        if isinstance(value, (tuple, list)):
            return float(value[0]), float(value[1])
        return self.coordinates[str(value)]


class StubStationSelector:
    def __init__(self, chargers: List[Charger]) -> None:
        self.chargers = chargers

    def find_chargers_near_route(self, route_polyline: Any, threshold_km: float) -> List[Charger]:
        return self.chargers

    def select_best_charger(self, current_location: str) -> Charger:
        for charger in self.chargers:
            if charger.station_name == current_location:
                return charger
        raise ValueError(f"No charger at {current_location}")


def planner(provider: FakeRouteProvider, chargers: List[Charger]) -> EVTripPlanner:
    return EVTripPlanner(
        travel_time_tool=provider,
        energy_tool=EnergyConsumptionTool(),
        charging_time_tool=ChargingTimeTool(),
        charging_cost_tool=ChargingCostTool(),
        station_selector=StubStationSelector(chargers),
    )


class EVTripPlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.vehicle = Vehicle("Test EV", usable_battery_kwh=50.0, efficiency_kwh_per_km=0.2)

    def test_direct_trip_needs_no_charging_stop(self) -> None:
        origin = (0.0, 0.0)
        destination = (0.0, 1.0)
        provider = FakeRouteProvider(
            {"Origin": origin, "Destination": destination},
            {(origin, destination): (100.0, 90.0)},
        )

        result = planner(provider, []).plan_trip(
            "Origin",
            "Destination",
            self.vehicle,
            BatteryState(start_soc_percent=80.0),
        )

        self.assertEqual(result.status, "success")
        self.assertEqual(result.summary.total_stops, 0)
        self.assertAlmostEqual(result.summary.final_soc_percent, 40.0)

    def test_trip_uses_charger_when_direct_edge_is_not_feasible(self) -> None:
        origin = (0.0, 0.0)
        charger_coordinates = (0.0, 1.0)
        destination = (0.0, 2.0)
        charger = Charger(
            "station-1",
            "Midway Charger",
            power_kw=100.0,
            price_per_kwh_vnd=3_000.0,
            lat=charger_coordinates[0],
            lon=charger_coordinates[1],
        )
        provider = FakeRouteProvider(
            {"Origin": origin, "Destination": destination},
            {
                (origin, destination): (300.0, 240.0),
                (origin, charger_coordinates): (150.0, 120.0),
                (charger_coordinates, destination): (150.0, 120.0),
            },
        )

        result = planner(provider, [charger]).plan_trip(
            "Origin",
            "Destination",
            self.vehicle,
            BatteryState(start_soc_percent=80.0),
        )

        self.assertEqual(result.status, "success")
        self.assertEqual(result.summary.total_stops, 1)
        self.assertEqual([step["type"] for step in result.itinerary], ["drive", "charge", "drive"])
        self.assertGreaterEqual(result.summary.final_soc_percent, 10.0)

    def test_returns_structured_failure_when_destination_is_unreachable(self) -> None:
        origin = (0.0, 0.0)
        destination = (0.0, 3.0)
        provider = FakeRouteProvider(
            {"Origin": origin, "Destination": destination},
            {(origin, destination): (500.0, 400.0)},
        )

        result = planner(provider, []).plan_trip(
            "Origin",
            "Destination",
            self.vehicle,
            BatteryState(start_soc_percent=50.0),
        )

        self.assertEqual(result.status, "failed")
        self.assertFalse(result.summary.trip_feasible)
        self.assertIn("No battery-feasible route", result.errors[0])

    def test_rejects_invalid_battery_state(self) -> None:
        provider = FakeRouteProvider({}, {})
        result = planner(provider, []).plan_trip(
            "Origin",
            "Destination",
            self.vehicle,
            BatteryState(start_soc_percent=120.0),
            PlannerPolicy(),
        )

        self.assertEqual(result.status, "failed")
        self.assertIn("between 0 and 100", result.errors[0])


if __name__ == "__main__":
    unittest.main()
