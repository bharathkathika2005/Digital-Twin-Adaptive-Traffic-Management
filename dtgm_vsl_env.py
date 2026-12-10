import traci


class DTGMVSLEnv:

    def __init__(self):

        self.config = "DT_GM_workday_dynamic_flow.sumocfg"

        self.edge = "N_ES147"

        self.actions = [60, 80, 100, 120]

        self.decision_interval = 60

        self.max_time = 3600


    def reset(self):

        traci.start([
            "sumo",
            "-c",
            self.config,
            "--no-step-log",
            "true"
        ])

        return [0.0, 0.0]


    def apply_action(self, action):

        speed_kmh = self.actions[action]

        speed_ms = speed_kmh / 3.6

        lanes = traci.edge.getLaneNumber(
            self.edge
        )

        for i in range(lanes):

            lane = self.edge + "_" + str(i)

            traci.lane.setMaxSpeed(
                lane,
                speed_ms
            )

        return speed_kmh


    def step(self, action):

        selected_speed = self.apply_action(action)

        start_time = traci.simulation.getTime()

        end_time = start_time + self.decision_interval

        vehicle_sum = 0
        speed_sum = 0
        speed_samples = 0

        entered_vehicles = 0

        previous_ids = set()


        while traci.simulation.getTime() < end_time:

            traci.simulationStep()

            vehicles = traci.edge.getLastStepVehicleNumber(
                self.edge
            )

            vehicle_sum += vehicles

            if vehicles > 0:

                speed = traci.edge.getLastStepMeanSpeed(
                    self.edge
                ) * 3.6

                speed_sum += speed

                speed_samples += 1


            current_ids = set(
                traci.edge.getLastStepVehicleIDs(
                    self.edge
                )
            )

            new_ids = current_ids - previous_ids

            entered_vehicles += len(new_ids)

            previous_ids = current_ids


        steps = self.decision_interval / 0.25

        avg_vehicles = vehicle_sum / steps


        if speed_samples > 0:

            avg_speed = speed_sum / speed_samples

        else:

            avg_speed = 0


        state = [
            avg_vehicles,
            avg_speed
        ]


        speed_reward = avg_speed / 120

        flow_reward = min(
            entered_vehicles / 100,
            1
        )

        reward = (
            0.7 * speed_reward
            +
            0.3 * flow_reward
        )


        done = (
            traci.simulation.getTime()
            >= self.max_time
        )


        return (
            state,
            reward,
            selected_speed,
            entered_vehicles,
            done
        )


    def close(self):

        traci.close()