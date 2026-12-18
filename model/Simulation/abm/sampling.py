# abm/sampling.py

import numpy as np

def sample_age_gender(agent_type, n, sampling_params, rng):
    age_params = sampling_params["age_gender"]

    gender_probs = age_params["gender_probabilities"]

    genders = rng.choice(
        ["male", "female"],
        size=n,
        p=[gender_probs["male"], gender_probs["female"]]
    )

    bin_labels = age_params["age_bins"]["labels"]
    ranges = age_params["age_bins"]["ranges"]

    male_probs = np.array(age_params["age_bins"]["male_probabilities"])
    female_probs = np.array(age_params["age_bins"]["female_probabilities"])

    male_probs = male_probs / male_probs.sum()
    female_probs = female_probs / female_probs.sum()

    ages = np.empty(n, dtype=int)

    male_idx = np.where(genders == "male")[0]
    female_idx = np.where(genders == "female")[0]

    if len(male_idx) > 0:
        male_bins = rng.choice(bin_labels, size=len(male_idx), p=male_probs)

        for i, bin_label in zip(male_idx, male_bins):
            low, high = ranges[bin_label]
            ages[i] = rng.integers(low, high + 1)

    if len(female_idx) > 0:
        female_bins = rng.choice(bin_labels, size=len(female_idx), p=female_probs)

        for i, bin_label in zip(female_idx, female_bins):
            low, high = ranges[bin_label]
            ages[i] = rng.integers(low, high + 1)

    return ages, genders


def sample_operator_type(n, sampling_params, rng):
    trucker_params = sampling_params["trucker_behavior"]
    operator_probs = trucker_params["operator_type_probabilities"]

    return rng.choice(
        ["independent", "company"],
        size=n,
        p=[operator_probs["independent"], operator_probs["company"]]
    )


def sample_parking_sign_usage(n, sampling_params, rng):
    trucker_params = sampling_params["trucker_behavior"]
    p = trucker_params["parking_sign_usage_probability"]

    return rng.random(n) < p