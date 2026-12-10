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

lanes = traci.edge.getLaneNumber(edge)

print("Control edge:", edge)
print("Number of lanes:", lanes)

print("\nORIGINAL SPEED LIMIT")

for i in range(lanes):
    lane = edge + "_" + str(i)
    speed = traci.lane.getMaxSpeed(lane) * 3.6
    print(lane, "=", round(speed, 2), "km/h")


print("\nAPPLYING 80 km/h")

for i in range(lanes):
    lane = edge + "_" + str(i)
    traci.lane.setMaxSpeed(lane, 80 / 3.6)


print("\nAFTER VSL")

for i in range(lanes):
    lane = edge + "_" + str(i)
    speed = traci.lane.getMaxSpeed(lane) * 3.6
    print(lane, "=", round(speed, 2), "km/h")


print("\nRESTORING 120 km/h")

for i in range(lanes):
    lane = edge + "_" + str(i)
    traci.lane.setMaxSpeed(lane, 120 / 3.6)


print("\nAFTER RESTORE")

for i in range(lanes):
    lane = edge + "_" + str(i)
    speed = traci.lane.getMaxSpeed(lane) * 3.6
    print(lane, "=", round(speed, 2), "km/h")

traci.close()

print("\nVSL control test completed")