# demand/capture_rate.py

import numpy as np
from scipy.stats import norm


class CaptureRateModel:
    def __init__(self, system_params):
        self.params = system_params["capture_rate_model"]

    def compute(self, facility_context):
        baseline_capture_rate = facility_context["baseline_capture_rate"]

        current_serviceq = facility_context["serviceQ"]
        initial_serviceq = facility_context["initial_serviceQ"]

        current_tc_0_5mi = facility_context.get("tc_0_5mi", 0)
        baseline_tc_0_5mi = facility_context.get(
            "baseline_tc_0_5mi",
            current_tc_0_5mi
        )

        baseline_linear_score = norm.ppf(
            np.clip(baseline_capture_rate, 1e-6, 1 - 1e-6)
        )

        delta_linear_score = (
            self.params["serviceq_coeff"] * (current_serviceq - initial_serviceq)
            + self.params["tc_0_5mi_coeff"] * (current_tc_0_5mi - baseline_tc_0_5mi)
        )

        current_linear_score = baseline_linear_score + delta_linear_score
        base_capture_rate = norm.cdf(current_linear_score)
        base_capture_rate = float(np.clip(base_capture_rate, 0.0, 1.0))

        base_captured_vehicles = (
            base_capture_rate * facility_context["total_volume"]
        )

        return {
            "baseline_capture_rate": float(baseline_capture_rate),
            "base_capture_rate_after_model_update": float(base_capture_rate),
            "base_captured_vehicles_after_model_update": float(base_captured_vehicles),
            "serviceQ": float(current_serviceq),
            "initial_serviceQ": float(initial_serviceq),
            "delta_linear_score": float(delta_linear_score)
        }