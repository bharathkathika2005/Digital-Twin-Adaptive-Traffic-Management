"""Synthetic-checkpoint tests for verified inference-only policy injection."""

from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

import torch

from dqn_evaluation_controllers import (
    ADAPTER_TYPES,
    load_evaluation_registry,
    validate_evaluation_registry,
)
from shared_evaluation_assembler import (
    SharedEvaluationAssembly,
    SharedEvaluationExecutionDisabled,
)
from shared_evaluation_prepared_input import (
    _PREPARED_HANDOFF_SEAL,
    PreparedEvaluationInputError,
    PreparedSharedEvaluation,
    execute_prepared_shared_evaluation,
    load_verified_inference_policy,
)
from shared_sumo_evaluation_engine import FixedVSLController


ROOT = Path(__file__).resolve().parent
REGISTRY = ROOT / "evaluation_controller_registry.json"


def _synthetic_checkpoint(family_id, variant=None):
    adapter = ADAPTER_TYPES[family_id]()
    policy = adapter.build_policy_network()
    with torch.no_grad():
        for parameter in policy.parameters():
            parameter.zero_()
        policy.network[-1].bias.copy_(torch.tensor([0.0, 1.0, 3.0, 2.0]))
    online = dict(policy.state_dict())
    target = dict(policy.state_dict())
    wrapper = {
        "model_state_dict": online,
        "target_model_state_dict": target,
        "optimizer_state_dict": {},
        "epsilon": 0.37,
        "train_steps": 123,
    }
    if variant == "missing_key":
        online.pop(next(iter(online)))
    elif variant == "extra_key":
        online["unexpected.weight"] = torch.zeros(1)
    elif variant == "bad_shape":
        online["network.0.weight"] = torch.zeros((99, 99))
    elif variant == "target_only":
        wrapper.pop("model_state_dict")
    elif variant == "optimizer_only":
        wrapper["model_state_dict"] = wrapper["optimizer_state_dict"]
    return wrapper


class VerifiedInferenceLoadingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.output_root = self.root / "must-not-be-created"

    def tearDown(self):
        self.temporary.cleanup()

    def _prepared(self, family_id, *, checkpoint=None, digest=None, adapter=None, spec_update=None):
        adapter = adapter or ADAPTER_TYPES[family_id]()
        if checkpoint is None:
            checkpoint = self.root / f"{family_id}.pth"
            torch.save(_synthetic_checkpoint(family_id), checkpoint)
        if digest is None and checkpoint.is_file():
            digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
        registry, _ = load_evaluation_registry(REGISTRY)
        spec = dict(validate_evaluation_registry(registry)[family_id])
        spec["checkpoint_path"] = str(checkpoint.resolve())
        spec["checkpoint_sha256"] = digest
        if spec_update:
            spec.update(spec_update)
        assembly = SharedEvaluationAssembly.__new__(SharedEvaluationAssembly)
        assembly.strategy_id = family_id
        assembly.controller = adapter
        assembly._executed = False
        assembly.output_root = self.output_root
        return PreparedSharedEvaluation(
            assembly=assembly,
            metadata={"dataset_id": "a" * 64},
            payload_path=self.root / "payload.json",
            reporting_labels_path=None,
            controller_spec=spec,
            controller_registry_path=REGISTRY,
            _verification_seal=_PREPARED_HANDOFF_SEAL,
        )

    def _execution_ready(self, prepared):
        class _Sink:
            def __init__(self):
                self.finalize_calls = []

            def finalize(self, **kwargs):
                self.finalize_calls.append(kwargs)

        prepared.assembly.event_collector = _Sink()
        prepared.assembly.close_non_engine_resources = Mock()
        prepared.assembly.engine_arguments = Mock(return_value={})
        return prepared

    def test_all_four_families_load_strict_online_policy_and_remain_unexecuted(self):
        for family_id in ADAPTER_TYPES:
            with self.subTest(family_id=family_id):
                prepared = self._prepared(family_id)
                with patch.object(torch, "save", wraps=torch.save) as save_mock:
                    result = load_verified_inference_policy(prepared)
                controller = result.assembly.controller
                self.assertIs(result, prepared)
                self.assertEqual(controller.family_id, family_id)
                self.assertFalse(controller._policy.training)
                self.assertEqual(controller.epsilon, 0.0)
                self.assertTrue(all(not p.requires_grad for p in controller._policy.parameters()))
                before = [p.detach().clone() for p in controller._policy.parameters()]
                grad_enabled_during_forward = []
                hook = controller._policy.register_forward_hook(
                    lambda _module, _inputs, _output: grad_enabled_during_forward.append(
                        torch.is_grad_enabled()
                    )
                )
                self.assertEqual(controller.select_action((0.0,) * controller.state_size), 2)
                hook.remove()
                self.assertEqual(grad_enabled_during_forward, [False])
                after = list(controller._policy.parameters())
                self.assertTrue(all(torch.equal(a, b) for a, b in zip(before, after)))
                for training_api in ("remember", "train", "optimizer", "memory", "save_checkpoint"):
                    self.assertFalse(hasattr(controller, training_api))
                self.assertEqual(controller._loaded_checkpoint_sha256, prepared.controller_spec["checkpoint_sha256"])
                self.assertFalse(result.executed)
                save_mock.assert_not_called()
                self.assertFalse(self.output_root.exists())

    def test_checkpoint_changed_after_prepared_handoff_is_rejected(self):
        prepared = self._prepared("original")
        Path(prepared.controller_spec["checkpoint_path"]).write_bytes(b"changed after handoff")
        with self.assertRaisesRegex(PreparedEvaluationInputError, "SHA-256 mismatch"):
            load_verified_inference_policy(prepared)
        self.assertIsNone(prepared.assembly.controller._policy)

    def test_missing_checkpoint_is_rejected(self):
        missing = self.root / "missing.pth"
        prepared = self._prepared(
            "original", checkpoint=missing, digest="a" * 64
        )
        with self.assertRaisesRegex(FileNotFoundError, "not a regular file"):
            load_verified_inference_policy(prepared)

    def test_missing_and_placeholder_hashes_are_rejected(self):
        for invalid in (None, "0" * 64, "f" * 64):
            with self.subTest(hash=invalid):
                prepared = self._prepared(
                    "original", spec_update={"checkpoint_sha256": invalid}
                )
                with self.assertRaises(PreparedEvaluationInputError):
                    load_verified_inference_policy(prepared)

    def test_wrong_family_and_architecture_contracts_are_rejected(self):
        wrong_controller = self._prepared(
            "improved", adapter=ADAPTER_TYPES["original"]()
        )
        with self.assertRaisesRegex(PreparedEvaluationInputError, "does not match family"):
            load_verified_inference_policy(wrong_controller)
        wrong_arch = self._prepared(
            "original", spec_update={"architecture": {
                "input_size": 2, "hidden_layers": [64, 64], "output_size": 4
            }}
        )
        with self.assertRaisesRegex(PreparedEvaluationInputError, "invalid architecture"):
            load_verified_inference_policy(wrong_arch)

    def test_invalid_state_dict_keys_shapes_and_substitutions_are_rejected(self):
        cases = (
            ("missing_key", "missing="),
            ("extra_key", "unexpected="),
            ("bad_shape", "tensor dimensions"),
            ("target_only", "unsupported fields"),
            ("optimizer_only", "do not match its policy network"),
        )
        for variant, message in cases:
            with self.subTest(variant=variant):
                path = self.root / f"{variant}.pth"
                torch.save(_synthetic_checkpoint("original", variant), path)
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                prepared = self._prepared("original", checkpoint=path, digest=digest)
                with self.assertRaisesRegex(PreparedEvaluationInputError, message):
                    load_verified_inference_policy(prepared)
                self.assertIsNone(prepared.assembly.controller._policy)

    def test_fixed_vsl_bypasses_checkpoint_loading(self):
        controller = FixedVSLController(80)
        assembly = SharedEvaluationAssembly.__new__(SharedEvaluationAssembly)
        assembly.strategy_id = "fixed_vsl_80"
        assembly.controller = controller
        assembly._executed = False
        prepared = PreparedSharedEvaluation(
            assembly,
            {},
            self.root / "payload.json",
            None,
            _verification_seal=_PREPARED_HANDOFF_SEAL,
        )
        with patch(
            "shared_evaluation_prepared_input.load_evaluation_controller"
        ) as load_mock:
            self.assertIs(load_verified_inference_policy(prepared), prepared)
        load_mock.assert_not_called()

    def test_invalid_or_executed_prepared_objects_are_rejected(self):
        with self.assertRaises(PreparedEvaluationInputError):
            load_verified_inference_policy(object())
        unsealed = self._prepared("original")
        unsealed = replace(unsealed, _verification_seal=None)
        with self.assertRaisesRegex(PreparedEvaluationInputError, "not issued"):
            load_verified_inference_policy(unsealed)
        prepared = self._prepared("original")
        prepared.assembly._executed = True
        with self.assertRaisesRegex(PreparedEvaluationInputError, "after the evaluation assembly"):
            load_verified_inference_policy(prepared)

    def test_unauthorized_execution_is_dry_and_never_loads_or_calls_engine(self):
        prepared = self._execution_ready(self._prepared("original"))
        with (
            patch("shared_evaluation_prepared_input.load_evaluation_controller") as loader,
            patch("shared_evaluation_prepared_input.run_shared_evaluation_assembly") as execute,
        ):
            with self.assertRaisesRegex(SharedEvaluationExecutionDisabled, "dry-run mode"):
                execute_prepared_shared_evaluation(prepared)
        loader.assert_not_called()
        execute.assert_not_called()
        prepared.assembly.engine_arguments.assert_not_called()
        self.assertFalse(prepared.assembly._executed)
        self.assertFalse(self.output_root.exists())

    def test_authorized_dqn_executes_only_after_verified_policy_load(self):
        prepared = self._execution_ready(self._prepared("original"))
        with patch("shared_evaluation_assembler.run_shared_evaluation", return_value="result") as engine:
            with self.assertRaisesRegex(PreparedEvaluationInputError, "has not received"):
                execute_prepared_shared_evaluation(prepared, allow_execution=True)
            engine.assert_not_called()

        load_verified_inference_policy(prepared)
        with (
            patch("shared_evaluation_prepared_input.load_evaluation_controller") as second_load,
            patch("shared_evaluation_assembler.run_shared_evaluation", return_value="result") as engine,
        ):
            result = execute_prepared_shared_evaluation(prepared, allow_execution=True)
        self.assertEqual(result, "result")
        second_load.assert_not_called()
        engine.assert_called_once_with(**prepared.assembly.engine_arguments())
        self.assertTrue(prepared.assembly._executed)
        self.assertEqual(len(prepared.assembly.event_collector.finalize_calls), 1)
        prepared.assembly.close_non_engine_resources.assert_called_once()

    def test_wrong_family_or_unverified_policy_is_rejected(self):
        prepared = self._execution_ready(self._prepared("original"))
        prepared.assembly.strategy_id = "improved"
        with self.assertRaisesRegex(PreparedEvaluationInputError, "does not match strategy"):
            execute_prepared_shared_evaluation(prepared, allow_execution=True)
        prepared = self._execution_ready(self._prepared("original"))
        prepared.assembly.controller.inject_policy(lambda _state: [0, 0, 0, 1])
        with self.assertRaisesRegex(PreparedEvaluationInputError, "unverified injected policy"):
            execute_prepared_shared_evaluation(prepared)

    def test_fixed_vsl_executes_without_checkpoint_and_rejects_dqn_controller(self):
        assembly = SharedEvaluationAssembly.__new__(SharedEvaluationAssembly)
        assembly.strategy_id = "fixed_vsl_80"
        assembly.controller = FixedVSLController(80)
        assembly._executed = False
        prepared = PreparedSharedEvaluation(
            assembly,
            {},
            self.root / "payload.json",
            None,
            _verification_seal=_PREPARED_HANDOFF_SEAL,
        )
        prepared = self._execution_ready(prepared)
        with (
            patch("shared_evaluation_prepared_input.load_evaluation_controller") as loader,
            patch("shared_evaluation_assembler.run_shared_evaluation", return_value="fixed-result") as engine,
        ):
            result = execute_prepared_shared_evaluation(prepared, allow_execution=True)
        self.assertEqual(result, "fixed-result")
        loader.assert_not_called()
        engine.assert_called_once()

        invalid = self._execution_ready(prepared)
        invalid.assembly._executed = False
        invalid.assembly.controller = ADAPTER_TYPES["original"](
            policy=lambda _state: [0, 0, 0, 1]
        )
        with self.assertRaisesRegex(PreparedEvaluationInputError, "inconsistent controller"):
            execute_prepared_shared_evaluation(invalid, allow_execution=True)

    def test_engine_failure_propagates_through_existing_cleanup_and_repeat_is_blocked(self):
        assembly = SharedEvaluationAssembly.__new__(SharedEvaluationAssembly)
        assembly.strategy_id = "fixed_vsl_60"
        assembly.controller = FixedVSLController(60)
        assembly._executed = False
        prepared = self._execution_ready(
            PreparedSharedEvaluation(
                assembly,
                {},
                self.root / "payload.json",
                None,
                _verification_seal=_PREPARED_HANDOFF_SEAL,
            )
        )
        failure = RuntimeError("mock engine failure")
        with patch("shared_evaluation_assembler.run_shared_evaluation", side_effect=failure) as engine:
            with self.assertRaisesRegex(RuntimeError, "mock engine failure") as raised:
                execute_prepared_shared_evaluation(prepared, allow_execution=True)
            self.assertIs(raised.exception, failure)
            with self.assertRaisesRegex(RuntimeError, "only once"):
                execute_prepared_shared_evaluation(prepared, allow_execution=True)
        engine.assert_called_once()
        self.assertEqual(
            prepared.assembly.event_collector.finalize_calls[0]["error"],
            failure,
        )
        prepared.assembly.close_non_engine_resources.assert_called_once()


if __name__ == "__main__":
    unittest.main()
