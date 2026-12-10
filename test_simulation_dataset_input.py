"""Tests for CLI dataset selection without importing the simulation script."""

import ast
import json
import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

from prepared_dataset_io import write_prepared_dataset
from dataset_registry import DatasetRegistry
from simulation_dataset_input import (
    load_simulation_dataset_input,
    prepare_sumo_detector_output_files,
    simulation_output_path,
)


PROJECT_DIR = Path(__file__).resolve().parent
SIMULATION_SCRIPT = PROJECT_DIR / "DT_GM_generic_dataset_test.py"


def _simulation_tree():
    return ast.parse(SIMULATION_SCRIPT.read_text(encoding="utf-8"))


class SimulationDatasetInputTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.output_dir = self.root / "simulation_outputs"
        self.output_dir.mkdir()
        self.records = {
            "Detector_A": [[12.5, 81.0, 3.5, 64.0], [13.5, 82.0, 4.5, 65.0]],
            "Detector_B": [[22.5, 91.0, 5.5, 74.0], [23.5, 92.0, 6.5, 75.0]],
        }
        self.labels = ["2022-03-24-00-00", "2022-03-24-01-00"]
        self.source_path = self.root / "synthetic.xlsx"
        self.source_path.write_bytes(b"synthetic workbook")
        self.dataset_config = {"file_path": str(self.source_path.resolve())}
        self.simulation_config = {"simulation_duration_hours": 2}
        self.dataset_id = DatasetRegistry.identify_dataset(
            self.dataset_config
        )["dataset_id"]
        self.payload_path = write_prepared_dataset(
            self.records, self.labels, self.root,
            self.dataset_config, self.simulation_config,
            dataset_id=self.dataset_id,
        )

    def _load_input(self, argv=None):
        return load_simulation_dataset_input(
            argv,
            dataset_config=self.dataset_config,
            simulation_config=self.simulation_config,
        )

    def _input_args(self, *extra):
        return [
            *extra,
            "--prepared-dataset", str(self.payload_path),
            "--output-dir", str(self.output_dir),
        ]

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_payload(self, payload, filename):
        path = self.root / filename
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def _payload_object(self):
        return json.loads(self.payload_path.read_text(encoding="utf-8"))

    def test_no_payload_argument_selects_legacy_mode(self):
        self.assertIsNone(self._load_input([]))

    def test_valid_payload_selects_prepared_mode(self):
        self.assertIsNotNone(self._load_input([
            "--prepared-dataset", str(self.payload_path),
            "--output-dir", str(self.output_dir),
        ]))

    def test_detector_records_are_returned(self):
        records, _, output_dir = self._load_input(self._input_args())
        self.assertEqual(records, self.records)
        self.assertEqual(output_dir, self.output_dir.resolve())

    def test_reporting_labels_are_returned_separately(self):
        _, labels, _ = self._load_input(self._input_args())
        self.assertEqual(labels, self.labels)

    def test_four_record_values_keep_standardized_order(self):
        records, _, _ = self._load_input(self._input_args())
        self.assertEqual(
            records["Detector_A"][0], [12.5, 81.0, 3.5, 64.0]
        )

    def test_missing_payload_file_is_rejected(self):
        missing = self.root / "absent.json"
        with self.assertRaisesRegex(ValueError, "explicitly supplied.*does not exist"):
            self._load_input([
                "--prepared-dataset", str(missing), "--output-dir", str(self.output_dir)
            ])

    def test_malformed_json_is_rejected(self):
        malformed = self.root / "malformed.json"
        malformed.write_text('{"schema_version": 1,', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Malformed or incomplete"):
            self._load_input([
                "--prepared-dataset", str(malformed), "--output-dir", str(self.output_dir)
            ])

    def test_unsupported_schema_is_rejected(self):
        payload = self._payload_object()
        payload["schema_version"] = 2
        path = self._write_payload(payload, "unsupported.json")
        with self.assertRaisesRegex(ValueError, "Unsupported.*schema_version"):
            self._load_input([
                "--prepared-dataset", str(path), "--output-dir", str(self.output_dir)
            ])

    def test_invalid_record_structure_is_rejected(self):
        payload = self._payload_object()
        payload["detector_records"]["Detector_A"][0] = [12.5, 81.0, 3.5]
        path = self._write_payload(payload, "invalid-record.json")
        with self.assertRaisesRegex(ValueError, "exactly four values"):
            self._load_input([
                "--prepared-dataset", str(path), "--output-dir", str(self.output_dir)
            ])

    def test_invalid_reporting_labels_are_rejected(self):
        payload = self._payload_object()
        payload["reporting_labels"] = ["2022-03-24-00-00", "bad/label"]
        path = self._write_payload(payload, "invalid-label.json")
        with self.assertRaisesRegex(ValueError, "not safe for report filenames"):
            self._load_input([
                "--prepared-dataset", str(path), "--output-dir", str(self.output_dir)
            ])

    def test_explicit_invalid_payload_does_not_select_legacy_mode(self):
        with self.assertRaises(ValueError):
            self._load_input([
                "--prepared-dataset", str(self.root / "missing.json"),
                "--output-dir", str(self.output_dir),
            ])

    def test_unrelated_arguments_are_ignored(self):
        records, labels, _ = self._load_input(self._input_args(
            "--unrelated-option", "value", "--another-flag",
        ))
        self.assertEqual(records, self.records)
        self.assertEqual(labels, self.labels)

    def test_missing_payload_path_argument_is_rejected_clearly(self):
        with self.assertRaisesRegex(ValueError, "expected one argument"):
            self._load_input(["--prepared-dataset"])

    def test_prepared_mode_requires_valid_empty_output_directory(self):
        with self.assertRaisesRegex(ValueError, "requires --output-dir"):
            self._load_input(["--prepared-dataset", str(self.payload_path)])
        with self.assertRaisesRegex(ValueError, "existing directory"):
            self._load_input([
                "--prepared-dataset", str(self.payload_path),
                "--output-dir", str(self.root / "missing"),
            ])
        (self.output_dir / "keep.txt").write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "must be empty"):
            self._load_input([
                "--prepared-dataset", str(self.payload_path),
                "--output-dir", str(self.output_dir),
            ])

    def test_output_paths_are_redirected_only_in_prepared_mode(self):
        configured = Path("Results") / "model.pth"
        self.assertEqual(simulation_output_path(configured), configured)
        self.assertEqual(
            simulation_output_path(configured, self.output_dir),
            self.output_dir / "model.pth",
        )

    def test_detector_outputs_are_overlaid_under_run_directory(self):
        source = self.root / "detectors.add.xml"
        source.write_text(
            '<additional><inductionLoop id="loop" file="detector.xml"/></additional>',
            encoding="utf-8",
        )
        config = self.root / "test.sumocfg"
        config.write_text(
            '<configuration><input><additional-files value="detectors.add.xml"/>'
            '</input></configuration>', encoding="utf-8",
        )
        files, targets = prepare_sumo_detector_output_files(config, self.output_dir)
        self.assertEqual(len(files), 1)
        self.assertTrue(Path(files[0]).is_relative_to(self.output_dir))
        self.assertEqual(targets, [str(self.output_dir / "detector.xml")])
        self.assertIn(str(self.output_dir / "detector.xml"), Path(files[0]).read_text())

    def test_overlay_preserves_detector_ids_and_all_non_output_attributes(self):
        source = self.root / "detectors.add.xml"
        original_xml = (
            '<additional><inductionLoop id="loop_A" lane="edge_0" pos="5" '
            'freq="60" file="a.xml"/><inductionLoop id="loop_B" lane="edge_1" '
            'pos="6" freq="60" file="b.xml"/></additional>'
        )
        source.write_text(original_xml, encoding="utf-8")
        config = self.root / "test.sumocfg"
        original_config = (
            '<configuration><input><additional-files value="detectors.add.xml"/>'
            '</input></configuration>'
        )
        config.write_text(original_config, encoding="utf-8")
        source_before = source.read_bytes()
        config_before = config.read_bytes()

        files, targets = prepare_sumo_detector_output_files(config, self.output_dir)
        overlay_root = ET.parse(files[0]).getroot()
        original_root = ET.parse(source).getroot()
        source_nodes = list(original_root.iter("inductionLoop"))
        overlay_nodes = list(overlay_root.iter("inductionLoop"))
        self.assertEqual([n.get("id") for n in overlay_nodes], [n.get("id") for n in source_nodes])
        self.assertEqual(len({n.get("id") for n in overlay_nodes}), len(overlay_nodes))
        for original, overlaid in zip(source_nodes, overlay_nodes):
            original_attributes = dict(original.attrib)
            output = original_attributes.pop("file")
            self.assertEqual(
                {k: v for k, v in overlaid.attrib.items() if k != "file"},
                original_attributes,
            )
            self.assertEqual(Path(overlaid.get("file")), self.output_dir / Path(output).name)
        self.assertEqual(source.read_bytes(), source_before)
        self.assertEqual(config.read_bytes(), config_before)
        self.assertEqual(len(targets), 2)

    def test_overlay_writes_absolute_xml_escaped_output_paths(self):
        escaped_output_dir = self.root / "run & output"
        escaped_output_dir.mkdir()
        source = self.root / "detectors.add.xml"
        source.write_text(
            '<additional><inductionLoop id="loop" file="det.xml"/></additional>',
            encoding="utf-8",
        )
        config = self.root / "test.sumocfg"
        config.write_text(
            '<configuration><input><additional-files value="detectors.add.xml"/>'
            '</input></configuration>', encoding="utf-8",
        )
        files, targets = prepare_sumo_detector_output_files(config, escaped_output_dir)
        overlay_file = Path(files[0])
        overlay_text = overlay_file.read_text(encoding="utf-8")
        parsed_target = ET.parse(overlay_file).getroot().find("inductionLoop").get("file")
        self.assertTrue(Path(parsed_target).is_absolute())
        self.assertEqual(Path(parsed_target), escaped_output_dir / "det.xml")
        self.assertIn("&amp;", overlay_text)
        self.assertEqual(targets, [str(escaped_output_dir / "det.xml")])

    def test_missing_original_additional_xml_is_rejected(self):
        config = self.root / "missing.sumocfg"
        config.write_text(
            '<configuration><input><additional-files value="missing.add.xml"/>'
            '</input></configuration>', encoding="utf-8",
        )
        with self.assertRaisesRegex(FileNotFoundError, "SUMO additional file does not exist"):
            prepare_sumo_detector_output_files(config, self.output_dir)

    def test_existing_overlay_collision_is_rejected_without_overwrite(self):
        source = self.root / "detectors.add.xml"
        source.write_text(
            '<additional><inductionLoop id="loop" file="det.xml"/></additional>',
            encoding="utf-8",
        )
        config = self.root / "test.sumocfg"
        config.write_text(
            '<configuration><input><additional-files value="detectors.add.xml"/>'
            '</input></configuration>', encoding="utf-8",
        )
        collision = self.output_dir / "sumo_detectors_1.add.xml"
        collision.write_text("keep-existing-overlay", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            prepare_sumo_detector_output_files(config, self.output_dir)
        self.assertEqual(collision.read_text(encoding="utf-8"), "keep-existing-overlay")

    def test_configured_geneva_detector_outputs_are_all_redirected(self):
        project_dir = Path(__file__).resolve().parent
        sumocfg = project_dir / "DT_GM_workday_dynamic_flow.sumocfg"
        files, targets = prepare_sumo_detector_output_files(sumocfg, self.output_dir)
        self.assertEqual(len(targets), 4)
        self.assertEqual(len(targets), len(set(targets)))
        self.assertTrue(all(Path(target).parent == self.output_dir for target in targets))
        self.assertTrue(any(Path(path).parent == self.output_dir for path in files))
        overlay = next(Path(path) for path in files if Path(path).parent == self.output_dir)
        overlay_text = overlay.read_text(encoding="utf-8")
        self.assertTrue(all(target in overlay_text for target in targets))
        self.assertEqual(
            {Path(target).name for target in targets},
            {"det_car_E_out0.xml", "det_car_E_out1.xml",
             "det_truck_E_out1.xml", "det_truck_E_out0.xml"},
        )
        overlay_ids = [
            node.get("id") for node in ET.parse(overlay).getroot().iter("inductionLoop")
        ]
        original_detector_xml = project_dir / "in/add/detector/detectors.add.xml"
        original_ids = [
            node.get("id")
            for node in ET.parse(original_detector_xml).getroot().iter("inductionLoop")
        ]
        self.assertEqual(overlay_ids, original_ids)
        self.assertEqual(len(overlay_ids), len(set(overlay_ids)))

        sumocfg_root = ET.parse(sumocfg).getroot()
        configured = [
            entry.strip() for entry in sumocfg_root.find("./input/additional-files")
            .get("value").split(",") if entry.strip()
        ]
        self.assertEqual(len(files), len(configured))
        self.assertEqual(Path(files[3]), overlay)
        for index, configured_file in enumerate(configured):
            if index == 3:
                continue
            self.assertEqual(Path(files[index]), (project_dir / configured_file).resolve())
        self.assertNotEqual(Path(files[3]), original_detector_xml.resolve())

        detector_bytes = original_detector_xml.read_bytes()
        sumocfg_bytes = sumocfg.read_bytes()
        second_run = self.root / "second-run"
        second_run.mkdir()
        prepare_sumo_detector_output_files(sumocfg, second_run)
        self.assertEqual(original_detector_xml.read_bytes(), detector_bytes)
        self.assertEqual(sumocfg.read_bytes(), sumocfg_bytes)

    def test_simulation_redirects_all_script_generated_file_outputs(self):
        tree = _simulation_tree()
        source = SIMULATION_SCRIPT.read_text(encoding="utf-8")
        for path_variable in ("checkpoint_path", "final_model_path", "log_file"):
            assignment = next(
                node for node in tree.body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == path_variable
                        for target in node.targets)
            )
            self.assertIsInstance(assignment.value, ast.Call)
            self.assertEqual(assignment.value.func.id, "simulation_output_path")
        self.assertIn("df.to_excel(path_data+", source)
        self.assertIn('sumoCmd.extend(["--log", str(prepared_output_dir / "sumo.log")])', source)
        self.assertIn('sumoCmd.extend(["--additional-files", ",".join(additional_files)])', source)

    def test_script_keeps_legacy_loading_and_skips_it_for_payload_mode(self):
        tree = _simulation_tree()
        mode_branch = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.If)
            and any(
                isinstance(name, ast.Name) and name.id == "prepared_dataset_input"
                for name in ast.walk(node.test)
            )
        )
        legacy_calls = [
            node.func for node in ast.walk(ast.Module(
                body=mode_branch.body, type_ignores=[]
            ))
            if isinstance(node, ast.Call)
        ]
        payload_calls = [
            node.func for node in ast.walk(ast.Module(
                body=mode_branch.orelse, type_ignores=[]
            ))
            if isinstance(node, ast.Call)
        ]
        self.assertTrue(any(
            isinstance(func, ast.Name) and func.id == "GenericDatasetManager"
            for func in legacy_calls
        ))
        self.assertTrue(any(
            isinstance(func, ast.Attribute) and func.attr == "load_from_config"
            for func in legacy_calls
        ))
        self.assertFalse(any(
            isinstance(func, ast.Name)
            and func.id in {"GenericDatasetManager", "SUMODataAdapter"}
            for func in payload_calls
        ))

        adapter_branch = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.If)
            and any(
                isinstance(name, ast.Name) and name.id == "prepared_dataset_input"
                for name in ast.walk(node.test)
            )
            and any(
                isinstance(call.func, ast.Name)
                and call.func.id == "SUMODataAdapter"
                for call in ast.walk(ast.Module(
                    body=node.body, type_ignores=[]
                )) if isinstance(call, ast.Call)
            )
        )
        adapter_legacy_calls = [
            call.func for call in ast.walk(ast.Module(
                body=adapter_branch.body, type_ignores=[]
            )) if isinstance(call, ast.Call)
        ]
        adapter_payload_calls = [
            call.func for call in ast.walk(ast.Module(
                body=adapter_branch.orelse, type_ignores=[]
            )) if isinstance(call, ast.Call)
        ]
        self.assertTrue(any(
            isinstance(func, ast.Name) and func.id == "SUMODataAdapter"
            for func in adapter_legacy_calls
        ))
        self.assertFalse(any(
            isinstance(func, ast.Attribute) and func.attr == "prepare"
            for func in adapter_payload_calls
        ))
        self.assertFalse(any(
            isinstance(func, ast.Attribute)
            and func.attr in {"load_from_config", "prepare"}
            for func in payload_calls
        ))

    def test_payload_is_loaded_before_dqn_agent_and_training_log_setup(self):
        tree = _simulation_tree()
        nodes = [node for node in tree.body if isinstance(node, ast.stmt)]
        payload_call = next(
            node for node in nodes
            if any(
                isinstance(call.func, ast.Name)
                and call.func.id == "load_simulation_dataset_input"
                for call in ast.walk(node) if isinstance(call, ast.Call)
            )
        )
        dqn_call = next(
            node for node in nodes
            if any(
                isinstance(call.func, ast.Name) and call.func.id == "DQNAgent"
                for call in ast.walk(node) if isinstance(call, ast.Call)
            )
        )
        self.assertLess(payload_call.lineno, dqn_call.lineno)


if __name__ == "__main__":
    unittest.main()
