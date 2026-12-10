
from generic_dataset_manager import GenericDatasetManager
from sumo_data_adapter import SUMODataAdapter

# Load the configured traffic dataset
manager = GenericDatasetManager()
traffic_data = manager.load_from_config("dataset_config.json")

# Validate data using the SUMO adapter
adapter = SUMODataAdapter()
sumo_data = adapter.prepare(traffic_data)

# Verify the record structure
for detector, records in sumo_data.items():
    assert len(records) == 1441
    assert all(len(record) == 4 for record in records)

print("\nSAFE ADAPTER TEST PASSED")
print("Total detectors:", len(sumo_data))
print("Records per detector:", len(next(iter(sumo_data.values()))))
print("Values per record:", len(next(iter(sumo_data.values()))[0]))
