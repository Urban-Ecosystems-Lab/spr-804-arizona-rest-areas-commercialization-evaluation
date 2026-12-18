# demand/capture_rate.py

import numpy as np
from scipy.stats import norm


class CaptureRateModel:
    def __init__(self, lookup_df, system_params=None):
        self.lookup_df = lookup_df.copy()
        self.system_params = system_params or {}
        self.validate_lookup()

    def validate_lookup(self):
        required_cols = {
            "truck_space_avail_over_0",
            "Car_Parking_Spaces_Avail",
            "Perceived_Parking_Avail_hat"
        }

        missing = required_cols - set(self.lookup_df.columns)

        if missing:
            raise ValueError(
                f"Perceived-parking lookup table is missing columns: {missing}"
            )

    def compute(self, facility_context):
        lookup_inputs = self.compute_lookup_inputs(
            facility_context=facility_context
        )

        matched_row = self.lookup_row(
            lookup_inputs=lookup_inputs
        )

        perceived_parking_avail = float(
            matched_row["Perceived_Parking_Avail_hat"]
        )

        baseline_perceived_parking_avail = self.compute_baseline_perceived_parking_avail(
            facility_context=facility_context
        )

        capture_rate_result = self.compute_capture_rate_from_baseline(
            facility_context=facility_context,
            perceived_parking_avail=perceived_parking_avail,
            baseline_perceived_parking_avail=baseline_perceived_parking_avail
        )

        raw_capture_rate = capture_rate_result["base_capture_rate_after_model_update"]

        capture_rate_adjustment = float(
            facility_context.get("capture_rate_adjustment", 1.0)
        )

        adjusted_capture_rate = float(
            np.clip(raw_capture_rate * capture_rate_adjustment, 0.0, 1.0)
        )

        total_volume = float(facility_context["total_volume"])
        captured_vehicles = adjusted_capture_rate * total_volume

        return {
            "lookup_inputs": lookup_inputs,

            "perceived_parking_avail": perceived_parking_avail,
            "baseline_perceived_parking_avail": baseline_perceived_parking_avail,
            "perceived_parking_avail_change": (
                perceived_parking_avail - baseline_perceived_parking_avail
            ),

            "baseline_capture_rate": float(facility_context["baseline_capture_rate"]),

            "baseline_linear_score": capture_rate_result["baseline_linear_score"],
            "delta_linear_score": capture_rate_result["delta_linear_score"],
            "current_linear_score": capture_rate_result["current_linear_score"],

            "raw_capture_rate": float(raw_capture_rate),
            "base_capture_rate_after_model_update": float(raw_capture_rate),

            "capture_rate_adjustment": capture_rate_adjustment,
            "capture_rate": adjusted_capture_rate,

            "captured_vehicles": float(captured_vehicles),

            # Compatibility with demand_generation.py
            "base_captured_vehicles_after_model_update": float(captured_vehicles)
        }

    def compute_lookup_inputs(self, facility_context):
        self.validate_facility_context(facility_context)

        truck_parking_spaces_avail = self.compute_current_truck_parking_spaces_avail(
            facility_context=facility_context
        )

        car_parking_spaces_avail = self.compute_current_car_parking_spaces_avail(
            facility_context=facility_context
        )

        truck_space_avail_over_0 = self.compute_truck_space_avail_over_0(
            truck_parking_spaces_avail
        )

        return {
            "truck_space_avail_over_0": float(truck_space_avail_over_0),
            "Car_Parking_Spaces_Avail": float(car_parking_spaces_avail)
        }

    def validate_facility_context(self, facility_context):
        required_fields = {
            "total_volume",
            "baseline_capture_rate",
            "truck_parking_spaces_availability",
            "car_parking_spaces_availability"
        }

        missing = required_fields - set(facility_context.keys())

        if missing:
            raise ValueError(
                f"Facility context is missing fields required for "
                f"capture-rate model: {missing}"
            )

    def compute_capture_rate_from_baseline(
        self,
        facility_context,
        perceived_parking_avail,
        baseline_perceived_parking_avail
    ):
        coefficients = self.get_capture_rate_coefficients()

        baseline_capture_rate = float(facility_context["baseline_capture_rate"])

        baseline_linear_score = float(
            norm.ppf(np.clip(baseline_capture_rate, 1e-6, 1 - 1e-6))
        )

        perceived_parking_avail_change = (
            float(perceived_parking_avail)
            - float(baseline_perceived_parking_avail)
        )

        current_tc_0_5mi = float(facility_context.get("tc_0_5mi", 0))
        baseline_tc_0_5mi = float(
            facility_context.get("baseline_tc_0_5mi", current_tc_0_5mi)
        )

        current_tpas = float(facility_context.get("TPAS", 0))
        baseline_tpas = float(
            facility_context.get("baseline_TPAS", current_tpas)
        )

        delta_linear_score = (
            coefficients.get("Perceived_Parking_Avail", 0.0)
            * perceived_parking_avail_change
            + coefficients.get("tc_0_5mi", 0.0)
            * (current_tc_0_5mi - baseline_tc_0_5mi)
            + coefficients.get("TPAS", 0.0)
            * (current_tpas - baseline_tpas)
        )

        current_linear_score = baseline_linear_score + delta_linear_score

        base_capture_rate = float(
            norm.cdf(current_linear_score)
        )

        base_capture_rate = float(
            np.clip(base_capture_rate, 0.0, 1.0)
        )

        return {
            "baseline_linear_score": float(baseline_linear_score),
            "delta_linear_score": float(delta_linear_score),
            "current_linear_score": float(current_linear_score),
            "base_capture_rate_after_model_update": float(base_capture_rate)
        }

    def get_capture_rate_coefficients(self):
        default_coefficients = {
            "Perceived_Parking_Avail": 1.0,
            "tc_0_5mi": -0.17,
            "TPAS": 0.22
        }

        return (
            self.system_params
            .get("capture_rate_model", {})
            .get("coefficients", default_coefficients)
        )

    def compute_baseline_perceived_parking_avail(self, facility_context):
        if "baseline_perceived_parking_avail" in facility_context:
            return float(facility_context["baseline_perceived_parking_avail"])

        baseline_truck_availability = float(
            facility_context["truck_parking_spaces_availability"]
        )

        baseline_car_availability = float(
            facility_context["car_parking_spaces_availability"]
        )

        baseline_lookup_inputs = {
            "truck_space_avail_over_0": float(
                self.compute_truck_space_avail_over_0(baseline_truck_availability)
            ),
            "Car_Parking_Spaces_Avail": float(baseline_car_availability)
        }

        baseline_row = self.lookup_row(
            lookup_inputs=baseline_lookup_inputs
        )

        return float(baseline_row["Perceived_Parking_Avail_hat"])

    def compute_current_truck_parking_spaces_avail(self, facility_context):
        if "current_truck_parking_spaces_availability" in facility_context:
            return float(facility_context["current_truck_parking_spaces_availability"])

        return float(facility_context["truck_parking_spaces_availability"])

    def compute_current_car_parking_spaces_avail(self, facility_context):
        if "current_car_parking_spaces_availability" in facility_context:
            return float(facility_context["current_car_parking_spaces_availability"])

        return float(facility_context["car_parking_spaces_availability"])

    def compute_truck_space_avail_over_0(self, truck_parking_spaces_avail):
        truck_parking_spaces_avail = float(truck_parking_spaces_avail)
        return truck_parking_spaces_avail * float(truck_parking_spaces_avail > 0)

    def lookup_row(self, lookup_inputs):
        scored_df = self.lookup_df.copy()
        scored_df["_distance"] = 0.0

        for col, target_value in lookup_inputs.items():
            if col not in scored_df.columns:
                raise ValueError(f"Lookup column missing from table: {col}")

            values = scored_df[col].astype(float)
            target_value = float(target_value)

            col_range = values.max() - values.min()

            if col_range <= 1e-9:
                normalized_diff = values - target_value
            else:
                normalized_diff = (values - target_value) / col_range

            scored_df["_distance"] += normalized_diff ** 2

        matched_row = scored_df.loc[
            scored_df["_distance"].idxmin()
        ].drop(labels=["_distance"])

        return matched_row