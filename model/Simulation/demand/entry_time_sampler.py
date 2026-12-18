# demand/entry_time_sampler.py

import numpy as np
from scipy.stats import skewnorm

class EntryTimeSampler:
    def __init__(self, random_seed=None):
        self.rng_by_agent_type = {
            "passenger": np.random.default_rng(None if random_seed is None else random_seed + 301),
            "truck": np.random.default_rng(None if random_seed is None else random_seed + 402)
        }

    def sample(self, n, agent_type, entry_time_distribution):
        if n <= 0:
            return np.array([], dtype=float)

        if agent_type not in entry_time_distribution:
            raise ValueError(
                f"No entry_time_distribution found for agent_type={agent_type}"
            )

        dist_info = entry_time_distribution[agent_type]
        dist_type = dist_info["type"]

        if dist_type == "skewnorm":
            return self.sample_skewnorm(n, dist_info, agent_type)

        if dist_type == "piecewise_weights":
            return self.sample_piecewise_weights(n, dist_info, agent_type)

        raise ValueError(f"Unknown entry time distribution type: {dist_type}")

    def sample_skewnorm(self, n, dist_info, agent_type):
        a = dist_info["a"]
        loc = dist_info["loc"]
        scale = dist_info["scale"]
        amp = dist_info["amp"]
        base = dist_info["base"]
        lower_bound = dist_info.get("lower_bound", 0)
        upper_bound = dist_info.get("upper_bound", 1440)

        cdf_u = skewnorm.cdf(
            upper_bound,
            a=a,
            loc=loc,
            scale=scale
        )

        cdf_l = skewnorm.cdf(
            lower_bound,
            a=a,
            loc=loc,
            scale=scale
        )

        denom = max(cdf_u - cdf_l, 1e-12)

        x_peak_grid = np.linspace(lower_bound, upper_bound, 2000)
        pdf_peak_grid = skewnorm.pdf(
            x_peak_grid,
            a=a,
            loc=loc,
            scale=scale
        ) / denom

        peak = max(np.max(pdf_peak_grid), 1e-12)
        y_max = base + amp

        samples = np.empty(n, dtype=float)
        filled = 0

        while filled < n:
            needed = n - filled
            batch_size = max(needed * 2, 100)

            x_try = self.rng_by_agent_type[agent_type].uniform(
                lower_bound,
                upper_bound,
                size=batch_size
            )

            y_try = self.rng_by_agent_type[agent_type].uniform(
                0.0,
                y_max,
                size=batch_size
            )

            pdf = skewnorm.pdf(
                x_try,
                a=a,
                loc=loc,
                scale=scale
            )

            truncated_pdf = np.where(
                (x_try >= lower_bound) & (x_try <= upper_bound),
                pdf / denom,
                0.0
            )

            shape = truncated_pdf / peak
            y_fit = base + amp * shape

            accepted = x_try[y_try <= y_fit]
            n_accept = min(len(accepted), needed)

            if n_accept > 0:
                samples[filled:filled + n_accept] = accepted[:n_accept]
                filled += n_accept

        return samples

    def sample_piecewise_weights(self, n, dist_info, agent_type):
        probabilities = self.build_piecewise_probability_profile(dist_info)
        minutes = np.arange(1440)

        return self.rng_by_agent_type[agent_type].choice(
            minutes,
            size=n,
            p=probabilities
        ).astype(float)

    def build_piecewise_probability_profile(self, dist_info):
        control_points = sorted(
            dist_info["control_points"],
            key=lambda x: x["minute"]
        )

        if len(control_points) < 2:
            raise ValueError("At least two control points are required.")

        for point in control_points:
            if point["minute"] < 0 or point["minute"] >= 1440:
                raise ValueError("Control point minutes must be in [0, 1439].")

            if point["weight"] < 0:
                raise ValueError("Control point weights cannot be negative.")

        weights = np.zeros(1440, dtype=float)

        for i in range(len(control_points)):
            start_point = control_points[i]
            end_point = control_points[(i + 1) % len(control_points)]

            start_minute = start_point["minute"]
            end_minute = end_point["minute"]
            start_weight = start_point["weight"]
            end_weight = end_point["weight"]

            if i == len(control_points) - 1:
                wrapped_end_minute = end_minute + 1440

                values = np.linspace(
                    start_weight,
                    end_weight,
                    wrapped_end_minute - start_minute,
                    endpoint=False
                )

                for offset, minute in enumerate(range(start_minute, wrapped_end_minute)):
                    weights[minute % 1440] = values[offset]

            else:
                if end_minute <= start_minute:
                    raise ValueError("Control points must be strictly increasing.")

                values = np.linspace(
                    start_weight,
                    end_weight,
                    end_minute - start_minute,
                    endpoint=False
                )

                weights[start_minute:end_minute] = values

        if weights.sum() <= 0:
            raise ValueError("Entry time weights must sum to a positive value.")

        return weights / weights.sum()