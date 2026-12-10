import traci

sumo_config = "DT_GM_workday_dynamic_flow.sumocfg"

traci.start(["sumo", "-c", sumo_config])

print("SUMO connected successfully")

for step in range(300):
    traci.simulationStep()

    if step % 60 == 0:
        print("\nTime:", traci.simulation.getTime())

        active_edges = []

        for edge in traci.edge.getIDList():
            if edge.startswith(":"):
                continue

            vehicles = traci.edge.getLastStepVehicleNumber(edge)

            if vehicles > 0:
                speed = traci.edge.getLastStepMeanSpeed(edge) * 3.6

                active_edges.append(
                    (edge, vehicles, round(speed, 2))
                )

        active_edges.sort(key=lambda x: x[1], reverse=True)

        for edge, vehicles, speed in active_edges[:15]:
            print(
                edge,
                "| Vehicles:", vehicles,
                "| Speed:", speed, "km/h"
            )

traci.close()

print("\nTest completed")