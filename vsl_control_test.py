import traci

sumo_config = "DT_GM_workday_dynamic_flow.sumocfg"

edge_id = "N_ES147"

traci.start(["sumo", "-c", sumo_config])

lanes = traci.edge.getLaneNumber(edge_id)

print("Connected to SUMO")
print("Control edge:", edge_id)
print("Number of lanes:", lanes)

print("\nOriginal speed limits:")

for i in range(lanes):
    lane = edge_id + "_" + str(i)
    speed = traci.lane.getMaxSpeed(lane) * 3.6

    print(lane, "=", round(speed, 2), "km/h")


print("\nApplying VSL = 80 km/h")

new_speed = 80 / 3.6

for i in range(lanes):
    lane = edge_id + "_" + str(i)
    traci.lane.setMaxSpeed(lane, new_speed)


print("\nNew speed limits:")

for i in range(lanes):
    lane = edge_id + "_" + str(i)
    speed = traci.lane.getMaxSpeed(lane) * 3.6

    print(lane, "=", round(speed, 2), "km/h")


for step in range(40):
    traci.simulationStep()


print("\nRestoring original speed = 120 km/h")

original_speed = 120 / 3.6

for i in range(lanes):
    lane = edge_id + "_" + str(i)
    traci.lane.setMaxSpeed(lane, original_speed)


print("\nRestored speed limits:")

for i in range(lanes):
    lane = edge_id + "_" + str(i)
    speed = traci.lane.getMaxSpeed(lane) * 3.6

    print(lane, "=", round(speed, 2), "km/h")


traci.close()

print("\nVSL control test completed")