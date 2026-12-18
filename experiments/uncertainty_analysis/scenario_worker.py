import copy
import traceback

from functools import lru_cache

from run_project import configure_model

simulation_main = configure_model()
run_single_simulation = simulation_main.run_single_simulation
load_json = simulation_main.load_json
INPUT_DIR = simulation_main.INPUT_DIR


BASE_RUN_CONFIG = {
    "run_id": "scenario_grid_run",
    "rest_area_id": None,
    "simulation_days": 4,
    "state_revenue_share": 0.10,
    "random_seed": 200,
    "output_options": {
        "include_travelers": False,
        "include_activities": False,
        "include_planned_activities": False,
        "include_traffic": False,
        "include_activity_load": False,
        "include_demand_generation": False,
        "include_population_generation": False,
        "include_population_generation_traveler_records": False,
        "include_population_generation_vehicle_records": False,
        "include_entry_time_unsatisfied_demand": True
    },
    "scenario_schedule": []
}


def build_scenario_schedule(
    rest_area_id,
    fuel_multiplier,
    food_service_scenario_id,
    food_service_multiplier,
    convenience_store_multiplier,
    shower_multiplier,
    passenger_parking_scenario_id,
    truck_parking_scenario_id,
    tc_0_5mi_scenario_id,
    capture_rate_adjustment_scenario_id,
    tpas_scenario_id,
    facility_ids_by_rest_area
):
    facility_ids = facility_ids_by_rest_area[rest_area_id]
    schedule = []

    if fuel_multiplier is not None:
        schedule.append({
            "start_day": 0,
            "scenario_id": "gas_station",
            "scope": "facility",
            "scenario_effect_multiplier": fuel_multiplier,
            "facility_ids": facility_ids
        })

    if food_service_scenario_id is not None:
        schedule.append({
            "start_day": 0,
            "scenario_id": food_service_scenario_id,
            "scope": "facility",
            "scenario_effect_multiplier": food_service_multiplier,
            "facility_ids": facility_ids
        })

    if convenience_store_multiplier is not None:
        schedule.append({
            "start_day": 0,
            "scenario_id": "convenience_store",
            "scope": "facility",
            "scenario_effect_multiplier": convenience_store_multiplier,
            "facility_ids": facility_ids
        })

    if shower_multiplier is not None:
        schedule.append({
            "start_day": 0,
            "scenario_id": "shower",
            "scope": "facility",
            "scenario_effect_multiplier": shower_multiplier,
            "facility_ids": facility_ids
        })

    # Parking expansion starts on day 1 so day 0 can establish baseline utilization.
    if passenger_parking_scenario_id is not None:
        schedule.append({
            "start_day": 1,
            "scenario_id": passenger_parking_scenario_id,
            "scope": "facility",
            "facility_ids": facility_ids
        })

    if truck_parking_scenario_id is not None:
        schedule.append({
            "start_day": 1,
            "scenario_id": truck_parking_scenario_id,
            "scope": "facility",
            "facility_ids": facility_ids
        })

    if tc_0_5mi_scenario_id is not None:
        schedule.append({
            "start_day": 0,
            "scenario_id": tc_0_5mi_scenario_id,
            "scope": "facility",
            "facility_ids": facility_ids
        })

    if capture_rate_adjustment_scenario_id is not None:
        schedule.append({
            "start_day": 0,
            "scenario_id": capture_rate_adjustment_scenario_id,
            "scope": "facility",
            "facility_ids": facility_ids
        })

    if tpas_scenario_id is not None:
        schedule.append({
            "start_day": 0,
            "scenario_id": tpas_scenario_id,
            "scope": "facility",
            "facility_ids": facility_ids
        })

    return schedule


def build_fuel_price_overrides(system_params, fuel_price_multiplier):
    base_fuel_params = system_params.get("fuel", {})

    gasoline_base = base_fuel_params.get("gasoline_price_per_gallon")
    diesel_base = base_fuel_params.get("diesel_price_per_gallon")

    if gasoline_base is None or diesel_base is None:
        raise ValueError(
            "Missing gasoline_price_per_gallon or diesel_price_per_gallon "
            "in system_params['fuel']."
        )

    return {
        "gasoline_price_per_gallon": float(gasoline_base) * fuel_price_multiplier,
        "diesel_price_per_gallon": float(diesel_base) * fuel_price_multiplier,
    }


def build_run_config(
    rest_area_id,
    fuel_label,
    fuel_multiplier,
    food_service_label,
    food_service_scenario_id,
    food_service_multiplier,
    convenience_store_label,
    convenience_store_multiplier,
    fuel_price_label,
    fuel_price_multiplier,
    passenger_parking_label,
    passenger_parking_scenario_id,
    truck_parking_label,
    truck_parking_scenario_id,
    shower_label,
    shower_multiplier,
    tc_0_5mi_label,
    tc_0_5mi_scenario_id,
    capture_rate_adjustment_label,
    capture_rate_adjustment_scenario_id,
    tpas_label,
    tpas_scenario_id,
    system_params,
    iteration,
    facility_ids_by_rest_area,
    base_seed=42
):
    run_config = copy.deepcopy(BASE_RUN_CONFIG)

    run_config["rest_area_id"] = rest_area_id
    run_config["random_seed"] = base_seed + iteration

    food_service_type = food_service_scenario_id or "none"

    run_config["run_id"] = (
        f"{rest_area_id}"
        f"_fuel_{fuel_label}"
        f"_foodservice_{food_service_label}"
        f"_convenience_store_{convenience_store_label}"
        f"_shower_{shower_label}"
        f"_fuelprice_{fuel_price_label}"
        f"_passpark_{passenger_parking_label}"
        f"_truckpark_{truck_parking_label}"
        f"_tc_{tc_0_5mi_label}"
        f"_capadj_{capture_rate_adjustment_label}"
        f"_tpas_{tpas_label}"
        f"_iter_{iteration}"
    )

    run_config["scenario_schedule"] = build_scenario_schedule(
        rest_area_id=rest_area_id,
        fuel_multiplier=fuel_multiplier,
        food_service_scenario_id=food_service_scenario_id,
        food_service_multiplier=food_service_multiplier,
        convenience_store_multiplier=convenience_store_multiplier,
        shower_multiplier=shower_multiplier,
        passenger_parking_scenario_id=passenger_parking_scenario_id,
        truck_parking_scenario_id=truck_parking_scenario_id,
        tc_0_5mi_scenario_id=tc_0_5mi_scenario_id,
        capture_rate_adjustment_scenario_id=capture_rate_adjustment_scenario_id,
        tpas_scenario_id=tpas_scenario_id,
        facility_ids_by_rest_area=facility_ids_by_rest_area
    )

    run_config["fuel_price_overrides"] = build_fuel_price_overrides(
        system_params=system_params,
        fuel_price_multiplier=fuel_price_multiplier
    )

    run_config["food_service_type"] = food_service_type
    run_config["food_service_label"] = food_service_label
    run_config["food_service_multiplier"] = food_service_multiplier

    return run_config

def get_first_available(dictionary, keys, default=0):
    for key in keys:
        if key in dictionary and dictionary[key] is not None:
            return dictionary[key]
    return default


def safe_rate(numerator, denominator):
    numerator = float(numerator or 0)
    denominator = float(denominator or 0)

    if denominator <= 0:
        return 0.0

    return numerator / denominator

def summarize_history(
    history,
    rest_area_id,
    fuel_label,
    fuel_multiplier,
    food_service_label,
    food_service_scenario_id,
    food_service_multiplier,
    convenience_store_label,
    convenience_store_multiplier,
    shower_label,
    shower_multiplier,
    fuel_price_label,
    fuel_price_multiplier,
    passenger_parking_label,
    truck_parking_label,
    tc_0_5mi_label,
    capture_rate_adjustment_label,
    tpas_label,
    run_config,
    iteration
):
    day = history[-1]

    rows = []

    restaurant_label = (
        food_service_label
        if food_service_scenario_id == "restaurant"
        else "not_available"
    )
    restaurant_multiplier = (
        food_service_multiplier
        if food_service_scenario_id == "restaurant"
        else None
    )

    micro_market_label = (
        food_service_label
        if food_service_scenario_id == "micro_market"
        else "not_available"
    )
    micro_market_multiplier = (
        food_service_multiplier
        if food_service_scenario_id == "micro_market"
        else None
    )

    for facility_id, facility_output in day["facilities"].items():
        capture = facility_output["capture"]
        abm = facility_output["abm"]
        summary = abm["summary"]
        unsatisfied_demand = facility_output["demand_framework"]["entry_time_unsatisfied_demand"]["summary"]

        fuel_overrides = run_config.get("fuel_price_overrides", {})

        row = {
            "run_id": run_config["run_id"],
            "iteration": iteration,

            "rest_area_id": rest_area_id,
            "facility_id": facility_id,
            "facility_name": f"{rest_area_id}_{facility_id}",

            "fuel_scenario": fuel_label,
            "fuel_multiplier": fuel_multiplier,

            "food_service_scenario": food_service_label,
            "food_service_type": food_service_scenario_id or "none",
            "food_service_multiplier": food_service_multiplier,

            "restaurant_scenario": restaurant_label,
            "restaurant_multiplier": restaurant_multiplier,

            "micro_market_scenario": micro_market_label,
            "micro_market_multiplier": micro_market_multiplier,

            "convenience_store_scenario": convenience_store_label,
            "convenience_store_multiplier": convenience_store_multiplier,

            "shower_scenario": shower_label,
            "shower_multiplier": shower_multiplier,

            "fuel_price_scenario": fuel_price_label,
            "fuel_price_multiplier": fuel_price_multiplier,
            "gasoline_price_per_gallon": fuel_overrides.get("gasoline_price_per_gallon"),
            "diesel_price_per_gallon": fuel_overrides.get("diesel_price_per_gallon"),

            "passenger_parking_scenario": passenger_parking_label,
            "truck_parking_scenario": truck_parking_label,
            "tc_0_5mi_scenario": tc_0_5mi_label,
            "capture_rate_adjustment_scenario": capture_rate_adjustment_label,
            "tpas_scenario": tpas_label,

            "capture_rate": capture.get("capture_rate"),
            "raw_capture_rate": capture.get("raw_capture_rate"),
            "base_capture_rate_after_model_update": capture.get(
                "base_capture_rate_after_model_update"
            ),
            "capture_rate_adjustment": capture.get("capture_rate_adjustment"),
            "captured_vehicles": capture.get("captured_vehicles"),
            "unsatisfied_removed_passengers": unsatisfied_demand.get(
                "passenger_removed_vehicles", 0
            ),
            "unsatisfied_removed_trucks": unsatisfied_demand.get(
                "truck_removed_vehicles", 0
            ),

            "passenger_removed_rate_same_day": unsatisfied_demand.get(
                "passenger_removed_rate_same_day",
                unsatisfied_demand.get("passenger_removed_rate", 0.0)
            ),
            "truck_removed_rate_same_day": unsatisfied_demand.get(
                "truck_removed_rate_same_day",
                unsatisfied_demand.get("truck_removed_rate", 0.0)
            ),

            "passenger_removed_rate_original_demand": unsatisfied_demand.get(
                "passenger_removed_rate_original_demand",
                unsatisfied_demand.get("passenger_removed_rate", 0.0)
            ),
            "truck_removed_rate_original_demand": unsatisfied_demand.get(
                "truck_removed_rate_original_demand",
                unsatisfied_demand.get("truck_removed_rate", 0.0)
            ),

            "perceived_parking_avail": capture.get("perceived_parking_avail"),
            "baseline_perceived_parking_avail": capture.get(
                "baseline_perceived_parking_avail"
            ),
            "perceived_parking_avail_change": capture.get(
                "perceived_parking_avail_change"
            ),
            "delta_linear_score": capture.get("delta_linear_score"),

            "n_passenger_vehicles": summary["n_passenger_vehicles"],
            "n_truck_vehicles": summary["n_truck_vehicles"],
            "n_passenger_people": summary["n_passenger_people"],
            "n_trucker_people": summary["n_trucker_people"],

            "n_truck_vehicles_before_tpas_reclassification": summary.get(
                "n_truck_vehicles_before_tpas_reclassification"
            ),
            "n_trucker_people_before_tpas_reclassification": summary.get(
                "n_trucker_people_before_tpas_reclassification"
            ),
            "truck_tpas_diverted_vehicles": summary.get(
                "truck_tpas_diverted_vehicles", 0
            ),

            "total_consumer_spending": summary["total_consumer_spending"],
            "number_of_buyers": summary["number_of_buyers"],

            "gas_station_spending": summary.get("gas_station_spending", 0.0),
            "restaurant_spending": summary.get("restaurant_spending", 0.0),
            "micro_market_spending": summary.get("micro_market_spending", 0.0),
            "convenience_store_spending": summary.get(
                "convenience_store_spending", 0.0
            ),
            "shower_spending": summary.get("shower_spending", 0.0),

            "gas_station_buyers": summary.get("gas_station_buyers", 0),
            "restaurant_buyers": summary.get("restaurant_buyers", 0),
            "micro_market_buyers": summary.get("micro_market_buyers", 0),
            "convenience_store_buyers": summary.get(
                "convenience_store_buyers", 0
            ),
            "shower_buyers": summary.get("shower_buyers", 0),

            "passenger_avg_parking_utilization": summary[
                "passenger_avg_parking_utilization"
            ],
            "truck_avg_parking_utilization": summary[
                "truck_avg_parking_utilization"
            ],
            "passenger_max_parking_utilization": summary[
                "passenger_max_parking_utilization"
            ],
            "truck_max_parking_utilization": summary[
                "truck_max_parking_utilization"
            ],

            "parking_required_vehicles": summary["parking_required_vehicles"],
            "parking_accepted_vehicles": summary["parking_accepted_vehicles"],
            "parking_rejected_vehicles": summary["parking_rejected_vehicles"],
            "parking_rejection_rate": summary["parking_rejection_rate"],

            "fully_serviced_vehicles": summary["fully_serviced_vehicles"],
            "partially_serviced_vehicles": summary["partially_serviced_vehicles"],
            "unserviced_vehicles": summary["unserviced_vehicles"],
            "fully_serviced_vehicle_rate": summary[
                "fully_serviced_vehicle_rate"
            ],

            "passenger_fully_serviced_vehicles": summary[
                "passenger_fully_serviced_vehicles"
            ],
            "passenger_partially_serviced_vehicles": summary[
                "passenger_partially_serviced_vehicles"
            ],
            "passenger_unserviced_vehicles": summary[
                "passenger_unserviced_vehicles"
            ],

            "truck_fully_serviced_vehicles": summary[
                "truck_fully_serviced_vehicles"
            ],
            "truck_partially_serviced_vehicles": summary[
                "truck_partially_serviced_vehicles"
            ],
            "truck_unserviced_vehicles": summary["truck_unserviced_vehicles"],

            "passenger_original_demand_vehicles": summary.get(
                "passenger_original_demand_vehicles", 0.0
            ),
            "truck_original_demand_vehicles": summary.get(
                "truck_original_demand_vehicles", 0.0
            ),
            "total_original_demand_vehicles": summary.get(
                "total_original_demand_vehicles", 0.0
            ),

            "passenger_lost_vehicles": summary.get("passenger_lost_vehicles", 0),
            "passenger_lost_rate_same_day": summary.get(
                "passenger_lost_rate_same_day",
                summary.get("passenger_lost_vehicle_rate", 0.0)
            ),
            "passenger_lost_rate_original_demand": summary.get(
                "passenger_lost_rate_original_demand", 0.0
            ),

            "truck_lost_vehicles": summary.get("truck_lost_vehicles", 0),
            "truck_lost_rate_same_day": summary.get(
                "truck_lost_rate_same_day",
                summary.get("truck_lost_vehicle_rate", 0.0)
            ),
            "truck_lost_rate_original_demand": summary.get(
                "truck_lost_rate_original_demand", 0.0
            ),

            "total_lost_vehicles": summary.get("total_lost_vehicles", 0),
            "total_lost_rate_same_day": summary.get(
                "total_lost_rate_same_day",
                summary.get("total_lost_vehicle_rate", 0.0)
            ),
            "total_lost_rate_original_demand": summary.get(
                "total_lost_rate_original_demand", 0.0
            ),

            "total_lost_vehicles": summary.get("total_lost_vehicles", 0),
            "total_lost_rate_same_day": summary.get(
                "total_lost_rate_same_day",
                summary.get("total_lost_vehicle_rate", 0.0)
            ),
            "total_lost_rate_baseline_capture": summary.get(
                "total_lost_rate_baseline_capture", 0.0
            ),

            "converged": day.get("convergence", {}).get("converged", False),
            "convergence_day": day.get("convergence", {}).get("convergence_day"),
            "truck_loss_acceptable_today": day.get("convergence", {}).get(
                "truck_loss_acceptable_today", False
            ),
            "convergence_truck_lost_rate_same_day": day.get("convergence", {}).get(
                "truck_lost_rate_same_day"
            ),

            # Backward-compatible old names, optional
            "truck_lost_vehicle_rate": summary.get("truck_lost_vehicle_rate", 0.0),
        }

        rows.append(row)

    return rows


ACTIVITY_PROFILE_VALUE_COLUMNS = [
    "bathroom_count_avg", "shower_count_avg", "restaurant_count_avg",
    "convenience_store_count_avg", "information_maps_count_avg",
    "rest_count_avg", "packed_food_count_avg", "micro_market_count_avg",
]
ACTIVITY_PROFILE_COLUMNS = [
    "rest_area_id", "facility_id", "iteration", "fuel_station",
    "restaurant", "micro_market", "convenience_store", "shower",
    "passenger_parking_multiplier", "truck_parking_multiplier",
    "tc_0_5mi", "capture_rate_adjustment", "TPAS", "hour",
] + ACTIVITY_PROFILE_VALUE_COLUMNS


@lru_cache(maxsize=1)
def profile_rest_areas():
    return load_json(INPUT_DIR / "rest_areas.json")


def amenity_level(multiplier):
    return {None: "absent", 0.0: "absent", 0.5: "low",
            1.0: "medium", 1.5: "high"}[multiplier]


def extract_activity_profiles(history, summary_rows):
    """Export hourly mean concurrent activity counts from the final day only."""
    profiles = []
    for row in summary_rows:
        facility_id = row["facility_id"]
        baseline = profile_rest_areas()[row["rest_area_id"]]["facilities"][facility_id]
        metadata = {
            "rest_area_id": row["rest_area_id"],
            "facility_id": facility_id,
            "iteration": row["iteration"],
            "fuel_station": amenity_level(row["fuel_multiplier"]),
            "restaurant": amenity_level(row["restaurant_multiplier"]),
            "micro_market": amenity_level(row["micro_market_multiplier"]),
            "convenience_store": amenity_level(row["convenience_store_multiplier"]),
            "shower": amenity_level(row["shower_multiplier"]),
            "passenger_parking_multiplier": float(
                row["passenger_parking_scenario"].removeprefix("passenger_parking_").removesuffix("x").replace("_", ".")
            ),
            "truck_parking_multiplier": float(
                row["truck_parking_scenario"].removeprefix("truck_parking_").removesuffix("x").replace("_", ".")
            ),
            "tc_0_5mi": 1 if row["tc_0_5mi_scenario"] == "tc_0_5mi_1" else int(baseline.get("tc_0_5mi", 0)),
            "capture_rate_adjustment": row["capture_rate_adjustment_scenario"].removeprefix("capture_adjustment_"),
            "TPAS": 1 if row["tpas_scenario"] == "TPAS_1" else int(baseline.get("TPAS", 0)),
        }
        hourly = history[-1]["facilities"][facility_id]["abm"]["activity_load"]["hourly_profile"]
        if len(hourly) != 24 or {item["hour"] for item in hourly} != set(range(24)):
            raise ValueError(f"Expected 24 distinct hourly activity profiles for {facility_id}")
        for item in sorted(hourly, key=lambda item: item["hour"]):
            profiles.append({
                **metadata, "hour": item["hour"],
                **{column: float(item.get(column, 0.0)) for column in ACTIVITY_PROFILE_VALUE_COLUMNS},
            })
    return profiles


def run_one_scenario(args, output_activity_profiles=False):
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
        base_seed,
        facility_ids_by_rest_area
    ) = args

    try:
        fuel_label, fuel_multiplier = fuel_item
        food_service_label, food_service_value = food_service_item
        convenience_store_label, convenience_store_multiplier = convenience_store_item
        shower_label, shower_multiplier = shower_item
        fuel_price_label, fuel_price_multiplier = fuel_price_item
        passenger_parking_label, passenger_parking_scenario_id = passenger_parking_item
        truck_parking_label, truck_parking_scenario_id = truck_parking_item
        tc_0_5mi_label, tc_0_5mi_scenario_id = tc_0_5mi_item
        capture_rate_adjustment_label, capture_rate_adjustment_scenario_id = (
            capture_rate_adjustment_item
        )
        tpas_label, tpas_scenario_id = tpas_item

        if food_service_value is None:
            food_service_scenario_id = None
            food_service_multiplier = None
        else:
            food_service_scenario_id = food_service_value["scenario_name"]
            food_service_multiplier = food_service_value["level"]

        run_config = build_run_config(
            rest_area_id=rest_area_id,
            fuel_label=fuel_label,
            fuel_multiplier=fuel_multiplier,
            food_service_label=food_service_label,
            food_service_scenario_id=food_service_scenario_id,
            food_service_multiplier=food_service_multiplier,
            convenience_store_label=convenience_store_label,
            convenience_store_multiplier=convenience_store_multiplier,
            shower_label=shower_label,
            shower_multiplier=shower_multiplier,
            fuel_price_label=fuel_price_label,
            fuel_price_multiplier=fuel_price_multiplier,
            passenger_parking_label=passenger_parking_label,
            passenger_parking_scenario_id=passenger_parking_scenario_id,
            truck_parking_label=truck_parking_label,
            truck_parking_scenario_id=truck_parking_scenario_id,
            tc_0_5mi_label=tc_0_5mi_label,
            tc_0_5mi_scenario_id=tc_0_5mi_scenario_id,
            capture_rate_adjustment_label=capture_rate_adjustment_label,
            capture_rate_adjustment_scenario_id=capture_rate_adjustment_scenario_id,
            tpas_label=tpas_label,
            tpas_scenario_id=tpas_scenario_id,
            system_params=system_params,
            iteration=iteration,
            facility_ids_by_rest_area=facility_ids_by_rest_area,
            base_seed=base_seed
        )

        if output_activity_profiles:
            run_config["output_options"]["include_activity_load"] = True
            run_config["output_options"]["activity_load_hourly_only"] = True

        history = run_single_simulation(
            run_config,
            system_params=system_params,
            show_progress=False
        )

        rows = summarize_history(
            history=history,
            rest_area_id=rest_area_id,
            fuel_label=fuel_label,
            fuel_multiplier=fuel_multiplier,
            food_service_label=food_service_label,
            food_service_scenario_id=food_service_scenario_id,
            food_service_multiplier=food_service_multiplier,
            convenience_store_label=convenience_store_label,
            convenience_store_multiplier=convenience_store_multiplier,
            shower_label=shower_label,
            shower_multiplier=shower_multiplier,
            fuel_price_label=fuel_price_label,
            fuel_price_multiplier=fuel_price_multiplier,
            passenger_parking_label=passenger_parking_label,
            truck_parking_label=truck_parking_label,
            tc_0_5mi_label=tc_0_5mi_label,
            capture_rate_adjustment_label=capture_rate_adjustment_label,
            tpas_label=tpas_label,
            run_config=run_config,
            iteration=iteration
        )

        for row in rows:
            row["status"] = "success"
            row["error"] = ""

        if output_activity_profiles:
            return rows, extract_activity_profiles(history, rows)
        return rows

    except Exception as exc:
        failure_rows = [{
            "rest_area_id": rest_area_id,
            "facility_id": None,
            "facility_name": None,
            "iteration": iteration,
            "status": "failed",
            "error": str(exc),
            "traceback": traceback.format_exc()
        }]
        return (failure_rows, []) if output_activity_profiles else failure_rows
