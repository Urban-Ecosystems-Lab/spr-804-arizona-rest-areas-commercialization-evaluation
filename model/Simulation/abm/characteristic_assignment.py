# abm/characteristic_assignment.py

import numpy as np

from .sampling import (
    sample_age_gender,
    sample_operator_type,
    sample_parking_sign_usage,
)


class CharacteristicAssignment:
    def __init__(self, agent_sampling_params, random_seed=None):
        self.params = agent_sampling_params
        self.rng = np.random.default_rng(random_seed)

    def assign(self, population_generation_output, facility_context):
        traveler_records = population_generation_output["traveler_records"]

        passenger_records = [
            r for r in traveler_records
            if r["agent_type"] == "passenger"
        ]

        trucker_records = [
            r for r in traveler_records
            if r["agent_type"] == "truck"
        ]

        self.assign_passenger_attributes(
            records=passenger_records,
            facility_context=facility_context
        )

        self.assign_trucker_attributes(
            records=trucker_records,
            facility_context=facility_context
        )

        return traveler_records

    def assign_passenger_attributes(self, records, facility_context):
        n = len(records)

        if n <= 0:
            return

        ages, genders = sample_age_gender(
            agent_type="passenger",
            n=n,
            sampling_params=self.params,
            rng=self.rng
        )

        for i, record in enumerate(records):
            if "entry_time" not in record:
                raise KeyError(
                    "Passenger traveler record is missing 'entry_time'. "
                    "Entry time should now be assigned before population generation."
                )

            record.update({
                "entry_time": float(record["entry_time"]),
                "age": int(ages[i]),
                "gender": str(genders[i])
            })

    def assign_trucker_attributes(self, records, facility_context):
        n = len(records)

        if n <= 0:
            return

        ages, genders = sample_age_gender(
            agent_type="truck",
            n=n,
            sampling_params=self.params,
            rng=self.rng
        )

        operator_types = sample_operator_type(
            n=n,
            sampling_params=self.params,
            rng=self.rng
        )

        parking_sign_usage = sample_parking_sign_usage(
            n=n,
            sampling_params=self.params,
            rng=self.rng
        )

        for i, record in enumerate(records):
            if "entry_time" not in record:
                raise KeyError(
                    "Truck traveler record is missing 'entry_time'. "
                    "Entry time should now be assigned before population generation."
                )

            record.update({
                "entry_time": float(record["entry_time"]),
                "age": int(ages[i]),
                "gender": str(genders[i]),
                "operator_type": str(operator_types[i]),
                "parking_sign_usage": bool(parking_sign_usage[i])
            })