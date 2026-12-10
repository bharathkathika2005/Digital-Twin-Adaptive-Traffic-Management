"""Mock-only tests for prepared shared-evaluation handoff preflight."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from dataset_registry import DatasetRegistry
from dqn_evaluation_controllers import ADAPTER_TYPES, OriginalDQNAdapter
from prepared_dataset_io import write_prepared_dataset
import shared_evaluation_prepared_input as handoff
from shared_sumo_evaluation_engine import EvaluationSchedule, FixedVSLController


class _Calculator:
    GROUPS = {f"q{i}": [] for i in range(1, 7)}
    SPEED_GROUPS = {key: "q1" for key in (
        "v_E_ref", "v_E_ref_in", "v_N_ref", "v_N_ref_in", "v_S_ref", "v_S_ref_in"
    )}

    def calculate(self, *_args):
        return {}


class PreparedSharedInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "traffic.xlsx"
        self.source.write_bytes(b"source-data-v1")
        self.dataset_config = {"file_path": str(self.source)}
        self.simulation_config = {"fixture": "sim-config-v1"}
        self.network_config = {"fixture": "network"}
        self.traffic_group_config = {"fixture": "groups"}
        self.records = {"Detector_A": [[10, 80, 2, 60], [11, 81, 3, 61]]}
        self.labels = [f"hour-{index:02d}" for index in range(24)]
        self.payload_path = self._write_payload()
        self.output_root = self.root / "empty_run"
        self.output_root.mkdir()
        self.session_root = self.root / "session_base"
        self.session_root.mkdir()
        self.assembler_patch = patch.object(
            handoff,
            "build_shared_evaluation",
            return_value=SimpleNamespace(_executed=False),
        )
        self.build_mock = self.assembler_patch.start()
        self.addCleanup(self.assembler_patch.stop)

    def tearDown(self):
        self.temp.cleanup()

    def _write_payload(self, *, config=None, sim_config=None, records=None, labels=None,
                       filename="payload.json", dataset_id=None):
        config = config or self.dataset_config
        sim_config = sim_config or self.simulation_config
        if dataset_id is None:
            dataset_id = DatasetRegistry.identify_dataset(config)["dataset_id"]
        return write_prepared_dataset(
            records or self.records,
            self.labels if labels is None else labels,
            self.root / "payloads",
            config,
            sim_config,
            dataset_id=dataset_id,
            filename=filename,
        )

    def _build(self, **overrides):
        args = dict(
            payload_path=self.payload_path,
            reporting_labels_path=None,
            dataset_config=self.dataset_config,
            network_config=self.network_config,
            traffic_group_config=self.traffic_group_config,
            simulation_config=self.simulation_config,
            traffic_group_calculator=_Calculator(),
            strategy_id="fixed_vsl_80",
            output_root=self.output_root,
            session_output_base=self.session_root,
            run_id="fixture-run",
            project_root=self.root,
        )
        args.update(overrides)
        return handoff.build_prepared_shared_evaluation(**args)

    def test_valid_excel_payload_passes_records_labels_and_provenance_to_assembler(self):
        result = self._build()
        self.assertFalse(result.executed)
        self.assertEqual(result.payload_path, self.payload_path.resolve())
        passed = self.build_mock.call_args.kwargs
        self.assertEqual(passed["prepared_data"], self.records)
        self.assertEqual(passed["reporting_labels"], self.labels)
        self.assertEqual(passed["dataset_id"], DatasetRegistry.identify_dataset(self.dataset_config)["dataset_id"])
        self.assertEqual(passed["controller"].fixed_vsl_kmh, 80)
        self.assertIsNone(passed["controller_spec"])
        self.assertFalse(any(self.output_root.iterdir()))
        self.assertFalse(any(self.session_root.iterdir()))

    def test_explicit_bounded_schedule_passes_through_fixed_vsl_prepared_handoff(self):
        schedule = EvaluationSchedule.three_interval_integration_test()
        result = self._build(strategy_id="fixed_vsl_100", schedule=schedule)
        passed = self.build_mock.call_args.kwargs
        self.assertIs(passed["schedule"], schedule)
        self.assertEqual(passed["controller"].fixed_vsl_kmh, 100)
        self.assertIsNone(passed["controller_spec"])
        self.assertIsNone(result.controller_spec)
        self.assertFalse(result.executed)
        self.assertFalse(any(self.output_root.iterdir()))

    def test_missing_payload_is_rejected_before_assembly(self):
        with self.assertRaises(FileNotFoundError):
            self._build(payload_path=self.root / "missing.json")
        self.build_mock.assert_not_called()

    def test_malformed_payload_and_unsupported_schema_are_rejected(self):
        malformed = self.root / "malformed.json"
        malformed.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Malformed or incomplete"):
            self._build(payload_path=malformed)
        unsupported = self.root / "unsupported.json"
        payload = json.loads(self.payload_path.read_text(encoding="utf-8"))
        payload["schema_version"] = 99
        unsupported.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "schema_version"):
            self._build(payload_path=unsupported)
        self.build_mock.assert_not_called()

    def test_payload_dataset_id_and_source_content_mismatch_are_rejected(self):
        bad_id_payload = self._write_payload(
            filename="bad-id.json", dataset_id="a" * 64
        )
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            self._build(payload_path=bad_id_payload)
        changed_source_payload = self.payload_path
        self.source.write_bytes(b"source-data-v2")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            self._build(payload_path=changed_source_payload)
        self.build_mock.assert_not_called()

    def test_effective_configuration_hash_mismatch_is_rejected(self):
        changed = dict(self.dataset_config, added_config_value=True)
        with self.assertRaisesRegex(ValueError, "dataset_config_sha256 mismatch"):
            self._build(dataset_config=changed)
        with self.assertRaisesRegex(ValueError, "simulation_config_sha256 mismatch"):
            self._build(simulation_config={"fixture": "changed"})
        self.build_mock.assert_not_called()

    def test_missing_external_reporting_labels_file_is_rejected(self):
        csv_source = self.root / "traffic.csv"
        csv_source.write_text("ts,id,value\nt0,D,1\n", encoding="utf-8")
        label_path = self.root / "labels.csv"
        label_path.write_text("label\nhour-00\n", encoding="utf-8")
        config = {
            "file_path": str(csv_source),
            "reporting_labels_file_path": str(label_path),
        }
        payload = self._write_payload(config=config, filename="csv-payload.json")
        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "explicit reporting_labels_path"):
            self._build(payload_path=payload, dataset_config=config)
        with self.assertRaisesRegex(FileNotFoundError, "Reporting-label source"):
            self._build(
                payload_path=payload,
                dataset_config=config,
                reporting_labels_path=self.root / "absent-labels.csv",
            )
        self.build_mock.assert_not_called()

    def test_external_reporting_label_path_must_match_effective_configuration(self):
        csv_source = self.root / "traffic.csv"
        csv_source.write_text("ts,id,value\nt0,D,1\n", encoding="utf-8")
        label_path = self.root / "labels.csv"
        label_path.write_text("label\nhour-00\n", encoding="utf-8")
        other_path = self.root / "other.csv"
        other_path.write_text("label\nhour-00\n", encoding="utf-8")
        config = {"file_path": str(csv_source), "reporting_labels_file_path": str(label_path)}
        payload = self._write_payload(config=config, filename="csv-payload.json")
        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "does not match"):
            self._build(
                payload_path=payload,
                dataset_config=config,
                reporting_labels_path=other_path,
            )
        result = self._build(
            payload_path=payload,
            dataset_config=config,
            reporting_labels_path=label_path,
        )
        self.assertEqual(result.reporting_labels_path, label_path.resolve())
        self.assertEqual(self.build_mock.call_args.kwargs["reporting_labels"], self.labels)

    def test_csv_traffic_and_reporting_label_content_changes_fail_handoff(self):
        csv_source = self.root / "traffic.csv"
        csv_source.write_text("ts,id,value\nt0,D,1\n", encoding="utf-8")
        label_path = self.root / "labels.csv"
        label_path.write_text("label\nhour-00\n", encoding="utf-8")
        config = {"file_path": str(csv_source), "reporting_labels_file_path": str(label_path)}
        payload = self._write_payload(config=config, filename="csv-payload.json")

        csv_source.write_text("ts,id,value\nt0,D,2\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            self._build(payload_path=payload, dataset_config=config, reporting_labels_path=label_path)

        csv_source.write_text("ts,id,value\nt0,D,1\n", encoding="utf-8")
        label_path.write_text("label\nhour-01\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "provenance mismatch"):
            self._build(payload_path=payload, dataset_config=config, reporting_labels_path=label_path)
        self.build_mock.assert_not_called()

    def test_explicit_flow_override_is_passed_to_assembler_without_changing_payload(self):
        flow_override = self.root / "flows.flows.experimental.xml"
        flow_override.write_text(
            "<routes><flow id='f' begin='0' end='60' from='a' to='b'/></routes>",
            encoding="utf-8",
        )
        self._build(flow_file_override=flow_override)
        self.assertEqual(
            self.build_mock.call_args.kwargs["flow_file_override"],
            flow_override,
        )

    def test_invalid_detector_records_and_missing_labels_are_rejected_by_payload_loader(self):
        malformed = self.root / "bad-record.json"
        payload = json.loads(self.payload_path.read_text(encoding="utf-8"))
        payload["detector_records"]["Detector_A"][0] = [1, 2, 3]
        malformed.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "exactly four values"):
            self._build(payload_path=malformed)
        missing_labels = self.root / "missing-labels.json"
        payload = json.loads(self.payload_path.read_text(encoding="utf-8"))
        payload["reporting_labels"] = []
        missing_labels.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            self._build(payload_path=missing_labels)
        self.build_mock.assert_not_called()

    def test_actual_checkpoint_sha256_is_checked_without_weight_loading(self):
        checkpoint = self.root / "model.pth"
        contents = b"synthetic-checkpoint-bytes-only"
        checkpoint.write_bytes(contents)
        digest = hashlib.sha256(contents).hexdigest()
        registry = Path(__file__).resolve().parent / "evaluation_controller_registry.json"
        controller = OriginalDQNAdapter()

        with patch.object(handoff, "build_shared_evaluation", return_value=SimpleNamespace(_executed=False)) as build:
            result = self._build(
                strategy_id="original",
                controller=controller,
                controller_registry_path=registry,
                checkpoint_path=checkpoint,
                expected_checkpoint_sha256=digest,
            )
        spec = build.call_args.kwargs["controller_spec"]
        self.assertEqual(spec["checkpoint_path"], str(checkpoint.resolve()))
        self.assertEqual(spec["checkpoint_sha256"], digest)
        self.assertFalse(result.executed)
        self.assertEqual(dict(result.controller_spec), spec)
        self.assertIs(build.call_args.kwargs["controller"], controller)

        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "SHA-256 mismatch"):
            self._build(
                strategy_id="original",
                controller=controller,
                controller_registry_path=registry, checkpoint_path=checkpoint,
                expected_checkpoint_sha256="1" * 64,
            )

    def test_dqn_handoff_never_invokes_checkpoint_loader(self):
        registry = Path(__file__).resolve().parent / "evaluation_controller_registry.json"
        checkpoint = self.root / "model.pth"
        checkpoint.write_bytes(b"synthetic-only")
        digest = hashlib.sha256(b"synthetic-only").hexdigest()
        controller = OriginalDQNAdapter()
        with patch.object(handoff, "build_shared_evaluation", return_value=SimpleNamespace(_executed=False)) as build:
            result = self._build(
                strategy_id="original",
                controller=controller,
                controller_registry_path=registry,
                checkpoint_path=checkpoint,
                expected_checkpoint_sha256=digest,
            )
        self.assertIs(build.call_args.kwargs["controller"], controller)
        self.assertEqual(result.controller_spec["checkpoint_sha256"], digest)
        self.assertIsNone(controller._policy)

    def test_each_dqn_family_has_a_separate_verified_handoff_contract(self):
        registry = Path(__file__).resolve().parent / "evaluation_controller_registry.json"
        for family_id, adapter_type in ADAPTER_TYPES.items():
            with self.subTest(family_id=family_id):
                checkpoint = self.root / f"{family_id}.pth"
                contents = f"synthetic-{family_id}".encode()
                checkpoint.write_bytes(contents)
                digest = hashlib.sha256(contents).hexdigest()
                controller = adapter_type()
                with patch.object(
                    handoff,
                    "build_shared_evaluation",
                    return_value=SimpleNamespace(_executed=False),
                ) as build:
                    result = self._build(
                        strategy_id=family_id,
                        controller=controller,
                        controller_registry_path=registry,
                        checkpoint_path=checkpoint,
                        expected_checkpoint_sha256=digest,
                    )
                self.assertIs(build.call_args.kwargs["controller"], controller)
                self.assertEqual(result.controller_spec["family_id"], family_id)
                self.assertEqual(result.controller_spec["checkpoint_sha256"], digest)
                self.assertIsNone(controller._policy)

    def test_policy_bearing_adapter_is_rejected_without_loading_weights(self):
        registry = Path(__file__).resolve().parent / "evaluation_controller_registry.json"
        checkpoint = self.root / "model.pth"
        contents = b"synthetic-only"
        checkpoint.write_bytes(contents)
        with self.assertRaisesRegex(
            handoff.PreparedEvaluationInputError,
            "uninitialized DQN adapter",
        ):
            self._build(
                strategy_id="original",
                controller=OriginalDQNAdapter(policy=lambda _state: [0, 1, 2, 3]),
                controller_registry_path=registry,
                checkpoint_path=checkpoint,
                expected_checkpoint_sha256=hashlib.sha256(contents).hexdigest(),
            )
        self.build_mock.assert_not_called()

    def test_dqn_missing_checkpoint_hash_file_and_injected_controller_are_rejected(self):
        registry = Path(__file__).resolve().parent / "evaluation_controller_registry.json"
        controller = OriginalDQNAdapter(policy=lambda _state: [0, 1, 2, 3])
        checkpoint = self.root / "model.pth"
        checkpoint.write_bytes(b"mock")
        digest = hashlib.sha256(b"mock").hexdigest()
        common = dict(
            strategy_id="original",
            controller=controller,
            controller_registry_path=registry, checkpoint_path=checkpoint,
            expected_checkpoint_sha256=digest,
        )
        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "explicit non-placeholder"):
            self._build(**{**common, "expected_checkpoint_sha256": None})
        with self.assertRaisesRegex(FileNotFoundError, "does not exist"):
            self._build(**{**common, "checkpoint_path": self.root / "absent.pth"})
        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "requires OriginalDQNAdapter"):
            from dqn_evaluation_controllers import ImprovedDQNAdapter
            self._build(**{**common, "controller": ImprovedDQNAdapter()})
        self.build_mock.assert_not_called()

    def test_dqn_registry_contract_cannot_be_overridden(self):
        registry = Path(__file__).resolve().parent / "evaluation_controller_registry.json"
        checkpoint = self.root / "model.pth"
        checkpoint.write_bytes(b"bytes")
        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "cannot be supplied or overridden"):
            self._build(
                strategy_id="original", controller=OriginalDQNAdapter(),
                controller_registry_path=registry, checkpoint_path=checkpoint,
                expected_checkpoint_sha256=hashlib.sha256(b"bytes").hexdigest(),
                controller_spec={"family_id": "improved"},
            )

    def test_invalid_registry_architecture_or_feature_contract_is_rejected(self):
        registry = json.loads(
            (Path(__file__).resolve().parent / "evaluation_controller_registry.json")
            .read_text(encoding="utf-8")
        )
        registry["families"][0]["architecture"]["input_size"] = 4
        registry_path = self.root / "bad-controller-registry.json"
        registry_path.write_text(json.dumps(registry), encoding="utf-8")
        checkpoint = self.root / "model.pth"
        checkpoint.write_bytes(b"bytes")
        controller = OriginalDQNAdapter(policy=lambda _state: [0, 1, 2, 3])
        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "registry is invalid"):
            self._build(
                strategy_id="original", controller=OriginalDQNAdapter(),
                controller_registry_path=registry_path, checkpoint_path=checkpoint,
                expected_checkpoint_sha256=hashlib.sha256(b"bytes").hexdigest(),
            )
        self.build_mock.assert_not_called()

    def test_fixed_vsl_rejects_dqn_controller_and_checkpoint_selection(self):
        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "cannot use a DQN"):
            self._build(controller=OriginalDQNAdapter())
        with self.assertRaisesRegex(handoff.PreparedEvaluationInputError, "do not accept DQN checkpoint"):
            self._build(checkpoint_path=self.root / "model.pth")
        self.assertIsInstance(FixedVSLController(60), FixedVSLController)
        self.build_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
