# abm/facility_traffic_simulator.py

import copy
import numpy as np


class FacilityTrafficSimulator:
    def __init__(self):
        pass

    def compute(self, traveler_records, activity_records, facility_context):
        passenger_capacity = facility_context["passenger_parking_spaces"]
        truck_capacity = facility_context["truck_parking_spaces"]

        parking_queue_max_wait_minutes = float(
            facility_context.get("parking_queue_max_wait_minutes", 0.0)
        )
        parking_queue_max_wait_minutes = max(0.0, parking_queue_max_wait_minutes)

        facility_has_tpas = bool(
            facility_context.get("TPAS", facility_context.get("tpas", False))
        )

        vehicle_records = self.build_vehicle_records(
            traveler_records=traveler_records,
            activity_records=activity_records
        )

        minute_profile, realized_activity_records, next_day_carryover_parking_records = (
            self.build_minute_profile(
                vehicle_records=vehicle_records,
                activity_records=activity_records,
                passenger_capacity=passenger_capacity,
                truck_capacity=truck_capacity,
                carryover_parking_records=facility_context.get(
                    "carryover_parking_records",
                    []
                ),
                facility_has_tpas=facility_has_tpas,
                parking_queue_max_wait_minutes=parking_queue_max_wait_minutes
            )
        )

        summary = self.summarize(
            minute_profile=minute_profile,
            vehicle_records=vehicle_records,
            facility_context=facility_context
        )

        return {
            "vehicle_records": vehicle_records,
            "realized_activity_records": realized_activity_records,
            "minute_profile": minute_profile,
            "next_day_carryover_parking_records": next_day_carryover_parking_records,
            "summary": summary
        }

    def build_vehicle_records(self, traveler_records, activity_records):
        activities_by_vehicle = {}

        for activity in activity_records:
            vehicle_id = activity["vehicle_id"]
            activities_by_vehicle.setdefault(vehicle_id, []).append(activity)

        travelers_by_vehicle = {}

        for traveler in traveler_records:
            vehicle_id = traveler["vehicle_id"]
            travelers_by_vehicle.setdefault(vehicle_id, []).append(traveler)

        vehicle_records = []

        for vehicle_id, travelers in travelers_by_vehicle.items():
            first_traveler = travelers[0]
            agent_type = first_traveler["agent_type"]
            entry_time = first_traveler["entry_time"]

            vehicle_activities = activities_by_vehicle.get(vehicle_id, [])

            has_gas_station_activity = self.has_activity(
                activities=vehicle_activities,
                activity_name="gas_station"
            )

            non_fuel_activities = self.get_non_fuel_activities(vehicle_activities)

            has_non_fuel_activities = len(non_fuel_activities) > 0

            has_non_fuel_parking_required_activities = any(
                activity.get("parking_required", True)
                for activity in non_fuel_activities
            )

            requires_parking = self.vehicle_requires_parking(
                agent_type=agent_type,
                has_non_fuel_activities=has_non_fuel_activities,
                has_non_fuel_parking_required_activities=has_non_fuel_parking_required_activities
            )

            planned_exit_time = self.get_planned_exit_time(
                entry_time=entry_time,
                activities=vehicle_activities
            )

            planned_parking_exit_time = self.get_planned_exit_time(
                entry_time=entry_time,
                activities=non_fuel_activities
            )

            parking_sign_usage = any(
                bool(traveler.get("parking_sign_usage", False))
                for traveler in travelers
            )

            vehicle_records.append({
                "vehicle_id": vehicle_id,
                "agent_type": agent_type,
                "entry_time": float(entry_time),

                "planned_exit_time": float(planned_exit_time),
                "planned_parking_exit_time": float(planned_parking_exit_time),
                "exit_time": float(planned_exit_time),

                "n_travelers": len(travelers),

                "has_gas_station_activity": bool(has_gas_station_activity),
                "has_non_fuel_activities": bool(has_non_fuel_activities),
                "has_non_fuel_parking_required_activities": bool(
                    has_non_fuel_parking_required_activities
                ),

                "requires_parking": bool(requires_parking),
                "parking_accepted": None,
                "parking_required_activities_removed": False,

                "entered_parking_queue": False,
                "parked_after_queue": False,
                "left_after_queue_timeout": False,
                "parking_queue_entry_time": None,
                "actual_parking_start_time": None,
                "parking_wait_time_minutes": 0.0,
                "parking_queue_timeout_minutes": 0.0,
                "parking_rejection_time": None,

                "gas_station_buffer_used": False,
                "gas_station_buffer_minutes": 0.0,

                "n_planned_activity_units": int(
                    self.count_activity_units(vehicle_activities)
                ),
                "n_realized_activity_units": 0,
                "n_removed_activity_units": 0,

                "fully_serviced": False,
                "partially_serviced": False,
                "unserviced": False,
                "activity_items_removed": False,
                "service_status": None,

                "parking_sign_usage": bool(parking_sign_usage),
                "tpas_diverted": False,
                "tpas_reclassified": False,

                "shifted_by_unsatisfied_adjustment": bool(
                    first_traveler.get("shifted_by_unsatisfied_adjustment", False)
                ),
                "removed_by_unsatisfied_adjustment": bool(
                    first_traveler.get("removed_by_unsatisfied_adjustment", False)
                ),
                "original_entry_time": first_traveler.get("original_entry_time"),
                "original_time_bin": first_traveler.get("original_time_bin"),
                "shifted_time_bin": first_traveler.get("shifted_time_bin"),
                "entry_time_shift_minutes": float(
                    first_traveler.get("entry_time_shift_minutes", 0.0)
                ),
            })

        vehicle_records.sort(key=lambda x: x["entry_time"])

        return vehicle_records

    def vehicle_requires_parking(
        self,
        agent_type,
        has_non_fuel_activities,
        has_non_fuel_parking_required_activities
    ):
        if not has_non_fuel_activities:
            return False

        if agent_type in ["passenger", "truck"]:
            return has_non_fuel_parking_required_activities

        raise ValueError(f"Unknown agent_type: {agent_type}")

    def add_carryover_parking_records(
        self,
        passenger_parked,
        truck_parked,
        carryover_parking_records
    ):
        for record in carryover_parking_records:
            agent_type = record["agent_type"]

            start = int(np.floor(record.get("carryover_start_time", 0)))
            end = int(np.ceil(record.get("carryover_exit_time", 0)))

            start = max(0, start)
            end = min(1440, end)

            if end <= start:
                continue

            if agent_type == "passenger":
                passenger_parked[start:end] += 1
            elif agent_type == "truck":
                truck_parked[start:end] += 1
            else:
                raise ValueError(f"Unknown carryover agent_type: {agent_type}")

    def build_minute_profile(
        self,
        vehicle_records,
        activity_records,
        passenger_capacity,
        truck_capacity,
        carryover_parking_records=None,
        facility_has_tpas=False,
        parking_queue_max_wait_minutes=0.0
    ):
        activities_by_vehicle = {}

        for activity in activity_records:
            vehicle_id = activity["vehicle_id"]
            activities_by_vehicle.setdefault(vehicle_id, []).append(activity)

        passenger_arrivals = np.zeros(1440, dtype=int)
        truck_arrivals = np.zeros(1440, dtype=int)

        passenger_exits = np.zeros(1440, dtype=int)
        truck_exits = np.zeros(1440, dtype=int)

        passenger_rejected_parking = np.zeros(1440, dtype=int)
        truck_rejected_parking = np.zeros(1440, dtype=int)

        passenger_waiting_for_parking = np.zeros(1440, dtype=int)
        truck_waiting_for_parking = np.zeros(1440, dtype=int)

        passenger_parked = np.zeros(1440, dtype=int)
        truck_parked = np.zeros(1440, dtype=int)

        next_day_carryover_parking_records = []

        self.add_carryover_parking_records(
            passenger_parked=passenger_parked,
            truck_parked=truck_parked,
            carryover_parking_records=carryover_parking_records or []
        )

        realized_activity_records = []

        for vehicle in vehicle_records:
            vehicle_id = vehicle["vehicle_id"]
            agent_type = vehicle["agent_type"]

            entry_time = vehicle["entry_time"]
            entry_minute = int(np.floor(entry_time))

            if entry_minute < 0 or entry_minute >= 1440:
                continue

            planned_activities = activities_by_vehicle.get(vehicle_id, [])

            if agent_type == "passenger":
                passenger_arrivals[entry_minute] += 1
                parked_array = passenger_parked
                capacity = passenger_capacity
                exits_array = passenger_exits
                rejected_array = passenger_rejected_parking
                waiting_array = passenger_waiting_for_parking

            elif agent_type == "truck":
                truck_arrivals[entry_minute] += 1
                parked_array = truck_parked
                capacity = truck_capacity
                exits_array = truck_exits
                rejected_array = truck_rejected_parking
                waiting_array = truck_waiting_for_parking

            else:
                raise ValueError(f"Unknown agent_type: {agent_type}")

            # --------------------------------------------------
            # Case 0: Vehicle does not require parking.
            # --------------------------------------------------
            if not vehicle["requires_parking"]:
                vehicle["parking_accepted"] = None

                realized_activities = self.rebuild_non_parking_timeline(
                    vehicle=vehicle,
                    activities=planned_activities
                )

                exit_time = self.get_exit_time_from_activities(
                    entry_time=entry_time,
                    activities=realized_activities
                )

                vehicle["exit_time"] = float(exit_time)

                self.record_exit(
                    exits_array=exits_array,
                    exit_time=exit_time
                )

                self.update_vehicle_service_status(
                    vehicle=vehicle,
                    planned_activities=planned_activities,
                    realized_activities=realized_activities
                )

                realized_activity_records.extend(realized_activities)
                continue

            # --------------------------------------------------
            # Case 1: Vehicle requires parking.
            # It may park immediately or after waiting up to
            # parking_queue_max_wait_minutes.
            # --------------------------------------------------
            parking_start_time = self.find_parking_start_with_wait(
                parked_array=parked_array,
                capacity=capacity,
                entry_time=entry_time,
                planned_parking_exit_time=vehicle["planned_parking_exit_time"],
                max_wait_minutes=parking_queue_max_wait_minutes
            )

            if parking_start_time is not None:
                wait_minutes = float(parking_start_time - entry_time)

                vehicle["parking_accepted"] = True
                vehicle["actual_parking_start_time"] = float(parking_start_time)
                vehicle["parking_wait_time_minutes"] = float(wait_minutes)
                vehicle["parking_queue_timeout_minutes"] = float(
                    parking_queue_max_wait_minutes
                )

                if wait_minutes > 1e-9:
                    vehicle["entered_parking_queue"] = True
                    vehicle["parked_after_queue"] = True
                    vehicle["parking_queue_entry_time"] = float(entry_time)

                    self.add_waiting_interval(
                        waiting_array=waiting_array,
                        start_time=entry_time,
                        end_time=parking_start_time
                    )

                realized_activities = self.shift_activities_by_minutes(
                    activities=planned_activities,
                    shift_minutes=wait_minutes
                )

                exit_time = vehicle["planned_exit_time"] + wait_minutes
                parking_exit_time = (
                    vehicle["planned_parking_exit_time"] + wait_minutes
                )

                vehicle["exit_time"] = float(exit_time)

                self.record_exit(
                    exits_array=exits_array,
                    exit_time=exit_time
                )

                carryover_record = self.add_parking_interval(
                    parked_array=parked_array,
                    entry_time=parking_start_time,
                    exit_time=parking_exit_time
                )

                if carryover_record is not None:
                    carryover_record.update({
                        "vehicle_id": vehicle["vehicle_id"],
                        "agent_type": vehicle["agent_type"]
                    })
                    next_day_carryover_parking_records.append(carryover_record)

                self.update_vehicle_service_status(
                    vehicle=vehicle,
                    planned_activities=planned_activities,
                    realized_activities=realized_activities
                )

                realized_activity_records.extend(realized_activities)
                continue

            # --------------------------------------------------
            # Case 2: Vehicle requires parking, waits if enabled,
            # but still cannot park. It leaves after timeout.
            # --------------------------------------------------
            vehicle["parking_accepted"] = False
            vehicle["entered_parking_queue"] = parking_queue_max_wait_minutes > 0
            vehicle["left_after_queue_timeout"] = (
                parking_queue_max_wait_minutes > 0
            )
            vehicle["parking_queue_entry_time"] = float(entry_time)
            vehicle["parking_queue_timeout_minutes"] = float(
                parking_queue_max_wait_minutes
            )
            vehicle["parking_wait_time_minutes"] = float(
                parking_queue_max_wait_minutes
            )

            timeout_time = entry_time + parking_queue_max_wait_minutes
            vehicle["parking_rejection_time"] = float(timeout_time)
            vehicle["exit_time"] = float(timeout_time)

            timeout_minute = int(np.floor(timeout_time))

            if 0 <= timeout_minute < 1440:
                rejected_array[timeout_minute] += 1

            if parking_queue_max_wait_minutes > 0:
                self.add_waiting_interval(
                    waiting_array=waiting_array,
                    start_time=entry_time,
                    end_time=timeout_time
                )

            self.record_exit(
                exits_array=exits_array,
                exit_time=timeout_time
            )

            if vehicle["has_non_fuel_parking_required_activities"]:
                vehicle["parking_required_activities_removed"] = True

            realized_activities = []

            self.update_vehicle_service_status(
                vehicle=vehicle,
                planned_activities=planned_activities,
                realized_activities=realized_activities
            )

            realized_activity_records.extend(realized_activities)

        if facility_has_tpas:
            self.reclassify_tpas_diverted_trucks(
                vehicle_records=vehicle_records,
                truck_arrivals=truck_arrivals,
                truck_exits=truck_exits,
                truck_rejected_parking=truck_rejected_parking
            )

        passenger_utilization = passenger_parked / max(passenger_capacity, 1)
        truck_utilization = truck_parked / max(truck_capacity, 1)

        minute_profile = []

        for minute in range(1440):
            minute_profile.append({
                "minute": int(minute),

                "passenger_arrivals": int(passenger_arrivals[minute]),
                "truck_arrivals": int(truck_arrivals[minute]),

                "passenger_exits": int(passenger_exits[minute]),
                "truck_exits": int(truck_exits[minute]),

                "passenger_rejected_parking": int(
                    passenger_rejected_parking[minute]
                ),
                "truck_rejected_parking": int(
                    truck_rejected_parking[minute]
                ),

                "passenger_waiting_for_parking": int(
                    passenger_waiting_for_parking[minute]
                ),
                "truck_waiting_for_parking": int(
                    truck_waiting_for_parking[minute]
                ),

                "passenger_parked": int(passenger_parked[minute]),
                "truck_parked": int(truck_parked[minute]),

                "passenger_parking_utilization": float(
                    passenger_utilization[minute]
                ),
                "truck_parking_utilization": float(
                    truck_utilization[minute]
                )
            })

        return (
            minute_profile,
            realized_activity_records,
            next_day_carryover_parking_records
        )

    def find_parking_start_with_wait(
        self,
        parked_array,
        capacity,
        entry_time,
        planned_parking_exit_time,
        max_wait_minutes
    ):
        if capacity <= 0:
            return None

        parking_duration = float(planned_parking_exit_time - entry_time)

        if parking_duration <= 0:
            parking_duration = 1.0

        start_minute = int(np.floor(entry_time))
        max_start_minute = int(np.floor(entry_time + max_wait_minutes))

        start_minute = max(0, start_minute)
        max_start_minute = min(1439, max_start_minute)

        for candidate_start_minute in range(start_minute, max_start_minute + 1):
            candidate_start_time = float(candidate_start_minute)
            candidate_exit_time = candidate_start_time + parking_duration

            if self.parking_available_for_today_interval(
                parked_array=parked_array,
                capacity=capacity,
                entry_time=candidate_start_time,
                exit_time=candidate_exit_time
            ):
                return candidate_start_time

        return None

    def shift_activities_by_minutes(self, activities, shift_minutes):
        shifted_activities = []

        for activity in activities:
            new_activity = copy.deepcopy(activity)
            new_activity["start_time"] = float(
                new_activity["start_time"] + shift_minutes
            )
            new_activity["end_time"] = float(
                new_activity["end_time"] + shift_minutes
            )
            shifted_activities.append(new_activity)

        return shifted_activities

    def add_waiting_interval(self, waiting_array, start_time, end_time):
        start = int(np.floor(start_time))
        end = int(np.floor(end_time))

        start = max(0, start)
        end = min(1440, end)

        if end > start:
            waiting_array[start:end] += 1

    def parking_available_for_today_interval(
        self,
        parked_array,
        capacity,
        entry_time,
        exit_time
    ):
        if capacity <= 0:
            return False

        start = int(np.floor(entry_time))
        end = int(np.ceil(exit_time))

        if end <= start:
            end = start + 1

        today_start = max(0, start)
        today_end = min(1440, end)

        if today_start >= today_end:
            return True

        return bool(np.all(parked_array[today_start:today_end] < capacity))

    def get_non_fuel_activities(self, activities):
        return [
            activity for activity in activities
            if activity.get("activity") != "gas_station"
        ]

    def has_activity(self, activities, activity_name):
        return any(
            activity.get("activity") == activity_name
            for activity in activities
        )

    def get_planned_exit_time(self, entry_time, activities):
        if activities:
            return max(activity["end_time"] for activity in activities)

        return entry_time + 1.0

    def rebuild_truck_gas_station_timeline(self, vehicle, activities):
        if not activities:
            return []

        entry_time = vehicle["entry_time"]

        activity_units = self.group_activity_units(activities)

        gas_units = [
            unit for unit in activity_units
            if unit["activity"] == "gas_station"
        ]

        if not gas_units:
            return []

        gas_duration = max(unit["duration"] for unit in gas_units)

        vehicle["gas_station_buffer_used"] = True
        vehicle["gas_station_buffer_minutes"] = float(gas_duration)

        other_units = [
            unit for unit in activity_units
            if unit["activity"] != "gas_station"
        ]

        other_units = sorted(
            other_units,
            key=lambda unit: (
                unit.get("activity_order", 999),
                unit.get("start_time", entry_time)
            )
        )

        selected_other_units = list(other_units)

        while self.total_unit_duration(selected_other_units) > gas_duration:
            if not selected_other_units:
                break
            selected_other_units.pop()

        rebuilt = []

        for gas_unit in gas_units:
            for record in gas_unit["records"]:
                new_record = copy.deepcopy(record)
                new_record["start_time"] = float(entry_time)
                new_record["end_time"] = float(entry_time + gas_duration)
                rebuilt.append(new_record)

        current_time = entry_time

        for unit in selected_other_units:
            unit_start = current_time
            unit_end = unit_start + unit["duration"]

            if unit_end > entry_time + gas_duration:
                break

            for record in unit["records"]:
                new_record = copy.deepcopy(record)
                new_record["start_time"] = float(unit_start)
                new_record["end_time"] = float(unit_end)
                rebuilt.append(new_record)

            current_time = unit_end

        return rebuilt

    def group_activity_units(self, activities):
        units = {}
        order = []

        for idx, activity in enumerate(activities):
            group_id = activity.get("activity_group_id")

            if group_id is None:
                key = (
                    "individual",
                    activity.get("traveler_id"),
                    activity.get("activity"),
                    idx
                )
            else:
                key = (
                    "group",
                    group_id
                )

            if key not in units:
                units[key] = {
                    "key": key,
                    "activity": activity.get("activity"),
                    "need": activity.get("need"),
                    "activity_order": activity.get("activity_order", 999),
                    "start_time": activity.get("start_time", 0.0),
                    "duration": float(activity.get("duration", 0.0)),
                    "records": []
                }
                order.append(key)

            units[key]["records"].append(activity)
            units[key]["duration"] = max(
                units[key]["duration"],
                float(activity.get("duration", 0.0))
            )

        return [units[key] for key in order]

    def total_unit_duration(self, units):
        return sum(unit["duration"] for unit in units)

    def rebuild_non_parking_timeline(self, vehicle, activities):
        if not activities:
            return []

        rebuilt = []
        current_time_by_traveler = {}

        for activity in sorted(
            activities,
            key=lambda x: (
                x.get("activity_order", 999),
                x.get("start_time", vehicle["entry_time"])
            )
        ):
            new_activity = copy.deepcopy(activity)

            traveler_id = new_activity["traveler_id"]
            current_time = current_time_by_traveler.get(
                traveler_id,
                vehicle["entry_time"]
            )

            duration = new_activity["duration"]

            new_activity["start_time"] = float(current_time)
            new_activity["end_time"] = float(current_time + duration)

            current_time_by_traveler[traveler_id] = current_time + duration

            rebuilt.append(new_activity)

        return rebuilt

    def get_exit_time_from_activities(self, entry_time, activities):
        if not activities:
            return entry_time

        return max(activity["end_time"] for activity in activities)

    def add_parking_interval(
        self,
        parked_array,
        entry_time,
        exit_time
    ):
        start = int(np.floor(entry_time))
        end = int(np.ceil(exit_time))

        if end <= start:
            end = start + 1

        today_start = max(0, start)
        today_end = min(1440, end)

        if today_start < today_end:
            parked_array[today_start:today_end] += 1

        if end > 1440:
            return {
                "carryover_start_time": 0,
                "carryover_exit_time": int(min(end - 1440, 1440))
            }

        return None

    def record_exit(self, exits_array, exit_time):
        exit_minute = int(np.ceil(exit_time))

        if 0 <= exit_minute < 1440:
            exits_array[exit_minute] += 1

    def count_activity_units(self, activities):
        if not activities:
            return 0

        return len(self.group_activity_units(activities))

    def update_vehicle_service_status(
        self,
        vehicle,
        planned_activities,
        realized_activities
    ):
        planned_units = self.count_activity_units(planned_activities)
        realized_units = self.count_activity_units(realized_activities)

        removed_units = max(0, planned_units - realized_units)

        vehicle["n_planned_activity_units"] = int(planned_units)
        vehicle["n_realized_activity_units"] = int(realized_units)
        vehicle["n_removed_activity_units"] = int(removed_units)

        vehicle["activity_items_removed"] = removed_units > 0

        if planned_units == 0:
            vehicle["fully_serviced"] = True
            vehicle["partially_serviced"] = False
            vehicle["unserviced"] = False
            vehicle["service_status"] = "fully_serviced"

        elif realized_units >= planned_units:
            vehicle["fully_serviced"] = True
            vehicle["partially_serviced"] = False
            vehicle["unserviced"] = False
            vehicle["service_status"] = "fully_serviced"

        elif realized_units > 0:
            vehicle["fully_serviced"] = False
            vehicle["partially_serviced"] = True
            vehicle["unserviced"] = False
            vehicle["service_status"] = "partially_serviced"

        else:
            vehicle["fully_serviced"] = False
            vehicle["partially_serviced"] = False
            vehicle["unserviced"] = True
            vehicle["service_status"] = "unserviced"

    def reclassify_tpas_diverted_trucks(
        self,
        vehicle_records,
        truck_arrivals,
        truck_exits,
        truck_rejected_parking
    ):
        for vehicle in vehicle_records:
            if vehicle.get("agent_type") != "truck":
                continue

            if not vehicle.get("parking_sign_usage", False):
                continue

            if vehicle.get("service_status") != "unserviced":
                continue

            entry_minute = int(np.floor(vehicle["entry_time"]))

            rejection_time = vehicle.get(
                "parking_rejection_time",
                vehicle.get("entry_time", 0.0)
            )
            rejection_minute = int(np.floor(rejection_time))

            exit_minute = int(
                np.ceil(vehicle.get("exit_time", vehicle["entry_time"]))
            )

            if 0 <= entry_minute < 1440:
                truck_arrivals[entry_minute] = max(
                    0,
                    truck_arrivals[entry_minute] - 1
                )

            if 0 <= rejection_minute < 1440:
                if vehicle.get("parking_accepted") is False:
                    truck_rejected_parking[rejection_minute] = max(
                        0,
                        truck_rejected_parking[rejection_minute] - 1
                    )

            if 0 <= exit_minute < 1440:
                truck_exits[exit_minute] = max(
                    0,
                    truck_exits[exit_minute] - 1
                )

            vehicle["tpas_diverted"] = True
            vehicle["tpas_reclassified"] = True

            vehicle["fully_serviced"] = False
            vehicle["partially_serviced"] = False
            vehicle["unserviced"] = False
            vehicle["service_status"] = "tpas_diverted"

            vehicle["parking_accepted"] = None
            vehicle["parking_required_activities_removed"] = False
            vehicle["activity_items_removed"] = False
            vehicle["n_realized_activity_units"] = 0
            vehicle["n_removed_activity_units"] = 0

            vehicle["entered_parking_queue"] = False
            vehicle["parked_after_queue"] = False
            vehicle["left_after_queue_timeout"] = False
            vehicle["parking_wait_time_minutes"] = 0.0

    def summarize(self, minute_profile, vehicle_records, facility_context=None):
        passenger_utils = [
            row["passenger_parking_utilization"]
            for row in minute_profile
        ]

        truck_utils = [
            row["truck_parking_utilization"]
            for row in minute_profile
        ]

        passenger_vehicles = [
            vehicle for vehicle in vehicle_records
            if vehicle["agent_type"] == "passenger"
        ]

        truck_vehicles = [
            vehicle for vehicle in vehicle_records
            if vehicle["agent_type"] == "truck"
        ]

        baseline_captured_passenger_vehicles = 0.0
        baseline_captured_truck_vehicles = 0.0
        baseline_captured_total_vehicles = 0.0

        if facility_context is not None:
            baseline_captured_passenger_vehicles = float(
                facility_context.get("baseline_captured_passenger_vehicles", 0.0)
            )

            baseline_captured_truck_vehicles = float(
                facility_context.get("baseline_captured_truck_vehicles", 0.0)
            )

            baseline_captured_total_vehicles = float(
                facility_context.get("baseline_captured_total_vehicles", 0.0)
            )

        total_summary = self.summarize_vehicle_group(
            vehicles=vehicle_records,
            prefix="",
            baseline_captured_vehicles=baseline_captured_total_vehicles
        )

        passenger_summary = self.summarize_vehicle_group(
            vehicles=passenger_vehicles,
            prefix="passenger_",
            baseline_captured_vehicles=baseline_captured_passenger_vehicles
        )

        truck_summary = self.summarize_vehicle_group(
            vehicles=truck_vehicles,
            prefix="truck_",
            baseline_captured_vehicles=baseline_captured_truck_vehicles
        )

        summary = {
            "passenger_avg_utilization": float(np.mean(passenger_utils)),
            "truck_avg_utilization": float(np.mean(truck_utils)),
            "passenger_max_utilization": float(np.max(passenger_utils)),
            "truck_max_utilization": float(np.max(truck_utils)),

            "baseline_captured_passenger_vehicles": float(
                baseline_captured_passenger_vehicles
            ),
            "baseline_captured_truck_vehicles": float(
                baseline_captured_truck_vehicles
            ),
            "baseline_captured_total_vehicles": float(
                baseline_captured_total_vehicles
            )
        }

        summary.update(total_summary)
        summary.update(passenger_summary)
        summary.update(truck_summary)

        return summary

    def summarize_vehicle_group(
        self,
        vehicles,
        prefix="",
        baseline_captured_vehicles=0.0
    ):
        tpas_diverted_count = sum(
            1 for vehicle in vehicles
            if vehicle.get("tpas_diverted", False)
        )

        active_vehicles = [
            vehicle for vehicle in vehicles
            if not vehicle.get("tpas_diverted", False)
        ]

        total_vehicles = len(active_vehicles)

        parking_required_count = sum(
            1 for vehicle in active_vehicles
            if vehicle["requires_parking"]
        )

        parking_accepted_count = sum(
            1 for vehicle in active_vehicles
            if vehicle["parking_accepted"] is True
        )

        parking_rejected_count = sum(
            1 for vehicle in active_vehicles
            if vehicle["parking_accepted"] is False
        )

        parking_required_removed_count = sum(
            1 for vehicle in active_vehicles
            if vehicle["parking_required_activities_removed"]
        )

        activity_items_removed_count = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("activity_items_removed", False)
        )

        gas_station_buffer_used_count = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("gas_station_buffer_used", False)
        )

        fuel_only_count = sum(
            1 for vehicle in active_vehicles
            if (
                vehicle.get("has_gas_station_activity", False)
                and not vehicle.get("has_non_fuel_activities", False)
            )
        )

        fully_serviced_vehicles = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("fully_serviced", False)
        )

        partially_serviced_vehicles = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("partially_serviced", False)
        )

        unserviced_vehicles = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("unserviced", False)
        )

        lost_vehicles = partially_serviced_vehicles + unserviced_vehicles

        shifted_vehicles = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("shifted_by_unsatisfied_adjustment", False)
        )

        shifted_lost_vehicles = sum(
            1 for vehicle in active_vehicles
            if (
                vehicle.get("shifted_by_unsatisfied_adjustment", False)
                and vehicle.get("service_status") in [
                    "partially_serviced",
                    "unserviced"
                ]
            )
        )

        entered_queue_count = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("entered_parking_queue", False)
        )

        parked_after_queue_count = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("parked_after_queue", False)
        )

        left_after_queue_timeout_count = sum(
            1 for vehicle in active_vehicles
            if vehicle.get("left_after_queue_timeout", False)
        )

        if entered_queue_count > 0:
            avg_parking_wait_time = float(np.mean([
                vehicle.get("parking_wait_time_minutes", 0.0)
                for vehicle in active_vehicles
                if vehicle.get("entered_parking_queue", False)
            ]))
        else:
            avg_parking_wait_time = 0.0

        planned_activity_units = sum(
            vehicle.get("n_planned_activity_units", 0)
            for vehicle in active_vehicles
        )

        realized_activity_units = sum(
            vehicle.get("n_realized_activity_units", 0)
            for vehicle in active_vehicles
        )

        removed_activity_units = sum(
            vehicle.get("n_removed_activity_units", 0)
            for vehicle in active_vehicles
        )

        return {
            f"{prefix}tpas_diverted_vehicles": int(tpas_diverted_count),

            f"{prefix}raw_total_vehicles_before_tpas_reclassification": int(
                len(vehicles)
            ),

            f"{prefix}total_vehicles": int(total_vehicles),

            f"{prefix}parking_required_vehicles": int(parking_required_count),
            f"{prefix}parking_accepted_vehicles": int(parking_accepted_count),
            f"{prefix}parking_rejected_vehicles": int(parking_rejected_count),
            f"{prefix}parking_required_activities_removed_vehicles": int(
                parking_required_removed_count
            ),

            f"{prefix}entered_parking_queue_vehicles": int(entered_queue_count),
            f"{prefix}parked_after_queue_vehicles": int(
                parked_after_queue_count
            ),
            f"{prefix}left_after_queue_timeout_vehicles": int(
                left_after_queue_timeout_count
            ),
            f"{prefix}avg_parking_wait_time_minutes": float(
                avg_parking_wait_time
            ),

            f"{prefix}activity_items_removed_vehicles": int(
                activity_items_removed_count
            ),

            f"{prefix}gas_station_buffer_used_vehicles": int(
                gas_station_buffer_used_count
            ),
            f"{prefix}fuel_only_vehicles": int(fuel_only_count),

            f"{prefix}parking_rejection_rate": (
                float(parking_rejected_count / parking_required_count)
                if parking_required_count > 0
                else 0.0
            ),

            f"{prefix}fully_serviced_vehicles": int(fully_serviced_vehicles),
            f"{prefix}partially_serviced_vehicles": int(
                partially_serviced_vehicles
            ),
            f"{prefix}unserviced_vehicles": int(unserviced_vehicles),

            f"{prefix}fully_serviced_vehicle_rate": (
                float(fully_serviced_vehicles / total_vehicles)
                if total_vehicles > 0
                else 0.0
            ),

            f"{prefix}partially_serviced_vehicle_rate": (
                float(partially_serviced_vehicles / total_vehicles)
                if total_vehicles > 0
                else 0.0
            ),

            f"{prefix}unserviced_vehicle_rate": (
                float(unserviced_vehicles / total_vehicles)
                if total_vehicles > 0
                else 0.0
            ),

            f"{prefix}lost_vehicles": int(lost_vehicles),

            f"{prefix}shifted_vehicles": int(shifted_vehicles),

            f"{prefix}shifted_lost_vehicles": int(shifted_lost_vehicles),

            f"{prefix}shifted_lost_rate": (
                float(shifted_lost_vehicles / shifted_vehicles)
                if shifted_vehicles > 0
                else 0.0
            ),

            f"{prefix}lost_rate_same_day": (
                float(lost_vehicles / total_vehicles)
                if total_vehicles > 0
                else 0.0
            ),

            f"{prefix}lost_rate_baseline_capture": (
                float(lost_vehicles / baseline_captured_vehicles)
                if baseline_captured_vehicles > 0
                else 0.0
            ),

            f"{prefix}lost_vehicle_rate": (
                float(lost_vehicles / total_vehicles)
                if total_vehicles > 0
                else 0.0
            ),

            f"{prefix}planned_activity_units": int(planned_activity_units),
            f"{prefix}realized_activity_units": int(realized_activity_units),
            f"{prefix}removed_activity_units": int(removed_activity_units),

            f"{prefix}activity_completion_rate": (
                float(realized_activity_units / planned_activity_units)
                if planned_activity_units > 0
                else 1.0
            )
        }