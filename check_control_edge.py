import traci

config = "DT_GM_workday_dynamic_flow.sumocfg"
edge = "N_ES149"

traci.start([
    "sumo",
    "-c",
    config,
    "--no-step-log",
    "true"
])

print("Control edge:", edge)

lanes = traci.edge.getLaneNumber(edge)

print("Number of lanes:", lanes)

for i in range(lanes):
    lane = edge + "_" + str(i)

    speed = traci.lane.getMaxSpeed(lane) * 3.6
    length = traci.lane.getLength(lane)

    print(
        lane,
        "| Speed limit:",
        round(speed, 2),
        "km/h",
        "| Length:",
        round(length, 2),
        "m"
    )

traci.close()

print("Control edge test completed")