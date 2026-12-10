"""Isolated tests for inference-only prepared DQN evaluation helpers."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import patch

import dqn_prepared_evaluation_support as support
import run_dqn_prepared_evaluation as entrypoint
from prepared_dataset_io import _canonical_config_hash, write_prepared_dataset
from dataset_registry import DatasetRegistry
from simulation_dataset_input import prepare_sumo_detector_output_files
from dqn_prepared_evaluation_support import write_run_local_sumocfg


def compatible_config():
    return {
        "state": {
            "vehicle_count_normalization": 10.0,
            "speed_normalization": 120.0,
        },
        "reward": {
            "target_speed": 90.0,
            "congestion_normalization": 10.0,
            "congestion_weight": 0.7,
        },
        "vsl": {"actions": [60, 80, 100, 120]},
        "original_dqn": {"hidden_layer_sizes": [32, 32]},
    }


def compatible_shapes():
    return {
        "network.0.weight": (32, 2),
        "network.0.bias": (32,),
        "network.2.weight": (32, 32),
        "network.2.bias": (32,),
        "network.4.weight": (4, 32),
        "network.4.bias": (4,),
    }


class ShapeValue:
    def __init__(self, shape):
        self.shape = shape


class PreparedEvaluationTests(unittest.TestCase):
    def test_expected_model_dimensions_are_2_32_32_4(self):
        expected = support.expected_state_dict_shapes(2, (32, 32), 4)
        self.assertEqual(expected, compatible_shapes())
        self.assertEqual(
            support.validate_state_dict_shapes(
                {key: ShapeValue(shape) for key, shape in expected.items()}
            ),
            expected,
        )

    def test_incompatible_model_dimensions_are_rejected(self):
        invalid = {key: ShapeValue(shape) for key, shape in compatible_shapes().items()}
        invalid["network.4.weight"] = ShapeValue((3, 32))
        with self.assertRaisesRegex(ValueError, "tensor dimensions"):
            support.validate_state_dict_shapes(invalid)

    def test_config_requires_actions_and_reward_v2_contract(self):
        config = compatible_config()
        self.assertEqual(support.validate_evaluation_contract(config)["actions"], [60, 80, 100, 120])
        config["vsl"]["actions"] = [50, 70, 90, 110]
        with self.assertRaisesRegex(ValueError, "Expected VSL actions"):
            support.validate_evaluation_contract(config)

    def test_payload_is_loaded_and_hash_checked_without_workbook_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            dataset_config_path = base / "dataset_config.json"
            sim_config_path = base / "simulation_config.json"
            payload_dir = base / "payloads"
            payload_dir.mkdir()
            dataset_config = {"file_path": "unopened-workbook.xlsx", "flow_unit": "vehicles/hour"}
            source_path = base / "unopened-workbook.xlsx"
            source_path.write_bytes(b"synthetic workbook")
            effective_dataset_config = {
                **dataset_config, "file_path": str(source_path.resolve()),
            }
            simulation_config = compatible_config()
            dataset_config_path.write_text(json.dumps(dataset_config), encoding="utf-8")
            sim_config_path.write_text(json.dumps(simulation_config), encoding="utf-8")
            payload = write_prepared_dataset(
                {"detector-A": [[1, 2, 3, 4]]},
                ["hour-00"],
                payload_dir,
                effective_dataset_config,
                simulation_config,
                dataset_id=DatasetRegistry.identify_dataset(
                    effective_dataset_config
                )["dataset_id"],
                filename="prepared.json",
            )

            records, labels, metadata, _, loaded_sim_config = (
                support.load_validated_evaluation_payload(
                    payload,
                    dataset_config_path,
                    sim_config_path,
                    base,
                )
            )
            self.assertEqual(records["detector-A"], [[1.0, 2.0, 3.0, 4.0]])
            self.assertEqual(labels, ["hour-00"])
            self.assertEqual(metadata["dataset_config_sha256"], _canonical_config_hash(effective_dataset_config, "dataset_config"))
            self.assertEqual(loaded_sim_config, simulation_config)
            self.assertTrue((base / "unopened-workbook.xlsx").is_file())

    def test_payload_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            dataset_config = {"file_path": str((base / "unused.xlsx").resolve())}
            sim_config = compatible_config()
            dataset_path = base / "dataset_config.json"
            sim_path = base / "simulation_config.json"
            dataset_path.write_text(json.dumps(dataset_config), encoding="utf-8")
            altered = dict(sim_config)
            altered["extra"] = True
            sim_path.write_text(json.dumps(altered), encoding="utf-8")
            payload = write_prepared_dataset(
                {"D": [[0, 0, 0, 0]]}, ["label"], base,
                dataset_config, sim_config, dataset_id="b" * 64,
                filename="payload.json",
            )
            with self.assertRaisesRegex(ValueError, "simulation_config_sha256 mismatch"):
                support.load_validated_evaluation_payload(
                    payload, dataset_path, sim_path, base
                )

    def test_output_planning_is_unique_collision_safe_and_isolated(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "evaluation_runs"
            model = base / "training" / "simulation_outputs" / "model.pth"
            payload = base / "prepared" / "payload.json"
            first, first_output = support.plan_evaluation_run(
                root, "c" * 64, lambda: SimpleNamespace(hex="run-one")
            )
            self.assertEqual(first_output, first / "simulation_outputs")
            support.assert_output_isolated(first, model, payload)
            first.mkdir(parents=True)
            with self.assertRaises(FileExistsError):
                support.plan_evaluation_run(
                    root, "c" * 64, lambda: SimpleNamespace(hex="run-one")
                )
            with self.assertRaisesRegex(ValueError, "overlaps protected"):
                support.assert_output_isolated(model.parent / "child", model, payload)
            with self.assertRaisesRegex(ValueError, "overlaps protected"):
                support.assert_output_isolated(model.parent.parent / "child", model, payload)

    def test_detector_xml_overlay_redirects_outputs_into_evaluation_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            original_xml = base / "detectors.add.xml"
            original_xml.write_text(
                '<additional><inductionLoop id="loop-A" lane="edge_0" '
                'pos="1" freq="60" file="historical.xml"/></additional>',
                encoding="utf-8",
            )
            network = base / "network.net.xml"
            network.write_text("<net/>", encoding="utf-8")
            sumocfg = base / "network.sumocfg"
            sumocfg.write_text(
                '<configuration><input><net-file value="network.net.xml"/>'
                '<additional-files '
                f'value="{original_xml}"/></input></configuration>',
                encoding="utf-8",
            )
            output = base / "evaluation" / "simulation_outputs"
            output.mkdir(parents=True)
            before = original_xml.read_bytes()

            additional_files, targets = prepare_sumo_detector_output_files(
                sumocfg, output
            )
            run_local_config = write_run_local_sumocfg(
                sumocfg, output, additional_files
            )

            self.assertEqual(len(additional_files), 1)
            self.assertTrue(Path(additional_files[0]).is_relative_to(output.resolve()))
            self.assertEqual(len(targets), 1)
            self.assertTrue(Path(targets[0]).is_relative_to(output.resolve()))
            self.assertEqual(original_xml.read_bytes(), before)
            overlay_root = ET.parse(additional_files[0]).getroot()
            loops = list(overlay_root.iter("inductionLoop"))
            self.assertEqual([node.get("id") for node in loops], ["loop-A"])
            self.assertEqual(Path(loops[0].get("file")).parent, output.resolve())
            self.assertEqual(original_xml.read_bytes(), before)
            local_config = ET.parse(run_local_config).getroot()
            self.assertEqual(
                local_config.find("./report/log").get("value"),
                str(output.resolve() / "sumo.log"),
            )
            self.assertIn(
                str(Path(additional_files[0]).resolve()),
                local_config.find("./input/additional-files").get("value"),
            )
            self.assertEqual(
                local_config.find("./input/net-file").get("value"),
                str(network.resolve()),
            )

    def test_metrics_summary_contains_requested_aggregates(self):
        metrics = support.EvaluationMetrics("d" * 64, "model.pth")
        metrics.record(4, 72, 0.8, 1, 80)
        metrics.record(6, 68, 0.6, 0, 60)
        metrics.add_duration(3600)
        report = metrics.to_dict()
        self.assertEqual(report["average_vehicle_count"], 5.0)
        self.assertEqual(report["average_vehicle_speed"], 70.0)
        self.assertEqual(report["average_reward"], 0.7)
        self.assertEqual(report["evaluation_decisions"], 2)
        self.assertEqual(report["simulation_duration_seconds"], 3600.0)
        self.assertEqual(report["action_distribution"], {"0": 1, "1": 1})
        self.assertEqual(report["vsl_distribution_km_h"], {"60": 1, "80": 1})

    def test_default_entrypoint_is_dry_and_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            output_root = base / "not-created"
            records = {"D": [[0.0, 0.0, 0.0, 0.0]]}
            metadata = {"dataset_id": "e" * 64}
            model_path = base / "training" / "simulation_outputs" / "model.pth"
            model_path.parent.mkdir(parents=True)
            model_path.write_bytes(b"synthetic checkpoint placeholder")
            payload_path = base / "prepared" / "payload.json"
            with (
                patch.object(entrypoint, "load_validated_evaluation_payload", return_value=(records, ["h"], metadata, {}, compatible_config())),
                patch.object(entrypoint, "load_inference_policy", return_value=object()) as load_policy,
                patch.object(entrypoint, "DEFAULT_OUTPUT_ROOT", output_root),
                patch("subprocess.run") as subprocess_run,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                result = entrypoint.main([
                    "--prepared-dataset", str(payload_path),
                    "--model", str(model_path),
                    "--output-root", str(output_root),
                ])
            self.assertEqual(result, 0)
            self.assertFalse(output_root.exists())
            load_policy.assert_not_called()
            subprocess_run.assert_not_called()

    def test_dry_run_rejects_missing_checkpoint_without_loading_weights(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            with (
                patch.object(entrypoint, "load_validated_evaluation_payload", return_value=(
                    {"D": [[0.0, 0.0, 0.0, 0.0]]}, ["h"],
                    {"dataset_id": "e" * 64}, {}, compatible_config(),
                )),
                patch.object(entrypoint, "load_inference_policy") as load_policy,
            ):
                with self.assertRaisesRegex(FileNotFoundError, "regular file"):
                    entrypoint.main([
                        "--prepared-dataset", str(base / "payload.json"),
                        "--model", str(base / "missing.pth"),
                        "--output-root", str(base / "runs"),
                    ])
            load_policy.assert_not_called()

    def test_dry_run_rejects_invalid_provenance_without_loading_weights(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            model_path = base / "model.pth"
            model_path.write_bytes(b"synthetic")
            with (
                patch.object(
                    entrypoint, "load_validated_evaluation_payload",
                    side_effect=ValueError("dataset provenance mismatch"),
                ),
                patch.object(entrypoint, "load_inference_policy") as load_policy,
            ):
                with self.assertRaisesRegex(ValueError, "provenance mismatch"):
                    entrypoint.main([
                        "--prepared-dataset", str(base / "payload.json"),
                        "--model", str(model_path),
                        "--output-root", str(base / "runs"),
                    ])
            load_policy.assert_not_called()

    def test_dry_run_rejects_incompatible_model_config_without_loading(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            model_path = base / "model.pth"
            model_path.write_bytes(b"synthetic")
            invalid_config = compatible_config()
            invalid_config["original_dqn"]["hidden_layer_sizes"] = [64, 64]
            with (
                patch.object(entrypoint, "load_validated_evaluation_payload", return_value=(
                    {"D": [[0.0, 0.0, 0.0, 0.0]]}, ["h"],
                    {"dataset_id": "e" * 64}, {}, invalid_config,
                )),
                patch.object(entrypoint, "load_inference_policy") as load_policy,
            ):
                with self.assertRaisesRegex(ValueError, "Expected DQN hidden layers"):
                    entrypoint.main([
                        "--prepared-dataset", str(base / "payload.json"),
                        "--model", str(model_path),
                        "--output-root", str(base / "runs"),
                    ])
            load_policy.assert_not_called()

    def test_explicit_execution_loads_weights_after_preflight_and_before_output_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            input_root = base / "inputs"
            model_path = input_root / "training" / "simulation_outputs" / "model.pth"
            model_path.parent.mkdir(parents=True)
            model_path.write_bytes(b"synthetic")
            payload_path = input_root / "prepared" / "payload.json"
            output_root = base / "evaluation_outputs" / "runs"
            run_dir = output_root / ("e" * 64 + "_run")
            output_dir = run_dir / "simulation_outputs"
            loaded_policy = object()

            def load_after_preflight(path, config):
                self.assertTrue(model_path.is_file())
                self.assertFalse(run_dir.exists())
                self.assertEqual(config, compatible_config())
                return loaded_policy

            with (
                patch.object(entrypoint, "load_validated_evaluation_payload", return_value=(
                    {"D": [[0.0, 0.0, 0.0, 0.0]]}, ["h"],
                    {"dataset_id": "e" * 64}, {}, compatible_config(),
                )),
                patch.object(entrypoint, "plan_evaluation_run", return_value=(run_dir, output_dir)),
                patch.object(entrypoint, "load_inference_policy", side_effect=load_after_preflight) as load_policy,
                patch.object(entrypoint, "_execute_evaluation_simulation") as execute_simulation,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                result = entrypoint.main([
                    "--prepared-dataset", str(payload_path),
                    "--model", str(model_path),
                    "--output-root", str(output_root),
                    "--execute",
                ])
            self.assertEqual(result, 0)
            load_policy.assert_called_once()
            execute_simulation.assert_called_once()
            self.assertIs(execute_simulation.call_args.args[4], loaded_policy)

    def test_bad_loaded_tensor_dimensions_fail_before_output_or_simulation(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            input_root = base / "inputs"
            model_path = input_root / "training" / "simulation_outputs" / "model.pth"
            model_path.parent.mkdir(parents=True)
            model_path.write_bytes(b"synthetic")
            payload_path = input_root / "prepared" / "payload.json"
            output_root = base / "evaluation_outputs" / "runs"
            with (
                patch.object(entrypoint, "load_validated_evaluation_payload", return_value=(
                    {"D": [[0.0, 0.0, 0.0, 0.0]]}, ["h"],
                    {"dataset_id": "e" * 64}, {}, compatible_config(),
                )),
                patch.object(
                    entrypoint, "load_inference_policy",
                    side_effect=ValueError("Model tensor dimensions are incompatible"),
                ),
                patch.object(entrypoint, "_execute_evaluation_simulation") as execute_simulation,
            ):
                with self.assertRaisesRegex(ValueError, "tensor dimensions"):
                    entrypoint.main([
                        "--prepared-dataset", str(payload_path),
                        "--model", str(model_path),
                        "--output-root", str(output_root),
                        "--execute",
                    ])
            self.assertFalse(output_root.exists())
            execute_simulation.assert_not_called()

    def test_simulation_source_has_no_training_or_workbook_paths(self):
        source = Path(entrypoint.__file__).read_text(encoding="utf-8-sig")
        for forbidden in (
            "DQNAgent(", "agent.remember(", "agent.train(", "torch.save(",
            "optimizer.step(", "pd.read_excel(", "load_from_config(",
        ):
            self.assertNotIn(forbidden, source)
        self.assertIn("select_greedy_action(policy_model, vsl_state)", source)
        self.assertIn("if __name__ == \"__main__\"", source)


if __name__ == "__main__":
    unittest.main()
