# multiprocess_grid_runner.py

import copy
import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from run_project import configure_model

simulation_main = configure_model()
run_single_simulation = simulation_main.run_single_simulation
save_run_config = simulation_main.save_run_config
save_iteration_history = simulation_main.save_iteration_history
build_average_history = simulation_main.build_average_history
save_average_history = simulation_main.save_average_history


# --------------------------------------------------
# General settings
# --------------------------------------------------

RUNS_DIR = Path(__file__).resolve().parent / "runs"

# For testing
SIMULATION_DAYS = 9125
MAX_WARMUP_DAYS = 30
N_ITERATIONS = 1

CAPITAL_RECOVERY_YEARS = 25

BASE_RANDOM_SEED = 200

MAX_WORKERS = max(1, os.cpu_count() or 1)


# --------------------------------------------------
# Sensitivity levels
# --------------------------------------------------

REVENUE_SHARE_LEVELS = [
    {
        "label": "low_revenue_share",
        "fuel_revenue_share_per_gallon": 0.04,
        "nonfuel_gross_sales_share": 0.03,
    },
    {
        "label": "mid_revenue_share",
        "fuel_revenue_share_per_gallon": 0.065,
        "nonfuel_gross_sales_share": 0.06,
    },
    {
        "label": "high_revenue_share",
        "fuel_revenue_share_per_gallon": 0.09,
        "nonfuel_gross_sales_share": 0.9,
    },
]

P3_REVENUE_SHARE_LEVELS = [
    {
        "label": "lease_only",
        "fuel_revenue_share_per_gallon": 0.0,
        "nonfuel_gross_sales_share": 0.0,
    }
]

CAPITAL_RECOVERY_RATES = [
    {
        "label": "crf_3pct",
        "capital_recovery_rate": 0.03,
    },
    {
        "label": "crf_5pct",
        "capital_recovery_rate": 0.05,
    },
    {
        "label": "crf_7pct",
        "capital_recovery_rate": 0.07,
    },
]


# --------------------------------------------------
# Output options
# --------------------------------------------------

OUTPUT_OPTIONS = {
    "include_travelers": False,
    "include_activities": False,
    "include_planned_activities": False,
    "include_traffic": False,
    "include_activity_load": False,
    "include_demand_generation": False,
    "include_population_generation": False,
    "include_population_generation_traveler_records": False,
    "include_population_generation_vehicle_records": False,
    "include_entry_time_unsatisfied_demand": False,
}


# --------------------------------------------------
# Scenario builders
# --------------------------------------------------

def facility_scenario(
    scenario_id,
    facility_ids,
    start_day=0,
    scenario_effect_multiplier=None
):
    item = {
        "start_day": start_day,
        "scenario_id": scenario_id,
        "scope": "facility",
        "facility_ids": facility_ids,
    }

    if scenario_effect_multiplier is not None:
        item["scenario_effect_multiplier"] = scenario_effect_multiplier

    return item


def rest_area_scenario(scenario_id, start_day=0):
    return {
        "start_day": start_day,
        "scenario_id": scenario_id,
        "scope": "rest_area",
    }


def parking_2x_scenarios(facility_ids, start_day=0):
    return [
        facility_scenario(
            scenario_id="passenger_parking_expansion_2_0x",
            facility_ids=facility_ids,
            start_day=start_day,
        ),
        facility_scenario(
            scenario_id="truck_parking_expansion_2_0x",
            facility_ids=facility_ids,
            start_day=start_day,
        ),
    ]


def rest_oasis_schedule(facility_ids):
    return [
        facility_scenario(
            "gas_station",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1.5,
        ),
        facility_scenario(
            "restaurant",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1.5,
        ),
        facility_scenario(
            "convenience_store",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1.5,
        ),
        facility_scenario(
            "shower",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1.5,
        ),
        facility_scenario(
            "tc_0_5mi_to_1",
            facility_ids,
            start_day=0,
        ),
        *parking_2x_scenarios(facility_ids, start_day=0),
        rest_area_scenario("rest_oasis_om", start_day=0),
    ]


def rest_oasis_no_fuel_schedule(facility_ids):
    return [
        facility_scenario(
            "restaurant",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1.5,
        ),
        facility_scenario(
            "convenience_store",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1.5,
        ),
        facility_scenario(
            "shower",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1.5,
        ),
        facility_scenario(
            "tc_0_5mi_to_1",
            facility_ids,
            start_day=0,
        ),
        *parking_2x_scenarios(facility_ids, start_day=0),
        rest_area_scenario("rest_oasis_no_fuel_om", start_day=0),
    ]


def state_route_p3_schedule(facility_ids):
    return [
        facility_scenario(
            "restaurant",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1,
        ),
        facility_scenario(
            "convenience_store",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1,
        ),
        facility_scenario(
            "shower",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1,
        ),
        facility_scenario(
            "tc_0_5mi_to_1",
            facility_ids,
            start_day=0,
        ),
        *parking_2x_scenarios(facility_ids, start_day=0),
        rest_area_scenario("rest_area_ppp_om", start_day=0),
    ]


def micro_market_schedule(facility_ids):
    return [
        facility_scenario(
            "micro_market",
            facility_ids,
            start_day=0,
            scenario_effect_multiplier=1,
        ),
        facility_scenario(
            "tc_0_5mi_to_1",
            facility_ids,
            start_day=0,
        ),
        *parking_2x_scenarios(facility_ids, start_day=0),
        rest_area_scenario("micro_market_rest_area_om", start_day=0),
    ]


# --------------------------------------------------
# Base scenario definitions
# --------------------------------------------------

SCENARIOS = {
    # 1. Rest Oasis strategy for Sacaton
    "rest_oasis_sacaton": {
        "rest_area_id": "Sacaton",
        "strategy_name": "rest_oasis",
        "capital_cost": 10_000_000.0,
        "annual_admin_cost": 100_000,
        "facility_ids": ["EB", "WB"],
        "scenario_schedule": rest_oasis_schedule(["EB", "WB"]),
    },

    # 2. Rest Oasis strategy for Bouse Wash
    "rest_oasis_bouse_wash": {
        "rest_area_id": "Bouse_Wash",
        "strategy_name": "rest_oasis",
        "capital_cost": 10_000_000.0,
        "annual_admin_cost": 100_000,
        "facility_ids": ["EB", "WB"],
        "scenario_schedule": rest_oasis_schedule(["EB", "WB"]),
    },

    # 3. Rest Oasis strategy without fuel for Sacaton
    "rest_oasis_no_fuel_sacaton": {
        "rest_area_id": "Sacaton",
        "strategy_name": "rest_oasis_no_fuel",
        "capital_cost": 8_500_000.0,
        "annual_admin_cost": 80_000,
        "facility_ids": ["EB", "WB"],
        "scenario_schedule": rest_oasis_no_fuel_schedule(["EB", "WB"]),
    },

    # 4. Rest Oasis strategy without fuel for Bouse Wash
    "rest_oasis_no_fuel_bouse_wash": {
        "rest_area_id": "Bouse_Wash",
        "strategy_name": "rest_oasis_no_fuel",
        "capital_cost": 8_500_000.0,
        "annual_admin_cost": 80_000,
        "facility_ids": ["EB", "WB"],
        "scenario_schedule": rest_oasis_no_fuel_schedule(["EB", "WB"]),
    },

    # 5. State Route P3 strategy for Sacaton
    "state_route_p3_sacaton": {
        "rest_area_id": "Sacaton",
        "strategy_name": "state_route_p3",
        "capital_cost": 1_700_000.0,
        "annual_admin_cost": 200_000,
        "annual_lease_payment": 275_000.0,
        "uses_revenue_share_sensitivity": False,
        "facility_ids": ["EB", "WB"],
        "scenario_schedule": state_route_p3_schedule(["EB", "WB"]),
    },

    # 6. State Route P3 strategy for Bouse Wash
    "state_route_p3_bouse_wash": {
        "rest_area_id": "Bouse_Wash",
        "strategy_name": "state_route_p3",
        "capital_cost": 1_700_000.0,
        "annual_admin_cost": 200_000,
        "annual_lease_payment": 275_000.0,
        "uses_revenue_share_sensitivity": False,
        "facility_ids": ["EB", "WB"],
        "scenario_schedule": state_route_p3_schedule(["EB", "WB"]),
    },

    # 7. Micro-market strategy for Painted Cliffs
    "micro_market_painted_cliffs": {
        "rest_area_id": "Painted_Cliffs",
        "strategy_name": "micro_market",
        "capital_cost": 250_000.0,
        "annual_admin_cost": 20_000,
        "facility_ids": ["Main"],
        "scenario_schedule": micro_market_schedule(["Main"]),
    },

    # 8. Micro-market strategy for Hassayampa
    "micro_market_hassayampa": {
        "rest_area_id": "Hassayampa",
        "strategy_name": "micro_market",
        "capital_cost": 250_000.0,
        "annual_admin_cost": 20_000,
        "facility_ids": ["Main"],
        "scenario_schedule": micro_market_schedule(["Main"]),
    },
}


# --------------------------------------------------
# Active scenarios
# --------------------------------------------------

ACTIVE_SCENARIOS = [
    SCENARIOS["rest_oasis_bouse_wash"],
    SCENARIOS["rest_oasis_sacaton"],
    SCENARIOS["rest_oasis_no_fuel_sacaton"],
    SCENARIOS["rest_oasis_no_fuel_bouse_wash"],
    SCENARIOS["state_route_p3_sacaton"],
    SCENARIOS["state_route_p3_bouse_wash"],
    SCENARIOS["micro_market_painted_cliffs"],
    SCENARIOS["micro_market_hassayampa"],
]


# --------------------------------------------------
# Run-plan construction
# --------------------------------------------------

def make_run_id(base_scenario, revenue_level, crf_level):
    return (
        f"{base_scenario['rest_area_id']}"
        f"__{base_scenario['strategy_name']}"
        f"__{revenue_level['label']}"
        f"__{crf_level['label']}"
    )


def build_run_config(base_scenario, revenue_level, crf_level, run_index):
    run_id = make_run_id(
        base_scenario=base_scenario,
        revenue_level=revenue_level,
        crf_level=crf_level,
    )

    financial_strategy = {
        "strategy_name": base_scenario["strategy_name"],
        "initial_budget": 0.0,
        "initial_public_capital_cost": float(base_scenario["capital_cost"]),
        "capital_recovery_rate": float(crf_level["capital_recovery_rate"]),
        "capital_recovery_years": float(CAPITAL_RECOVERY_YEARS),
        "fuel_revenue_share_per_gallon": float(
            revenue_level["fuel_revenue_share_per_gallon"]
        ),
        "nonfuel_gross_sales_share": float(
            revenue_level["nonfuel_gross_sales_share"]
        ),
        "annual_sponsorship_payment": float(
            base_scenario.get("annual_sponsorship_payment", 0.0)
        ),
        "annual_lease_payment": float(
            base_scenario.get("annual_lease_payment", 0.0)
        ),
        "oversight_admin_cost_daily": (
            float(base_scenario.get("annual_admin_cost", 0.0)) / 365.0
        )
    }

    return {
        "run_id": run_id,
        "rest_area_id": base_scenario["rest_area_id"],
        "notes": (
            f"{base_scenario['strategy_name']} | "
            f"{revenue_level['label']} | "
            f"{crf_level['label']}"
        ),
        "simulation_days": int(SIMULATION_DAYS),
        "max_warmup_days": int(MAX_WARMUP_DAYS),
        "random_seed": int(BASE_RANDOM_SEED + run_index),
        "n_iterations": int(N_ITERATIONS),
        "financial_strategy": financial_strategy,
        "output_options": copy.deepcopy(OUTPUT_OPTIONS),
        "scenario_schedule": copy.deepcopy(base_scenario["scenario_schedule"]),
    }


def get_revenue_levels_for_scenario(base_scenario):
    uses_revenue_share_sensitivity = base_scenario.get(
        "uses_revenue_share_sensitivity",
        True
    )

    if uses_revenue_share_sensitivity:
        return REVENUE_SHARE_LEVELS

    return P3_REVENUE_SHARE_LEVELS


def build_run_plan():
    runs = []
    run_index = 0

    for base_scenario in ACTIVE_SCENARIOS:
        scenario_revenue_levels = get_revenue_levels_for_scenario(
            base_scenario
        )

        for revenue_level in scenario_revenue_levels:
            for crf_level in CAPITAL_RECOVERY_RATES:
                run_index += 1

                run_config = build_run_config(
                    base_scenario=base_scenario,
                    revenue_level=revenue_level,
                    crf_level=crf_level,
                    run_index=run_index,
                )

                runs.append(run_config)

    return {"runs": runs}


# --------------------------------------------------
# Running and saving
# --------------------------------------------------

def make_output_dir(run_id):
    RUNS_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_run_id = run_id.replace("/", "_").replace(" ", "_")

    output_dir = RUNS_DIR / f"{safe_run_id}_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=True)

    return output_dir


def make_iteration_run_config(base_run_config, iteration):
    run_config = copy.deepcopy(base_run_config)

    base_seed = base_run_config.get("random_seed")
    run_config["iteration"] = iteration

    if base_seed is not None:
        run_config["random_seed"] = int(base_seed) + iteration - 1

    return run_config


def run_one_iteration(task):
    run_config = task["run_config"]
    output_dir = Path(task["output_dir"])
    iteration = int(task["iteration"])

    history = run_single_simulation(
        run_config=run_config,
        show_progress=False,
    )

    # save_iteration_history(
    #     output_dir=output_dir,
    #     history=history,
    #     iteration=iteration,
    # )

    return {
        "run_id": run_config["run_id"],
        "output_dir": str(output_dir),
        "iteration": iteration,
        "history": history,
    }


def run_grid(run_plan):
    all_tasks = []
    run_output_dirs = {}

    for base_run_config in run_plan["runs"]:
        run_id = base_run_config["run_id"]
        n_iterations = int(base_run_config.get("n_iterations", 1))

        output_dir = make_output_dir(run_id)
        run_output_dirs[run_id] = output_dir

        save_run_config(
            output_dir=output_dir,
            run_config=base_run_config,
        )

        for iteration in range(1, n_iterations + 1):
            iteration_run_config = make_iteration_run_config(
                base_run_config=base_run_config,
                iteration=iteration,
            )

            all_tasks.append({
                "run_config": iteration_run_config,
                "output_dir": str(output_dir),
                "iteration": iteration,
            })

    print(f"Total runs: {len(run_plan['runs'])}")
    print(f"Total iteration tasks: {len(all_tasks)}")
    print(f"Max workers: {MAX_WORKERS}")

    histories_by_run = {
        run_config["run_id"]: []
        for run_config in run_plan["runs"]
    }

    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [
            executor.submit(run_one_iteration, task)
            for task in all_tasks
        ]

        for future in as_completed(futures):
            result = future.result()

            run_id = result["run_id"]
            iteration = result["iteration"]

            histories_by_run[run_id].append(result["history"])

            print(f"Finished {run_id} | iteration {iteration}")

    for run_id, iteration_histories in histories_by_run.items():
        output_dir = run_output_dirs[run_id]

        iteration_histories = sorted(
            iteration_histories,
            key=lambda h: h[0].get("iteration", 0) if h else 0,
        )

        average_history = build_average_history(iteration_histories)

        save_average_history(
            output_dir=output_dir,
            average_history=average_history,
        )

    print("All runs finished.")


def save_generated_run_plan(run_plan):
    RUNS_DIR.mkdir(parents=True, exist_ok=True)

    output_path = RUNS_DIR / "generated_grid_run_plan.json"

    with open(output_path, "w") as f:
        json.dump(run_plan, f, indent=4)

    print(f"Saved generated run plan to: {output_path}")


def main():
    run_plan = build_run_plan()

    save_generated_run_plan(run_plan)

    run_grid(run_plan)


if __name__ == "__main__":
    main()