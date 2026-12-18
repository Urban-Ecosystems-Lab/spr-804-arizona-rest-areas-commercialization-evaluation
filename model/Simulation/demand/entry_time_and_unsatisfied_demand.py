# abm/entry_time_and_unsatisfied_demand.py

import copy
import numpy as np

from .entry_time_sampler import EntryTimeSampler


class EntryTimeAndUnsatisfiedDemandModel:
    def __init__(self, random_seed=None):
        self.rng_by_agent_type = {
            "passenger": np.random.default_rng(
                None if random_seed is None else random_seed + 101
            ),
            "truck": np.random.default_rng(
                None if random_seed is None else random_seed + 202
            )
        }

        self.entry_time_sampler = EntryTimeSampler(random_seed=random_seed)

    def compute(self, demand_output, facility_context):
        vehicle_demand_records = self.build_vehicle_demand_records(
            demand_output=demand_output
        )

        vehicle_demand_records = self.assign_entry_times(
            vehicle_demand_records=vehicle_demand_records,
            facility_context=facility_context
        )

        kept_records, removed_records, adjustment_summary = (
            self.apply_time_bin_unsatisfied_adjustment(
                vehicle_demand_records=vehicle_demand_records,
                facility_context=facility_context
            )
        )

        return {
            "vehicle_demand_records": kept_records,
            "unsatisfied_removed_vehicles": removed_records,
            "summary": adjustment_summary
        }

    def build_vehicle_demand_records(self, demand_output):
        records = []

        baseline_by_type = demand_output.get("baseline_vehicles_by_type", {})
        induced_vehicles = demand_output.get("induced_vehicles", [])

        vehicle_counter = 0

        for agent_type, count in baseline_by_type.items():
            count = int(count)

            for _ in range(count):
                records.append({
                    "demand_vehicle_id": f"{agent_type}_baseline_{vehicle_counter}",
                    "vehicle_id": f"{agent_type}_baseline_{vehicle_counter}",
                    "agent_type": agent_type,
                    "demand_segment": "baseline",
                    "source": "baseline",
                    "required_activities": [],
                    "scenario_id": None,
                    "entry_time": None
                })
                vehicle_counter += 1

        for induced_idx, item in enumerate(induced_vehicles):
            agent_type = item["agent_type"]
            count = int(item["vehicles"])

            for _ in range(count):
                records.append({
                    "demand_vehicle_id": f"{agent_type}_induced_{induced_idx}_{vehicle_counter}",
                    "vehicle_id": f"{agent_type}_induced_{induced_idx}_{vehicle_counter}",
                    "agent_type": agent_type,
                    "demand_segment": "induced",
                    "source": item.get("source"),
                    "required_activities": copy.deepcopy(
                        item.get("required_activities", [])
                    ),
                    "scenario_id": item.get("scenario_id"),
                    "base_bonus": item.get("base_bonus"),
                    "scenario_effect_multiplier": item.get(
                        "scenario_effect_multiplier"
                    ),
                    "adjusted_bonus": item.get("adjusted_bonus"),
                    "entry_time": None
                })
                vehicle_counter += 1

        return records

    def assign_entry_times(self, vehicle_demand_records, facility_context):
        records = copy.deepcopy(vehicle_demand_records)

        for agent_type in ["passenger", "truck"]:
            agent_records = [
                record for record in records
                if record["agent_type"] == agent_type
            ]

            if not agent_records:
                continue

            entry_times_by_vehicle = self.sample_entry_times_by_vehicle(
                vehicle_records=agent_records,
                agent_type=agent_type,
                facility_context=facility_context
            )

            for record in agent_records:
                vehicle_id = record["vehicle_id"]
                record["entry_time"] = float(entry_times_by_vehicle[vehicle_id])

        records.sort(key=lambda x: x["entry_time"])

        return records

    def sample_entry_times_by_vehicle(
        self,
        vehicle_records,
        agent_type,
        facility_context
    ):
        vehicle_ids = sorted(
            {record["vehicle_id"] for record in vehicle_records}
        )

        entry_time_distribution = facility_context.get(
            "entry_time_distribution",
            {}
        )

        if agent_type not in entry_time_distribution:
            raise ValueError(
                f"Missing entry_time_distribution for agent_type={agent_type} "
                f"in facility_id={facility_context.get('facility_id')}"
            )

        entry_times = self.entry_time_sampler.sample(
            n=len(vehicle_ids),
            agent_type=agent_type,
            entry_time_distribution=entry_time_distribution
        )

        return {
            vehicle_id: float(entry_times[i])
            for i, vehicle_id in enumerate(vehicle_ids)
        }

    def apply_time_bin_unsatisfied_adjustment(
        self,
        vehicle_demand_records,
        facility_context
    ):
        records = copy.deepcopy(vehicle_demand_records)

        bin_minutes = int(
            facility_context.get("unsatisfied_time_bin_minutes", 120)
        )

        remove_fraction = float(
            facility_context.get("unsatisfied_remove_fraction", 1.0)
        )
        remove_fraction = float(np.clip(remove_fraction, 0.0, 1.0))

        shift_fraction = 1.0 - remove_fraction

        shift_max_bins = int(
            facility_context.get("unsatisfied_shift_max_bins", 0)
        )
        shift_max_bins = max(0, shift_max_bins)

        shift_loss_rate_threshold = float(
            facility_context.get("unsatisfied_shift_loss_rate_threshold", 0.03)
        )
        shift_loss_rate_threshold = float(
            np.clip(shift_loss_rate_threshold, 0.0, 1.0)
        )

        min_eligible_shift_bins = int(
            facility_context.get("unsatisfied_min_eligible_shift_bins", 1)
        )
        min_eligible_shift_bins = max(1, min_eligible_shift_bins)

        passenger_profile = self.normalize_unsatisfied_profile(
            profile=facility_context.get(
                "passenger_unsatisfied_time_bin_profile",
                {}
            ),
            bin_minutes=bin_minutes
        )

        truck_profile = self.normalize_unsatisfied_profile(
            profile=facility_context.get(
                "truck_unsatisfied_time_bin_profile",
                {}
            ),
            bin_minutes=bin_minutes
        )

        profiles = {
            "passenger": passenger_profile,
            "truck": truck_profile
        }

        # --------------------------------------------------
        # Initialize record-level diagnostics.
        # Important: original_entry_time/original_time_bin must be frozen
        # before any shifting happens.
        # --------------------------------------------------
        for record in records:
            record["removed_by_unsatisfied_adjustment"] = False
            record["shifted_by_unsatisfied_adjustment"] = False

            record["unsatisfied_adjustment_rate"] = 0.0
            record["unsatisfied_adjustment_time_bin"] = None
            record["unsatisfied_memory_count"] = 0.0

            record["original_entry_time"] = record.get("entry_time")
            record["original_time_bin"] = None
            record["shifted_time_bin"] = None
            record["entry_time_shift_minutes"] = 0.0

        # --------------------------------------------------
        # Freeze bin membership before shifting.
        # This prevents a shifted vehicle from being processed again
        # in its new target bin during the same adjustment pass.
        # --------------------------------------------------
        bin_indices_by_agent_type = {
            "passenger": {
                int(bin_start): []
                for bin_start in range(0, 1440, bin_minutes)
            },
            "truck": {
                int(bin_start): []
                for bin_start in range(0, 1440, bin_minutes)
            }
        }

        for i, record in enumerate(records):
            agent_type = record.get("agent_type")

            if agent_type not in ["passenger", "truck"]:
                continue

            entry_time = record.get("entry_time")

            if entry_time is None:
                continue

            try:
                entry_time = float(entry_time)
            except (TypeError, ValueError):
                continue

            if entry_time < 0 or entry_time >= 1440:
                continue

            bin_start = int(np.floor(entry_time / bin_minutes) * bin_minutes)

            if bin_start not in bin_indices_by_agent_type[agent_type]:
                continue

            record["original_time_bin"] = int(bin_start)

            bin_indices_by_agent_type[agent_type][bin_start].append(i)

        removed_indices = set()
        shifted_indices = set()
        affected_indices = set()

        removed_by_bin = {}

        for agent_type in ["passenger", "truck"]:
            rng = self.rng_by_agent_type[agent_type]

            removed_by_bin[agent_type] = {}

            for bin_start in range(0, 1440, bin_minutes):
                bin_start = int(bin_start)

                # Frozen original-bin membership.
                bin_indices = list(
                    bin_indices_by_agent_type[agent_type].get(bin_start, [])
                )

                # Safety: do not process the same vehicle twice.
                bin_indices = [
                    idx for idx in bin_indices
                    if idx not in affected_indices
                ]

                n_in_bin = len(bin_indices)

                memory_count = float(
                    profiles.get(agent_type, {}).get(bin_start, 0.0)
                )
                memory_count = max(0.0, memory_count)

                if n_in_bin <= 0:
                    removed_by_bin[agent_type][bin_start] = {
                        "vehicles_in_bin": 0,
                        "memory_count": float(memory_count),
                        "affected_vehicles": 0,
                        "removed_vehicles": 0,
                        "shifted_vehicles": 0,
                        "affected_vehicle_rate": 0.0,
                        "removed_vehicle_rate": 0.0,
                        "shifted_vehicle_rate": 0.0
                    }
                    continue

                n_affected = int(round(memory_count))
                n_affected = max(0, min(n_affected, n_in_bin))

                n_remove = 0
                n_shift = n_affected

                affected_vehicle_rate = (
                    float(n_affected / n_in_bin)
                    if n_in_bin > 0
                    else 0.0
                )

                removed_vehicle_rate = (
                    float(n_remove / n_in_bin)
                    if n_in_bin > 0
                    else 0.0
                )

                shifted_vehicle_rate = (
                    float(n_shift / n_in_bin)
                    if n_in_bin > 0
                    else 0.0
                )

                for idx in bin_indices:
                    records[idx]["unsatisfied_adjustment_rate"] = float(
                        affected_vehicle_rate
                    )
                    records[idx]["unsatisfied_adjustment_time_bin"] = int(
                        bin_start
                    )
                    records[idx]["unsatisfied_memory_count"] = float(
                        memory_count
                    )

                if n_affected > 0:
                    selected_indices = rng.choice(
                        bin_indices,
                        size=n_affected,
                        replace=False
                    ).tolist()

                    affected_indices.update(selected_indices)

                    selected_remove_indices = []
                    selected_shift_indices = selected_indices

                    for idx in selected_remove_indices:
                        records[idx]["removed_by_unsatisfied_adjustment"] = True
                        records[idx]["unsatisfied_adjustment_rate"] = float(
                            removed_vehicle_rate
                        )
                        records[idx]["unsatisfied_adjustment_time_bin"] = int(
                            bin_start
                        )
                        records[idx]["unsatisfied_memory_count"] = float(
                            memory_count
                        )

                    removed_indices.update(selected_remove_indices)

                    successful_shift_count = 0
                    failed_shift_count = 0

                    for idx in selected_shift_indices:
                        shifted_successfully = self.shift_record_entry_time(
                            record=records[idx],
                            current_bin_start=bin_start,
                            bin_minutes=bin_minutes,
                            shift_max_bins=shift_max_bins,
                            target_memory_profile=profiles[agent_type],
                            target_bin_indices_by_start=bin_indices_by_agent_type[agent_type],
                            shift_loss_rate_threshold=shift_loss_rate_threshold,
                            min_eligible_shift_bins=min_eligible_shift_bins,
                            rng=rng
                        )
                        if shifted_successfully:
                            shifted_indices.add(idx)
                            successful_shift_count += 1
                        else:
                            # If no valid target bin exists, remove it.
                            records[idx]["removed_by_unsatisfied_adjustment"] = True
                            records[idx]["unsatisfied_adjustment_rate"] = float(
                                removed_vehicle_rate
                            )
                            records[idx]["unsatisfied_adjustment_time_bin"] = int(
                                bin_start
                            )
                            records[idx]["unsatisfied_memory_count"] = float(
                                memory_count
                            )

                            removed_indices.add(idx)
                            failed_shift_count += 1

                    n_remove = n_remove + failed_shift_count
                    n_shift = successful_shift_count

                removed_by_bin[agent_type][bin_start] = {
                    "vehicles_in_bin": int(n_in_bin),
                    "memory_count": float(memory_count),
                    "affected_vehicles": int(n_affected),
                    "removed_vehicles": int(n_remove),
                    "shifted_vehicles": int(n_shift),
                    "affected_vehicle_rate": (
                        float(n_affected / n_in_bin)
                        if n_in_bin > 0
                        else 0.0
                    ),
                    "removed_vehicle_rate": (
                        float(n_remove / n_in_bin)
                        if n_in_bin > 0
                        else 0.0
                    ),
                    "shifted_vehicle_rate": (
                        float(n_shift / n_in_bin)
                        if n_in_bin > 0
                        else 0.0
                    )
                }

        kept_records = [
            record for i, record in enumerate(records)
            if i not in removed_indices
        ]

        removed_records = [
            record for i, record in enumerate(records)
            if i in removed_indices
        ]

        shifted_records = [
            record for i, record in enumerate(records)
            if i in shifted_indices and i not in removed_indices
        ]

        kept_records.sort(key=lambda x: x["entry_time"])

        summary = self.summarize_adjustment(
            original_records=records,
            kept_records=kept_records,
            removed_records=removed_records,
            shifted_records=shifted_records,
            removed_by_bin=removed_by_bin,
            bin_minutes=bin_minutes,
            passenger_profile=passenger_profile,
            truck_profile=truck_profile,
            remove_fraction=remove_fraction,
            shift_fraction=shift_fraction,
            shift_max_bins=shift_max_bins,
            shift_loss_rate_threshold=shift_loss_rate_threshold,
            min_eligible_shift_bins=min_eligible_shift_bins
        )

        return kept_records, removed_records, summary

    def shift_record_entry_time(
        self,
        record,
        current_bin_start,
        bin_minutes,
        shift_max_bins,
        target_memory_profile,
        target_bin_indices_by_start,
        shift_loss_rate_threshold,
        min_eligible_shift_bins,
        rng
    ):
        if shift_max_bins <= 0:
            return False

        current_bin_index = int(current_bin_start // bin_minutes)
        n_bins_per_day = int(1440 // bin_minutes)

        # Cap search distance so very large shift_max_bins does not cause issues.
        # Example:
        # bin_minutes = 120 -> n_bins_per_day = 12
        # shift_max_bins = 24 still just checks all other bins once.
        max_search_distance = min(int(shift_max_bins), n_bins_per_day - 1)

        acceptable_candidate_bin_indices = []
        seen_candidate_bins = set()

        for distance in range(1, max_search_distance + 1):
            previous_bin_index = current_bin_index - distance
            next_bin_index = current_bin_index + distance

            for target_bin_index in [previous_bin_index, next_bin_index]:

                # Wrap around the day, so large shift windows can cover the full day.
                target_bin_index = target_bin_index % n_bins_per_day

                # Avoid duplicate bins when shift_max_bins is large.
                if target_bin_index == current_bin_index:
                    continue

                if target_bin_index in seen_candidate_bins:
                    continue

                seen_candidate_bins.add(target_bin_index)

                target_bin_start = int(target_bin_index * bin_minutes)

                target_memory_count = float(
                    target_memory_profile.get(target_bin_start, 0.0)
                )
                target_memory_count = max(0.0, target_memory_count)

                target_vehicle_count = len(
                    target_bin_indices_by_start.get(target_bin_start, [])
                )

                if target_vehicle_count > 0:
                    target_loss_rate = target_memory_count / target_vehicle_count
                else:
                    target_loss_rate = 0.0

                target_loss_rate = float(np.clip(target_loss_rate, 0.0, 1.0))

                if target_loss_rate <= shift_loss_rate_threshold:
                    acceptable_candidate_bin_indices.append(target_bin_index)

        if len(acceptable_candidate_bin_indices) < min_eligible_shift_bins:
            return False

        # Uniform choice among all eligible bins.
        target_bin_index = int(
            rng.choice(acceptable_candidate_bin_indices)
        )

        target_bin_start = target_bin_index * bin_minutes
        target_bin_end = target_bin_start + bin_minutes

        old_entry_time = float(record["entry_time"])

        new_entry_time = float(
            target_bin_start + rng.uniform(0.0, bin_minutes)
        )

        new_entry_time = min(new_entry_time, target_bin_end - 1e-6)
        new_entry_time = max(0.0, min(new_entry_time, 1440.0 - 1e-6))

        record["shifted_by_unsatisfied_adjustment"] = True
        record["entry_time"] = float(new_entry_time)
        record["shifted_time_bin"] = int(target_bin_start)
        record["entry_time_shift_minutes"] = float(
            new_entry_time - old_entry_time
        )

        return True

    def normalize_unsatisfied_profile(self, profile, bin_minutes):
        normalized = {
            int(bin_start): 0.0
            for bin_start in range(0, 1440, bin_minutes)
        }

        if profile is None:
            return normalized

        for key, value in profile.items():
            try:
                bin_start = int(float(key))
                profile_value = float(value)
            except (TypeError, ValueError):
                continue

            if bin_start in normalized:
                normalized[bin_start] = max(0.0, profile_value)

        return normalized

    def summarize_adjustment(
        self,
        original_records,
        kept_records,
        removed_records,
        shifted_records,
        removed_by_bin,
        bin_minutes,
        passenger_profile,
        truck_profile,
        remove_fraction,
        shift_fraction,
        shift_max_bins,
        shift_loss_rate_threshold,
        min_eligible_shift_bins
    ):
        def count(records, agent_type):
            return sum(
                1 for record in records
                if record["agent_type"] == agent_type
            )

        passenger_original = count(original_records, "passenger")
        truck_original = count(original_records, "truck")

        passenger_kept = count(kept_records, "passenger")
        truck_kept = count(kept_records, "truck")

        passenger_removed = count(removed_records, "passenger")
        truck_removed = count(removed_records, "truck")

        passenger_shifted = count(shifted_records, "passenger")
        truck_shifted = count(shifted_records, "truck")

        total_original = len(original_records)
        total_kept = len(kept_records)
        total_removed = len(removed_records)
        total_shifted = len(shifted_records)

        passenger_removed_rate_original_demand = (
            float(passenger_removed / passenger_original)
            if passenger_original > 0
            else 0.0
        )

        truck_removed_rate_original_demand = (
            float(truck_removed / truck_original)
            if truck_original > 0
            else 0.0
        )

        total_removed_rate_original_demand = (
            float(total_removed / total_original)
            if total_original > 0
            else 0.0
        )

        passenger_shifted_rate_original_demand = (
            float(passenger_shifted / passenger_original)
            if passenger_original > 0
            else 0.0
        )

        truck_shifted_rate_original_demand = (
            float(truck_shifted / truck_original)
            if truck_original > 0
            else 0.0
        )

        total_shifted_rate_original_demand = (
            float(total_shifted / total_original)
            if total_original > 0
            else 0.0
        )

        passenger_memory_values = list(passenger_profile.values())
        truck_memory_values = list(truck_profile.values())

        passenger_avg_memory_count = (
            float(np.mean(passenger_memory_values))
            if passenger_memory_values else 0.0
        )

        truck_avg_memory_count = (
            float(np.mean(truck_memory_values))
            if truck_memory_values else 0.0
        )

        passenger_max_memory_count = (
            float(np.max(passenger_memory_values))
            if passenger_memory_values else 0.0
        )

        truck_max_memory_count = (
            float(np.max(truck_memory_values))
            if truck_memory_values else 0.0
        )

        return {
            "bin_minutes": int(bin_minutes),
            "remove_fraction": float(remove_fraction),
            "shift_fraction": float(shift_fraction),
            "shift_max_bins": int(shift_max_bins),
            "shift_loss_rate_threshold": float(shift_loss_rate_threshold),
            "min_eligible_shift_bins": int(min_eligible_shift_bins),

            # --------------------------------------------------
            # Total memory adjustment counts
            # --------------------------------------------------
            "original_total_vehicles": int(total_original),
            "kept_total_vehicles": int(total_kept),
            "removed_total_vehicles": int(total_removed),
            "shifted_total_vehicles": int(total_shifted),

            "total_removed_rate_original_demand": float(
                total_removed_rate_original_demand
            ),
            "total_shifted_rate_original_demand": float(
                total_shifted_rate_original_demand
            ),

            # --------------------------------------------------
            # Passenger memory adjustment
            # --------------------------------------------------
            "passenger_original_vehicles": int(passenger_original),
            "passenger_kept_vehicles": int(passenger_kept),
            "passenger_removed_vehicles": int(passenger_removed),
            "passenger_shifted_vehicles": int(passenger_shifted),

            "passenger_removed_rate_original_demand": float(
                passenger_removed_rate_original_demand
            ),
            "passenger_shifted_rate_original_demand": float(
                passenger_shifted_rate_original_demand
            ),

            # Backward-compatible alias.
            "passenger_removed_rate": float(
                passenger_removed_rate_original_demand
            ),

            # --------------------------------------------------
            # Truck memory adjustment
            # --------------------------------------------------
            "truck_original_vehicles": int(truck_original),
            "truck_kept_vehicles": int(truck_kept),
            "truck_removed_vehicles": int(truck_removed),
            "truck_shifted_vehicles": int(truck_shifted),

            "truck_removed_rate_original_demand": float(
                truck_removed_rate_original_demand
            ),
            "truck_shifted_rate_original_demand": float(
                truck_shifted_rate_original_demand
            ),

            # Backward-compatible alias.
            "truck_removed_rate": float(
                truck_removed_rate_original_demand
            ),

            # --------------------------------------------------
            # Memory state diagnostics
            # --------------------------------------------------
            "passenger_avg_unsatisfied_memory_count": float(
                passenger_avg_memory_count
            ),
            "truck_avg_unsatisfied_memory_count": float(
                truck_avg_memory_count
            ),
            "passenger_max_unsatisfied_memory_count": float(
                passenger_max_memory_count
            ),
            "truck_max_unsatisfied_memory_count": float(
                truck_max_memory_count
            ),

            "removed_by_bin": removed_by_bin
        }