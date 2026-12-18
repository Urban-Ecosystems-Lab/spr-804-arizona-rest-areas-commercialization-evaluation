# demand/serviceQ_model.py

import numpy as np


class ServiceQModel:
    def __init__(self, lookup_df):
        self.lookup_df = lookup_df.copy()
        self.validate_lookup()

    def validate_lookup(self):
        required_cols = {
            "RestArea_Direction",
            "Parking_Availability",
            "log_truck_parking_pressure",
            "ServiceQ_hat"
        }

        missing = required_cols - set(self.lookup_df.columns)

        if missing:
            raise ValueError(f"ServiceQ lookup table is missing columns: {missing}")

    def compute(self, facility_context, sd_state=None):
        parking_availability = self.compute_current_parking_availability(
            facility_context
        )

        log_truck_parking_pressure = self.compute_log_truck_parking_pressure(
            facility_context
        )

        base_serviceQ = self.lookup_serviceQ(
            rest_area_id=facility_context["rest_area_id"],
            facility_id=facility_context["facility_id"],
            parking_availability=parking_availability,
            log_truck_parking_pressure=log_truck_parking_pressure
        )

        adjustment = 0.0
        if sd_state is not None:
            adjustment = sd_state.get("ServiceQ_Adjustment", 0.0)

        return base_serviceQ + adjustment

    def lookup_serviceQ(
        self,
        rest_area_id,
        facility_id,
        parking_availability,
        log_truck_parking_pressure
    ):
        rest_area_direction = f"{rest_area_id}_{facility_id}"

        facility_df = self.lookup_df[
            self.lookup_df["RestArea_Direction"] == rest_area_direction
        ]

        if facility_df.empty:
            raise ValueError(
                f"No ServiceQ lookup values found for RestArea_Direction={rest_area_direction}"
            )

        closest_parking_availability = self.find_closest_value(
            values=facility_df["Parking_Availability"],
            target=parking_availability
        )

        availability_df = facility_df[
            facility_df["Parking_Availability"] == closest_parking_availability
        ]

        closest_log_pressure = self.find_closest_value(
            values=availability_df["log_truck_parking_pressure"],
            target=log_truck_parking_pressure
        )

        matched_df = availability_df[
            availability_df["log_truck_parking_pressure"] == closest_log_pressure
        ]

        if matched_df.empty:
            raise ValueError(
                f"No ServiceQ value found for "
                f"RestArea_Direction={rest_area_direction}, "
                f"Parking_Availability={closest_parking_availability}, "
                f"log_truck_parking_pressure={closest_log_pressure}"
            )

        return float(matched_df.iloc[0]["ServiceQ_hat"])

    def find_closest_value(self, values, target):
        values = np.asarray(values, dtype=float)
        return values[np.argmin(np.abs(values - target))]

    def compute_truck_parking_pressure(self, facility_context):
        truck_share = facility_context["truck_share"]
        total_volume = facility_context["total_volume"]
        truck_parking_spaces = facility_context["truck_parking_spaces"]

        if truck_parking_spaces <= 0:
            return 0.0

        return truck_share * total_volume / truck_parking_spaces

    def compute_log_truck_parking_pressure(self, facility_context):
        pressure = self.compute_truck_parking_pressure(facility_context)

        if pressure is None:
            return None

        return float(np.log1p(pressure))

    def compute_current_parking_availability(self, facility_context):
        initial_availability = facility_context["initial_parking_availability"]

        initial_util = facility_context.get("initial_parking_utilization")
        current_util = facility_context.get("current_parking_utilization")

        if initial_util is None or current_util is None:
            return float(np.clip(initial_availability, -1.0, 1.0))

        if initial_util <= 1e-6:
            utilization_change = 0.0
        else:
            utilization_change = (current_util - initial_util) / initial_util

        current_availability = initial_availability - utilization_change

        return float(np.clip(current_availability, -1.0, 1.0))