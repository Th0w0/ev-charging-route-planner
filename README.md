<div align="center">

# EV Charging Route Planner

**Battery-aware charging-stop optimization with a policy-weighted Dijkstra search**

[Overview](#overview) · [How it works](#how-the-planner-works) · [Optimization policies](#optimization-policies) · [Run](#run-the-planner) · [Limitations](#current-limitations)

</div>

## Overview

This project plans long-distance electric-vehicle journeys where the geographically shortest route may not be drivable on the available battery. It combines road distance and travel time from Geoapify with vehicle efficiency, battery state, charger power, and charging price to find a feasible sequence of driving and charging actions.

The core implementation is a graph-based planner in [`src/ev_route_planner.py`](src/ev_route_planner.py). The origin, charging stations near the route corridor, and destination are represented as graph nodes. Candidate edges are filtered by battery range and reserve constraints, then Dijkstra's algorithm selects the lowest-cost feasible path under a configurable optimization policy.

The planner is implemented as a small, standalone codebase and does not require an LLM or agent framework.

## Why EV routing needs a constrained graph

Ordinary navigation minimizes distance or travel time between two locations. EV routing must additionally answer three questions:

- Can the vehicle complete each road segment without dropping below its minimum battery reserve?
- Where should it charge, and how much time and money will charging require?
- Should the route prioritize total time, charging cost, number of stops, or a balance of all three?

The planner converts those operational constraints into graph feasibility checks and edge weights. This keeps route selection deterministic and makes each decision traceable from vehicle and charger parameters.

## How the planner works

### 1. Build candidate nodes

Geoapify returns the initial road-route geometry. The station selector samples that polyline and retains chargers within a configurable corridor. The graph contains the trip origin, the candidate chargers, and the final destination.

### 2. Evaluate candidate edges

A great-circle-distance check quickly rejects obviously unreachable pairs before requesting detailed road information. Remaining edges use Geoapify road distance and driving time. The energy estimator computes:

```text
energy used (kWh) = road distance (km) × vehicle efficiency (kWh/km)
```

An edge remains feasible only when the vehicle can arrive above the configured minimum state of charge. If charging is required at the source node, the planner also estimates energy added, charging duration, and charging cost.

### 3. Search with Dijkstra's algorithm

A priority queue expands the feasible node with the lowest cumulative objective value. For every improved path, the planner records:

- cumulative objective value;
- predecessor node;
- arrival state of charge; and
- driving and charging details for the selected edge.

After reaching the destination, predecessor links are followed backward to reconstruct the complete itinerary.

### 4. Return an operational itinerary

The output includes individual drive and charge steps together with total distance, driving time, charging time, charging cost, final state of charge, and number of charging stops. When no feasible path exists, the planner returns a structured failure instead of an invalid route.

## Optimization policies

| Policy | Edge objective |
| --- | --- |
| `min_time` | Driving time plus charging time |
| `min_cost` | Charging cost |
| `min_stops` | Number of charging sessions |
| `balanced` | Weighted drive time, charging time, cost, stop count, and low-battery risk |

The balanced policy can be adjusted through `PlannerPolicy` without changing the search algorithm.

## Agent integration contract

An assistant that calls the planner must collect enough information before starting route search. The required inputs are:

- origin;
- destination;
- vehicle model or equivalent battery capacity and efficiency values; and
- current state of charge.

If any required value is missing or ambiguous, the assistant should ask a concise follow-up question instead of silently assuming a city, vehicle, or battery level. Minimum arrival SOC, maximum charging target, corridor radius, and optimization policy are optional because the planner provides explicit defaults.

Example clarification:

```text
What is your departure location, vehicle model, and current battery percentage?
```

The planner validates its inputs again at the code interface, so invalid SOC ranges, empty locations, and non-positive battery parameters return structured failures even when an upstream assistant misses them.

## Core modules

| Module | Responsibility |
| --- | --- |
| `TravelTimeTool` | Geocoding, road distance, travel time, and route geometry |
| `EnergyConsumptionTool` | Energy and state-of-charge consumption estimates |
| `ChargingTimeTool` | Charging energy and duration estimates |
| `ChargingCostTool` | Electricity cost calculation |
| `ChargingStationSelector` | Charger lookup and route-corridor filtering |
| `EVTripPlanner` | Graph construction, feasibility checks, Dijkstra search, and itinerary reconstruction |

## Repository layout

```text
.
├── src/
│   ├── __init__.py
│   └── ev_route_planner.py    # Complete planning engine and demo scenarios
├── tests/
│   └── test_ev_route_planner.py
├── .gitignore
├── requirements.txt
└── README.md
```

## Run the planner

Python 3.10 or newer is recommended.

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Set a Geoapify API key:

```bash
export GEOAPIFY_API_KEY=your_geoapify_key
```

Run the included scenarios:

```bash
python src/ev_route_planner.py
```

The examples cover direct travel, journeys requiring charging stops, longer multi-station routes, and alternative optimization policies.

Run the offline test suite without a Geoapify key:

```bash
python -m unittest discover -s tests -v
```

## Current limitations

- Charging stations and prices are prototype data rather than a live operator feed.
- Energy consumption uses a constant efficiency value and does not model weather, elevation, payload, traffic, or battery temperature.
- Charging duration uses constant effective power instead of a vehicle-specific charging curve.
- The search keeps one best label per location; a full resource-constrained implementation would track multiple non-dominated cost and state-of-charge labels.
- Candidate expansion favors geographic progress toward the destination, which can exclude useful detours in a general road network.
