class SUMODataAdapter:

    REQUIRED_DETECTORS = [
        "X_0200_01", "X_0200_02", "X_0200_03",
        "X_0200_04", "X_0200_05", "X_0200_06",
        "X_0272_01", "X_0272_02", "X_0272_03",
        "X_0272_04", "X_0224_01", "X_0224_02",
        "X_0224_03", "X_0224_04"
    ]

    def prepare(self, traffic_data):

        missing = [
            name for name in self.REQUIRED_DETECTORS
            if name not in traffic_data
        ]

        if missing:
            raise ValueError(
                f"Missing SUMO detectors: {missing}"
            )

        prepared_data = {}

        for detector in self.REQUIRED_DETECTORS:

            records = traffic_data[detector]

            if len(records) != 1441:
                raise ValueError(
                    f"{detector}: Expected 1441 records, "
                    f"found {len(records)}"
                )

            prepared_data[detector] = records

        print("SUMO data adapter completed.")
        print("Compatible detectors:", len(prepared_data))
        print("Records per detector: 1441")

        return prepared_data