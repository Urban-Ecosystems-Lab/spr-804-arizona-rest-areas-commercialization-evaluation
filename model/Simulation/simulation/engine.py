# simulation/engine.py

import numpy as np
from tqdm import tqdm


class SimulationEngine:
    def __init__(
        self,
        rest_area_context,
        scenario_manager,
        capture_rate_model,
        demand_generation_model,
        entry_time_unsatisfied_model,
        abm_model,
        sd_model,
        public_finance_model,
        output_options=None,
        random_seed=None,
        system_params=None
    ):
        self.rest_area_context = rest_area_context
        self.scenario_manager = scenario_manager
        self.capture_rate_model = capture_rate_model
        self.demand_generation_model = demand_generation_model
        self.entry_time_unsatisfied_model = entry_time_unsatisfied_model
        self.abm_model = abm_model
        self.sd_model = sd_model
        self.public_finance_model = public_finance_model
        self.system_params = system_params or {}

        self.unsatisfied_memory_params = self.system_params.get(
            "unsatisfied_memory",
            {}
        )

        self.convergence_params = self.system_params.get(
            "convergence",
            {}
        )

        self.output_options = output_options or {
            "include_travelers": False,
            "include_activities": False,
            "include_planned_activities": False,
            "include_traffic": False,
            "include_activity_load": False,
            "include_demand_generation": True,
            "include_entry_time_unsatisfied_demand": True,
            "include_population_generation": True,
            "include_population_generation_traveler_records": False,
            "include_population_generation_vehicle_records": False
        }

    def run(self, steps, show_progress=True):
        self.initialize_baseline_values()
        history = []

        convergence_enabled = bool(
            self.convergence_params.get("enabled", False)
        )

        if convergence_enabled:
            max_warmup_days = int(
                self.convergence_params.get("max_warmup_days", steps)
            )

            analysis_days = int(
                self.convergence_params.get("analysis_days", 0)
            )

            max_warmup_days = max(1, max_warmup_days)
            analysis_days = max(0, analysis_days)

            max_steps = max_warmup_days + analysis_days
        else:
            max_warmup_days = int(steps)
            analysis_days = 0
            max_steps = int(steps)

        max_steps = max(1, max_steps)

        stability_window_days = int(
            self.convergence_params.get("stability_window_days", 3)
        )

        lost_rate_absolute_tolerance = float(
            self.convergence_params.get("lost_rate_absolute_tolerance", 0.01)
        )

        lost_rate_relative_tolerance = float(
            self.convergence_params.get("lost_rate_relative_tolerance", 0.30)
        )

        lost_rate_stability_epsilon = float(
            self.convergence_params.get("lost_rate_stability_epsilon", 0.01)
        )

        truck_lost_rate_convergence_threshold = float(
            self.convergence_params.get(
                "truck_lost_rate_convergence_threshold",
                1.0
            )
        )

        truck_lost_rate_convergence_threshold = float(
            np.clip(truck_lost_rate_convergence_threshold, 0.0, 1.0)
        )

        consecutive_required = int(
            self.convergence_params.get("consecutive_converged_days", 1)
        )

        latest_scenario_start_day = self.get_latest_scenario_start_day()

        consecutive_converged_days = 0
        converged = False
        convergence_day = None
        analysis_start_day = None
        total_run_days = None
        lost_rate_history = []

        with tqdm(
            total=max_steps,
            desc="Running simulation",
            disable=not show_progress
        ) as pbar:
            for t in range(max_steps):

                self.rest_area_context = self.scenario_manager.apply_scenarios(
                    time_step=t,
                    rest_area_context=self.rest_area_context
                )
                
                facility_outputs = {}
                total_daily_people = 0
                total_daily_vehicles = 0

                total_consumer_spending = 0.0
                total_fuel_consumer_spending = 0.0
                total_nonfuel_consumer_spending = 0.0

                total_gasoline_gallons = 0.0
                total_diesel_gallons = 0.0
                total_fuel_gallons = 0.0

                for facility_id, facility_context in self.rest_area_context["facilities"].items():
                    facility_context["facility_id"] = facility_id
                    facility_context["rest_area_id"] = self.rest_area_context["rest_area_id"]

                    capture_output = self.capture_rate_model.compute(
                        facility_context=facility_context
                    )

                    facility_context["perceived_parking_avail"] = capture_output[
                        "perceived_parking_avail"
                    ]

                    facility_context["capture_rate"] = capture_output["capture_rate"]

                    demand_generation_output = self.demand_generation_model.compute(
                        capture_rate_output=capture_output,
                        facility_context=facility_context
                    )

                    entry_time_unsatisfied_output = self.entry_time_unsatisfied_model.compute(
                        demand_output=demand_generation_output,
                        facility_context=facility_context
                    )

                    demand_framework_output = {
                        "capture_rate": capture_output,
                        "demand_generation": demand_generation_output,
                        "entry_time_unsatisfied_demand": entry_time_unsatisfied_output,
                        "vehicle_demand_records": entry_time_unsatisfied_output[
                            "vehicle_demand_records"
                        ],
                        "unsatisfied_removed_vehicles": entry_time_unsatisfied_output[
                            "unsatisfied_removed_vehicles"
                        ],
                        "summary": {
                            "demand_generation": demand_generation_output.get(
                                "total_vehicles_by_type",
                                {}
                            ),
                            "entry_time_unsatisfied_demand": entry_time_unsatisfied_output[
                                "summary"
                            ]
                        }
                    }

                    abm_output = self.abm_model.step(
                        demand_framework_output=demand_framework_output,
                        facility_context=facility_context
                    )

                    self.update_parking_utilization_state(
                        facility_context=facility_context,
                        traffic_output=abm_output["traffic"]
                    )

                    self.update_unsatisfied_demand_state(
                        facility_context=facility_context,
                        traffic_output=abm_output["traffic"]
                    )

                    self.update_carryover_state(
                        facility_context=facility_context,
                        abm_output=abm_output
                    )

                    facility_outputs[facility_id] = {
                        "capture": capture_output,
                        "demand_framework": self.filter_demand_framework_output_for_history(
                            demand_framework_output
                        ),
                        "abm": self.filter_abm_output_for_history(abm_output),
                        "carryover_state": {
                            "parking_records": len(
                                facility_context.get("carryover_parking_records", [])
                            ),
                            "activity_records": len(
                                facility_context.get("carryover_activity_records", [])
                            )
                        },
                        "unsatisfied_memory_state": {
                            "passenger": dict(
                                facility_context.get(
                                    "passenger_unsatisfied_time_bin_profile",
                                    {}
                                )
                            ),
                            "truck": dict(
                                facility_context.get(
                                    "truck_unsatisfied_time_bin_profile",
                                    {}
                                )
                            ),
                            "remove_fraction": float(
                                facility_context.get("unsatisfied_remove_fraction", 1.0)
                            ),
                            "shift_fraction": float(
                                1.0 - facility_context.get("unsatisfied_remove_fraction", 1.0)
                            ),
                            "shift_max_bins": int(
                                facility_context.get("unsatisfied_shift_max_bins", 0)
                            ),
                            "shift_loss_rate_threshold": float(
                                facility_context.get("unsatisfied_shift_loss_rate_threshold", 0.03)
                            ),
                            "min_eligible_shift_bins": int(
                                facility_context.get("unsatisfied_min_eligible_shift_bins", 1)
                            ),
                            "min_lost_count_to_update_memory": float(
                                facility_context.get("min_lost_count_to_update_memory", 0.0)
                            ),
                            "parking_queue_max_wait_minutes": float(
                                facility_context.get("parking_queue_max_wait_minutes", 0.0)
                            )
                        }
                    }

                    total_daily_people += (
                        abm_output["summary"]["n_passenger_people"]
                        + abm_output["summary"]["n_trucker_people"]
                    )

                    total_daily_vehicles += (
                        abm_output["summary"]["n_passenger_vehicles"]
                        + abm_output["summary"]["n_truck_vehicles"]
                    )

                    summary = abm_output["summary"]

                    total_consumer_spending += summary.get(
                        "total_consumer_spending",
                        0.0
                    )

                    total_fuel_consumer_spending += summary.get(
                        "total_fuel_consumer_spending",
                        0.0
                    )

                    total_nonfuel_consumer_spending += summary.get(
                        "total_nonfuel_consumer_spending",
                        0.0
                    )

                    total_gasoline_gallons += summary.get(
                        "total_gasoline_gallons",
                        0.0
                    )

                    total_diesel_gallons += summary.get(
                        "total_diesel_gallons",
                        0.0
                    )

                    total_fuel_gallons += summary.get(
                        "total_fuel_gallons",
                        0.0
                    )

                if "initial_daily_people" not in self.rest_area_context:
                    self.rest_area_context["initial_daily_people"] = total_daily_people

                finance_output = self.public_finance_model.compute(
                    total_consumer_spending=total_consumer_spending,
                    total_fuel_consumer_spending=total_fuel_consumer_spending,
                    total_nonfuel_consumer_spending=total_nonfuel_consumer_spending,
                    total_gasoline_gallons=total_gasoline_gallons,
                    total_diesel_gallons=total_diesel_gallons,
                    total_fuel_gallons=total_fuel_gallons,
                    rest_area_context=self.rest_area_context
                )

                public_revenue = float(finance_output.get("total_public_revenue", 0.0))
                public_cost = float(finance_output.get("total_public_cost", 0.0))
                net_public_cashflow = float(
                    finance_output.get(
                        "net_public_cashflow",
                        public_revenue - public_cost
                    )
                )

                state_revenue = public_revenue

                sd_inputs = {
                    "total_daily_people": total_daily_people,
                    "initial_daily_people": self.rest_area_context.get(
                        "initial_daily_people",
                        total_daily_people
                    ),

                    "total_consumer_spending": total_consumer_spending,
                    "total_fuel_consumer_spending": total_fuel_consumer_spending,
                    "total_nonfuel_consumer_spending": total_nonfuel_consumer_spending,

                    "total_gasoline_gallons": total_gasoline_gallons,
                    "total_diesel_gallons": total_diesel_gallons,
                    "total_fuel_gallons": total_fuel_gallons,

                    # Public finance values
                    "public_revenue": public_revenue,
                    "public_cost": public_cost,
                    "net_public_cashflow": net_public_cashflow,

                    # Backward-compatible alias
                    "state_revenue": state_revenue,

                    # Revenue details
                    "fuel_public_revenue": finance_output.get("fuel_public_revenue", 0.0),
                    "nonfuel_public_revenue": finance_output.get("nonfuel_public_revenue", 0.0),
                    "sponsorship_public_revenue": finance_output.get(
                        "sponsorship_public_revenue",
                        0.0
                    ),
                    "lease_public_revenue": finance_output.get(
                        "lease_public_revenue",
                        0.0
                    ),

                    # Cost details
                    "total_operations_maintenance_cost": finance_output.get(
                        "total_operations_maintenance_cost",
                        0.0
                    ),
                    "daily_public_capital_cost": finance_output.get(
                        "daily_public_capital_cost",
                        0.0
                    ),
                    "oversight_admin_cost_daily": finance_output.get(
                        "oversight_admin_cost_daily",
                        0.0
                    )
                }

                sd_result = self.sd_model.step(
                    inputs=sd_inputs,
                    facility_context=self.rest_area_context,
                    dt=1.0
                )

                convergence_metrics = self.compute_convergence_metrics(
                    facility_outputs=facility_outputs
                )

                eligible_for_convergence_check = (
                    convergence_enabled
                    and not converged
                    and t >= latest_scenario_start_day
                    and t < max_warmup_days
                )

                total_lost_vehicles = convergence_metrics["total_lost_vehicles"]

                total_same_day_vehicles = convergence_metrics["total_same_day_vehicles"]

                total_original_demand_vehicles = convergence_metrics[
                    "total_original_demand_vehicles"
                ]

                total_lost_rate_same_day = convergence_metrics[
                    "total_lost_rate_same_day"
                ]

                total_lost_rate_original_demand = convergence_metrics[
                    "total_lost_rate_original_demand"
                ]

                # # Use original-demand-normalized rate for convergence stability.
                # total_lost_vehicle_rate = total_lost_rate_original_demand

                # Use within-rest-area same-day lost rate for convergence stability.
                total_lost_vehicle_rate = total_lost_rate_same_day

                lost_rate_history.append(float(total_lost_vehicle_rate))

                lost_rate_absolute_range = None
                lost_rate_relative_range = None
                stability_converged_today = False

                truck_lost_rate_today = float(
                    convergence_metrics["max_facility_truck_lost_rate_same_day"]
                )

                truck_loss_acceptable_today = (
                    truck_lost_rate_today <= truck_lost_rate_convergence_threshold
                )

                if convergence_enabled and eligible_for_convergence_check:
                    if len(lost_rate_history) >= stability_window_days:
                        recent_rates = lost_rate_history[-stability_window_days:]

                        max_rate = max(recent_rates)
                        min_rate = min(recent_rates)
                        mean_rate = sum(recent_rates) / len(recent_rates)

                        lost_rate_absolute_range = max_rate - min_rate

                        lost_rate_relative_range = (
                            lost_rate_absolute_range
                            / max(mean_rate, lost_rate_stability_epsilon)
                        )

                        stability_converged_today = (
                            lost_rate_absolute_range <= lost_rate_absolute_tolerance
                            or lost_rate_relative_range <= lost_rate_relative_tolerance
                        )

                    if stability_converged_today:
                        consecutive_converged_days += 1
                    else:
                        consecutive_converged_days = 0

                    if consecutive_converged_days >= consecutive_required and truck_loss_acceptable_today:
                        converged = True
                        convergence_day = t
                        analysis_start_day = t + 1
                        total_run_days = analysis_start_day + analysis_days

                # If convergence is enabled but not reached by the max warm-up limit,
                # start the analysis period after max_warmup_days.
                if (
                    convergence_enabled
                    and not converged
                    and t == max_warmup_days - 1
                ):
                    analysis_start_day = max_warmup_days
                    total_run_days = analysis_start_day + analysis_days

                is_warmup = (
                    convergence_enabled
                    and (
                        analysis_start_day is None
                        or t < analysis_start_day
                    )
                )

                is_analysis = (
                    convergence_enabled
                    and analysis_start_day is not None
                    and t >= analysis_start_day
                )

                history.append({
                    "time": t,
                    "is_warmup": bool(is_warmup),
                    "is_analysis": bool(is_analysis),
                    "rest_area_id": self.rest_area_context["rest_area_id"],
                    "facilities": facility_outputs,
                    "finance": finance_output,
                    "sd": sd_result,
                    "summary": {
                        "total_daily_people": total_daily_people,
                        "total_daily_vehicles": total_daily_vehicles,

                        "total_consumer_spending": float(total_consumer_spending),
                        "total_fuel_consumer_spending": float(total_fuel_consumer_spending),
                        "total_nonfuel_consumer_spending": float(total_nonfuel_consumer_spending),

                        "total_gasoline_gallons": float(total_gasoline_gallons),
                        "total_diesel_gallons": float(total_diesel_gallons),
                        "total_fuel_gallons": float(total_fuel_gallons),

                        "fuel_public_revenue": float(
                            finance_output.get("fuel_public_revenue", 0.0)
                        ),
                        "nonfuel_public_revenue": float(
                            finance_output.get("nonfuel_public_revenue", 0.0)
                        ),
                        "sponsorship_public_revenue": float(
                            finance_output.get("sponsorship_public_revenue", 0.0)
                        ),
                        "lease_public_revenue": float(
                            finance_output.get("lease_public_revenue", 0.0)
                        ),
                        "public_revenue": float(public_revenue),
                        "total_operations_maintenance_cost": float(
                            finance_output.get("total_operations_maintenance_cost", 0.0)
                        ),
                        "daily_public_capital_cost": float(
                            finance_output.get("daily_public_capital_cost", 0.0)
                        ),
                        "oversight_admin_cost_daily": float(
                            finance_output.get("oversight_admin_cost_daily", 0.0)
                        ),
                    },
                    "convergence": {
                        "enabled": bool(convergence_enabled),
                        "eligible_for_convergence_check": bool(
                            eligible_for_convergence_check
                        ),
                        "converged": bool(converged),
                        "convergence_day": convergence_day,
                        "analysis_start_day": (
                            None if analysis_start_day is None
                            else int(analysis_start_day)
                        ),
                        "analysis_days": int(analysis_days),
                        "total_run_days": (
                            None if total_run_days is None
                            else int(total_run_days)
                        ),
                        "is_analysis": bool(is_analysis),
                        "consecutive_converged_days": int(
                            consecutive_converged_days
                        ),
                        "required_consecutive_converged_days": int(
                            consecutive_required
                        ),
                        "passenger_lost_vehicles": float(
                            convergence_metrics["passenger_lost_vehicles"]
                        ),
                        "passenger_total_same_day_vehicles": float(
                            convergence_metrics["passenger_total_same_day_vehicles"]
                        ),
                        "passenger_lost_rate_same_day": float(
                            convergence_metrics["passenger_lost_rate_same_day"]
                        ),
                        "passenger_original_demand_vehicles": float(
                            convergence_metrics["passenger_original_demand_vehicles"]
                        ),
                        "passenger_lost_rate_original_demand": float(
                            convergence_metrics["passenger_lost_rate_original_demand"]
                        ),

                        "truck_lost_vehicles": float(
                            convergence_metrics["truck_lost_vehicles"]
                        ),
                        "truck_total_same_day_vehicles": float(
                            convergence_metrics["truck_total_same_day_vehicles"]
                        ),
                        "truck_lost_rate_same_day": float(
                            convergence_metrics["truck_lost_rate_same_day"]
                        ),
                        "truck_original_demand_vehicles": float(
                            convergence_metrics["truck_original_demand_vehicles"]
                        ),
                        "truck_lost_rate_original_demand": float(
                            convergence_metrics["truck_lost_rate_original_demand"]
                        ),

                        "total_lost_vehicles": float(total_lost_vehicles),
                        "total_same_day_vehicles": float(total_same_day_vehicles),
                        "total_lost_rate_same_day": float(total_lost_rate_same_day),
                        "total_original_demand_vehicles": float(total_original_demand_vehicles),
                        "total_lost_rate_original_demand": float(total_lost_rate_original_demand),

                        # This is the rate used by convergence.
                        "total_lost_vehicle_rate": float(total_lost_vehicle_rate),
                        "stability_window_days": int(stability_window_days),
                        "lost_rate_absolute_range": (
                            None if lost_rate_absolute_range is None
                            else float(lost_rate_absolute_range)
                        ),
                        "lost_rate_relative_range": (
                            None if lost_rate_relative_range is None
                            else float(lost_rate_relative_range)
                        ),
                        "lost_rate_absolute_tolerance": float(lost_rate_absolute_tolerance),
                        "lost_rate_relative_tolerance": float(lost_rate_relative_tolerance),
                        "lost_rate_stability_epsilon": float(lost_rate_stability_epsilon),
                        "stability_converged_today": bool(stability_converged_today),
                        "truck_lost_rate_convergence_threshold": float(
                            truck_lost_rate_convergence_threshold
                        ),
                        "truck_loss_acceptable_today": bool(
                            truck_loss_acceptable_today
                        ),
                    }
                })

                pbar.update(1)

                if show_progress:
                    pbar.set_postfix(
                        day=t,
                        # passenger_lost=f"{convergence_metrics['passenger_lost_rate_original_demand']:.3f}",
                        # truck_lost=f"{convergence_metrics['truck_lost_rate_original_demand']:.3f}",
                        passenger_lost=f"{convergence_metrics['passenger_lost_rate_same_day']:.3f}",
                        truck_lost=f"{convergence_metrics['truck_lost_rate_same_day']:.3f}",
                        converged=converged
                    )

                if convergence_enabled:
                    if total_run_days is not None and t >= total_run_days - 1:
                        break

        return history

    def get_latest_scenario_start_day(self):
        scenario_schedule = getattr(
            self.scenario_manager,
            "scenario_schedule",
            []
        )

        latest_day = 0

        for scenario in scenario_schedule:
            latest_day = max(
                latest_day,
                int(scenario.get("start_day", 0))
            )

        return latest_day

    def initialize_baseline_values(self):
        for facility_context in self.rest_area_context["facilities"].values():
            facility_context.setdefault(
                "initial_passenger_parking_spaces",
                facility_context["passenger_parking_spaces"]
            )

            facility_context.setdefault(
                "initial_truck_parking_spaces",
                facility_context["truck_parking_spaces"]
            )

            facility_context.setdefault(
                "baseline_tc_0_5mi",
                facility_context.get("tc_0_5mi", 0)
            )

            facility_context.setdefault(
                "baseline_TPAS",
                facility_context.get("TPAS", 0)
            )

            self.initialize_baseline_capture_denominators(
                facility_context=facility_context
            )

            self.initialize_unsatisfied_time_bin_profiles(
                facility_context=facility_context
            )

            facility_context.setdefault("carryover_parking_records", [])
            facility_context.setdefault("carryover_activity_records", [])

    def initialize_baseline_capture_denominators(self, facility_context):
        total_volume = float(
            facility_context.get("total_volume", 0.0)
        )

        baseline_capture_rate = float(
            facility_context.get(
                "baseline_capture_rate", 0.0)
        )       

        passenger_share = float(
                facility_context.get("passenger_vehicle_ratio", 0.0)
            )
        
        truck_share = 1.0 - passenger_share

        baseline_captured_truck_vehicles = (
            total_volume * baseline_capture_rate * truck_share
        )

        baseline_captured_passenger_vehicles = (
            total_volume * baseline_capture_rate * passenger_share
        )

        facility_context["baseline_captured_truck_vehicles"] = float(
            baseline_captured_truck_vehicles
        )

        facility_context["baseline_captured_passenger_vehicles"] = float(
            baseline_captured_passenger_vehicles
        )

        facility_context["baseline_captured_total_vehicles"] = float(
            baseline_captured_truck_vehicles
            + baseline_captured_passenger_vehicles
        )

        return facility_context

    def initialize_unsatisfied_time_bin_profiles(self, facility_context):
        memory_enabled = bool(
            self.unsatisfied_memory_params.get("enabled", True)
        )

        bin_minutes = int(
            self.unsatisfied_memory_params.get(
                "time_bin_minutes",
                facility_context.get("unsatisfied_time_bin_minutes", 120)
            )
        )

        facility_context["unsatisfied_memory_enabled"] = memory_enabled
        facility_context["unsatisfied_time_bin_minutes"] = bin_minutes

        remove_fraction = float(
            self.unsatisfied_memory_params.get(
                "remove_fraction",
                facility_context.get("unsatisfied_remove_fraction", 1.0)
            )
        )

        remove_fraction = float(np.clip(remove_fraction, 0.0, 1.0))

        shift_max_bins = int(
            self.unsatisfied_memory_params.get(
                "shift_max_bins",
                facility_context.get("unsatisfied_shift_max_bins", 0)
            )
        )

        shift_max_bins = max(0, shift_max_bins)

        shift_loss_rate_threshold = float(
            self.unsatisfied_memory_params.get(
                "shift_loss_rate_threshold",
                facility_context.get("unsatisfied_shift_loss_rate_threshold", 0.03)
            )
        )
        shift_loss_rate_threshold = float(
            np.clip(shift_loss_rate_threshold, 0.0, 1.0)
        )

        min_eligible_shift_bins = int(
            self.unsatisfied_memory_params.get(
                "min_eligible_shift_bins",
                facility_context.get("unsatisfied_min_eligible_shift_bins", 1)
            )
        )

        min_eligible_shift_bins = max(1, min_eligible_shift_bins)

        parking_queue_max_wait_minutes = float(
            self.unsatisfied_memory_params.get(
                "parking_queue_max_wait_minutes",
                facility_context.get("parking_queue_max_wait_minutes", 0.0)
            )
        )

        parking_queue_max_wait_minutes = max(0.0, parking_queue_max_wait_minutes)

        facility_context["parking_queue_max_wait_minutes"] = (
            parking_queue_max_wait_minutes
        )

        min_lost_count_to_update_memory = float(
            self.unsatisfied_memory_params.get(
                "min_lost_count_to_update_memory",
                facility_context.get("min_lost_count_to_update_memory", 0.0)
            )
        )

        min_lost_count_to_update_memory = max(0.0, min_lost_count_to_update_memory)

        facility_context["min_lost_count_to_update_memory"] = (
            min_lost_count_to_update_memory
        )

        facility_context["unsatisfied_remove_fraction"] = remove_fraction
        facility_context["unsatisfied_shift_max_bins"] = shift_max_bins
        facility_context["unsatisfied_shift_loss_rate_threshold"] = shift_loss_rate_threshold
        facility_context["unsatisfied_min_eligible_shift_bins"] = min_eligible_shift_bins

        zero_profile = {
            int(bin_start): 0.0
            for bin_start in range(0, 1440, bin_minutes)
        }

        # These now represent memory COUNTS, not memory rates.
        facility_context.setdefault(
            "passenger_unsatisfied_time_bin_profile",
            dict(zero_profile)
        )

        facility_context.setdefault(
            "truck_unsatisfied_time_bin_profile",
            dict(zero_profile)
        )

        # These now represent observed lost vehicle COUNTS by bin.
        facility_context.setdefault(
            "passenger_observed_lost_time_bin_profile",
            dict(zero_profile)
        )

        facility_context.setdefault(
            "truck_observed_lost_time_bin_profile",
            dict(zero_profile)
        )

    def update_unsatisfied_demand_state(self, facility_context, traffic_output):
        vehicle_records = traffic_output.get("vehicle_records", [])

        memory_enabled = bool(
            self.unsatisfied_memory_params.get(
                "enabled",
                facility_context.get("unsatisfied_memory_enabled", True)
            )
        )

        bin_minutes = int(
            self.unsatisfied_memory_params.get(
                "time_bin_minutes",
                facility_context.get("unsatisfied_time_bin_minutes", 120)
            )
        )

        facility_context["unsatisfied_time_bin_minutes"] = bin_minutes

        observed_profiles = self.compute_unsatisfied_time_bin_profiles(
            vehicle_records=vehicle_records,
            bin_minutes=bin_minutes
        )

        facility_context["passenger_observed_lost_time_bin_profile"] = {
            int(k): float(v)
            for k, v in observed_profiles["passenger"].items()
        }

        facility_context["truck_observed_lost_time_bin_profile"] = {
            int(k): float(v)
            for k, v in observed_profiles["truck"].items()
        }

        if memory_enabled:
            passenger_memory = self.update_memory_profile(
                previous_profile=facility_context.get(
                    "passenger_unsatisfied_time_bin_profile",
                    {}
                ),
                observed_profile=observed_profiles["passenger"],
                bin_minutes=bin_minutes
            )

            truck_memory = self.update_memory_profile(
                previous_profile=facility_context.get(
                    "truck_unsatisfied_time_bin_profile",
                    {}
                ),
                observed_profile=observed_profiles["truck"],
                bin_minutes=bin_minutes
            )
        else:
            passenger_memory = {
                int(k): 0.0 if v is None else float(v)
                for k, v in observed_profiles["passenger"].items()
            }

            truck_memory = {
                int(k): 0.0 if v is None else float(v)
                for k, v in observed_profiles["truck"].items()
            }

        facility_context["passenger_unsatisfied_time_bin_profile"] = (
            passenger_memory
        )

        facility_context["truck_unsatisfied_time_bin_profile"] = (
            truck_memory
        )

        summary = traffic_output["summary"]

        facility_context["current_passenger_lost_vehicle_rate"] = float(
            summary.get("passenger_lost_vehicle_rate", 0.0)
        )

        facility_context["current_truck_lost_vehicle_rate"] = float(
            summary.get("truck_lost_vehicle_rate", 0.0)
        )

    def update_memory_profile(
        self,
        previous_profile,
        observed_profile,
        bin_minutes
    ):
        alpha_up = float(
            self.unsatisfied_memory_params.get("alpha_up", 1.0)
        )

        alpha_down = float(
            self.unsatisfied_memory_params.get("alpha_down", 1.0)
        )

        min_lost_count_to_update_memory = float(
            self.unsatisfied_memory_params.get(
                "min_lost_count_to_update_memory",
                0.0
            )
        )
        min_lost_count_to_update_memory = max(
            0.0,
            min_lost_count_to_update_memory
        )

        updated_profile = {}

        for bin_start in range(0, 1440, bin_minutes):
            bin_start = int(bin_start)

            previous_count = float(
                previous_profile.get(bin_start, 0.0)
            )

            observed_lost_count = float(
                observed_profile.get(bin_start, 0.0)
            )

            # Ignore small random loss counts.
            # Example: if threshold = 3, then 0, 1, and 2 lost vehicles
            # do not make this time window look bad.
            if observed_lost_count < min_lost_count_to_update_memory:
                observed_lost_count = 0.0

            updated_count = (
                alpha_down * previous_count
                + alpha_up * observed_lost_count
            )

            updated_count = max(0.0, updated_count)

            updated_profile[bin_start] = float(updated_count)

        return updated_profile

    def compute_unsatisfied_time_bin_profiles(
        self,
        vehicle_records,
        bin_minutes
    ):
        profiles = {
            "passenger": {},
            "truck": {}
        }

        for agent_type in ["passenger", "truck"]:
            for bin_start in range(0, 1440, bin_minutes):
                bin_end = bin_start + bin_minutes

                lost_vehicles = 0

                for record in vehicle_records:
                    if record.get("agent_type") != agent_type:
                        continue

                    if record.get("tpas_diverted", False):
                        continue

                    try:
                        entry_time = float(record.get("entry_time", -1.0))
                    except (TypeError, ValueError):
                        continue

                    if entry_time < 0 or entry_time >= 1440:
                        continue

                    if not (bin_start <= entry_time < bin_end):
                        continue

                    if record.get("service_status") in [
                        "partially_serviced",
                        "unserviced"
                    ]:
                        lost_vehicles += 1

                profiles[agent_type][int(bin_start)] = float(lost_vehicles)

        return profiles

    def compute_convergence_metrics(self, facility_outputs):
        passenger_lost = 0.0
        passenger_total_same_day = 0.0
        passenger_original_demand = 0.0

        truck_lost = 0.0
        truck_total_same_day = 0.0
        truck_original_demand = 0.0

        facility_truck_lost_rates_same_day = {}
        facility_truck_lost_rates_original_demand = {}

        for facility_id, facility_output in facility_outputs.items():
            summary = facility_output["abm"]["summary"]

            passenger_fully = float(
                summary.get("passenger_fully_serviced_vehicles", 0.0)
            )
            passenger_partially = float(
                summary.get("passenger_partially_serviced_vehicles", 0.0)
            )
            passenger_unserviced = float(
                summary.get("passenger_unserviced_vehicles", 0.0)
            )

            truck_fully = float(
                summary.get("truck_fully_serviced_vehicles", 0.0)
            )
            truck_partially = float(
                summary.get("truck_partially_serviced_vehicles", 0.0)
            )
            truck_unserviced = float(
                summary.get("truck_unserviced_vehicles", 0.0)
            )

            passenger_lost += passenger_partially + passenger_unserviced
            truck_lost += truck_partially + truck_unserviced

            passenger_total_same_day += (
                passenger_fully
                + passenger_partially
                + passenger_unserviced
            )

            facility_truck_lost = truck_partially + truck_unserviced

            facility_truck_total_same_day = (
                truck_fully
                + truck_partially
                + truck_unserviced
            )

            facility_truck_original_demand = float(
                summary.get("truck_original_demand_vehicles", 0.0)
            )

            truck_total_same_day += facility_truck_total_same_day

            passenger_original_demand += float(
                summary.get("passenger_original_demand_vehicles", 0.0)
            )

            truck_original_demand += facility_truck_original_demand

            facility_truck_lost_rates_same_day[facility_id] = (
                float(facility_truck_lost / facility_truck_total_same_day)
                if facility_truck_total_same_day > 0
                else 0.0
            )

            facility_truck_lost_rates_original_demand[facility_id] = (
                float(facility_truck_lost / facility_truck_original_demand)
                if facility_truck_original_demand > 0
                else 0.0
            )

        passenger_lost_rate_same_day = (
            passenger_lost / passenger_total_same_day
            if passenger_total_same_day > 0
            else 0.0
        )

        truck_lost_rate_same_day = (
            truck_lost / truck_total_same_day
            if truck_total_same_day > 0
            else 0.0
        )

        passenger_lost_rate_original_demand = (
            passenger_lost / passenger_original_demand
            if passenger_original_demand > 0
            else 0.0
        )

        truck_lost_rate_original_demand = (
            truck_lost / truck_original_demand
            if truck_original_demand > 0
            else 0.0
        )

        max_facility_truck_lost_rate_same_day = (
            max(facility_truck_lost_rates_same_day.values())
            if facility_truck_lost_rates_same_day
            else 0.0
        )

        max_facility_truck_lost_rate_original_demand = (
            max(facility_truck_lost_rates_original_demand.values())
            if facility_truck_lost_rates_original_demand
            else 0.0
        )

        total_lost = passenger_lost + truck_lost
        total_same_day = passenger_total_same_day + truck_total_same_day
        total_original_demand = passenger_original_demand + truck_original_demand

        total_lost_rate_same_day = (
            total_lost / total_same_day
            if total_same_day > 0
            else 0.0
        )

        total_lost_rate_original_demand = (
            total_lost / total_original_demand
            if total_original_demand > 0
            else 0.0
        )

        return {
            "passenger_lost_vehicles": float(passenger_lost),
            "passenger_total_same_day_vehicles": float(passenger_total_same_day),
            "passenger_original_demand_vehicles": float(passenger_original_demand),
            "passenger_lost_rate_same_day": float(passenger_lost_rate_same_day),
            "passenger_lost_rate_original_demand": float(
                passenger_lost_rate_original_demand
            ),

            "truck_lost_vehicles": float(truck_lost),
            "truck_total_same_day_vehicles": float(truck_total_same_day),
            "truck_original_demand_vehicles": float(truck_original_demand),
            "truck_lost_rate_same_day": float(truck_lost_rate_same_day),
            "truck_lost_rate_original_demand": float(
                truck_lost_rate_original_demand
            ),

            "facility_truck_lost_rates_same_day": dict(
                facility_truck_lost_rates_same_day
            ),
            "facility_truck_lost_rates_original_demand": dict(
                facility_truck_lost_rates_original_demand
            ),
            "max_facility_truck_lost_rate_same_day": float(
                max_facility_truck_lost_rate_same_day
            ),
            "max_facility_truck_lost_rate_original_demand": float(
                max_facility_truck_lost_rate_original_demand
            ),

            "total_lost_vehicles": float(total_lost),
            "total_same_day_vehicles": float(total_same_day),
            "total_original_demand_vehicles": float(total_original_demand),
            "total_lost_rate_same_day": float(total_lost_rate_same_day),
            "total_lost_rate_original_demand": float(
                total_lost_rate_original_demand
            ),

            # Backward-compatible aliases.
            "passenger_total_service_vehicles": float(passenger_total_same_day),
            "truck_total_service_vehicles": float(truck_total_same_day),
            "passenger_lost_vehicle_rate": float(passenger_lost_rate_same_day),
            "truck_lost_vehicle_rate": float(truck_lost_rate_same_day)
        }

    def update_parking_utilization_state(self, facility_context, traffic_output):
        passenger_util = traffic_output["summary"]["passenger_avg_utilization"]
        truck_util = traffic_output["summary"]["truck_avg_utilization"]

        facility_context.setdefault(
            "initial_passenger_parking_utilization",
            passenger_util
        )
        facility_context.setdefault(
            "initial_truck_parking_utilization",
            truck_util
        )

        facility_context["current_passenger_parking_utilization"] = passenger_util
        facility_context["current_truck_parking_utilization"] = truck_util

        parking_update_params = self.system_params.get(
            "parking_availability_update",
            {}
        )

        passenger_coefficient = float(
            parking_update_params.get(
                "passenger_utilization_to_availability_coefficient",
                1.0
            )
        )

        truck_coefficient = float(
            parking_update_params.get(
                "truck_utilization_to_availability_coefficient",
                1.0
            )
        )

        facility_context["current_car_parking_spaces_availability"] = (
            self.compute_current_parking_spaces_availability(
                initial_availability=facility_context["car_parking_spaces_availability"],
                initial_utilization=facility_context["initial_passenger_parking_utilization"],
                current_utilization=passenger_util,
                utilization_to_availability_coefficient=passenger_coefficient
            )
        )

        facility_context["current_truck_parking_spaces_availability"] = (
            self.compute_current_parking_spaces_availability(
                initial_availability=facility_context["truck_parking_spaces_availability"],
                initial_utilization=facility_context["initial_truck_parking_utilization"],
                current_utilization=truck_util,
                utilization_to_availability_coefficient=truck_coefficient
            )
        )

    def compute_current_parking_spaces_availability(
        self,
        initial_availability,
        initial_utilization,
        current_utilization,
        utilization_to_availability_coefficient=1.0
    ):
        initial_availability = float(initial_availability)
        initial_utilization = float(initial_utilization)
        current_utilization = float(current_utilization)
        utilization_to_availability_coefficient = float(
            utilization_to_availability_coefficient
        )

        initial_availability_01 = (initial_availability + 1.0) / 2.0

        utilization_change = current_utilization - initial_utilization

        updated_availability_01 = (
            initial_availability_01
            - utilization_to_availability_coefficient * utilization_change
        )

        updated_availability_01 = np.clip(updated_availability_01, 0.0, 1.0)

        updated_availability = (updated_availability_01 * 2.0) - 1.0

        return float(np.clip(updated_availability, -1.0, 1.0))

    def update_carryover_state(self, facility_context, abm_output):
        facility_context["carryover_parking_records"] = (
            abm_output["traffic"].get(
                "next_day_carryover_parking_records",
                []
            )
        )

        facility_context["carryover_activity_records"] = (
            abm_output["activity_load"].get(
                "next_day_carryover_activity_records",
                []
            )
        )

    def filter_demand_framework_output_for_history(self, demand_framework_output):
        filtered = {}

        if self.output_options.get("include_demand_generation", True):
            filtered["demand_generation"] = demand_framework_output[
                "demand_generation"
            ]

        if self.output_options.get("include_entry_time_unsatisfied_demand", True):
            entry_output = dict(
                demand_framework_output["entry_time_unsatisfied_demand"]
            )

            entry_output.pop("vehicle_demand_records", None)
            entry_output.pop("unsatisfied_removed_vehicles", None)

            filtered["entry_time_unsatisfied_demand"] = entry_output

        return filtered

    def filter_abm_output_for_history(self, abm_output):
        filtered = {
            "summary": abm_output["summary"]
        }

        if self.output_options.get("include_population_generation", True):
            population_generation = dict(abm_output["population_generation"])

            if not self.output_options.get(
                "include_population_generation_traveler_records",
                False
            ):
                population_generation.pop("traveler_records", None)

            if not self.output_options.get(
                "include_population_generation_vehicle_records",
                False
            ):
                population_generation.pop("vehicle_records", None)

            filtered["population_generation"] = population_generation

        if self.output_options.get("include_travelers", False):
            filtered["travelers"] = abm_output["travelers"]

        if self.output_options.get("include_activities", False):
            filtered["activities"] = abm_output["activities"]

        if self.output_options.get("include_planned_activities", False):
            filtered["planned_activities"] = abm_output.get("planned_activities", [])

        if self.output_options.get("include_traffic", False):
            filtered["traffic"] = abm_output["traffic"]

        if self.output_options.get("include_activity_load", False):
            if self.output_options.get("activity_load_hourly_only", False):
                filtered["activity_load"] = {
                    "hourly_profile": abm_output["activity_load"]["hourly_profile"]
                }
            else:
                filtered["activity_load"] = abm_output["activity_load"]

        return filtered