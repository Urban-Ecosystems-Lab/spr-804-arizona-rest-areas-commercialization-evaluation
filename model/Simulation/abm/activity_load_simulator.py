# abm/activity_load_simulator.py

import copy
import numpy as np


class ActivityLoadSimulator:
    def __init__(self):
        pass

    def compute(self, activity_records, carryover_activity_records=None):
        carryover_activity_records = carryover_activity_records or []

        all_activity_records = (
            copy.deepcopy(carryover_activity_records)
            + copy.deepcopy(activity_records)
        )

        activity_names = sorted({
            a["activity"] for a in all_activity_records
        })

        agent_activity_names = sorted({
            (a["agent_type"], a["activity"])
            for a in all_activity_records
        })

        activity_counts = {
            activity: np.zeros(1440, dtype=int)
            for activity in activity_names
        }

        agent_activity_counts = {
            (agent_type, activity): np.zeros(1440, dtype=int)
            for agent_type, activity in agent_activity_names
        }

        inside_building_counts = np.zeros(1440, dtype=int)
        outside_building_counts = np.zeros(1440, dtype=int)

        next_day_carryover_activity_records = []

        for activity in all_activity_records:
            activity_name = activity["activity"]
            agent_type = activity["agent_type"]
            start_time = float(activity["start_time"])
            end_time = float(activity["end_time"])
            inside_building = activity.get("inside_building", False)

            carryover_record = self.add_activity_interval(
                count_array=activity_counts[activity_name],
                start_time=start_time,
                end_time=end_time
            )

            self.add_activity_interval(
                count_array=agent_activity_counts[(agent_type, activity_name)],
                start_time=start_time,
                end_time=end_time
            )

            if inside_building:
                self.add_activity_interval(
                    count_array=inside_building_counts,
                    start_time=start_time,
                    end_time=end_time
                )
            else:
                self.add_activity_interval(
                    count_array=outside_building_counts,
                    start_time=start_time,
                    end_time=end_time
                )

            if carryover_record is not None:
                next_day_record = copy.deepcopy(activity)
                next_day_record["start_time"] = float(
                    carryover_record["carryover_start_time"]
                )
                next_day_record["end_time"] = float(
                    carryover_record["carryover_end_time"]
                )
                next_day_record["is_carryover_activity"] = True

                next_day_carryover_activity_records.append(next_day_record)

        minute_profile = self.build_minute_profile(
            activity_names=activity_names,
            agent_activity_names=agent_activity_names,
            activity_counts=activity_counts,
            agent_activity_counts=agent_activity_counts,
            inside_building_counts=inside_building_counts,
            outside_building_counts=outside_building_counts
        )

        hourly_profile = self.build_hourly_profile(
            minute_profile=minute_profile
        )

        return {
            "minute_profile": minute_profile,
            "hourly_profile": hourly_profile,
            "next_day_carryover_activity_records": next_day_carryover_activity_records,
            "summary": self.summarize(
                minute_profile=minute_profile,
                hourly_profile=hourly_profile,
                activity_names=activity_names,
                agent_activity_names=agent_activity_names
            )
        }

    def build_minute_profile(
        self,
        activity_names,
        agent_activity_names,
        activity_counts,
        agent_activity_counts,
        inside_building_counts,
        outside_building_counts
    ):
        minute_profile = []

        for minute in range(1440):
            row = {
                "minute": minute,
                "inside_building_count": int(inside_building_counts[minute]),
                "outside_building_count": int(outside_building_counts[minute])
            }

            for activity in activity_names:
                row[f"{activity}_count"] = int(
                    activity_counts[activity][minute]
                )

            for agent_type, activity in agent_activity_names:
                row[f"{agent_type}_{activity}_count"] = int(
                    agent_activity_counts[(agent_type, activity)][minute]
                )

            minute_profile.append(row)

        return minute_profile

    def build_hourly_profile(self, minute_profile):
        hourly_profile = []

        if not minute_profile:
            return hourly_profile

        count_columns = [
            col for col in minute_profile[0].keys()
            if col != "minute"
        ]

        for hour in range(24):
            start_minute = hour * 60
            end_minute = start_minute + 60

            hour_rows = [
                row for row in minute_profile
                if start_minute <= row["minute"] < end_minute
            ]

            row = {
                "hour": hour,
                "start_minute": start_minute,
                "end_minute": end_minute
            }

            for col in count_columns:
                values = np.array(
                    [minute_row[col] for minute_row in hour_rows],
                    dtype=float
                )

                row[f"{col}_avg"] = float(np.mean(values))
                row[f"{col}_max"] = int(np.max(values))

            hourly_profile.append(row)

        return hourly_profile

    def add_activity_interval(self, count_array, start_time, end_time):
        start = int(np.floor(start_time))
        end = int(np.ceil(end_time))

        if end <= start:
            end = start + 1

        today_start = max(0, start)
        today_end = min(1440, end)

        if today_start < today_end:
            count_array[today_start:today_end] += 1

        if end > 1440:
            return {
                "carryover_start_time": 0,
                "carryover_end_time": int(min(end - 1440, 1440))
            }

        return None

    def summarize(
        self,
        minute_profile,
        hourly_profile,
        activity_names,
        agent_activity_names
    ):
        summary = {}

        for activity in activity_names:
            values = [row[f"{activity}_count"] for row in minute_profile]
            summary[f"{activity}_max_count"] = int(np.max(values))
            summary[f"{activity}_avg_count"] = float(np.mean(values))

        for agent_type, activity in agent_activity_names:
            col = f"{agent_type}_{activity}_count"
            values = [row[col] for row in minute_profile]

            summary[f"{col.replace('_count', '')}_max_count"] = int(np.max(values))
            summary[f"{col.replace('_count', '')}_avg_count"] = float(np.mean(values))

        inside_values = [row["inside_building_count"] for row in minute_profile]
        outside_values = [row["outside_building_count"] for row in minute_profile]

        summary["inside_building_max_count"] = int(np.max(inside_values))
        summary["inside_building_avg_count"] = float(np.mean(inside_values))

        summary["outside_building_max_count"] = int(np.max(outside_values))
        summary["outside_building_avg_count"] = float(np.mean(outside_values))

        # Optional hourly summaries: peak hourly average and peak hourly max
        if hourly_profile:
            hourly_count_columns = [
                col for col in hourly_profile[0].keys()
                if col not in ["hour", "start_minute", "end_minute"]
            ]

            for col in hourly_count_columns:
                values = [row[col] for row in hourly_profile]

                if col.endswith("_avg"):
                    summary[f"peak_hourly_{col}"] = float(np.max(values))
                elif col.endswith("_max"):
                    summary[f"peak_hourly_{col}"] = int(np.max(values))

        return summary