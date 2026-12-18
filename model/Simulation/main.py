# main.py

import copy
import json
from pathlib import Path
from datetime import datetime
from numbers import Number
import pandas as pd

from .abm.abm_model import ABMModel

from .demand.capture_rate import CaptureRateModel
from .demand.demand_generation import DemandGenerationModel
from .demand.entry_time_and_unsatisfied_demand import EntryTimeAndUnsatisfiedDemandModel

from .sd.sd_model import SDModel
from .sd.flow_functions import (
    net_public_cashflow_to_budget_flow,
)

from .simulation.engine import SimulationEngine
from .simulation.scenario_manager import ScenarioManager
from .simulation.public_finance_model import PublicFinanceModel

# --------------------------------------------------
# Paths
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

CONFIG_DIR = BASE_DIR / "config"
INPUT_DIR = BASE_DIR / "input"
RUNS_DIR = BASE_DIR / "runs"


# --------------------------------------------------
# Helpers
# --------------------------------------------------

def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def save_run_config(output_dir, run_config):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    with open(output_dir / "run_config.json", "w") as f:
        json.dump(run_config, f, indent=4)


def save_iteration_history(output_dir, history, iteration):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"history_iteration_{iteration}.json"

    with open(output_path, "w") as f:
        json.dump(history, f, indent=4)

def is_averageable_number(value):
    return isinstance(value, Number) and not isinstance(value, bool)


def average_nested_values(values):
    values = [v for v in values if v is not None]

    if not values:
        return None

    if all(is_averageable_number(v) for v in values):
        return float(sum(values) / len(values))

    if all(isinstance(v, dict) for v in values):
        keys = set()
        for v in values:
            keys.update(v.keys())

        averaged = {}

        for key in keys:
            # Skip raw individual-level records
            if key in {
                "travelers",
                "activities",
                "vehicle_records",
                "realized_activity_records",
                "traveler_records"
            }:
                continue

            child_values = [
                v.get(key)
                for v in values
                if key in v
            ]

            averaged_value = average_nested_values(child_values)

            if averaged_value is not None:
                averaged[key] = averaged_value

        return averaged

    if all(isinstance(v, list) for v in values):
        lengths = [len(v) for v in values]

        if len(set(lengths)) != 1:
            return None

        if lengths[0] == 0:
            return []

        averaged_list = []

        for i in range(lengths[0]):
            item_values = [v[i] for v in values]
            averaged_item = average_nested_values(item_values)

            if averaged_item is not None:
                averaged_list.append(averaged_item)

        return averaged_list

    # Keep identical non-numeric values, such as rest_area_id
    if all(v == values[0] for v in values):
        return values[0]

    return None


def build_average_history(iteration_histories):
    if not iteration_histories:
        return []

    history_lengths = [len(history) for history in iteration_histories]

    # If convergence causes different run lengths, align histories from the end.
    # This preserves the final/converged analysis period better than aligning from day 0.
    min_length = min(history_lengths)

    if len(set(history_lengths)) != 1:
        print(
            "Warning: histories have different lengths due to convergence. "
            f"End-aligning and averaging the last {min_length} days. "
            f"Original lengths: {history_lengths}"
        )

    aligned_histories = [
        history[-min_length:]
        for history in iteration_histories
    ]

    averaged_history = []

    for day_idx in range(min_length):
        day_values = [
            history[day_idx]
            for history in aligned_histories
        ]

        averaged_day = average_nested_values(day_values)
        averaged_history.append(averaged_day)

    return averaged_history


def save_average_history(output_dir, average_history):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / "history_average.json"

    with open(output_path, "w") as f:
        json.dump(average_history, f, indent=4)

    print(f"Saved averaged history to: {output_path}")

def make_run_output_dir(run_id):
    RUNS_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = RUNS_DIR / f"{run_id}_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=True)

    return output_dir

def initialize_sd_model(rest_area_config, system_params, financial_strategy=None):
    sd = SDModel(params=system_params)

    financial_strategy = financial_strategy or {}

    initial_budget = float(
        financial_strategy.get(
            "initial_budget",
            rest_area_config.get("initial_budget", 0.0)
        )
    )

    sd.add_stock(
        name="Development_Operations_Maintenance_Budget",
        initial=initial_budget
    )

    sd.add_flow(
        name="Net_Public_Cashflow_To_Budget",
        source="net_public_cashflow",
        destination="Development_Operations_Maintenance_Budget",
        func=net_public_cashflow_to_budget_flow
    )

    return sd

def apply_run_level_system_overrides(system_params, run_config):
    system_params = copy.deepcopy(system_params)

    fuel_overrides = run_config.get("fuel_price_overrides", {})

    if fuel_overrides:
        system_params.setdefault("fuel", {})
        system_params["fuel"].update(fuel_overrides)

    system_params.setdefault("convergence", {})

    if "simulation_days" in run_config:
        system_params["convergence"]["analysis_days"] = int(
            run_config["simulation_days"]
        )

    if "max_warmup_days" in run_config:
        system_params["convergence"]["max_warmup_days"] = int(
            run_config["max_warmup_days"]
        )

    return system_params

def run_single_simulation(
    run_config,
    agent_sampling_params=None,
    activity_params=None,
    system_params=None,
    rest_areas=None,
    scenarios=None,
    parking_avail_lookup_df=None,
    show_progress=True
):
    if agent_sampling_params is None:
        agent_sampling_params = load_json(CONFIG_DIR / "agent_sampling_params.json")

    if activity_params is None:
        activity_params = load_json(CONFIG_DIR / "activity_params.json")

    if system_params is None:
        system_params = load_json(CONFIG_DIR / "system_params.json")

    if rest_areas is None:
        rest_areas = load_json(INPUT_DIR / "rest_areas.json")

    if scenarios is None:
        scenarios = load_json(INPUT_DIR / "scenarios.json")

    if parking_avail_lookup_df is None:
        parking_avail_lookup_df = pd.read_csv(CONFIG_DIR / "parking_avail_lookup_values.csv")

    rest_area_id = run_config["rest_area_id"]

    # In the new setup, this means post-convergence analysis days.
    simulation_days = int(run_config.get("simulation_days", 0))
    steps = simulation_days

    rest_area_context = copy.deepcopy(rest_areas[rest_area_id])
    rest_area_context["rest_area_id"] = rest_area_id

    system_params = apply_run_level_system_overrides(
        system_params=system_params,
        run_config=run_config
    )

    scenario_manager = ScenarioManager(
        scenario_definitions=scenarios,
        scenario_schedule=run_config.get("scenario_schedule", [])
    )

    capture_rate_model = CaptureRateModel(
        lookup_df=parking_avail_lookup_df,
        system_params=system_params
    )

    demand_generation_model = DemandGenerationModel(
        random_seed=run_config.get("random_seed")
    )

    entry_time_unsatisfied_model = EntryTimeAndUnsatisfiedDemandModel(
        random_seed=run_config.get("random_seed")
    )

    abm_model = ABMModel(
        agent_sampling_params=agent_sampling_params,
        activity_params=activity_params,
        system_params=system_params,
        random_seed=run_config.get("random_seed")
    )

    financial_strategy = copy.deepcopy(
        run_config.get("financial_strategy", {})
    )

    analysis_days = int(
        system_params.get("convergence", {}).get("analysis_days", simulation_days)
    )

    sd_model = initialize_sd_model(
        rest_area_config=rest_area_context,
        system_params=system_params,
        financial_strategy=financial_strategy
    )

    public_finance_model = PublicFinanceModel(
        financial_strategy=financial_strategy,
        system_params=system_params,
        analysis_days=analysis_days
    )

    engine = SimulationEngine(
        rest_area_context=rest_area_context,
        scenario_manager=scenario_manager,
        capture_rate_model=capture_rate_model,
        demand_generation_model=demand_generation_model,
        entry_time_unsatisfied_model=entry_time_unsatisfied_model,
        abm_model=abm_model,
        sd_model=sd_model,
        public_finance_model=public_finance_model,
        output_options=run_config.get("output_options"),
        system_params=system_params
    )

    return engine.run(steps=steps,show_progress=show_progress)


def make_iteration_run_config(base_run_config, iteration):
    run_config = copy.deepcopy(base_run_config)

    base_seed = base_run_config.get("random_seed")
    run_config["iteration"] = iteration

    if base_seed is not None:
        run_config["random_seed"] = base_seed + iteration - 1

    return run_config


def run_all_from_plan(run_plan):
    RUNS_DIR.mkdir(parents=True, exist_ok=True)

    for base_run_config in run_plan["runs"]:
        run_id = base_run_config["run_id"]
        n_iterations = base_run_config.get("n_iterations", 1)

        output_dir = make_run_output_dir(run_id)

        save_run_config(
            output_dir=output_dir,
            run_config=base_run_config
        )

        print(f"\nStarting run: {run_id}")
        print(f"Output folder: {output_dir}")
        print(f"Iterations: {n_iterations}")

        iteration_histories = []

        for iteration in range(1, n_iterations + 1):
            iteration_run_config = make_iteration_run_config(
                base_run_config=base_run_config,
                iteration=iteration
            )

            print(
                f"Running {run_id} iteration {iteration}/{n_iterations} "
                f"with seed {iteration_run_config.get('random_seed')}"
            )

            history = run_single_simulation(iteration_run_config)

            iteration_histories.append(history)

            save_iteration_history(
                output_dir=output_dir,
                history=history,
                iteration=iteration
            )

        average_history = build_average_history(iteration_histories)

        save_average_history(
            output_dir=output_dir,
            average_history=average_history
        )

def main():
    run_plan = load_json(INPUT_DIR / "run_plan.json")
    run_all_from_plan(run_plan)


if __name__ == "__main__":
    main()