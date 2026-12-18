# demand/demand_generation.py

import numpy as np


class DemandGenerationModel:
    def __init__(self, random_seed=None):
        self.rng = np.random.default_rng(random_seed)

    def compute(self, capture_rate_output, facility_context):
        baseline_by_type = self.compute_baseline_vehicles_by_type(
            capture_rate_output=capture_rate_output,
            facility_context=facility_context
        )

        induced_demand = self.compute_induced_demand(
            baseline_by_type=baseline_by_type,
            facility_context=facility_context
        )

        total_by_type = self.compute_total_by_type(
            baseline_by_type=baseline_by_type,
            induced_demand=induced_demand
        )

        return {
            "baseline_vehicles_by_type": baseline_by_type,
            "induced_vehicles": induced_demand,
            "total_vehicles_by_type": total_by_type
        }

    def compute_baseline_vehicles_by_type(self, capture_rate_output, facility_context):
        baseline_captured_vehicles = capture_rate_output[
            "base_captured_vehicles_after_model_update"
        ]

        passenger_vehicle_ratio = facility_context.get("passenger_vehicle_ratio", 0.7)
        passenger_vehicle_ratio = float(np.clip(passenger_vehicle_ratio, 0.0, 1.0))

        truck_vehicle_ratio = 1.0 - passenger_vehicle_ratio

        passenger_vehicles = baseline_captured_vehicles * passenger_vehicle_ratio
        truck_vehicles = baseline_captured_vehicles * truck_vehicle_ratio

        return {
            "passenger": int(round(passenger_vehicles)),
            "truck": int(round(truck_vehicles))
        }

    def compute_induced_demand(self, baseline_by_type, facility_context):
        induced = []

        for bonus in facility_context.get("capture_rate_bonuses", []):
            agent_type = bonus["agent_type"]

            if agent_type not in baseline_by_type:
                raise ValueError(f"Unknown agent_type in capture-rate bonus: {agent_type}")

            base_vehicle_count = baseline_by_type[agent_type]
            adjusted_bonus = float(bonus["adjusted_bonus"])

            induced_vehicles = int(round(base_vehicle_count * adjusted_bonus))

            if induced_vehicles <= 0:
                continue

            induced.append({
                "source": bonus["source"],
                "agent_type": agent_type,
                "vehicles": induced_vehicles,
                "required_activities": bonus.get("required_activities", []),
                "scenario_id": bonus.get("scenario_id"),
                "base_bonus": bonus.get("base_bonus"),
                "scenario_effect_multiplier": bonus.get("scenario_effect_multiplier"),
                "adjusted_bonus": adjusted_bonus
            })

        return induced

    def compute_total_by_type(self, baseline_by_type, induced_demand):
        total_by_type = dict(baseline_by_type)

        for item in induced_demand:
            agent_type = item["agent_type"]
            total_by_type[agent_type] = (
                total_by_type.get(agent_type, 0) + int(item["vehicles"])
            )

        return total_by_type