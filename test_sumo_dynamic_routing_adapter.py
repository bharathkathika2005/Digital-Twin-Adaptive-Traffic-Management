import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from shared_sumo_evaluation_engine import RoutingBoundaryContext, RoutingState
from sumo_dynamic_routing_adapter import (
    DynamicRoutingError,
    GenevaDynamicRoutingAdapter,
    GenevaRoutingPlan,
    GENEVA_ROUTE_PAIRS,
    RoutingCohort,
    RoutingAssignment,
    is_dynamic_routing_vehicle_eligible,
)


ROUTES = {
    "routedist_E_NS_50_50",
    "routedist_E_NS_0_100",
    "routedist_ES_N_Router123toRouter3_50_50",
    "routedist_N_S_Router3toRouter123_50_50",
    "routedist_N_SE_50_50",
    "routedist_equal_EN_S_border",
    "routedist_S_NE_50_50",
}


def network_config():
    return {
        "routing_start_ids": {
            "eastbound": "E_NS",
            "southbound": "ES_N_Router",
            "northbound": "N_S_Router",
            "northbound_south_east": "N_SE",
            "border": "EN_S",
            "southbound_route": "S_NE",
        },
        "routing_edges": {
            "eastbound": ["E_NS5", "E_NS6"],
            "southbound": ["ES_N6", "ES_N7"],
            "northbound_ramp1": ["N_ES148", "N_ES149"],
            "northbound_south_east": ["N_ES158", "N_ES159"],
            "border": ["EN_S1", "EN_S1.136"],
            "southbound_route": ["S_NE12", "S_NE13"],
        },
    }


def plan(vehicle_ids=("veh-1",)):
    route_by_pair = {
        "eastbound": "routedist_E_NS_50_50",
        "southbound": "routedist_ES_N_Router123toRouter3_50_50",
        "northbound": "routedist_N_S_Router3toRouter123_50_50",
        "northbound_south_east": "routedist_N_SE_50_50",
        "border": "routedist_equal_EN_S_border",
        "southbound_route": "routedist_S_NE_50_50",
    }
    return GenevaRoutingPlan({
        key: RoutingAssignment(route_by_pair[key], tuple(vehicle_ids))
        for key, *_ in GENEVA_ROUTE_PAIRS
    })


class FakeConnection:
    def __init__(self, edge_vehicles=None, all_vehicles=()):
        self.edge_vehicles = edge_vehicles or {}
        self.all_vehicles = list(all_vehicles)
        self.edge_calls = []
        self.route_calls = []
        self.vehicle = SimpleNamespace(
            setRouteID=self.set_route_id,
            getIDList=self.get_id_list,
        )
        self.edge = SimpleNamespace(getLastStepVehicleIDs=self.get_edge_ids)

    def get_edge_ids(self, edge_id):
        self.edge_calls.append(edge_id)
        return self.edge_vehicles.get(edge_id, ())

    def set_route_id(self, vehicle_id, route_id):
        self.route_calls.append((vehicle_id, route_id))

    def get_id_list(self):
        return self.all_vehicles


def session(connection):
    return SimpleNamespace(connection=connection)


def context(hour, minute):
    row = hour * 60 + minute
    return RoutingBoundaryContext(
        hour_index=hour,
        minute_index=minute,
        demand_row_index=row,
        global_time_seconds=row * 60,
        session_time_seconds=minute * 60,
    )


class GenevaDynamicRoutingAdapterTests(unittest.TestCase):
    def setUp(self):
        self.adapter = GenevaDynamicRoutingAdapter(
            network_config(), plan_provider=lambda *_: plan(),
            known_route_ids=tuple(ROUTES),
        )

    def test_all_six_route_pair_edge_and_start_mappings(self):
        self.assertEqual(len(self.adapter.pairs), 6)
        self.assertEqual(self.adapter.pairs, {
            "eastbound": ("E_NS5", "E_NS6", "E_NS"),
            "southbound": ("ES_N6", "ES_N7", "ES_N_Router"),
            "northbound": ("N_ES148", "N_ES149", "N_S_Router"),
            "northbound_south_east": ("N_ES158", "N_ES159", "N_SE"),
            "border": ("EN_S1", "EN_S1.136", "EN_S"),
            "southbound_route": ("S_NE12", "S_NE13", "S_NE"),
        })
        expected_routes = {
            "eastbound": "routedist_E_NS_50_50",
            "southbound": "routedist_ES_N_Router123toRouter3_50_50",
            "northbound": "routedist_N_S_Router3toRouter123_50_50",
            "northbound_south_east": "routedist_N_SE_50_50",
            "border": "routedist_equal_EN_S_border",
            "southbound_route": "routedist_S_NE_50_50",
        }
        self.assertEqual(
            {key: plan().assignments[key].route_id for key in self.adapter.pairs},
            expected_routes,
        )

    def test_route_ids_are_loaded_from_the_configured_route_xml(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            route_file = root / "routesDistributions.rou.xml"
            route_file.write_text(
                "<routes>" + "".join(
                    f'<routeDistribution id="{route_id}" />'
                    for route_id in sorted(ROUTES)
                ) + "</routes>",
                encoding="utf-8",
            )
            config = network_config()
            config["additional_files"] = [str(route_file)]
            adapter = GenevaDynamicRoutingAdapter(
                config, plan_provider=lambda *_: plan(), project_root=root,
            )
            self.assertEqual(adapter.known_route_ids, frozenset(ROUTES))

    def test_initial_setup_is_separate_and_does_not_apply_routes(self):
        connection = FakeConnection()
        state = self.adapter.initial_route_setup(
            session(connection), {}, context(0, 0), RoutingState()
        )
        self.assertEqual(connection.route_calls, [])
        self.assertEqual(set(state.temporary), set(self.adapter.pairs))
        self.assertEqual(state.permanent, {})
        for key in self.adapter.pairs:
            self.assertEqual(state.temporary[key][0][0], ["veh-1"])
            self.assertEqual(state.temporary[key][0][1], [plan().assignments[key].route_id])

    def test_duplicate_vehicle_entries_preserve_legacy_cohort_order(self):
        duplicate_plan = lambda *_: plan(("veh-1", "veh-1", "veh-2"))
        adapter = GenevaDynamicRoutingAdapter(
            network_config(), plan_provider=duplicate_plan,
            known_route_ids=tuple(ROUTES),
        )
        state = adapter.initial_route_setup(
            session(FakeConnection()), {}, context(0, 0), RoutingState()
        )
        self.assertEqual(
            state.temporary["eastbound"][0][0],
            ["veh-1", "veh-1", "veh-2"],
        )

    def test_correct_live_vehicle_filter_and_route_assignment(self):
        connection = FakeConnection({
            "E_NS5": ["veh-1", "unrelated"],
            "ES_N6": ["veh-1"],
            "N_ES148": ["veh-1"],
            "N_ES158": ["veh-1"],
            "EN_S1": ["veh-1"],
            "S_NE12": ["veh-1"],
        })
        state = self.adapter.initial_route_setup(
            session(connection), {}, context(0, 0), RoutingState()
        )
        updated = self.adapter.routing_update(
            session(connection), {}, context(0, 1), state
        )
        expected = {("veh-1", route) for route in (
            "routedist_E_NS_50_50",
            "routedist_ES_N_Router123toRouter3_50_50",
            "routedist_N_S_Router3toRouter123_50_50",
            "routedist_N_SE_50_50",
            "routedist_equal_EN_S_border",
            "routedist_S_NE_50_50",
        )}
        self.assertEqual(set(connection.route_calls), expected)
        self.assertEqual(len(connection.edge_calls), 6)
        self.assertEqual(updated.temporary["eastbound"][0][0], [])
        self.assertEqual(updated.permanent["eastbound"], [])

    def test_legacy_route_string_substring_match_is_preserved(self):
        altered = dict(plan().assignments)
        altered["eastbound"] = RoutingAssignment("routedist_N_SE_50_50", ("veh-1",))
        adapter = GenevaDynamicRoutingAdapter(
            network_config(),
            plan_provider=lambda *_: GenevaRoutingPlan(altered),
            known_route_ids=tuple(ROUTES),
        )
        connection = FakeConnection({"E_NS5": ["veh-1"]})
        state = adapter.initial_route_setup(
            session(connection), {}, context(0, 0), RoutingState()
        )
        adapter.routing_update(session(connection), {}, context(0, 1), state)
        self.assertNotIn(("veh-1", "routedist_N_SE_50_50"), connection.route_calls)

    def test_temporary_cohort_promotes_to_permanent_on_next_minute(self):
        state = self.adapter.initial_route_setup(
            session(FakeConnection()), {}, context(0, 0), RoutingState()
        )
        no_live_vehicles = FakeConnection()
        minute_one = self.adapter.routing_update(
            session(no_live_vehicles), {}, context(0, 1), state
        )
        # The prior minute-zero cohort is now permanent because it was nonempty.
        self.assertEqual(minute_one.permanent["eastbound"][0][0], ["veh-1"])
        self.assertEqual(minute_one.temporary["eastbound"][0][0], ["veh-1"])

    def test_discovery_time_route_id_is_retained_across_later_plan_changes(self):
        old_route = "routedist_E_NS_0_100"
        new_route = "routedist_E_NS_50_50"

        def discovery_plan(_session, _prepared, route_context):
            assignments = dict(plan(vehicle_ids=()).assignments)
            if route_context.minute_index == 0:
                assignments["eastbound"] = RoutingAssignment(old_route, ())
            elif route_context.minute_index == 1:
                assignments["eastbound"] = RoutingAssignment(
                    new_route, (), (RoutingCohort(old_route, ("veh-delayed",), 0),)
                )
            else:
                assignments["eastbound"] = RoutingAssignment(new_route, ())
            return GenevaRoutingPlan(assignments)

        adapter = GenevaDynamicRoutingAdapter(
            network_config(), plan_provider=discovery_plan, known_route_ids=tuple(ROUTES)
        )
        initial = adapter.initial_route_setup(
            session(FakeConnection()), {}, context(0, 0), RoutingState()
        )
        delayed = adapter.routing_update(
            session(FakeConnection()), {}, context(0, 1), initial
        )
        self.assertEqual(
            delayed.permanent["eastbound"][0][1], [old_route]
        )

        live = FakeConnection({"E_NS5": ["veh-delayed"]})
        assigned = adapter.routing_update(
            session(live), {}, context(0, 2), delayed
        )
        self.assertEqual(live.route_calls, [("veh-delayed", old_route)])
        self.assertEqual(assigned.permanent["eastbound"], [])

    def test_discovered_duplicate_entries_are_routed_once_per_legacy_occurrence(self):
        old_route = "routedist_E_NS_0_100"

        def duplicate_plan(_session, _prepared, route_context):
            assignments = dict(plan(vehicle_ids=()).assignments)
            if route_context.minute_index == 1:
                assignments["eastbound"] = RoutingAssignment(
                    "routedist_E_NS_50_50", (),
                    (RoutingCohort(old_route, ("veh-dup", "veh-dup"), 0),),
                )
            return GenevaRoutingPlan(assignments)

        adapter = GenevaDynamicRoutingAdapter(
            network_config(), plan_provider=duplicate_plan, known_route_ids=tuple(ROUTES)
        )
        state = adapter.initial_route_setup(
            session(FakeConnection()), {}, context(0, 0), RoutingState()
        )
        live = FakeConnection({"E_NS5": ["veh-dup"]})
        adapter.routing_update(session(live), {}, context(0, 1), state)
        self.assertEqual(live.route_calls, [("veh-dup", old_route), ("veh-dup", old_route)])

    def test_disappeared_discovery_cohort_is_retained_until_legacy_cleanup(self):
        old_route = "routedist_E_NS_0_100"

        def disappearing_plan(_session, _prepared, route_context):
            assignments = dict(plan(vehicle_ids=()).assignments)
            if route_context.minute_index == 1:
                assignments["eastbound"] = RoutingAssignment(
                    "routedist_E_NS_50_50", (),
                    (RoutingCohort(old_route, ("veh-gone",), 0),),
                )
            return GenevaRoutingPlan(assignments)

        adapter = GenevaDynamicRoutingAdapter(
            network_config(), plan_provider=disappearing_plan,
            known_route_ids=tuple(ROUTES), routing_cleanup_interval_seconds=120,
        )
        state = adapter.initial_route_setup(
            session(FakeConnection()), {}, context(0, 0), RoutingState()
        )
        at_minute_one = adapter.routing_update(
            session(FakeConnection()), {}, context(0, 1), state
        )
        self.assertEqual(at_minute_one.permanent["eastbound"][0][0], ["veh-gone"])
        at_cleanup = adapter.routing_update(
            session(FakeConnection(all_vehicles=[])), {}, context(0, 2), at_minute_one
        )
        self.assertEqual(at_cleanup.permanent["eastbound"], [])

    def test_initial_setup_rejects_post_step_discovery_cohorts(self):
        assignments = dict(plan(vehicle_ids=()).assignments)
        assignments["eastbound"] = RoutingAssignment(
            "routedist_E_NS_50_50", (),
            (RoutingCohort("routedist_E_NS_50_50", ("veh-1",), 0),),
        )
        adapter = GenevaDynamicRoutingAdapter(
            network_config(),
            plan_provider=lambda *_: GenevaRoutingPlan(assignments),
            known_route_ids=tuple(ROUTES),
        )
        with self.assertRaisesRegex(DynamicRoutingError, "Initial route setup"):
            adapter.initial_route_setup(
                session(FakeConnection()), {}, context(0, 0), RoutingState()
            )

    def test_permanent_state_persists_when_temporary_state_resets_for_next_hour(self):
        state = RoutingState(
            temporary={"eastbound": [[[], ["routedist_E_NS_50_50"], [0]]]},
            permanent={"eastbound": [[ ["veh-old"], ["routedist_E_NS_50_50"], [0] ]]},
        )
        # This mirrors the shared engine's PERSIST_PERMANENT hour transition.
        carried = RoutingState(permanent=state.permanent)
        next_hour = self.adapter.initial_route_setup(
            session(FakeConnection()), {}, context(1, 0), carried
        )
        self.assertEqual(next_hour.permanent["eastbound"][0][0], ["veh-old"])
        self.assertEqual(next_hour.temporary["eastbound"][0][0], ["veh-1"])
        self.assertNotIn("eastbound", carried.temporary or {})

    def test_minute_zero_is_not_accepted_as_dynamic_update(self):
        with self.assertRaisesRegex(DynamicRoutingError, "separate"):
            self.adapter.routing_update(
                session(FakeConnection()), {}, context(0, 0), RoutingState()
            )

    def test_invalid_vehicle_and_route_ids_fail_before_traci_changes(self):
        connection = FakeConnection({"E_NS5": ["veh-1"]})
        bad_vehicle_plan = lambda *_: plan(("",))
        adapter = GenevaDynamicRoutingAdapter(
            network_config(), plan_provider=bad_vehicle_plan,
            known_route_ids=tuple(ROUTES),
        )
        with self.assertRaises(DynamicRoutingError):
            adapter.initial_route_setup(session(connection), {}, context(0, 0), RoutingState())
        self.assertEqual(connection.route_calls, [])

        bad_route_assignments = dict(plan().assignments)
        bad_route_assignments["eastbound"] = RoutingAssignment("unknown-route", ("veh-1",))
        adapter = GenevaDynamicRoutingAdapter(
            network_config(),
            plan_provider=lambda *_: GenevaRoutingPlan(bad_route_assignments),
            known_route_ids=tuple(ROUTES),
        )
        with self.assertRaisesRegex(DynamicRoutingError, "Unknown"):
            adapter.initial_route_setup(session(connection), {}, context(0, 0), RoutingState())

    def test_injected_calibrator_ids_are_filtered_before_cohort_promotion(self):
        connection = FakeConnection({"E_NS5": [
            "caliCar1_E_NS5_0", "veh-ordinary"
        ]})
        assignments = dict(plan().assignments)
        assignments["eastbound"] = RoutingAssignment(
            "routedist_E_NS_50_50",
            ("caliTruck1_E_NS5_0", "veh-ordinary"),
            (RoutingCohort(
                "routedist_E_NS_50_50",
                ("calibration_generated", "veh-discovered"),
                0,
            ),),
        )

        def plan_for_context(_session, _prepared, route_context):
            current_assignments = dict(assignments)
            if route_context.minute_index == 0:
                current_assignments["eastbound"] = RoutingAssignment(
                    "routedist_E_NS_50_50",
                    ("caliTruck1_E_NS5_0", "veh-ordinary"),
                )
            return GenevaRoutingPlan(current_assignments)

        adapter = GenevaDynamicRoutingAdapter(
            network_config(),
            plan_provider=plan_for_context,
            known_route_ids=tuple(ROUTES),
        )
        initial = adapter.initial_route_setup(
            session(connection), {}, context(0, 0), RoutingState()
        )
        self.assertEqual(initial.temporary["eastbound"][0][0], ["veh-ordinary"])
        updated = adapter.routing_update(
            session(connection), {}, context(0, 1), initial
        )
        self.assertTrue(all(
            not vehicle_id.startswith("cali")
            for cohorts in (updated.temporary, updated.permanent)
            for cohort_list in cohorts.values()
            for cohort in cohort_list
            for vehicle_id in cohort[0]
        ))
        self.assertFalse(any(
            vehicle_id.startswith("cali")
            for vehicle_id, _route_id in connection.route_calls
        ))
        self.assertIn("veh-ordinary", [
            vehicle_id for vehicle_id, _route_id in connection.route_calls
        ])

    def test_injected_permanent_calibrator_id_is_never_passed_to_set_route_id(self):
        connection = FakeConnection({"E_NS5": ["caliInjected"]})
        permanent = {key: [] for key, *_ in GENEVA_ROUTE_PAIRS}
        permanent["eastbound"] = [[
            ["caliInjected"], ["routedist_E_NS_50_50"], [0]
        ]]
        result = self.adapter.routing_update(
            session(connection), {}, context(0, 1),
            RoutingState(permanent=permanent),
        )
        self.assertEqual(connection.route_calls, [])
        self.assertEqual(result.permanent["eastbound"], [])

    def test_traci_routing_failure_propagates(self):
        connection = FakeConnection({"E_NS5": ["veh-1"]})
        connection.vehicle.setRouteID = lambda *_: (_ for _ in ()).throw(RuntimeError("TraCI failed"))
        state = self.adapter.initial_route_setup(
            session(connection), {}, context(0, 0), RoutingState()
        )
        with self.assertRaisesRegex(RuntimeError, "TraCI failed"):
            self.adapter.routing_update(session(connection), {}, context(0, 1), state)

    def test_only_session_owned_connection_is_used(self):
        connection = FakeConnection({"E_NS5": ["veh-1"]})
        state = self.adapter.initial_route_setup(
            session(connection), {}, context(0, 0), RoutingState()
        )
        self.adapter.routing_update(session(connection), {}, context(0, 1), state)
        self.assertIn("E_NS5", connection.edge_calls)
        self.assertTrue(connection.route_calls)
        self.assertFalse(hasattr(self.adapter, "traci"))

    def test_cleanup_interval_prunes_permanent_vehicles_not_in_simulation(self):
        state = RoutingState(
            temporary={key: [] for key in self.adapter.pairs},
            permanent={key: [] for key in self.adapter.pairs},
        )
        state.permanent["eastbound"] = [[
            ["departed"], ["routedist_E_NS_50_50"], [0]
        ]]
        connection = FakeConnection(all_vehicles=[])
        result = self.adapter.routing_update(
            session(connection), {}, context(0, 40), state
        )
        self.assertEqual(result.permanent["eastbound"], [])


if __name__ == "__main__":
    unittest.main()
