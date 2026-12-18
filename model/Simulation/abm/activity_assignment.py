# abm/activity_assignment.py

import numpy as np


class ActivityAssignmentModel:
    def __init__(self, activity_params, system_params=None, random_seed=None):
        self.params = activity_params
        self.system_params = system_params or {}
        self.rng = np.random.default_rng(random_seed)

    def assign(self, traveler_records, facility_context=None):
        activity_records = []
        travelers_by_vehicle = self.group_travelers_by_vehicle(traveler_records)

        population_context = self.build_population_context(
            traveler_records=traveler_records
        )

        for vehicle_id, travelers in travelers_by_vehicle.items():
            vehicle_activity_records = []

            # 1. Required activities first
            vehicle_activity_records.extend(
                self.plan_required_activities(
                    vehicle_id=vehicle_id,
                    travelers=travelers,
                    facility_context=facility_context
                )
            )

            # 2. Optional individual activities
            for traveler in travelers:
                vehicle_activity_records.extend(
                    self.plan_individual_activities(
                        traveler=traveler,
                        facility_context=facility_context,
                        population_context=population_context
                    )
                )

            # 3. Optional joint activities
            vehicle_activity_records.extend(
                self.plan_joint_activities(
                    vehicle_id=vehicle_id,
                    travelers=travelers,
                    facility_context=facility_context,
                    population_context=population_context
                )
            )

            # 4. Remove duplicate optional/required activities
            vehicle_activity_records = self.remove_duplicate_vehicle_activities(
                vehicle_activity_records
            )

            # 5. Schedule by activity order
            vehicle_activity_records = self.schedule_vehicle_activities(
                travelers=travelers,
                activity_records=vehicle_activity_records
            )

            activity_records.extend(vehicle_activity_records)

        return activity_records

    def group_travelers_by_vehicle(self, traveler_records):
        travelers_by_vehicle = {}

        for traveler in traveler_records:
            vehicle_id = traveler["vehicle_id"]
            travelers_by_vehicle.setdefault(vehicle_id, []).append(traveler)

        return travelers_by_vehicle

    def plan_individual_activities(self, traveler, facility_context=None, population_context=None):
        records = []

        agent_type = traveler["agent_type"]
        activity_needs = self.params[agent_type]

        for need_name, need_info in activity_needs.items():
            if need_info.get("activity_level") != "individual":
                continue

            if not self.should_do_need(
                traveler=traveler,
                need_name=need_name,
                need_info=need_info,
                facility_context=facility_context,
                population_context=population_context
            ):
                continue

            selected_option_name, selected_option = self.select_activity_option(
                traveler=traveler,
                need_name=need_name,
                need_info=need_info,
                facility_context=facility_context,
                current_time=traveler["entry_time"],
                population_context=population_context
            )

            if selected_option is None:
                continue

            records.append(
                self.create_activity_record(
                    traveler=traveler,
                    vehicle_id=traveler["vehicle_id"],
                    need_name=need_name,
                    option_name=selected_option_name,
                    option_info=selected_option,
                    need_info=need_info,
                    activity_level="individual",
                    activity_group_id=None,
                    is_required_activity=False,
                    group_size=1,
                    spending_owner=True,
                    facility_context=facility_context
                )
            )

        return records

    def plan_joint_activities(self, vehicle_id, travelers, facility_context=None, population_context=None):
        records = []

        representative = travelers[0]
        agent_type = representative["agent_type"]
        activity_needs = self.params[agent_type]

        for need_name, need_info in activity_needs.items():
            if need_info.get("activity_level") != "joint":
                continue

            if not self.should_do_need(
                traveler=representative,
                need_name=need_name,
                need_info=need_info,
                facility_context=facility_context,
                population_context=population_context
            ):
                continue

            selected_option_name, selected_option = self.select_activity_option(
                traveler=representative,
                need_name=need_name,
                need_info=need_info,
                facility_context=facility_context,
                current_time=representative["entry_time"],
                population_context=population_context
            )

            if selected_option is None:
                continue

            group_id = self.make_activity_group_id(
                vehicle_id=vehicle_id,
                activity_name=selected_option_name,
                is_required=False
            )

            duration = self.sample_activity_duration(
                traveler=representative,
                need_name=need_name,
                option_name=selected_option_name,
                option_info=selected_option,
                facility_context=facility_context
            )
            
            spending_details = self.compute_group_spending(
                option_info=selected_option,
                group_size=len(travelers)
            )

            for i, traveler in enumerate(travelers):
                records.append(
                    self.create_activity_record(
                        traveler=traveler,
                        vehicle_id=vehicle_id,
                        need_name=need_name,
                        option_name=selected_option_name,
                        option_info=selected_option,
                        need_info=need_info,
                        activity_level="joint",
                        activity_group_id=group_id,
                        is_required_activity=False,
                        group_size=len(travelers),
                        duration=duration,
                        spending_details=spending_details if i == 0 else None,
                        spending_owner=i == 0
                    )
                )

        return records

    def plan_required_activities(self, vehicle_id, travelers, facility_context=None):
        records = []

        representative = travelers[0]
        agent_type = representative["agent_type"]

        required_activities = self.collect_required_activities(travelers)

        if not required_activities:
            return records

        for required_activity in required_activities:
            match = self.find_activity_option(
                agent_type=agent_type,
                option_name=required_activity
            )

            if match is None:
                raise ValueError(
                    f"Required activity '{required_activity}' was not found "
                    f"in activity_params for agent_type='{agent_type}'."
                )

            need_name, need_info, option_name, option_info = match

            if not self.option_is_available(option_info, facility_context):
                continue

            group_id = self.make_activity_group_id(
                vehicle_id=vehicle_id,
                activity_name=option_name,
                is_required=True
            )

            duration = self.sample_activity_duration(
                traveler=representative,
                need_name=need_name,
                option_name=option_name,
                option_info=option_info,
                facility_context=facility_context
            )

            spending_details = self.compute_group_spending(
                option_info=option_info,
                group_size=len(travelers)
            )

            for i, traveler in enumerate(travelers):
                records.append(
                    self.create_activity_record(
                        traveler=traveler,
                        vehicle_id=vehicle_id,
                        need_name=need_name,
                        option_name=option_name,
                        option_info=option_info,
                        need_info=need_info,
                        activity_level="joint",
                        activity_group_id=group_id,
                        is_required_activity=True,
                        group_size=len(travelers),
                        duration=duration,
                        spending_details=spending_details if i == 0 else None,
                        spending_owner=i == 0
                    )
                )

        return records

    def collect_required_activities(self, travelers):
        required = []

        for traveler in travelers:
            required.extend(traveler.get("required_activities", []))

        return list(dict.fromkeys(required))

    def find_activity_option(self, agent_type, option_name):
        activity_needs = self.params[agent_type]

        for need_name, need_info in activity_needs.items():
            options = need_info.get("options", {})

            if option_name in options:
                return need_name, need_info, option_name, options[option_name]

        return None

    def create_activity_record(
        self,
        traveler,
        vehicle_id,
        need_name,
        option_name,
        option_info,
        need_info,
        activity_level,
        activity_group_id,
        is_required_activity,
        group_size,
        duration=None,
        spending_amount=None,
        spending_details=None,
        spending_owner=True,
        facility_context=None
    ):
        
        if duration is None:
            duration = self.sample_activity_duration(
                traveler=traveler,
                need_name=need_name,
                option_name=option_name,
                option_info=option_info,
                facility_context=facility_context
            )

        if not spending_owner:
            spending_details = {
                "spending_amount": 0.0,
                "fuel_type": None,
                "gasoline_gallons": 0.0,
                "diesel_gallons": 0.0,
                "total_fuel_gallons": 0.0,
                "is_fuel_spending": False,
            }
        else:
            if spending_details is None:
                spending_details = self.sample_spending_details(
                    option_info.get("spending")
                )

            if spending_amount is not None:
                spending_details["spending_amount"] = float(spending_amount)

        return {
            "traveler_id": traveler["traveler_id"],
            "vehicle_id": vehicle_id,
            "agent_type": traveler["agent_type"],

            "demand_segment": traveler.get("demand_segment", "baseline"),
            "demand_source": traveler.get("demand_source", "baseline"),
            "scenario_id": traveler.get("scenario_id"),

            "need": need_name,
            "activity": option_name,
            "activity_level": activity_level,
            "activity_group_id": activity_group_id,
            "is_required_activity": bool(is_required_activity),
            "activity_order": self.get_activity_order(
                need_info=need_info,
                option_info=option_info
            ),

            "parking_required": option_info.get(
                "parking_required",
                need_info.get("parking_required", True)
            ),
            "inside_building": option_info.get("inside_building", False),

            "start_time": None,
            "duration": float(duration),
            "end_time": None,

            "spending_amount": float(spending_details["spending_amount"]),
            "spending_owner": bool(spending_owner),
            "group_size": int(group_size),

            "fuel_type": spending_details.get("fuel_type"),
            "gasoline_gallons": float(spending_details.get("gasoline_gallons", 0.0)),
            "diesel_gallons": float(spending_details.get("diesel_gallons", 0.0)),
            "total_fuel_gallons": float(spending_details.get("total_fuel_gallons", 0.0)),
            "is_fuel_spending": bool(spending_details.get("is_fuel_spending", False)),
        }

    def schedule_vehicle_activities(self, travelers, activity_records):
        if not activity_records:
            return activity_records

        entry_time_by_traveler = {
            traveler["traveler_id"]: float(traveler["entry_time"])
            for traveler in travelers
        }

        current_time_by_traveler = dict(entry_time_by_traveler)

        activity_units = self.group_activity_units(activity_records)

        activity_units = sorted(
            activity_units,
            key=lambda unit: (
                unit.get("activity_order", 999),
                unit.get("activity_group_id") or unit["records"][0]["traveler_id"]
            )
        )

        scheduled_records = []

        for unit in activity_units:
            records = unit["records"]
            duration = unit["duration"]

            if unit["activity_level"] == "joint":
                traveler_ids = [record["traveler_id"] for record in records]

                start_time = max(
                    current_time_by_traveler.get(tid, entry_time_by_traveler.get(tid, 0.0))
                    for tid in traveler_ids
                )

                end_time = start_time + duration

                for record in records:
                    record["start_time"] = float(start_time)
                    record["end_time"] = float(end_time)
                    current_time_by_traveler[record["traveler_id"]] = end_time
                    scheduled_records.append(record)

            else:
                record = records[0]
                traveler_id = record["traveler_id"]

                start_time = current_time_by_traveler.get(
                    traveler_id,
                    entry_time_by_traveler.get(traveler_id, 0.0)
                )
                end_time = start_time + duration

                record["start_time"] = float(start_time)
                record["end_time"] = float(end_time)
                current_time_by_traveler[traveler_id] = end_time
                scheduled_records.append(record)

        return scheduled_records

    def group_activity_units(self, activity_records):
        units = {}
        order = []

        for idx, activity in enumerate(activity_records):
            group_id = activity.get("activity_group_id")

            if group_id is None:
                key = (
                    "individual",
                    activity["traveler_id"],
                    activity["activity"],
                    idx
                )
            else:
                key = (
                    "joint",
                    group_id
                )

            if key not in units:
                units[key] = {
                    "key": key,
                    "activity_level": activity["activity_level"],
                    "activity": activity["activity"],
                    "need": activity["need"],
                    "activity_group_id": group_id,
                    "activity_order": activity.get("activity_order", 999),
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

    def remove_duplicate_vehicle_activities(self, activity_records):
        if not activity_records:
            return activity_records

        groups = {}

        for record in activity_records:
            key = (
                record["vehicle_id"],
                record["activity"],
                record["activity_level"]
            )

            groups.setdefault(key, []).append(record)

        filtered = []

        for _, records in groups.items():
            required_records = [
                record for record in records
                if record.get("is_required_activity", False)
            ]

            if required_records:
                required_group_id = required_records[0].get("activity_group_id")
                filtered.extend([
                    record for record in required_records
                    if record.get("activity_group_id") == required_group_id
                ])
            else:
                first_group_id = records[0].get("activity_group_id")

                if first_group_id is None:
                    filtered.append(records[0])
                else:
                    filtered.extend([
                        record for record in records
                        if record.get("activity_group_id") == first_group_id
                    ])

        return filtered

    def make_activity_group_id(self, vehicle_id, activity_name, is_required):
        label = "required" if is_required else "optional"
        return f"{vehicle_id}_{activity_name}_{label}"

    def get_activity_order(self, need_info, option_info):
        return option_info.get(
            "order",
            need_info.get("order", 999)
        )

    def build_population_context(self, traveler_records):
        total_people_by_type = {}
        required_people_by_type_need = {}
        required_options_by_type_need = {}

        for traveler in traveler_records:
            agent_type = traveler["agent_type"]
            total_people_by_type[agent_type] = (
                total_people_by_type.get(agent_type, 0) + 1
            )

            for required_activity in traveler.get("required_activities", []):
                match = self.find_activity_option(
                    agent_type=agent_type,
                    option_name=required_activity
                )

                if match is None:
                    continue

                need_name, _, option_name, _ = match
                key = (agent_type, need_name)

                required_people_by_type_need[key] = (
                    required_people_by_type_need.get(key, 0) + 1
                )

                required_options_by_type_need.setdefault(key, set())
                required_options_by_type_need[key].add(option_name)

        return {
            "total_people_by_type": total_people_by_type,
            "required_people_by_type_need": required_people_by_type_need,
            "required_options_by_type_need": required_options_by_type_need,
            "runtime_need_probabilities": {},
            "runtime_option_weights": {}
        }

    def compute_runtime_need_probability(
        self,
        agent_type,
        need_name,
        target_probability,
        population_context
    ):
        total_people = population_context["total_people_by_type"].get(agent_type, 0)

        if total_people <= 0:
            return 0.0

        required_people = population_context["required_people_by_type_need"].get(
            (agent_type, need_name),
            0
        )

        eligible_optional_people = total_people - required_people

        if eligible_optional_people <= 0:
            return 0.0

        target_count = target_probability * total_people
        remaining_count = max(0.0, target_count - required_people)

        runtime_probability = remaining_count / eligible_optional_people

        return float(np.clip(runtime_probability, 0.0, 1.0))

    def get_runtime_need_probability(
        self,
        traveler,
        need_name,
        need_info,
        facility_context=None,
        population_context=None
    ):
        base_probability = float(need_info["probability"])

        probability_multiplier = self.get_probability_multiplier(
            traveler=traveler,
            need_name=need_name,
            facility_context=facility_context
        )

        adjusted_base_probability = float(
            np.clip(base_probability * probability_multiplier, 0.0, 1.0)
        )

        if facility_context is None or population_context is None:
            return adjusted_base_probability

        agent_type = traveler["agent_type"]

        target_info = (
            facility_context
            .get("activity_need_targets", {})
            .get(agent_type, {})
            .get(need_name)
        )

        if target_info is None:
            return adjusted_base_probability

        target_probability = float(target_info["target_probability"])

        adjusted_target_probability = float(
            np.clip(target_probability * probability_multiplier, 0.0, 1.0)
        )

        context_key = (
            agent_type,
            need_name,
            adjusted_target_probability
        )

        if context_key not in population_context["runtime_need_probabilities"]:
            runtime_probability = self.compute_runtime_need_probability(
                agent_type=agent_type,
                need_name=need_name,
                target_probability=adjusted_target_probability,
                population_context=population_context
            )

            population_context["runtime_need_probabilities"][context_key] = (
                runtime_probability
            )

        return population_context["runtime_need_probabilities"][context_key]

    def should_do_need(
        self,
        traveler,
        need_name,
        need_info,
        facility_context=None,
        population_context=None
    ):
        probability = self.get_runtime_need_probability(
            traveler=traveler,
            need_name=need_name,
            need_info=need_info,
            facility_context=facility_context,
            population_context=population_context
        )

        return self.rng.random() < probability

    def get_runtime_option_weights(
        self,
        agent_type,
        need_name,
        need_info,
        facility_context,
        population_context
    ):
        context_key = (agent_type, need_name)

        if context_key in population_context["runtime_option_weights"]:
            return population_context["runtime_option_weights"][context_key]

        weights = {
            option_name: float(option_info["weight"])
            for option_name, option_info in need_info["options"].items()
        }

        required_options = population_context["required_options_by_type_need"].get(
            (agent_type, need_name),
            set()
        )

        if not required_options:
            population_context["runtime_option_weights"][context_key] = weights
            return weights

        target_info = (
            facility_context
            .get("activity_need_targets", {})
            .get(agent_type, {})
            .get(need_name)
        )

        if target_info is None:
            population_context["runtime_option_weights"][context_key] = weights
            return weights

        target_probability = float(target_info["target_probability"])
        target_probability = float(np.clip(target_probability, 0.0, 1.0))

        base_probability = float(need_info["probability"])

        # Infer the scenario-driven option from required activities.
        # Example: eat_drink need + required restaurant => restaurant is the target option.
        target_option = list(required_options)[0]

        incremental_target_share = max(0.0, target_probability - base_probability)

        if target_option in weights:
            weights[target_option] = max(
                weights[target_option],
                incremental_target_share * 100.0
            )

        population_context["runtime_option_weights"][context_key] = weights
        return weights

    def select_activity_option(
        self,
        traveler,
        need_name,
        need_info,
        facility_context=None,
        current_time=None,
        population_context=None
    ):
        options = need_info["options"]
        available_options = {}

        for option_name, option_info in options.items():
            if not self.option_is_available(option_info, facility_context):
                continue

            if current_time is not None:
                if not self.is_in_time_window(
                    current_time,
                    option_info.get("time_window")
                ):
                    continue

            available_options[option_name] = option_info

        if not available_options:
            return None, None

        option_names = list(available_options.keys())

        weights = np.array(
            [
                self.get_option_weight(
                    traveler=traveler,
                    need_name=need_name,
                    option_name=name,
                    option_info=available_options[name],
                    need_info=need_info,
                    facility_context=facility_context,
                    population_context=population_context
                )
                for name in option_names
            ],
            dtype=float
        )

        if weights.sum() <= 0:
            return None, None

        probabilities = weights / weights.sum()
        selected_name = self.rng.choice(option_names, p=probabilities)

        return selected_name, available_options[selected_name]

    def get_option_weight(
        self,
        traveler,
        need_name,
        option_name,
        option_info,
        need_info,
        facility_context=None,
        population_context=None
    ):
        base_weight = float(option_info["weight"])

        if facility_context is None or population_context is None:
            return base_weight

        agent_type = traveler["agent_type"]

        target_info = (
            facility_context
            .get("activity_need_targets", {})
            .get(agent_type, {})
            .get(need_name)
        )

        if target_info is None:
            return base_weight

        runtime_weights = self.get_runtime_option_weights(
            agent_type=agent_type,
            need_name=need_name,
            need_info=need_info,
            facility_context=facility_context,
            population_context=population_context
        )

        return float(runtime_weights.get(option_name, base_weight))

    def option_is_available(self, option_info, facility_context=None):
        requirements = option_info.get("requires")

        if requirements is None:
            return True

        if facility_context is None:
            return True

        for key, required_value in requirements.items():
            if facility_context.get(key) != required_value:
                return False

        return True

    def is_in_time_window(self, current_time, time_window):
        if time_window is None:
            return True

        start = time_window["start"]
        end = time_window["end"]
        time = current_time % 1440

        if start <= end:
            return start <= time < end
        else:
            return time >= start or time < end
        
    def compute_group_spending(self, option_info, group_size):
        spending_info = option_info.get("spending")
        spending_details = self.sample_spending_details(spending_info)

        if spending_info is not None and spending_info.get("basis") == "per_person":
            spending_details["spending_amount"] *= group_size

        return spending_details

    def sample_quantity(self, quantity_info):
        distribution = quantity_info.get("distribution", "normal")
        min_value = quantity_info.get("min", 0.0)

        if distribution == "normal":
            mean = quantity_info["mean"]
            std = quantity_info["std"]
            value = self.rng.normal(mean, std)

        elif distribution == "lognormal":
            mean = quantity_info["mean"]
            sigma = quantity_info["sigma"]
            mu = np.log(mean) - 0.5 * sigma**2
            value = self.rng.lognormal(mean=mu, sigma=sigma)

        elif distribution == "constant":
            value = quantity_info["value"]

        else:
            raise ValueError(f"Unknown quantity distribution: {distribution}")

        if "max" in quantity_info:
            value = min(value, quantity_info["max"])

        return max(min_value, value)

    def sample_fuel_spending_details(self, spending_info):
        fuel_type = spending_info.get("fuel_type")

        if fuel_type == "gasoline":
            price_key = "gasoline_price_per_gallon"
        elif fuel_type == "diesel":
            price_key = "diesel_price_per_gallon"
        else:
            raise ValueError(f"Unknown fuel_type for fuel spending: {fuel_type}")

        fuel_params = self.system_params.get("fuel", {})

        if price_key not in fuel_params:
            raise ValueError(f"Missing fuel price in system_params['fuel']: {price_key}")

        price_per_gallon = float(fuel_params[price_key])

        gallons_info = spending_info["gallons"]
        gallons = float(self.sample_quantity(gallons_info))

        spending_amount = gallons * price_per_gallon

        gasoline_gallons = gallons if fuel_type == "gasoline" else 0.0
        diesel_gallons = gallons if fuel_type == "diesel" else 0.0

        return {
            "spending_amount": float(spending_amount),
            "fuel_type": fuel_type,
            "gasoline_gallons": float(gasoline_gallons),
            "diesel_gallons": float(diesel_gallons),
            "total_fuel_gallons": float(gallons),
            "is_fuel_spending": True,
        }
    
    def get_probability_multiplier(
        self,
        traveler,
        need_name,
        facility_context=None
    ):
        if facility_context is None:
            return 1.0

        agent_type = traveler["agent_type"]

        probability_multipliers = (
            facility_context
            .get("activity_probability_multipliers", {})
            .get(agent_type, {})
        )

        return float(probability_multipliers.get(need_name, 1.0))

    def get_duration_multiplier(
        self,
        traveler,
        need_name,
        option_name,
        facility_context=None
    ):
        if facility_context is None:
            return 1.0

        agent_type = traveler["agent_type"]

        duration_multipliers = (
            facility_context
            .get("activity_duration_multipliers", {})
            .get(agent_type, {})
        )

        value = duration_multipliers.get(need_name, 1.0)

        if isinstance(value, dict):
            return float(value.get(option_name, 1.0))

        return float(value)
    
    def sample_activity_duration(
        self,
        traveler,
        need_name,
        option_name,
        option_info,
        facility_context=None
    ):
        duration = self.sample_duration(option_info["duration"])

        multiplier = self.get_duration_multiplier(
            traveler=traveler,
            need_name=need_name,
            option_name=option_name,
            facility_context=facility_context
        )

        return duration * multiplier

    def sample_duration(self, duration_info, duration_multiplier=1.0):
        distribution = duration_info.get("distribution", "lognormal")

        if distribution == "lognormal":
            mean = float(duration_info["mean"]) * duration_multiplier
            sigma = float(duration_info.get("sigma", 0.3))

            mu = np.log(mean) - 0.5 * sigma**2
            duration = self.rng.lognormal(mean=mu, sigma=sigma)

            return float(max(duration, 1.0))

        elif distribution in ["uniform", "truncated_uniform"]:
            min_duration = float(duration_info["min"]) * duration_multiplier
            max_duration = float(duration_info["max"]) * duration_multiplier

            if max_duration < min_duration:
                raise ValueError(
                    f"Uniform duration max is smaller than min: {duration_info}"
                )

            duration = self.rng.uniform(min_duration, max_duration)

            return float(max(duration, 1.0))

        else:
            raise ValueError(f"Unknown duration distribution: {distribution}")

    def sample_spending_details(self, spending_info):
        if spending_info is None:
            return {
                "spending_amount": 0.0,
                "fuel_type": None,
                "gasoline_gallons": 0.0,
                "diesel_gallons": 0.0,
                "total_fuel_gallons": 0.0,
                "is_fuel_spending": False,
            }

        if spending_info.get("type") == "fuel":
            return self.sample_fuel_spending_details(spending_info)

        distribution = spending_info.get("distribution", "lognormal")
        min_spending = spending_info.get("min", 0.0)

        if distribution == "lognormal":
            mean = spending_info["mean"]
            sigma = spending_info["sigma"]
            mu = np.log(mean) - 0.5 * sigma**2
            spending = self.rng.lognormal(mean=mu, sigma=sigma)

        elif distribution == "normal":
            mean = spending_info["mean"]
            std = spending_info["std"]
            spending = self.rng.normal(mean, std)

        else:
            raise ValueError(f"Unknown spending distribution: {distribution}")

        if "max" in spending_info:
            spending = min(spending, spending_info["max"])

        spending = max(min_spending, spending)

        return {
            "spending_amount": float(spending),
            "fuel_type": None,
            "gasoline_gallons": 0.0,
            "diesel_gallons": 0.0,
            "total_fuel_gallons": 0.0,
            "is_fuel_spending": False,
        }

    def sample_spending(self, spending_info):
        return self.sample_spending_details(spending_info)["spending_amount"]