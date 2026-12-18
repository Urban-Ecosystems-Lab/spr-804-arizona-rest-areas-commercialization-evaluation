import itertools
import pickle
from pathlib import Path

from run_project import configure_model

simulation_main = configure_model()
load_json = simulation_main.load_json
CONFIG_DIR = simulation_main.CONFIG_DIR

system_params = load_json(CONFIG_DIR / "system_params.json")

N_ITERATIONS = 1
BASE_SEED = 200

# -----------------------------
# Scenario dimensions
# -----------------------------

REST_AREAS = [
    "Bouse_Wash",
    "Sacaton",
    "Painted_Cliffs",
    "Hassayampa",
]

FACILITY_IDS_BY_REST_AREA = {
    "Bouse_Wash": ["EB", "WB"],
    "Sacaton": ["EB", "WB"],
    "Painted_Cliffs": ["Main"],
    "Hassayampa": ["Main"],
}

# None means the commercial facility is not included.
SCENARIO_LEVELS = {
    "not_available": None,
    "low": 0.5,
    "mid": 1.0,
    "high": 1.5,
}

fuel_levels = SCENARIO_LEVELS
convenience_store_levels = SCENARIO_LEVELS
shower_levels = SCENARIO_LEVELS

# --------------------------------------------------
# Food-service scenarios
#
# Restaurant and micro market are mutually exclusive.
# This creates 7 food-service options:
#   1. none
#   2. restaurant_low
#   3. restaurant_mid
#   4. restaurant_high
#   5. micro_market_low
#   6. micro_market_mid
#   7. micro_market_high
# --------------------------------------------------
food_service_levels = {
    "food_service_not_available": None,

    "restaurant_low": {
        "scenario_name": "restaurant",
        "level": 0.5,
    },
    "restaurant_mid": {
        "scenario_name": "restaurant",
        "level": 1.0,
    },
    "restaurant_high": {
        "scenario_name": "restaurant",
        "level": 1.5,
    },

    "micro_market_low": {
        "scenario_name": "micro_market",
        "level": 0.5,
    },
    "micro_market_mid": {
        "scenario_name": "micro_market",
        "level": 1.0,
    },
    "micro_market_high": {
        "scenario_name": "micro_market",
        "level": 1.5,
    },
}

fuel_price_levels = {
    "low_price": 0.7,
    "base_price": 1.0,
    "high_price": 1.2,
}

tc_0_5mi_levels = {
    "tc_0_5mi_0": None,
    "tc_0_5mi_1": "tc_0_5mi_to_1",
}

tpas_levels = {
    "TPAS_base": None,
    "TPAS_1": "TPAS_to_1",
}

passenger_parking_levels = {
    "passenger_parking_1_0x": None,
    "passenger_parking_1_5x": "passenger_parking_expansion_1_5x",
    "passenger_parking_2_0x": "passenger_parking_expansion_2_0x",
}

truck_parking_levels = {
    "truck_parking_1_0x": None,
    "truck_parking_1_5x": "truck_parking_expansion_1_5x",
    "truck_parking_2_0x": "truck_parking_expansion_2_0x",
}

capture_rate_adjustment_levels = {
    "capture_adjustment_negative": "capture_rate_adjustment_negative",
    "capture_adjustment_zero": "capture_rate_adjustment_zero",
    "capture_adjustment_positive": "capture_rate_adjustment_positive",
}

scenario_grid = [
    (
        rest_area_id,
        fuel_item,
        food_service_item,
        convenience_store_item,
        shower_item,
        fuel_price_item,
        passenger_parking_item,
        truck_parking_item,
        tc_0_5mi_item,
        capture_rate_adjustment_item,
        tpas_item,
        iteration,
        system_params,
        BASE_SEED,
        FACILITY_IDS_BY_REST_AREA,
    )
    for (
        rest_area_id,
        fuel_item,
        food_service_item,
        convenience_store_item,
        shower_item,
        fuel_price_item,
        passenger_parking_item,
        truck_parking_item,
        tc_0_5mi_item,
        capture_rate_adjustment_item,
        tpas_item,
        iteration,
    ) in itertools.product(
        REST_AREAS,
        fuel_levels.items(),
        food_service_levels.items(),
        convenience_store_levels.items(),
        shower_levels.items(),
        fuel_price_levels.items(),
        passenger_parking_levels.items(),
        truck_parking_levels.items(),
        tc_0_5mi_levels.items(),
        capture_rate_adjustment_levels.items(),
        tpas_levels.items(),
        range(1, N_ITERATIONS + 1),
    )
]

# Save scenario_grid.pkl in the same folder as this .py file
SCENARIO_GRID_PATH = Path(__file__).resolve().parent / "scenario_grid.pkl"

with open(SCENARIO_GRID_PATH, "wb") as f:
    pickle.dump(scenario_grid, f)

print(f"Saved scenario_grid with {len(scenario_grid):,} scenarios to {SCENARIO_GRID_PATH}")