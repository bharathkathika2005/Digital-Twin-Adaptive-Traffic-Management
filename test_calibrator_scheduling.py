import ast
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("DT_GM_generic_dataset_test.py")
DECISION_GUARD = "step % int(decision_interval * (1 / step_length)) == 0"
EXPECTED_CALLS = {
    "cali_E_NS['car_calibrator']", "cali_E_NS['truck_calibrator']",
    "cali_S_NE['car_calibrator']", "cali_S_NE['truck_calibrator']",
    "cali_N_ES['car_calibrator']", "cali_N_ES['truck_calibrator']",
    "cali_N_ES_ramp['car_calibrator']", "cali_N_ES_ramp['truck_calibrator']",
    "cali_ES_N_ramp['car_calibrator']", "cali_ES_N_ramp['truck_calibrator']",
    "cali_x15_E_ramp['car_calibrator']", "cali_x15_E_ramp['truck_calibrator']",
    "cali_x16_N_ramp['car_calibrator']", "cali_x16_N_ramp['truck_calibrator']",
}


def source_tree():
    return ast.parse(SCRIPT.read_text(encoding="utf-8"))


def node_path(root, target):
    def visit(node, ancestors):
        if node is target:
            return ancestors
        for child in ast.iter_child_nodes(node):
            result = visit(child, ancestors + [node])
            if result is not None:
                return result
        return None
    return visit(root, [])


def is_decision_boundary(step, step_length=0.25, decision_interval=60):
    return step % int(decision_interval * (1 / step_length)) == 0


def calibrator_interval(step, step_length=0.25, decision_interval=60):
    begin = step * step_length
    return begin, begin + decision_interval


class CalibratorSchedulingTests(unittest.TestCase):
    def setUp(self):
        self.tree = source_tree()
        self.source = SCRIPT.read_text(encoding="utf-8")
        self.calls = [
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "setFlow"
        ]

    def test_initial_update_and_one_second_ticks(self):
        self.assertTrue(is_decision_boundary(0))
        for step in (4, 8, 12, 236):
            self.assertFalse(is_decision_boundary(step), step)
        self.assertTrue(is_decision_boundary(240))

    def test_subsequent_boundaries_and_intervals(self):
        expected = {240: (60, 120), 480: (120, 180), 720: (180, 240), 960: (240, 300)}
        for step, interval in expected.items():
            self.assertTrue(is_decision_boundary(step))
            self.assertEqual(calibrator_interval(step), interval)

    def test_hour_boundary_interval_and_next_hour_condition(self):
        self.assertTrue(is_decision_boundary(14400))
        self.assertEqual(calibrator_interval(14400), (3600, 3660))
        # The final step of each hour is excluded from this run's calibrator
        # block; timeID is advanced there only when another run follows.
        tests = [ast.unparse(n.test) for n in ast.walk(self.tree) if isinstance(n, ast.If)]
        self.assertIn("step < simulation_config['seconds_per_hour'] * (1 / step_length)", tests)
        self.assertTrue(any("run + 1 < hours" in test for test in tests))
        self.assertIn("timeID += 1", self.source)

    def test_all_fourteen_calls_are_guarded_and_share_intervals(self):
        self.assertEqual(len(self.calls), 14)
        actual_targets = {ast.unparse(call.args[0]) for call in self.calls}
        self.assertEqual(actual_targets, EXPECTED_CALLS)
        expected_begin = ast.dump(ast.parse("step * step_length", mode="eval").body)
        expected_end = ast.dump(ast.parse("(step * step_length) + decision_interval", mode="eval").body)
        for call in self.calls:
            ancestors = node_path(self.tree, call)
            guards = [n for n in ancestors if isinstance(n, ast.If)]
            self.assertTrue(any(ast.unparse(n.test) == DECISION_GUARD for n in guards), ast.unparse(call))
            self.assertTrue(any("step < simulation_config['seconds_per_hour']" in ast.unparse(n.test) for n in guards))
            self.assertEqual(ast.dump(call.args[1]), expected_begin)
            self.assertEqual(ast.dump(call.args[2]), expected_end)

    def test_measurement_and_dqn_decision_conditions_remain(self):
        tests = [ast.unparse(n.test) for n in ast.walk(self.tree) if isinstance(n, ast.If)]
        self.assertIn("step % (res_time * (1 / step_length)) == 0", tests)
        self.assertIn("step % (decision_interval * (1 / step_length)) == 0", tests)
        self.assertIn("step = 0", self.source)

    def test_dataset_row_advances_before_calibrator_consumers(self):
        increment = next(n for n in ast.walk(self.tree) if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id == "timeID")
        cache_updates = [n for n in ast.walk(self.tree) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "traffic_values" for t in n.targets) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute) and n.value.func.attr == "calculate"]
        self.assertTrue(cache_updates)
        first_call = min(self.calls, key=lambda n: n.lineno)
        self.assertLess(increment.lineno, first_call.lineno)
        self.assertTrue(all(n.lineno < first_call.lineno for n in cache_updates))
        first_initialization = next(n for n in cache_updates if n.lineno < increment.lineno)
        self.assertIn("timeID", ast.unparse(first_initialization.value))

    def test_terminal_hour_boundary_advances_only_for_a_following_run(self):
        increment = next(n for n in ast.walk(self.tree) if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id == "timeID")
        increment_ancestors = [n for n in node_path(self.tree, increment) if isinstance(n, ast.If)]
        self.assertTrue(any("run + 1 < hours" in ast.unparse(n.test) for n in increment_ancestors))
        # Dataset exhaustion is checked before starting the next SUMO session.
        start_line = self.source.index("traci.start(sumoCmd)")
        exhaustion_line = self.source.index("if timeID >= dataset_length:")
        self.assertLess(exhaustion_line, start_line)
        # The within-hour guard excludes the terminal 3600-second step from
        # the current SUMO session; the next session resets step to 0 and uses
        # the row selected by the terminal decision boundary.
        self.assertTrue(all(any("step < simulation_config['seconds_per_hour']" in ast.unparse(n.test) for n in node_path(self.tree, call) if isinstance(n, ast.If)) for call in self.calls))
        self.assertIn("step = 0", self.source)

    def test_no_duplicate_or_omitted_calibrator_calls(self):
        targets = [ast.unparse(call.args[0]) for call in self.calls]
        self.assertEqual(len(targets), len(set(targets)))
        self.assertEqual(set(targets), EXPECTED_CALLS)


if __name__ == "__main__":
    unittest.main()
