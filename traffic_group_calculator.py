
import json


class TrafficGroupCalculator:

    REQUIRED_GROUPS = frozenset(f"q{index}" for index in range(1, 7))
    REQUIRED_SPEED_GROUPS = frozenset({
        "v_E_ref", "v_E_ref_in", "v_N_ref", "v_N_ref_in",
        "v_S_ref", "v_S_ref_in"
    })

    def __init__(self, config_path="traffic_group_config.json"):

        with open(config_path, "r", encoding="utf-8") as file:
            config = json.load(file)

        if not isinstance(config, dict):
            raise ValueError("Traffic-group configuration must be a JSON object.")

        self.GROUPS = config.get("traffic_groups", {})
        self.SPEED_GROUPS = config.get("speed_groups", {})

        if not isinstance(self.GROUPS, dict):
            raise ValueError("'traffic_groups' must be a JSON object.")

        missing_groups = sorted(self.REQUIRED_GROUPS - set(self.GROUPS))
        if missing_groups:
            raise ValueError(
                f"Missing required traffic groups: {missing_groups}."
            )

        if not isinstance(self.SPEED_GROUPS, dict):
            raise ValueError("'speed_groups' must be a JSON object.")

        missing_speed_groups = sorted(
            self.REQUIRED_SPEED_GROUPS - set(self.SPEED_GROUPS)
        )
        if missing_speed_groups:
            raise ValueError(
                f"Missing required speed-reference keys: "
                f"{missing_speed_groups}."
            )

        for group_name, detectors in self.GROUPS.items():

            if (not isinstance(detectors, list) or not detectors
                    or any(not isinstance(detector, str) or not detector.strip()
                           for detector in detectors)):
                raise ValueError(
                    f"Invalid detector list for traffic group {group_name}; "
                    "expected a non-empty list of detector names."
                )

        for speed_name, flow_name in self.SPEED_GROUPS.items():

            if not isinstance(flow_name, str) or flow_name not in self.GROUPS:
                raise ValueError(
                    f"Invalid flow group {flow_name!r} for speed reference "
                    f"{speed_name!r}; it must name an existing traffic group."
                )

    def validate_detectors(self, traffic_data):
        configured_detectors = {
            detector
            for detectors in self.GROUPS.values()
            for detector in detectors
        }
        available_detectors = set(traffic_data)
        missing_detectors = sorted(configured_detectors - available_detectors)

        if missing_detectors:
            raise ValueError(
                "Traffic-group configuration references detectors missing "
                f"from standardized dataset: {missing_detectors}."
            )

    def calculate(self, traffic_data, time_index):

        results = {}

        for flow_name, detectors in self.GROUPS.items():

            flow = 0

            for detector in detectors:

                if detector not in traffic_data:
                    raise ValueError(
                        f"Missing detector: {detector}"
                    )

                if time_index < 0 or time_index >= len(traffic_data[detector]):
                    raise IndexError(
                        f"Invalid time index for {detector}: {time_index}"
                    )

                record = traffic_data[detector][time_index]

                flow += record[0] + record[2]

            results[flow_name] = flow

        for speed_name, flow_name in self.SPEED_GROUPS.items():

            detectors = self.GROUPS[flow_name]

            speeds = []

            for detector in detectors:

                record = traffic_data[detector][time_index]

                speeds.extend([record[1], record[3]])

            denominator = 0.001 + sum(
                speed > 0 for speed in speeds
            )

            results[speed_name] = sum(speeds) / denominator

        return results
