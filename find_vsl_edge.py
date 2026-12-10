import traci
import sumolib

sumo_config = "DT_GM_workday_dynamic_flow.sumocfg"
net_file = r"in\motorway_GE_edges_300m_x16.net.xml"

net = sumolib.net.readNet(net_file)

motorway_edges = []

for edge in net.getEdges():
    speed_kmh = edge.getSpeed() * 3.6

    if speed_kmh >= 115:
        motorway_edges.append(edge.getID())

traci.start(["sumo", "-c", sumo_config])

data = {}

for edge in motorway_edges:
    data[edge] = {
        "vehicles": 0,
        "speed_sum": 0,
        "samples": 0
    }

while traci.simulation.getTime() < 3600:

    traci.simulationStep()

    for edge in motorway_edges:

        vehicles = traci.edge.getLastStepVehicleNumber(edge)

        if vehicles > 0:

            speed = traci.edge.getLastStepMeanSpeed(edge) * 3.6

            data[edge]["vehicles"] += vehicles
            data[edge]["speed_sum"] += speed
            data[edge]["samples"] += 1

traci.close()

results = []

for edge, values in data.items():

    if values["samples"] > 0:

        avg_speed = (
            values["speed_sum"] /
            values["samples"]
        )

        results.append(
            (
                edge,
                values["vehicles"],
                avg_speed
            )
        )

results.sort(
    key=lambda x: x[1],
    reverse=True
)

print("\nTOP ACTIVE 120 km/h MOTORWAY EDGES\n")

for edge, vehicles, speed in results[:20]:

    print(
        edge,
        "| Traffic:", vehicles,
        "| Avg Speed:", round(speed, 2), "km/h"
    )