
import math

from generic_dataset_manager import GenericDatasetManager
from traffic_group_calculator import TrafficGroupCalculator


data = GenericDatasetManager().load_from_config("dataset_config.json")

calculator = TrafficGroupCalculator()

detectors = [
    "X_0224_01", "X_0224_02",
    "X_0224_03", "X_0224_04",
    "X_0272_01", "X_0272_02",
    "X_0272_03", "X_0272_04",
    "X_0200_01", "X_0200_02", "X_0200_03",
    "X_0200_04", "X_0200_05", "X_0200_06"
]

for detector in detectors:
    if detector not in data:
        raise ValueError(f"Missing detector: {detector}")

record_count = len(data["X_0224_01"])

for i in range(record_count):

    d = {name: data[name][i] for name in detectors}

    original = {}

    original["q1"] = d["X_0224_03"][0] + d["X_0224_03"][2] + d["X_0224_04"][0] + d["X_0224_04"][2]
    original["q2"] = d["X_0224_01"][0] + d["X_0224_01"][2] + d["X_0224_02"][0] + d["X_0224_02"][2]
    original["q3"] = d["X_0272_01"][0] + d["X_0272_01"][2] + d["X_0272_02"][0] + d["X_0272_02"][2]
    original["q4"] = d["X_0272_03"][0] + d["X_0272_03"][2] + d["X_0272_04"][0] + d["X_0272_04"][2]
    original["q5"] = d["X_0200_04"][0] + d["X_0200_04"][2] + d["X_0200_05"][0] + d["X_0200_05"][2] + d["X_0200_06"][0] + d["X_0200_06"][2]
    original["q6"] = d["X_0200_01"][0] + d["X_0200_01"][2] + d["X_0200_02"][0] + d["X_0200_02"][2] + d["X_0200_03"][0] + d["X_0200_03"][2]

    speed_groups = {
        "v_E_ref": ["X_0224_03", "X_0224_04"],
        "v_E_ref_in": ["X_0224_01", "X_0224_02"],
        "v_N_ref": ["X_0272_01", "X_0272_02"],
        "v_N_ref_in": ["X_0272_03", "X_0272_04"],
        "v_S_ref": ["X_0200_04", "X_0200_05", "X_0200_06"],
        "v_S_ref_in": ["X_0200_01", "X_0200_02", "X_0200_03"]
    }

    for speed_name, group in speed_groups.items():

        speeds = []

        for detector in group:
            speeds.extend([d[detector][1], d[detector][3]])

        denominator = 0.001 + sum(speed > 0 for speed in speeds)

        original[speed_name] = sum(speeds) / denominator

    calculated = calculator.calculate(data, i)

    for name, expected in original.items():

        actual = calculated[name]

        if not math.isclose(expected, actual, rel_tol=1e-12, abs_tol=1e-12):
            raise AssertionError(
                f"Mismatch at record {i}, {name}: "
                f"original={expected}, calculator={actual}"
            )

print("ORIGINAL FORMULA COMPARISON PASSED")
print("Records compared:", record_count)
print("Values compared per record:", 12)
print("Total values compared:", record_count * 12)
print("All original and new calculations match.")
