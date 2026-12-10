"""Isolated tests for DQN controller contracts; no checkpoints or SUMO used."""

import json
from pathlib import Path
import unittest

from dqn_evaluation_controllers import (
    ADAPTER_TYPES,
    AdaptiveCongestionDQNAdapter,
    EvaluationTransitionContext,
    ImprovedDQNAdapter,
    OriginalDQNAdapter,
    StabilityAwareDQNAdapter,
    TrafficObservation,
    VSL_ACTIONS_KMH,
    validate_evaluation_registry,
)


BASE_DIR = Path(__file__).resolve().parent


class MockPolicy:
    def __init__(self, scores):
        self.scores = scores
        self.calls = []
        self.training_api_calls = []
        self.eval_calls = 0

    def eval(self):
        self.eval_calls += 1
        return self

    def __call__(self, state):
        self.calls.append(state)
        return self.scores

    def remember(self, *args, **kwargs):
        self.training_api_calls.append("remember")

    def train(self, *args, **kwargs):
        self.training_api_calls.append("train")

    def save(self, *args, **kwargs):
        self.training_api_calls.append("save")


class DQNEvaluationControllerTests(unittest.TestCase):
    def setUp(self):
        self.observation = TrafficObservation(
            vehicle_count=5,
            mean_speed_kmh=60,
            occupancy_raw=20,
            average_halting=4,
            maximum_halting=7,
        )

    def test_original_state_order_and_normalization(self):
        self.assertEqual(
            OriginalDQNAdapter().build_state(self.observation), (0.5, 0.5)
        )

    def test_improved_state_order_and_normalization(self):
        self.assertEqual(
            ImprovedDQNAdapter().build_state(self.observation),
            (0.5, 0.5, 0.2, 0.4),
        )

    def test_stability_aware_state_matches_improved_contract(self):
        self.assertEqual(
            StabilityAwareDQNAdapter().build_state(self.observation),
            (0.5, 0.5, 0.2, 0.4),
        )

    def test_adaptive_state_uses_maximum_not_average_halting(self):
        state = AdaptiveCongestionDQNAdapter().build_state(
            TrafficObservation(11.5, 60, 0.06955, 2, 7)
        )
        self.assertEqual(state, (0.5, 0.5, 0.5, 0.7))

    def test_raw_occupancy_reaches_family_adapter_without_unit_conversion(self):
        observation = TrafficObservation(5, 60, 7.25, 4, 7)
        self.assertEqual(observation.validated_values()[2], 7.25)
        self.assertEqual(
            ImprovedDQNAdapter().build_state(observation),
            (0.5, 0.5, 0.0725, 0.4),
        )
        self.assertEqual(
            AdaptiveCongestionDQNAdapter().build_state(
                TrafficObservation(11.5, 60, 0.06955, 2, 7)
            )[2],
            0.5,
        )

    def test_original_dqn_state_does_not_depend_on_raw_occupancy(self):
        first = TrafficObservation(5, 60, 0.1, 4, 7)
        second = TrafficObservation(5, 60, 1000.0, 4, 7)
        self.assertEqual(
            OriginalDQNAdapter().build_state(first),
            OriginalDQNAdapter().build_state(second),
        )

    def test_state_values_saturate_at_the_trained_upper_normalization(self):
        observation = TrafficObservation(30, 150, 120, 15, 12)
        self.assertEqual(
            ImprovedDQNAdapter().build_state(observation),
            (1.0, 1.0, 1.0, 1.0),
        )

    def test_action_index_to_vsl_mapping_is_explicit(self):
        adapter = OriginalDQNAdapter()
        self.assertEqual(
            [adapter.action_index_to_vsl(index) for index in range(4)],
            list(VSL_ACTIONS_KMH),
        )

    def test_invalid_action_indices_are_rejected(self):
        adapter = OriginalDQNAdapter()
        for index in (-1, 4, True, 1.5):
            with self.subTest(index=index), self.assertRaises(ValueError):
                adapter.action_index_to_vsl(index)

    def test_invalid_state_length_is_rejected(self):
        adapter = ImprovedDQNAdapter(MockPolicy([0, 1, 2, 3]))
        with self.assertRaisesRegex(ValueError, "requires 4 state values"):
            adapter.select_action((0.1, 0.2))

    def test_nan_and_infinite_observations_are_rejected(self):
        for bad_value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=bad_value), self.assertRaisesRegex(ValueError, "finite"):
                OriginalDQNAdapter().build_state(
                    TrafficObservation(bad_value, 60, 20, 4, 7)
                )

    def test_invalid_policy_output_dimensions_are_rejected(self):
        cases = (
            [0.0, 1.0, 2.0],
            [[0.0, 1.0, 2.0, 3.0], [4.0, 5.0, 6.0, 7.0]],
            [[[[0.0, 1.0, 2.0, 3.0]]]],
        )
        for output in cases:
            with self.subTest(output=output), self.assertRaises(ValueError):
                OriginalDQNAdapter(MockPolicy(output)).select_action((0.1, 0.2))

    def test_greedy_inference_does_not_call_training_apis(self):
        policy = MockPolicy([0.1, 4.0, 0.2, 0.3])
        adapter = OriginalDQNAdapter(policy)
        state = adapter.build_state(self.observation)
        self.assertEqual(adapter.select_action(state), 1)
        self.assertEqual(adapter.select_action(state), 1)
        self.assertEqual(policy.eval_calls, 1)
        self.assertEqual(len(policy.calls), 2)
        self.assertEqual(policy.training_api_calls, [])
        self.assertEqual(adapter.action_index_to_vsl(1), 80)

    def test_transition_context_is_separate_and_holds_previous_decision(self):
        context = EvaluationTransitionContext(
            previous_state=(0.2, 0.7, 0.1, 0.3),
            previous_selected_action=2,
            previously_applied_vsl_kmh=100,
            previous_mean_speed_kmh=84,
            previous_rewarded_vsl_kmh=80,
            previous_demand_row_index=12,
        )
        self.assertEqual(context.previous_selected_action, 2)
        self.assertEqual(context.previously_applied_vsl_kmh, 100)
        self.assertEqual(context.previous_mean_speed_kmh, 84)
        self.assertEqual(context.previous_rewarded_vsl_kmh, 80)
        self.assertEqual(context.previous_demand_row_index, 12)
        self.assertFalse(hasattr(self.observation, "previous_state"))

    def test_registry_is_complete_and_keeps_families_distinct(self):
        path = BASE_DIR / "evaluation_controller_registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        validated = validate_evaluation_registry(registry)
        self.assertEqual(set(validated), set(ADAPTER_TYPES))
        self.assertEqual(len({id(adapter) for adapter in ADAPTER_TYPES.values()}), 4)
        for family_id, spec in validated.items():
            ADAPTER_TYPES[family_id]().validate_spec(spec)
            self.assertIn("checkpoint_path", spec)
            self.assertIsInstance(spec["checkpoint_path"], str)
            self.assertTrue((BASE_DIR / spec["checkpoint_path"]).is_file())
            self.assertIn("checkpoint_sha256", spec)
            self.assertIsInstance(spec["checkpoint_sha256"], str)

    def test_registry_rejects_missing_family_or_unknown_family(self):
        path = BASE_DIR / "evaluation_controller_registry.json"
        registry = json.loads(path.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "missing families"):
            validate_evaluation_registry({
                **registry,
                "families": registry["families"][:-1],
            })
        with self.assertRaisesRegex(ValueError, "Unknown evaluation controller"):
            validate_evaluation_registry({
                **registry,
                "families": [
                    *registry["families"][:-1],
                    {**registry["families"][-1], "family_id": "unrecognized"},
                ],
            })


if __name__ == "__main__":
    unittest.main()
