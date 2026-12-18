# abm/population_generation.py

import copy
import numpy as np


class PopulationGenerationModel:
    def __init__(self, agent_sampling_params, random_seed=None):
        self.params = agent_sampling_params["modal_split"]
        self.rng = np.random.default_rng(random_seed)

        self.occupancy_values = np.array(
            self.params["passenger_vehicle_occupancy"]["values"]
        )

        self.occupancy_probs = np.array(
            self.params["passenger_vehicle_occupancy"]["probabilities"]
        )

        self.validate_params()

    def validate_params(self):
        if len(self.occupancy_values) != len(self.occupancy_probs):
            raise ValueError(
                "Occupancy values and probabilities must have the same length."
            )

        if not np.isclose(self.occupancy_probs.sum(), 1.0):
            raise ValueError(
                "Passenger vehicle occupancy probabilities must sum to 1."
            )

    def generate(self, demand_framework_output):
        """
        Generates vehicle and traveler records from vehicle-level demand records.

        Expected input:
            demand_framework_output["vehicle_demand_records"]

        Each vehicle demand record should already contain:
            - vehicle_id
            - agent_type
            - demand_segment
            - source
            - required_activities
            - entry_time
        """

        vehicle_demand_records = demand_framework_output["vehicle_demand_records"]

        traveler_records = []
        vehicle_records = []

        counters = {
            "passenger_vehicle": 0,
            "truck_vehicle": 0,
            "passenger_traveler": 0,
            "truck_traveler": 0
        }

        for vehicle_demand_record in vehicle_demand_records:
            self.add_vehicle_from_demand_record(
                traveler_records=traveler_records,
                vehicle_records=vehicle_records,
                counters=counters,
                vehicle_demand_record=vehicle_demand_record
            )

        return {
            "n_passenger_vehicles": counters["passenger_vehicle"],
            "n_truck_vehicles": counters["truck_vehicle"],
            "n_passenger_people": counters["passenger_traveler"],
            "n_trucker_people": counters["truck_traveler"],
            "vehicle_records": vehicle_records,
            "traveler_records": traveler_records,
            "demand_summary": demand_framework_output
        }

    def add_vehicle_from_demand_record(
        self,
        traveler_records,
        vehicle_records,
        counters,
        vehicle_demand_record
    ):
        agent_type = vehicle_demand_record["agent_type"]

        if "entry_time" not in vehicle_demand_record:
            raise KeyError(
                "vehicle_demand_record is missing 'entry_time'. "
                "Entry time should be assigned before population generation."
            )

        if agent_type == "passenger":
            occupancy = int(
                self.rng.choice(
                    self.occupancy_values,
                    p=self.occupancy_probs
                )
            )
        elif agent_type == "truck":
            occupancy = 1
        else:
            raise ValueError(f"Unknown agent_type: {agent_type}")

        vehicle_id = self.create_vehicle_id(
            counters=counters,
            agent_type=agent_type,
            demand_source=vehicle_demand_record.get("source", "unknown")
        )

        entry_time = float(vehicle_demand_record["entry_time"])

        required_activities = copy.deepcopy(
            vehicle_demand_record.get("required_activities", [])
        )

        unsatisfied_adjustment_fields = {
            "removed_by_unsatisfied_adjustment": bool(
                vehicle_demand_record.get("removed_by_unsatisfied_adjustment", False)
            ),
            "shifted_by_unsatisfied_adjustment": bool(
                vehicle_demand_record.get("shifted_by_unsatisfied_adjustment", False)
            ),
            "unsatisfied_adjustment_rate": float(
                vehicle_demand_record.get("unsatisfied_adjustment_rate", 0.0)
            ),
            "unsatisfied_adjustment_time_bin": vehicle_demand_record.get(
                "unsatisfied_adjustment_time_bin"
            ),
            "unsatisfied_memory_count": float(
                vehicle_demand_record.get("unsatisfied_memory_count", 0.0)
            ),
            "original_entry_time": vehicle_demand_record.get("original_entry_time"),
            "original_time_bin": vehicle_demand_record.get("original_time_bin"),
            "shifted_time_bin": vehicle_demand_record.get("shifted_time_bin"),
            "entry_time_shift_minutes": float(
                vehicle_demand_record.get("entry_time_shift_minutes", 0.0)
            )
        }

        vehicle_record = {
            "vehicle_id": vehicle_id,
            "demand_vehicle_id": vehicle_demand_record.get("demand_vehicle_id"),
            "agent_type": agent_type,
            "occupancy": int(occupancy),
            "entry_time": entry_time,
            "demand_segment": vehicle_demand_record.get("demand_segment"),
            "demand_source": vehicle_demand_record.get("source"),
            "required_activities": required_activities,
            "scenario_id": vehicle_demand_record.get("scenario_id"),
            "base_bonus": vehicle_demand_record.get("base_bonus"),
            "scenario_effect_multiplier": vehicle_demand_record.get(
                "scenario_effect_multiplier"
            ),
            "adjusted_bonus": vehicle_demand_record.get("adjusted_bonus")
        }

        vehicle_record.update(unsatisfied_adjustment_fields)

        vehicle_records.append(vehicle_record)

        for _ in range(occupancy):
            traveler_id = self.create_traveler_id(
                counters=counters,
                agent_type=agent_type
            )

            traveler_record = {
                "traveler_id": traveler_id,
                "vehicle_id": vehicle_id,
                "demand_vehicle_id": vehicle_demand_record.get("demand_vehicle_id"),
                "agent_type": agent_type,
                "entry_time": entry_time,
                "demand_segment": vehicle_demand_record.get("demand_segment"),
                "demand_source": vehicle_demand_record.get("source"),
                "required_activities": copy.deepcopy(required_activities),
                "scenario_id": vehicle_demand_record.get("scenario_id")
            }

            traveler_record.update(unsatisfied_adjustment_fields)

            traveler_records.append(traveler_record)

    def create_vehicle_id(self, counters, agent_type, demand_source):
        if agent_type == "passenger":
            idx = counters["passenger_vehicle"]
            counters["passenger_vehicle"] += 1
            return f"passenger_vehicle_{demand_source}_{idx}"

        if agent_type == "truck":
            idx = counters["truck_vehicle"]
            counters["truck_vehicle"] += 1
            return f"truck_vehicle_{demand_source}_{idx}"

        raise ValueError(f"Unknown agent_type: {agent_type}")

    def create_traveler_id(self, counters, agent_type):
        if agent_type == "passenger":
            idx = counters["passenger_traveler"]
            counters["passenger_traveler"] += 1
            return f"passenger_{idx}"

        if agent_type == "truck":
            idx = counters["truck_traveler"]
            counters["truck_traveler"] += 1
            return f"truck_{idx}"

        raise ValueError(f"Unknown agent_type: {agent_type}")