# simulation/scenario_manager.py

import copy


class ScenarioManager:
    def __init__(self, scenario_definitions, scenario_schedule):
        self.scenario_definitions = scenario_definitions
        self.scenario_schedule = scenario_schedule
        self.applied_scenarios = set()

    def apply_scenarios(self, time_step, rest_area_context):
        context = copy.deepcopy(rest_area_context)

        for item in self.scenario_schedule:
            scenario_id = item["scenario_id"]
            start_day = item["start_day"]

            if time_step != start_day:
                continue

            scenario = self.scenario_definitions[scenario_id]

            scope = item.get(
                "scope",
                scenario.get("scope_default", "rest_area")
            )

            facility_ids = item.get("facility_ids")
            scenario_effect_multiplier = item.get(
                "scenario_effect_multiplier",
                1.0
            )

            event_key = (
                scenario_id,
                start_day,
                scope,
                tuple(facility_ids or []),
                float(scenario_effect_multiplier)
            )

            if event_key in self.applied_scenarios:
                continue

            if scope == "rest_area":
                self.apply_rest_area_effects(
                    context=context,
                    scenario=scenario
                )

            elif scope == "facility":
                self.apply_facility_effects(
                    context=context,
                    scenario=scenario,
                    facility_ids=facility_ids,
                    scenario_id=scenario_id,
                    scenario_effect_multiplier=scenario_effect_multiplier
                )

            else:
                raise ValueError(f"Unknown scenario scope: {scope}")

            self.applied_scenarios.add(event_key)

        return context

    def apply_rest_area_effects(self, context, scenario):
        effects = scenario.get("rest_area_effects", {})

        for key, value in effects.items():
            context[key] = value

    def apply_facility_effects(
        self,
        context,
        scenario,
        facility_ids=None,
        scenario_id=None,
        scenario_effect_multiplier=1.0
    ):
        effects = scenario.get("facility_effects", {})

        if facility_ids is None:
            facility_ids = list(context["facilities"].keys())

        scenario_effect_multiplier = float(scenario_effect_multiplier)

        for facility_id in facility_ids:
            if facility_id not in context["facilities"]:
                raise ValueError(f"Unknown facility_id in scenario: {facility_id}")

            facility_context = context["facilities"][facility_id]

            for key, value in effects.items():
                if key == "capture_rate_bonuses":
                    self.merge_capture_rate_bonuses(
                        facility_context=facility_context,
                        bonuses=value,
                        scenario_id=scenario_id,
                        scenario_effect_multiplier=scenario_effect_multiplier
                    )

                elif key == "activity_need_targets":
                    self.merge_activity_need_targets(
                        facility_context=facility_context,
                        targets=value,
                        scenario_effect_multiplier=scenario_effect_multiplier
                    )

                elif key == "parking_space_multipliers":
                    self.apply_parking_space_multipliers(
                        facility_context=facility_context,
                        multipliers=value
                    )

                else:
                    facility_context[key] = value

    def merge_capture_rate_bonuses(
        self,
        facility_context,
        bonuses,
        scenario_id,
        scenario_effect_multiplier
    ):
        facility_context.setdefault("capture_rate_bonuses", [])

        for bonus_info in bonuses:
            base_bonus = float(bonus_info["base_bonus"])
            adjusted_bonus = base_bonus * scenario_effect_multiplier

            facility_context["capture_rate_bonuses"].append({
                "scenario_id": scenario_id,
                "source": bonus_info["source"],
                "agent_type": bonus_info["agent_type"],
                "base_bonus": base_bonus,
                "scenario_effect_multiplier": float(scenario_effect_multiplier),
                "adjusted_bonus": float(adjusted_bonus),
                "required_activities": bonus_info.get("required_activities", [])
            })

    def merge_activity_need_targets(
        self,
        facility_context,
        targets,
        scenario_effect_multiplier
    ):
        facility_context.setdefault("activity_need_targets", {})

        for agent_type, needs in targets.items():
            facility_context["activity_need_targets"].setdefault(agent_type, {})

            for need_name, target_info in needs.items():
                adjusted_target_info = dict(target_info)

                if "target_probability" in adjusted_target_info:
                    base_target_probability = float(
                        adjusted_target_info["target_probability"]
                    )

                    adjusted_target_probability = (
                        base_target_probability
                        * scenario_effect_multiplier
                    )

                    adjusted_target_info["base_target_probability"] = (
                        base_target_probability
                    )
                    adjusted_target_info["scenario_effect_multiplier"] = float(
                        scenario_effect_multiplier
                    )
                    adjusted_target_info["target_probability"] = float(
                        max(0.0, min(1.0, adjusted_target_probability))
                    )

                facility_context["activity_need_targets"][agent_type][need_name] = (
                    adjusted_target_info
                )

    def apply_parking_space_multipliers(self, facility_context, multipliers):
        for parking_key, multiplier in multipliers.items():
            if parking_key not in facility_context:
                continue

            initial_key = f"initial_{parking_key}"

            facility_context.setdefault(
                initial_key,
                facility_context[parking_key]
            )

            facility_context[parking_key] = int(
                round(facility_context[initial_key] * float(multiplier))
            )