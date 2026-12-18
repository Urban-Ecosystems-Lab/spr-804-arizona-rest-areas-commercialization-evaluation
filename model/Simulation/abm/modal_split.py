# abm/modal_split.py

import numpy as np


class ModalSplitModel:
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
        if not np.isclose(self.occupancy_probs.sum(), 1.0):
            raise ValueError("Passenger vehicle occupancy probabilities must sum to 1.")

        if len(self.occupancy_values) != len(self.occupancy_probs):
            raise ValueError("Occupancy values and probabilities must have the same length.")

    def split(self, total_vehicles, facility_context):
        total_vehicles = max(0, int(round(total_vehicles)))

        passenger_vehicle_ratio = facility_context.get("passenger_vehicle_ratio", 0.7)
        passenger_vehicle_ratio = min(max(passenger_vehicle_ratio, 0.0), 1.0)

        n_passenger_vehicles = int(round(total_vehicles * passenger_vehicle_ratio))
        n_truck_vehicles = total_vehicles - n_passenger_vehicles

        traveler_records = []

        passenger_records = self.create_passenger_records(n_passenger_vehicles)
        trucker_records = self.create_trucker_records(n_truck_vehicles)

        traveler_records.extend(passenger_records)
        traveler_records.extend(trucker_records)

        return {
            "n_passenger_vehicles": n_passenger_vehicles,
            "n_truck_vehicles": n_truck_vehicles,
            "n_passenger_people": len(passenger_records),
            "n_trucker_people": len(trucker_records),
            "traveler_records": traveler_records
        }

    def create_passenger_records(self, n_passenger_vehicles):
        records = []

        if n_passenger_vehicles <= 0:
            return records

        occupancies = self.rng.choice(
            self.occupancy_values,
            size=n_passenger_vehicles,
            p=self.occupancy_probs
        )

        traveler_idx = 0

        for vehicle_idx, occupancy in enumerate(occupancies):
            vehicle_id = f"passenger_vehicle_{vehicle_idx}"

            for _ in range(int(occupancy)):
                records.append({
                    "traveler_id": f"passenger_{traveler_idx}",
                    "vehicle_id": vehicle_id,
                    "agent_type": "passenger"
                })
                traveler_idx += 1

        return records

    def create_trucker_records(self, n_truck_vehicles):
        records = []

        if n_truck_vehicles <= 0:
            return records

        for vehicle_idx in range(n_truck_vehicles):
            records.append({
                "traveler_id": f"truck_{vehicle_idx}",
                "vehicle_id": f"truck_vehicle_{vehicle_idx}",
                "agent_type": "truck"
            })

        return records