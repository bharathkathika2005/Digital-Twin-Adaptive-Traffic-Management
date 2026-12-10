# Experimental S_NE flow-route continuations

> **Experimental only.** These network-connected continuations are not confirmed research intent. Do not use this configuration for final research results without project-owner/supervisor approval.

The original six `from`/`via`/`to` definitions contain consecutive required edges that are not connected in the current network. For example, the S_NE1 pair specifies `S_NE8` followed by destination `S_NE13`, but the network continuation is through `S_NE11` and `S_NE12`. The other pairs also omit connecting edges between listed waypoints and/or before `S_NE13`.

This file is a copy of `../in/flow/flows.flows.xml` with only the six `via` attribute values changed and an explanatory XML comment added. All flow IDs, vehicle types, probabilities, times, departure settings, origins, destinations, and unrelated definitions are preserved.

| Pair | Experimental ordered edge sequence | Intermediate edges inserted |
|---|---|---|
| S_NE1 car/truck | `S_NE1 -> S_NE2 -> S_NE5 -> S_NE6 -> S_NE8 -> S_NE11 -> S_NE12 -> S_NE13` | `S_NE5`, `S_NE11`, `S_NE12` |
| S_NE2 car/truck | `S_NE1 -> S_NE3 -> S_NE5 -> S_NE6 -> S_NE9 -> S_NE10 -> S_NE11 -> S_NE12 -> S_NE13` | `S_NE5`, `S_NE10`, `S_NE11`, `S_NE12` |
| S_NE3 car/truck | `S_NE1 -> S_NE4 -> S_NE5 -> S_NE7 -> S_NE10 -> S_NE11 -> S_NE12 -> S_NE13` | `S_NE5`, `S_NE10`, `S_NE11`, `S_NE12` |

The originally declared waypoint order is retained in every pair. Static validation against the current network found each listed edge and a connected lane transition permitting both `passenger` and `truck`. This verifies network connectivity only; it does not establish the intended research demand or validate runtime SUMO behavior.
