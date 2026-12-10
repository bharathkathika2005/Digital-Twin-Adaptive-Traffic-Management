
import math


class SUMODataAdapter:

    REQUIRED_FIELDS = [
        "carFlows",
        "carSpeeds",
        "truckFlows",
        "truckSpeeds"
    ]

    def prepare(self, traffic_data):

        if not isinstance(traffic_data, dict):
            raise ValueError("Traffic data must be a dictionary.")

        if not traffic_data:
            raise ValueError("No traffic detector data provided.")

        prepared_data = {}

        for detector, records in traffic_data.items():

            if not isinstance(detector, str) or not detector.strip():
                raise ValueError("Invalid detector name.")

            if not isinstance(records, (list, tuple)) or not records:
                raise ValueError(
                    f"{detector}: No valid traffic records."
                )

            validated_records = []

            for index, record in enumerate(records):

                if not isinstance(record, (list, tuple)):
                    raise ValueError(
                        f"{detector}: Invalid record at row {index}."
                    )

                if len(record) != len(self.REQUIRED_FIELDS):
                    raise ValueError(
                        f"{detector}: Expected 4 values at row {index}, "
                        f"found {len(record)}."
                    )

                try:
                    values = [float(value) for value in record]
                except (TypeError, ValueError):
                    raise ValueError(
                        f"{detector}: Non-numeric value at row {index}."
                    )

                if not all(math.isfinite(value) for value in values):
                    raise ValueError(
                        f"{detector}: Invalid numeric value at row {index}."
                    )

                if values[0] < 0 or values[2] < 0:
                    raise ValueError(
                        f"{detector}: Negative traffic flow at row {index}."
                    )

                if values[1] < 0 or values[3] < 0:
                    raise ValueError(
                        f"{detector}: Negative traffic speed at row {index}."
                    )

                validated_records.append(values)

            prepared_data[detector] = validated_records

        print("SUMO data adapter completed.")
        print("Compatible detectors:", len(prepared_data))
        print(
            "Records per detector:",
            {name: len(records) for name, records in prepared_data.items()}
        )

        return prepared_data
