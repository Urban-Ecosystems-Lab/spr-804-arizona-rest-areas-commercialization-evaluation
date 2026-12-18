# abm/abm_model.py

from .activity_assignment import ActivityAssignmentModel
from .activity_load_simulator import ActivityLoadSimulator
from .characteristic_assignment import CharacteristicAssignment
from .facility_traffic_simulator import FacilityTrafficSimulator
from .population_generation import PopulationGenerationModel


class ABMModel:
    def __init__(
        self,
        agent_sampling_params,
        activity_params,
        system_params=None,
        random_seed=None
    ):

        self.population_generation_model = PopulationGenerationModel(
            agent_sampling_params,
            random_seed=random_seed
        )

        self.characteristic_assignment_model = CharacteristicAssignment(
            agent_sampling_params,
            random_seed=random_seed
        )

        self.activity_assignment_model = ActivityAssignmentModel(
            activity_params,
            system_params=system_params,
            random_seed=random_seed
        )

        self.traffic_simulator = FacilityTrafficSimulator()
        self.activity_load_simulator = ActivityLoadSimulator()

    def step(self, demand_framework_output, facility_context):

        population_generation_output = self.population_generation_model.generate(
            demand_framework_output=demand_framework_output
        )

        traveler_records = self.characteristic_assignment_model.assign(
            population_generation_output=population_generation_output,
            facility_context=facility_context
        )

        planned_activity_records = self.activity_assignment_model.assign(
            traveler_records=traveler_records,
            facility_context=facility_context
        )

        traffic_output = self.traffic_simulator.compute(
            traveler_records=traveler_records,
            activity_records=planned_activity_records,
            facility_context=facility_context
        )

        realized_activity_records = traffic_output["realized_activity_records"]

        activity_load_output = self.activity_load_simulator.compute(
            activity_records=realized_activity_records,
            carryover_activity_records=facility_context.get(
                "carryover_activity_records",
                []
            )
        )

        spending_by_activity = {}
        buyers_by_activity = {}

        total_gasoline_gallons = 0.0
        total_diesel_gallons = 0.0
        total_fuel_gallons = 0.0

        total_fuel_consumer_spending = 0.0
        total_nonfuel_consumer_spending = 0.0

        for activity in realized_activity_records:
            if not activity.get("spending_owner", True):
                continue

            spending_amount = float(activity.get("spending_amount", 0.0))

            gasoline_gallons = float(activity.get("gasoline_gallons", 0.0))
            diesel_gallons = float(activity.get("diesel_gallons", 0.0))
            fuel_gallons = float(activity.get("total_fuel_gallons", 0.0))

            is_fuel_spending = bool(activity.get("is_fuel_spending", False))

            total_gasoline_gallons += gasoline_gallons
            total_diesel_gallons += diesel_gallons
            total_fuel_gallons += fuel_gallons

            if spending_amount <= 0:
                continue

            activity_type = activity.get("activity")

            if activity_type is None:
                activity_type = activity.get("need_name", "unknown")

            spending_by_activity[activity_type] = (
                spending_by_activity.get(activity_type, 0.0)
                + spending_amount
            )

            buyers_by_activity[activity_type] = (
                buyers_by_activity.get(activity_type, 0)
                + 1
            )

            if is_fuel_spending:
                total_fuel_consumer_spending += spending_amount
            else:
                total_nonfuel_consumer_spending += spending_amount

        total_consumer_spending = sum(spending_by_activity.values())
        number_of_buyers = sum(buyers_by_activity.values())

        # Backstop in case older activity records do not have is_fuel_spending.
        if total_fuel_consumer_spending == 0.0:
            total_fuel_consumer_spending = float(
                spending_by_activity.get("gas_station", 0.0)
            )

        total_nonfuel_consumer_spending = (
            total_consumer_spending
            - total_fuel_consumer_spending
        )

        traffic_summary = traffic_output["summary"]

        passenger_vehicles_after_tpas = int(
            traffic_summary["passenger_total_vehicles"]
        )

        truck_vehicles_after_tpas = int(
            traffic_summary["truck_total_vehicles"]
        )

        truck_tpas_diverted_vehicles = int(
            traffic_summary.get("truck_tpas_diverted_vehicles", 0)
        )

        truck_vehicles_before_tpas = int(
            traffic_summary.get(
                "truck_raw_total_vehicles_before_tpas_reclassification",
                population_generation_output["n_truck_vehicles"]
            )
        )

        passenger_people_after_tpas = int(
            population_generation_output["n_passenger_people"]
        )

        trucker_people_before_tpas = int(
            population_generation_output["n_trucker_people"]
        )

        trucker_people_after_tpas = max(
            0,
            trucker_people_before_tpas - truck_tpas_diverted_vehicles
        )

        # --------------------------------------------------
        # Lost vehicle counts
        # --------------------------------------------------
        passenger_lost_vehicles = float(
            traffic_summary.get("passenger_partially_serviced_vehicles", 0.0)
            + traffic_summary.get("passenger_unserviced_vehicles", 0.0)
        )

        truck_lost_vehicles = float(
            traffic_summary.get("truck_partially_serviced_vehicles", 0.0)
            + traffic_summary.get("truck_unserviced_vehicles", 0.0)
        )

        total_lost_vehicles = (
            passenger_lost_vehicles
            + truck_lost_vehicles
        )

        # --------------------------------------------------
        # Same-day lost rates
        # Denominator = vehicles that actually entered/attempted service today
        # --------------------------------------------------
        passenger_lost_rate_same_day = float(
            traffic_summary.get("passenger_lost_vehicle_rate", 0.0)
        )

        truck_lost_rate_same_day = float(
            traffic_summary.get("truck_lost_vehicle_rate", 0.0)
        )

        total_lost_rate_same_day = (
            total_lost_vehicles
            / float(passenger_vehicles_after_tpas + truck_vehicles_after_tpas)
            if (passenger_vehicles_after_tpas + truck_vehicles_after_tpas) > 0
            else 0.0
        )

        # --------------------------------------------------
        # Baseline-capture denominators
        # Denominator = fixed baseline captured vehicles
        # --------------------------------------------------
        baseline_captured_truck_vehicles = float(
            facility_context.get("baseline_captured_truck_vehicles", 0.0)
        )

        baseline_captured_passenger_vehicles = float(
            facility_context.get("baseline_captured_passenger_vehicles", 0.0)
        )

        baseline_captured_total_vehicles = float(
            facility_context.get("baseline_captured_total_vehicles", 0.0)
        )

        entry_summary = demand_framework_output["entry_time_unsatisfied_demand"]["summary"]

        passenger_original_vehicles = entry_summary.get("passenger_original_vehicles", 0)
        truck_original_vehicles = entry_summary.get("truck_original_vehicles", 0)

        passenger_lost_rate_baseline_capture = (
            passenger_lost_vehicles / baseline_captured_passenger_vehicles
            if baseline_captured_passenger_vehicles > 0
            else 0.0
        )

        truck_lost_rate_baseline_capture = (
            truck_lost_vehicles / baseline_captured_truck_vehicles
            if baseline_captured_truck_vehicles > 0
            else 0.0
        )

        total_lost_rate_baseline_capture = (
            total_lost_vehicles / baseline_captured_total_vehicles
            if baseline_captured_total_vehicles > 0
            else 0.0
        )

        passenger_lost_rate_original_demand = (
            passenger_lost_vehicles / passenger_original_vehicles
            if passenger_original_vehicles > 0 else 0.0
        )

        truck_lost_rate_original_demand = (
            truck_lost_vehicles / truck_original_vehicles
            if truck_original_vehicles > 0 else 0.0
        )

        total_original_demand_vehicles = (
            passenger_original_vehicles + truck_original_vehicles
        )

        total_lost_rate_original_demand = (
            total_lost_vehicles / total_original_demand_vehicles
            if total_original_demand_vehicles > 0
            else 0.0
        )

        final_capture_rate = (
            passenger_vehicles_after_tpas
            + truck_vehicles_after_tpas
        ) / float(facility_context["total_volume"])

        next_day_carryover_parking_records = traffic_output.get(
            "next_day_carryover_parking_records",
            []
        )

        next_day_carryover_activity_records = activity_load_output.get(
            "next_day_carryover_activity_records",
            []
        )

        return {
            "demand_framework": demand_framework_output,
            "population_generation": population_generation_output,
            "travelers": traveler_records,
            "activities": realized_activity_records,
            "planned_activities": planned_activity_records,
            "traffic": traffic_output,
            "activity_load": activity_load_output,
            "summary": {
                # --------------------------------------------------
                # Post-TPAS realized captured demand
                # --------------------------------------------------
                "n_passenger_vehicles": passenger_vehicles_after_tpas,
                "n_truck_vehicles": truck_vehicles_after_tpas,
                "n_passenger_people": passenger_people_after_tpas,
                "n_trucker_people": trucker_people_after_tpas,
                "capture_rate_final": float(final_capture_rate),

                # --------------------------------------------------
                # Raw/pre-TPAS diagnostics
                # --------------------------------------------------
                "n_truck_vehicles_before_tpas_reclassification": truck_vehicles_before_tpas,
                "n_trucker_people_before_tpas_reclassification": trucker_people_before_tpas,
                "truck_tpas_diverted_vehicles": truck_tpas_diverted_vehicles,

                # --------------------------------------------------
                # Baseline captured vehicle denominators
                # --------------------------------------------------
                "baseline_captured_passenger_vehicles": float(
                    baseline_captured_passenger_vehicles
                ),
                "baseline_captured_truck_vehicles": float(
                    baseline_captured_truck_vehicles
                ),
                "baseline_captured_total_vehicles": float(
                    baseline_captured_total_vehicles
                ),

                # --------------------------------------------------
                # Spending
                # --------------------------------------------------
                "total_consumer_spending": float(total_consumer_spending),
                "total_fuel_consumer_spending": float(total_fuel_consumer_spending),
                "total_nonfuel_consumer_spending": float(total_nonfuel_consumer_spending),

                "total_gasoline_gallons": float(total_gasoline_gallons),
                "total_diesel_gallons": float(total_diesel_gallons),
                "total_fuel_gallons": float(total_fuel_gallons),

                "number_of_buyers": int(number_of_buyers),

                "gas_station_spending": float(spending_by_activity.get("gas_station", 0.0)),
                "restaurant_spending": float(spending_by_activity.get("restaurant", 0.0)),
                "shower_spending": float(spending_by_activity.get("shower", 0.0)),

                "gas_station_buyers": int(buyers_by_activity.get("gas_station", 0)),
                "restaurant_buyers": int(buyers_by_activity.get("restaurant", 0)),
                "shower_buyers": int(buyers_by_activity.get("shower", 0)),

                "micro_market_spending": float(spending_by_activity.get("micro_market", 0.0)),
                "convenience_store_spending": float(spending_by_activity.get("convenience_store", 0.0)),

                "micro_market_buyers": int(buyers_by_activity.get("micro_market", 0)),
                "convenience_store_buyers": int(buyers_by_activity.get("convenience_store", 0)),

                # --------------------------------------------------
                # Parking utilization
                # --------------------------------------------------
                "passenger_avg_parking_utilization": traffic_summary["passenger_avg_utilization"],
                "truck_avg_parking_utilization": traffic_summary["truck_avg_utilization"],
                "passenger_max_parking_utilization": traffic_summary["passenger_max_utilization"],
                "truck_max_parking_utilization": traffic_summary["truck_max_utilization"],

                # --------------------------------------------------
                # Parking/service outcomes after TPAS reclassification
                # --------------------------------------------------
                "parking_required_vehicles": traffic_summary["parking_required_vehicles"],
                "parking_accepted_vehicles": traffic_summary["parking_accepted_vehicles"],
                "parking_rejected_vehicles": traffic_summary["parking_rejected_vehicles"],
                "parking_rejection_rate": traffic_summary["parking_rejection_rate"],

                "fully_serviced_vehicles": traffic_summary["fully_serviced_vehicles"],
                "partially_serviced_vehicles": traffic_summary["partially_serviced_vehicles"],
                "unserviced_vehicles": traffic_summary["unserviced_vehicles"],
                "fully_serviced_vehicle_rate": traffic_summary["fully_serviced_vehicle_rate"],

                "passenger_fully_serviced_vehicles": traffic_summary["passenger_fully_serviced_vehicles"],
                "passenger_partially_serviced_vehicles": traffic_summary["passenger_partially_serviced_vehicles"],
                "passenger_unserviced_vehicles": traffic_summary["passenger_unserviced_vehicles"],

                "truck_fully_serviced_vehicles": traffic_summary["truck_fully_serviced_vehicles"],
                "truck_partially_serviced_vehicles": traffic_summary["truck_partially_serviced_vehicles"],
                "truck_unserviced_vehicles": traffic_summary["truck_unserviced_vehicles"],

                "passenger_lost_vehicles": float(passenger_lost_vehicles),
                "passenger_lost_rate_same_day": float(passenger_lost_rate_same_day),
                "passenger_lost_rate_baseline_capture": float(
                    passenger_lost_rate_baseline_capture
                ),
                "passenger_lost_rate_original_demand": float(
                    passenger_lost_rate_original_demand
                ),

                "truck_lost_vehicles": float(truck_lost_vehicles),
                "truck_lost_rate_same_day": float(truck_lost_rate_same_day),
                "truck_lost_rate_baseline_capture": float(
                    truck_lost_rate_baseline_capture
                ),
                "truck_lost_rate_original_demand": float(
                    truck_lost_rate_original_demand
                ),

                "passenger_original_demand_vehicles": float(passenger_original_vehicles),
                "truck_original_demand_vehicles": float(truck_original_vehicles),
                "total_original_demand_vehicles": float(
                    passenger_original_vehicles + truck_original_vehicles
                ),
                "total_lost_rate_original_demand": float(
                    total_lost_rate_original_demand
                ),

                # --------------------------------------------------
                # Shifted-vehicle loss diagnostics
                # --------------------------------------------------
                "passenger_shifted_vehicles": int(
                    traffic_summary.get("passenger_shifted_vehicles", 0)
                ),
                "passenger_shifted_lost_vehicles": int(
                    traffic_summary.get("passenger_shifted_lost_vehicles", 0)
                ),
                "passenger_shifted_lost_rate": float(
                    traffic_summary.get("passenger_shifted_lost_rate", 0.0)
                ),

                "truck_shifted_vehicles": int(
                    traffic_summary.get("truck_shifted_vehicles", 0)
                ),
                "truck_shifted_lost_vehicles": int(
                    traffic_summary.get("truck_shifted_lost_vehicles", 0)
                ),
                "truck_shifted_lost_rate": float(
                    traffic_summary.get("truck_shifted_lost_rate", 0.0)
                ),
                
                # --------------------------------------------------
                # Total loss diagnostics
                # --------------------------------------------------
                "total_lost_vehicles": float(total_lost_vehicles),
                "total_lost_rate_same_day": float(total_lost_rate_same_day),
                "total_lost_rate_baseline_capture": float(
                    total_lost_rate_baseline_capture
                ),

                # --------------------------------------------------
                # Backward-compatible aliases
                # --------------------------------------------------
                "passenger_lost_vehicle_rate": float(passenger_lost_rate_same_day),
                "truck_lost_vehicle_rate": float(truck_lost_rate_same_day),
                "total_lost_vehicle_rate": float(total_lost_rate_same_day),

                # --------------------------------------------------
                # Carryover diagnostics
                # --------------------------------------------------
                "next_day_carryover_parking_vehicle_count": int(
                    len(next_day_carryover_parking_records)
                ),
                "next_day_carryover_activity_record_count": int(
                    len(next_day_carryover_activity_records)
                ),
            }
        }