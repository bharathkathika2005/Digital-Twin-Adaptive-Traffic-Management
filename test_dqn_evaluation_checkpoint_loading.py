"""Synthetic-checkpoint tests for family-specific inference loading only."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import dqn_evaluation_controllers as controllers


BASE_DIR = Path(__file__).resolve().parent
REGISTRY_TEMPLATE = BASE_DIR / "evaluation_controller_registry.json"


def _policy_checkpoint(family_id, *, omit_key=None, unexpected_key=None, alter_shape=None):
    import torch

    adapter = controllers.ADAPTER_TYPES[family_id]()
    policy = adapter.build_policy_network()
    with torch.no_grad():
        for parameter in policy.parameters():
            parameter.zero_()
        policy.network[-1].bias.copy_(torch.tensor([0.0, 1.0, 3.0, 2.0]))
    state_dict = dict(policy.state_dict())
    if omit_key is not None:
        state_dict.pop(omit_key)
    if unexpected_key is not None:
        state_dict[unexpected_key] = torch.zeros(1)
    if alter_shape is not None:
        key, shape = alter_shape
        state_dict[key] = torch.zeros(shape)
    return {
        "model_state_dict": state_dict,
        "target_model_state_dict": dict(policy.state_dict()),
        "optimizer_state_dict": {},
        "epsilon": 0.0,
        "train_steps": list(controllers.ADAPTER_TYPES).index(family_id) + 100,
    }


def _write_checkpoint(directory, family_id, checkpoint=None):
    import torch

    path = directory / f"synthetic_{family_id}.pth"
    torch.save(checkpoint or _policy_checkpoint(family_id), path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return path, digest


def _write_registry(directory, configured=None):
    registry = json.loads(REGISTRY_TEMPLATE.read_text(encoding="utf-8"))
    configured = configured or {}
    for spec in registry["families"]:
        family_id = spec["family_id"]
        if family_id in configured:
            path, digest = configured[family_id]
            spec["checkpoint_path"] = path.name
            spec["checkpoint_sha256"] = digest
    path = directory / "evaluation_controller_registry.json"
    path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    return path


class FamilyPolicyNetworkTests(unittest.TestCase):
    def test_each_family_builds_its_expected_policy_dimensions(self):
        import torch

        expected = {
            "original": [(2, 32), (32, 32), (32, 4)],
            "improved": [(4, 64), (64, 64), (64, 4)],
            "stability_aware": [(4, 64), (64, 64), (64, 4)],
            "adaptive_congestion": [(4, 64), (64, 64), (64, 4)],
        }
        for family_id, dimensions in expected.items():
            with self.subTest(family_id=family_id):
                policy = controllers.ADAPTER_TYPES[family_id]().build_policy_network()
                linear_dimensions = [
                    (layer.in_features, layer.out_features)
                    for layer in policy.network
                    if isinstance(layer, torch.nn.Linear)
                ]
                self.assertEqual(linear_dimensions, dimensions)
                self.assertEqual(
                    set(policy.state_dict()),
                    {f"network.{i}.{part}" for i in (0, 2, 4)
                     for part in ("weight", "bias")},
                )

    def test_synthetic_source_format_loads_policy_for_each_family(self):
        import torch

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            configured = {}
            for family_id in controllers.ADAPTER_TYPES:
                configured[family_id] = _write_checkpoint(base, family_id)
            registry_path = _write_registry(base, configured)

            for family_id in controllers.ADAPTER_TYPES:
                with self.subTest(family_id=family_id):
                    with (
                        patch.object(torch, "save", wraps=torch.save) as save_checkpoint,
                        patch.object(torch, "load", wraps=torch.load) as load_checkpoint,
                    ):
                        adapter = controllers.load_evaluation_controller(
                            registry_path, family_id
                        )
                    self.assertEqual(adapter.family_id, family_id)
                    self.assertFalse(adapter._policy.training)
                    self.assertFalse(hasattr(adapter._policy, "memory"))
                    self.assertFalse(hasattr(adapter._policy, "optimizer"))
                    self.assertFalse(hasattr(adapter._policy, "remember"))
                    self.assertEqual(adapter.select_action((0.1,) * adapter.state_size), 2)
                    self.assertEqual(adapter.action_index_to_vsl(2), 100)
                    save_checkpoint.assert_not_called()
                    load_checkpoint.assert_called_once()
                    self.assertEqual(load_checkpoint.call_args.kwargs["map_location"], "cpu")
                    self.assertIs(load_checkpoint.call_args.kwargs["weights_only"], True)

    def test_missing_checkpoint_path_is_rejected_with_family_name(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            reg_data = json.loads(REGISTRY_TEMPLATE.read_text(encoding="utf-8"))
            for fam in reg_data["families"]:
                fam["checkpoint_path"] = None
                fam["checkpoint_sha256"] = None
            registry_path = base / "evaluation_controller_registry.json"
            registry_path.write_text(json.dumps(reg_data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "original.*checkpoint_path"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_unknown_family_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            registry_path = _write_registry(base)
            with self.assertRaisesRegex(ValueError, "Unknown.*family"):
                controllers.load_evaluation_controller(registry_path, "other")

    def test_missing_checkpoint_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            registry_path = _write_registry(
                base, {"original": (base / "absent.pth", "a" * 64)}
            )
            with self.assertRaisesRegex(FileNotFoundError, "original.*does not exist"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_directory_checkpoint_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint_dir = base / "checkpoint-directory"
            checkpoint_dir.mkdir()
            registry_path = _write_registry(
                base, {"original": (checkpoint_dir, "a" * 64)}
            )
            with self.assertRaisesRegex(ValueError, "not a regular file"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_malformed_checkpoint_is_rejected_without_unsafe_fallback(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint = base / "malformed.pth"
            checkpoint.write_bytes(b"not a torch checkpoint")
            digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
            registry_path = _write_registry(base, {"original": (checkpoint, digest)})
            with self.assertRaisesRegex(ValueError, "Could not safely load checkpoint"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_unsupported_weights_only_api_fails_without_unsafe_fallback(self):
        import torch

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint, digest = _write_checkpoint(base, "original")
            registry_path = _write_registry(base, {"original": (checkpoint, digest)})
            with patch.object(torch, "load", side_effect=TypeError("unsupported keyword")) as load:
                with self.assertRaisesRegex(RuntimeError, "weights_only"):
                    controllers.load_evaluation_controller(registry_path, "original")
            load.assert_called_once()

    def test_missing_policy_state_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint, digest = _write_checkpoint(
                base, "original",
                _policy_checkpoint("original", omit_key="network.0.bias"),
            )
            registry_path = _write_registry(base, {"original": (checkpoint, digest)})
            with self.assertRaisesRegex(ValueError, "missing=.*network.0.bias"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_unexpected_policy_state_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint, digest = _write_checkpoint(
                base, "original",
                _policy_checkpoint("original", unexpected_key="module.network.0.weight"),
            )
            registry_path = _write_registry(base, {"original": (checkpoint, digest)})
            with self.assertRaisesRegex(ValueError, "unexpected=.*module.network"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_incompatible_tensor_dimensions_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint, digest = _write_checkpoint(
                base, "original",
                _policy_checkpoint("original", alter_shape=("network.4.weight", (3, 32))),
            )
            registry_path = _write_registry(base, {"original": (checkpoint, digest)})
            with self.assertRaisesRegex(ValueError, "tensor dimensions.*network.4.weight"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_other_architecture_family_checkpoint_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint, digest = _write_checkpoint(base, "improved")
            registry_path = _write_registry(base, {"original": (checkpoint, digest)})
            with self.assertRaisesRegex(ValueError, "tensor dimensions"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_same_shape_cross_family_checkpoint_is_rejected_by_hash_pin(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            improved_path, improved_digest = _write_checkpoint(base, "improved")
            stability_path, _stability_digest = _write_checkpoint(base, "stability_aware")
            registry_path = _write_registry(
                base, {"improved": (improved_path, improved_digest)}
            )
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            improved_spec = next(
                item for item in registry["families"]
                if item["family_id"] == "improved"
            )
            improved_spec["checkpoint_path"] = stability_path.name
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch.*improved"):
                controllers.load_evaluation_controller(registry_path, "improved")

    def test_raw_state_dict_format_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint, digest = _write_checkpoint(
                base, "original", _policy_checkpoint("original")["model_state_dict"]
            )
            registry_path = _write_registry(base, {"original": (checkpoint, digest)})
            with self.assertRaisesRegex(ValueError, "unsupported fields"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_unverified_checkpoint_wrapper_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint = _policy_checkpoint("original")
            checkpoint.pop("optimizer_state_dict")
            path, digest = _write_checkpoint(base, "original", checkpoint)
            registry_path = _write_registry(base, {"original": (path, digest)})
            with self.assertRaisesRegex(ValueError, "unsupported fields.*optimizer_state_dict"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_selected_checkpoint_must_match_registry_sha256(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            checkpoint, _digest = _write_checkpoint(base, "original")
            registry_path = _write_registry(
                base, {"original": (checkpoint, "0" * 64)}
            )
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                controllers.load_evaluation_controller(registry_path, "original")

    def test_configured_registry_paths_exist_and_have_hashes(self):
        registry = json.loads(REGISTRY_TEMPLATE.read_text(encoding="utf-8"))
        for spec in registry["families"]:
            self.assertIsInstance(spec["checkpoint_path"], str)
            self.assertTrue((REGISTRY_TEMPLATE.parent / spec["checkpoint_path"]).is_file())
            self.assertIsInstance(spec["checkpoint_sha256"], str)
            self.assertEqual(len(spec["checkpoint_sha256"]), 64)


class DryRunLoadingSafetyTests(unittest.TestCase):
    def test_task_9b_dry_run_does_not_load_weights_or_start_execution(self):
        import torch
        import run_dqn_prepared_evaluation as entrypoint

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            input_root = base / "inputs"
            model_path = input_root / "training" / "model.pth"
            model_path.parent.mkdir(parents=True)
            model_path.write_bytes(b"synthetic placeholder; never deserialized")
            payload_path = input_root / "prepared" / "payload.json"
            output_root = base / "outputs" / "runs"
            records = {"D": [[0.0, 0.0, 0.0, 0.0]]}
            metadata = {"dataset_id": "e" * 64}
            sim_config = {
                "state": {"vehicle_count_normalization": 10.0, "speed_normalization": 120.0},
                "reward": {"target_speed": 90.0, "congestion_normalization": 10.0, "congestion_weight": 0.7},
                "vsl": {"actions": [60, 80, 100, 120]},
                "original_dqn": {"hidden_layer_sizes": [32, 32]},
            }
            with (
                patch.object(entrypoint, "load_validated_evaluation_payload", return_value=(
                    records, ["hour"], metadata, {}, sim_config,
                )),
                patch.object(entrypoint, "load_inference_policy") as load_policy,
                patch.object(entrypoint, "DEFAULT_OUTPUT_ROOT", output_root),
                patch.object(torch, "load") as torch_load,
                patch("subprocess.run") as subprocess_run,
            ):
                self.assertEqual(entrypoint.main([
                    "--prepared-dataset", str(payload_path),
                    "--model", str(model_path),
                    "--output-root", str(output_root),
                ]), 0)
            load_policy.assert_not_called()
            torch_load.assert_not_called()
            subprocess_run.assert_not_called()
            self.assertFalse(output_root.exists())

    def test_execution_preflight_failure_precedes_any_checkpoint_load(self):
        import torch
        import run_dqn_prepared_evaluation as entrypoint

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            with (
                patch.object(
                    entrypoint, "load_validated_evaluation_payload",
                    side_effect=ValueError("prepared payload provenance mismatch"),
                ),
                patch.object(entrypoint, "load_inference_policy") as load_policy,
                patch.object(torch, "load") as torch_load,
            ):
                with self.assertRaisesRegex(ValueError, "provenance mismatch"):
                    entrypoint.main([
                        "--prepared-dataset", str(base / "payload.json"),
                        "--model", str(base / "model.pth"),
                        "--output-root", str(base / "outputs"),
                        "--execute",
                    ])
            load_policy.assert_not_called()
            torch_load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
