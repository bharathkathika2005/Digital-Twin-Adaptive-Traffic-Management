"""Mock-only tests for isolated SUMO session management."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from sumo_session_backend import SumoSession, SumoSessionFactory


class FakeProcess:
    def __init__(self, command, **kwargs):
        self.command = list(command)
        self.kwargs = kwargs
        self.returncode = None
        self.terminated = False
        self.killed = False
        self.terminate_calls = 0
        self.kill_calls = 0
        self.wait_calls = 0
        self.wait_timeouts = []
        self.graceful_exits = True
        self.forced_exits = True
        self.terminate_error = None
        self.kill_error = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminate_calls += 1
        if self.terminate_error:
            raise self.terminate_error
        self.terminated = True

    def kill(self):
        self.kill_calls += 1
        if self.kill_error:
            raise self.kill_error
        self.killed = True

    def wait(self, timeout=None):
        self.wait_calls += 1
        self.wait_timeouts.append(timeout)
        if self.terminated and self.graceful_exits:
            self.returncode = 0
        elif self.killed and self.forced_exits:
            self.returncode = -9
        elif self.returncode is None:
            raise subprocess.TimeoutExpired(self.command, timeout)
        return self.returncode


class FakeSimulation:
    def __init__(self, time_value=0.0):
        self.time_value = time_value
        self.get_time_calls = 0
        self.step_calls = 0

    def getTime(self):
        self.get_time_calls += 1
        return self.time_value


class FakeConnection:
    def __init__(self, process, time_value=0.0, close_error=None, *, label=None, pool=None):
        self._process = process
        self.simulation = FakeSimulation(time_value)
        self.close_calls = 0
        self.close_error = close_error
        self.label = label
        self.pool = pool
        self.closed = False

    def simulationStep(self):
        self.simulation.step_calls += 1

    def close(self, wait=True):
        self.close_calls += 1
        if self.close_error:
            raise self.close_error
        self.closed = True
        if self.pool is not None and self.pool.get(self.label) is self:
            del self.pool[self.label]

    def getVersion(self):
        if self.closed:
            raise RuntimeError("connection socket is closed")
        return 22, "mock SUMO"


class FakeTraCI:
    def __init__(self):
        self._connections = {}
        self._currentLabel = [""]
        self._port = 8813
        self.next_connection_time = 0.0
        self.init_error = None
        self.register_before_error = True
        self.connections_created = []
        self.get_connection_error = None

    def getFreeSocketPort(self):
        self._port += 1
        return self._port

    def init(self, *, port, numRetries, host, label, proc, doSwitch):
        connection = FakeConnection(
            proc,
            self.next_connection_time,
            label=label,
            pool=self._connections,
        )
        self.connections_created.append(connection)
        if self.register_before_error:
            self._connections[label] = connection
        if self.init_error:
            raise self.init_error
        self._connections[label] = connection
        if doSwitch:
            self._currentLabel[0] = label

    def getConnection(self, label):
        if self.get_connection_error:
            error, self.get_connection_error = self.get_connection_error, None
            raise error
        return self._connections[label]


class PublicOnlyFakeTraCI:
    """Models TraCI's public API while hiding its private registry."""

    def __init__(self):
        self.__pool = {}
        self._port = 8813
        self.connections_created = []

    def getFreeSocketPort(self):
        self._port += 1
        return self._port

    def init(self, *, port, numRetries, host, label, proc, doSwitch):
        connection = FakeConnection(proc, label=label, pool=self.__pool)
        self.connections_created.append(connection)
        self.__pool[label] = connection

    def getConnection(self, label):
        if label not in self.__pool:
            raise RuntimeError(f"Connection {label!r} is not known")
        return self.__pool[label]


class SumoSessionBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.output_root = self.root / "evaluation_outputs"
        self.output_root.mkdir()
        self.net = self.inputs / "network.net.xml"
        self.net.write_text("<net/>", encoding="utf-8")
        self.detectors = self.inputs / "detectors.add.xml"
        ET.ElementTree(
            ET.fromstring(
                '<additional><inductionLoop id="detA" file="detA.xml" '
                'freq="60"/><inductionLoop id="detB" file="detB.xml" '
                'freq="60"/></additional>'
            )
        ).write(self.detectors, encoding="utf-8", xml_declaration=True)
        self.vehicle_types = self.inputs / "vehicle_types.add.xml"
        self.vehicle_types.write_text("<additional/>", encoding="utf-8")
        self.routes = self.inputs / "routes.rou.xml"
        self.routes.write_text("<routes/>", encoding="utf-8")
        self.flows = self.inputs / "flows.flows.xml"
        self.flows.write_text("<routes><flow id=\"original\"/></routes>", encoding="utf-8")
        self.restrictions = self.inputs / "restrictions.add.xml"
        self.restrictions.write_text("<additional/>", encoding="utf-8")
        self.experimental_flows = self.inputs / "flows.flows.experimental.xml"
        self.experimental_flows.write_text(
            "<routes><flow id=\"experimental\" begin=\"0\" end=\"60\" "
            "from=\"a\" to=\"b\"/></routes>", encoding="utf-8"
        )
        self.sumocfg = self.inputs / "base.sumocfg"
        ET.ElementTree(
            ET.fromstring(
                '<configuration><input><net-file value="network.net.xml"/>'
                '<additional-files value="detectors.add.xml,vehicle_types.add.xml,'
                'routes.rou.xml,flows.flows.xml,restrictions.add.xml"/></input>'
                '<time><begin value="0"/><end value="3600"/>'
                '<step-length value="0.25"/></time><report><log '
                'value="historical.log"/></report></configuration>'
            )
        ).write(self.sumocfg, encoding="utf-8", xml_declaration=True)
        self.sumo_exe = self.inputs / "sumo.exe"
        self.sumo_exe.write_bytes(b"mock executable; never launched")
        self.original_hashes = {
            path: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (
                self.net, self.detectors, self.vehicle_types, self.routes,
                self.flows, self.experimental_flows, self.restrictions,
                self.sumocfg,
            )
        }
        self.traci = FakeTraCI()
        self.processes = []

        def process_factory(command, **kwargs):
            process = FakeProcess(command, **kwargs)
            self.processes.append(process)
            return process

        self.process_factory = process_factory

    def tearDown(self):
        self.temp.cleanup()

    def session(self, hour=0, strategy="dqn_original", run_id="test-run", **kwargs):
        output_directory = kwargs.pop("output_directory", self.output_root)
        sumocfg_path = kwargs.pop("sumocfg_path", self.sumocfg)
        return SumoSession(
            sumocfg_path=sumocfg_path,
            sumo_executable=self.sumo_exe,
            seed=42,
            output_directory=output_directory,
            strategy_id=strategy,
            run_id=run_id,
            hour_index=hour,
            traci_api=self.traci,
            process_factory=self.process_factory,
            **kwargs,
        )

    def test_build_command_is_explicit_and_does_not_launch_process(self):
        session = self.session()
        command = session.build_command()
        self.assertEqual(command[0], str(self.sumo_exe.resolve()))
        self.assertEqual(command[1:3], ["-c", str(session.run_local_sumocfg)])
        self.assertEqual(command[3:5], ["--seed", "42"])
        self.assertIn("--start", command)
        self.assertIn("--quit-on-end", command)
        self.assertIn("--remote-port", command)
        self.assertEqual(self.processes, [])
        self.assertTrue(session.output_directory.is_dir())
        self.assertTrue(session.run_local_sumocfg.is_file())
        self.assertTrue(all(path.is_file() for path in session.output_directory.glob("sumo_detectors_*.add.xml")))
        self.assertEqual(session.build_command(), command)

    def test_unique_connection_label_and_exact_connection_retrieval(self):
        first, second = self.session(hour=0), self.session(hour=1)
        self.assertNotEqual(first.connection_label, second.connection_label)
        first.start()
        self.assertIs(first.connection, self.traci._connections[first.connection_label])
        self.assertEqual(self.traci._currentLabel, [""])
        first.close()
        second.close()

    def test_startup_failure_cleans_registered_connection_and_process(self):
        original = RuntimeError("TraCI handshake failed")
        self.traci.init_error = original
        session = self.session()
        with self.assertRaisesRegex(RuntimeError, "TraCI handshake failed") as caught:
            session.start()
        self.assertIs(caught.exception, original)
        self.assertEqual(self.processes[0].terminated, True)
        self.assertNotIn(session.connection_label, self.traci._connections)
        self.assertEqual(self.traci.connections_created[0].close_calls, 1)

    def test_startup_failure_after_process_before_connection_lookup_cleans_label(self):
        self.traci.get_connection_error = RuntimeError("first lookup failed")
        session = self.session()
        with self.assertRaisesRegex(RuntimeError, "first lookup failed"):
            session.start()
        self.assertEqual(self.traci.connections_created[0].close_calls, 1)
        self.assertTrue(self.processes[0].terminated)
        self.assertNotIn(session.connection_label, self.traci._connections)

    def test_connection_registry_cleanup_preserves_other_session(self):
        first, second = self.session(hour=0), self.session(hour=1)
        first.start()
        second.start()
        other = second.connection
        first.close()
        self.assertNotIn(first.connection_label, self.traci._connections)
        self.assertIs(self.traci._connections[second.connection_label], other)
        self.assertEqual(other.close_calls, 0)
        self.assertFalse(self.processes[1].terminated)
        second.close()

    def test_close_succeeds_when_private_registry_is_unavailable(self):
        session = self.session()
        traci = PublicOnlyFakeTraCI()
        session.traci_api = traci
        session.start()
        connection = session.connection
        session.close()
        self.assertTrue(connection.closed)
        self.assertTrue(session._closed)
        self.assertIsNone(session.connection)
        with self.assertRaisesRegex(RuntimeError, "not known"):
            traci.getConnection(session.connection_label)

    def test_connection_close_removes_only_its_label(self):
        session = self.session()
        session.start()
        connection = session.connection
        other_process = FakeProcess(["other"])
        other = FakeConnection(
            other_process, label="unrelated", pool=self.traci._connections
        )
        self.traci._connections["unrelated"] = other
        session.close()
        self.assertNotIn(session.connection_label, self.traci._connections)
        self.assertIs(self.traci.getConnection("unrelated"), other)
        self.assertEqual(other.close_calls, 0)
        self.assertFalse(other_process.terminated)

    def test_connection_close_is_not_followed_by_duplicate_unregister(self):
        session = self.session()
        session.start()
        connection = session.connection
        session.close()
        self.assertEqual(connection.close_calls, 1)
        self.assertTrue(connection.closed)
        with self.assertRaisesRegex(RuntimeError, "socket is closed"):
            connection.getVersion()
        self.assertNotIn(session.connection_label, self.traci._connections)

    def test_step_advances_exactly_once_and_time_getter_does_not_step(self):
        session = self.session()
        session.start()
        conn = session.connection
        self.assertEqual(session.simulation_time_seconds(), 0.0)
        self.assertEqual(conn.simulation.step_calls, 0)
        session.simulation_step()
        self.assertEqual(conn.simulation.step_calls, 1)
        session.close()

    def test_invalid_simulation_time_is_rejected_without_stepping(self):
        session = self.session()
        session.start()
        conn = session.connection
        for value in (math.nan, math.inf, -1.0, True, "1"):
            conn.simulation.time_value = value
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    session.simulation_time_seconds()
        self.assertEqual(conn.simulation.step_calls, 0)
        session.close()

    def test_close_is_idempotent_and_stops_owned_process(self):
        session = self.session()
        session.start()
        connection, process = session.connection, session.process
        session.close()
        session.close()
        self.assertEqual(connection.close_calls, 1)
        self.assertTrue(process.terminated)
        self.assertEqual(process.wait_calls, 1)
        self.assertEqual(process.wait_timeouts, [5])

    def test_graceful_termination_succeeds_and_process_exit_is_verified(self):
        session = self.session()
        session.start()
        process = session.process
        session.close()
        self.assertTrue(process.terminated)
        self.assertEqual(process.poll(), 0)
        self.assertEqual(process.wait_timeouts, [5])

    def test_timeout_falls_back_to_kill_and_verifies_exit(self):
        session = self.session()
        session.start()
        process = session.process
        process.graceful_exits = False
        session.close()
        self.assertTrue(process.terminated)
        self.assertTrue(process.killed)
        self.assertEqual(process.poll(), -9)
        self.assertEqual(process.wait_timeouts, [5, 5])

    def test_failed_graceful_and_forced_shutdown_surfaces_and_retains_process(self):
        session = self.session()
        session.start()
        process = session.process
        process.graceful_exits = False
        process.forced_exits = False
        process.terminate_error = OSError("terminate denied")
        process.kill_error = OSError("kill denied")
        with self.assertRaisesRegex(RuntimeError, "process is still running"):
            session.close()
        self.assertIs(session.process, process)
        self.assertFalse(session._closed)
        self.assertEqual(process.wait_timeouts, [5, 5])

    def test_later_close_retries_process_cleanup_after_failure(self):
        session = self.session()
        session.start()
        connection, process = session.connection, session.process
        process.graceful_exits = False
        process.forced_exits = False
        with self.assertRaises(RuntimeError):
            session.close()
        self.assertIs(session.process, process)
        process.forced_exits = True
        session.close()
        self.assertTrue(session._closed)
        self.assertIsNone(session.process)
        self.assertEqual(connection.close_calls, 1)

    def test_process_retry_does_not_repeat_successful_connection_cleanup(self):
        session = self.session()
        session.start()
        connection, process = session.connection, session.process
        process.graceful_exits = False
        process.forced_exits = False
        with self.assertRaises(RuntimeError):
            session.close()
        self.assertEqual(connection.close_calls, 1)
        process.forced_exits = True
        session.close()
        self.assertEqual(connection.close_calls, 1)

    def test_connection_and_process_failures_are_both_reported(self):
        session = self.session()
        session.start()
        connection, process = session.connection, session.process
        connection.close_error = RuntimeError("connection close denied")
        process.graceful_exits = False
        process.forced_exits = False
        process.terminate_error = OSError("terminate denied")
        process.kill_error = OSError("kill denied")
        with self.assertRaises(RuntimeError) as raised:
            session.close()
        details = str(raised.exception)
        self.assertIn("connection close denied", details)
        self.assertIn("process is still running", details)
        self.assertIs(session.connection, connection)
        self.assertIs(session.process, process)

    def test_startup_exception_is_preserved_when_cleanup_fails(self):
        startup_error = RuntimeError("TraCI startup failed")
        self.traci.init_error = startup_error
        session = self.session()
        process_holder = []

        def failing_process_factory(command, **kwargs):
            process = FakeProcess(command, **kwargs)
            process.graceful_exits = False
            process.forced_exits = False
            process_holder.append(process)
            self.processes.append(process)
            return process

        session.process_factory = failing_process_factory
        with self.assertRaisesRegex(RuntimeError, "TraCI startup failed") as raised:
            session.start()
        self.assertIs(raised.exception, startup_error)
        self.assertTrue(hasattr(startup_error, "cleanup_error"))
        self.assertIs(session.process, process_holder[0])
        self.assertFalse(session._closed)
        session.process.forced_exits = True
        self.traci.init_error = None
        session.close()

    def test_successful_repeated_close_does_not_repeat_termination(self):
        session = self.session()
        session.start()
        process = session.process
        session.close()
        terminate_calls = process.terminate_calls
        kill_calls = process.kill_calls
        wait_calls = process.wait_calls
        session.close()
        self.assertEqual(process.terminate_calls, terminate_calls)
        self.assertEqual(process.kill_calls, kill_calls)
        self.assertEqual(process.wait_calls, wait_calls)

    def test_connection_close_failure_retains_label_and_stops_process(self):
        session = self.session()
        session.start()
        connection, process = session.connection, session.process
        connection.close_error = RuntimeError("close failed")
        with self.assertRaisesRegex(RuntimeError, "close failed"):
            session.close()
        self.assertIn(session.connection_label, self.traci._connections)
        self.assertIs(session.connection, connection)
        self.assertTrue(process.terminated)
        connection.close_error = None
        session.close()
        self.assertNotIn(session.connection_label, self.traci._connections)

    def test_hourly_outputs_are_isolated_and_original_inputs_unchanged(self):
        first, second = self.session(hour=0), self.session(hour=1)
        first.build_command()
        second.build_command()
        self.assertNotEqual(first.log_path, second.log_path)
        self.assertNotEqual(first.detector_output_paths, second.detector_output_paths)
        for output in first.detector_output_paths + second.detector_output_paths:
            self.assertIn("evaluation_outputs", output.parts)
        self.assertNotEqual(first.run_local_sumocfg, second.run_local_sumocfg)
        for path, digest in self.original_hashes.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_local_config_routes_logs_and_detector_outputs_to_session(self):
        session = self.session()
        session.build_command()
        config_root = ET.parse(session.run_local_sumocfg).getroot()
        self.assertEqual(
            Path(config_root.find("./report/log").get("value")), session.log_path
        )
        add_files = config_root.find("./input/additional-files").get("value").split(",")
        overlay = ET.parse(add_files[0]).getroot()
        configured_targets = [Path(n.get("file")) for n in overlay.iter("inductionLoop")]
        self.assertEqual(set(configured_targets), set(session.detector_output_paths))
        self.assertTrue(all(p.parent == session.output_directory for p in configured_targets))
        self.assertEqual(Path(add_files[1]), self.vehicle_types.resolve())
        self.assertEqual(Path(add_files[2]), self.routes.resolve())
        self.assertEqual(Path(add_files[3]), self.flows.resolve())
        self.assertEqual(Path(add_files[4]), self.restrictions.resolve())

    def test_explicit_override_replaces_only_original_flow_entry_and_preserves_order(self):
        session = self.session(flow_file_override=self.experimental_flows)
        session.build_command()
        original_root = ET.parse(self.sumocfg).getroot()
        original_additional = original_root.find("./input/additional-files").get("value")
        original_paths = [
            (self.inputs / value).resolve()
            for value in original_additional.split(",")
        ]
        local_root = ET.parse(session.run_local_sumocfg).getroot()
        local_paths = [
            Path(value).resolve()
            for value in local_root.find("./input/additional-files").get("value").split(",")
        ]
        self.assertEqual(local_paths[0].name, "sumo_detectors_1.add.xml")
        self.assertEqual(local_paths[1:], [
            original_paths[1], original_paths[2], self.experimental_flows.resolve(),
            original_paths[4],
        ])
        self.assertEqual(session.protected_input_paths[-1], self.experimental_flows.resolve())
        for path, digest in self.original_hashes.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_override_rejects_missing_file_and_directory(self):
        with self.assertRaisesRegex(FileNotFoundError, "not a regular file"):
            self.session(flow_file_override=self.inputs / "missing.xml")
        with self.assertRaisesRegex(FileNotFoundError, "not a regular file"):
            self.session(flow_file_override=self.inputs)

    def test_override_rejects_malformed_unrelated_empty_and_invalid_flow_documents(self):
        cases = (
            ("malformed", "<routes><flow", "malformed XML"),
            ("wrong-root", "<additional><flow id='f'/></additional>", "<routes> root"),
            ("empty", "<routes/>", "no direct <flow>"),
            ("missing-id", "<routes><flow begin='0' end='60' from='a' to='b'/></routes>", "missing a non-empty id"),
            ("blank-id", "<routes><flow id=' ' begin='0' end='60' from='a' to='b'/></routes>", "missing a non-empty id"),
            ("duplicate-id", "<routes><flow id='f' begin='0' end='60' from='a' to='b'/><flow id='f' begin='0' end='60' from='a' to='b'/></routes>", "Duplicate flow id"),
            ("missing-route", "<routes><flow id='f' begin='0' end='60'/></routes>", "no route, edge, junction, or TAZ"),
            ("missing-schedule", "<routes><flow id='f' begin='0' from='a' to='b'/></routes>", "must define end or number"),
            ("invalid-begin", "<routes><flow id='f' begin='NaN' end='60' from='a' to='b'/></routes>", "begin time must be finite"),
        )
        for name, contents, expected in cases:
            with self.subTest(name=name):
                source = self.inputs / f"{name}.xml"
                source.write_text(contents, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, expected):
                    self.session(run_id=f"invalid-{name}", flow_file_override=source)

    def test_project_experimental_flow_document_meets_static_structure_contract(self):
        from sumo_session_backend import validate_sumo_flow_file

        project_flow = Path(__file__).resolve().parent / "experimental_routes" / "flows.flows.experimental.xml"
        self.assertEqual(validate_sumo_flow_file(project_flow), project_flow.resolve())

    def test_unreadable_override_is_rejected_when_read_failure_is_supported(self):
        from sumo_session_backend import validate_sumo_flow_file

        original_open = Path.open

        def deny_override(path, *args, **kwargs):
            if path.resolve() == self.experimental_flows.resolve():
                raise PermissionError("synthetic unreadable input")
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", deny_override):
            with self.assertRaisesRegex(ValueError, "unreadable or malformed XML"):
                validate_sumo_flow_file(self.experimental_flows)

    def test_override_rejects_missing_or_ambiguous_original_flow_entry(self):
        missing_cfg = self.inputs / "missing-flow.sumocfg"
        missing_cfg.write_text(
            '<configuration><input><net-file value="network.net.xml"/>'
            '<additional-files value="detectors.add.xml"/></input></configuration>',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "entry is missing"):
            self.session(
                run_id="missing-flow", sumocfg_path=missing_cfg,
                flow_file_override=self.experimental_flows,
            )

        duplicate_cfg = self.inputs / "duplicate-flow.sumocfg"
        duplicate_cfg.write_text(
            '<configuration><input><net-file value="network.net.xml"/>'
            '<additional-files value="flows.flows.xml,flows.flows.xml"/></input></configuration>',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.session(
                run_id="duplicate-flow", sumocfg_path=duplicate_cfg,
                flow_file_override=self.experimental_flows,
            )

    def test_override_under_output_root_is_rejected_before_output_creation(self):
        override = self.output_root / "input-flow.xml"
        override.write_text(
            "<routes><flow id='f' begin='0' end='60' from='a' to='b'/></routes>",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "Output directory overlaps experimental flow input"):
            self.session(flow_file_override=override)

    def test_symlink_resolving_into_output_root_is_rejected_when_supported(self):
        target = self.output_root / "symlink-target.xml"
        target.write_text(
            "<routes><flow id='f' begin='0' end='60' from='a' to='b'/></routes>",
            encoding="utf-8",
        )
        link = self.inputs / "flow-link.xml"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symbolic links are unavailable: {exc}")
        with self.assertRaisesRegex(ValueError, "Output directory overlaps experimental flow input"):
            self.session(flow_file_override=link)

    def test_unsafe_output_root_overlapping_inputs_is_rejected(self):
        probe = self.session()
        unsafe_dir = probe.output_directory
        unsafe_dir.mkdir(parents=True)
        for source in (
            self.net, self.detectors, self.vehicle_types, self.routes,
            self.flows, self.restrictions, self.sumocfg,
        ):
            shutil.copy2(source, unsafe_dir / source.name)
        with self.assertRaisesRegex(ValueError, "overlaps protected SUMO input"):
            SumoSession(
                sumocfg_path=unsafe_dir / self.sumocfg.name,
                sumo_executable=self.sumo_exe,
                seed=42,
                output_directory=self.output_root,
                strategy_id="dqn_original",
                run_id="test-run",
                hour_index=0,
                traci_api=self.traci,
                process_factory=self.process_factory,
            )

    def test_factory_rejects_duplicate_reporting_labels(self):
        with self.assertRaisesRegex(ValueError, "collide as output filenames"):
            SumoSessionFactory(
                sumocfg_path=self.sumocfg,
                sumo_executable=self.sumo_exe,
                seed=1,
                output_directory=self.output_root,
                strategy_id="fixed_60",
                reporting_labels=["Hour 1", "Hour 1"],
            )

    def test_factory_creates_distinct_hourly_sessions(self):
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=1,
            output_directory=self.output_root,
            strategy_id="fixed_60",
            reporting_labels=["Hour 1", "Hour 2"],
            run_id="factory-run",
            traci_api=self.traci,
            process_factory=self.process_factory,
        )
        first, second = factory(0), factory(1)
        first.build_command()
        second.build_command()
        self.assertNotEqual(first.output_directory, second.output_directory)
        self.assertNotEqual(first.run_local_sumocfg, second.run_local_sumocfg)
        self.assertNotEqual(first.log_path, second.log_path)

    def test_factory_runtime_provenance_records_identity_without_starting_process(self):
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=28815,
            output_directory=self.output_root,
            strategy_id="original",
            run_id="provenance-run",
            traci_api=self.traci,
            process_factory=self.process_factory,
            runtime_context={
                "controller_id": "original",
                "checkpoint_sha256": "a" * 64,
                "checkpoint_seed": 42,
                "effective_random_seeds": {"ramp_flow_solver_seed": 1234},
            },
        )
        session = factory(0)
        provenance = factory.runtime_provenance()
        self.assertEqual(provenance["sessions"][0]["evaluation_session_id"], "provenance-run:hour_00")
        self.assertEqual(provenance["sessions"][0]["controller_id"], "original")
        self.assertEqual(provenance["sessions"][0]["checkpoint_seed"], 42)
        self.assertIsNone(provenance["sessions"][0]["effective_random_seeds"]["sumo_seed"])
        self.assertIsNone(provenance["sessions"][0]["sumo_version"])
        self.assertEqual(self.processes, [])
        self.assertIsNone(session.process)

    def test_runtime_provenance_uses_actual_command_seed_over_conflicting_context(self):
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=28815,
            output_directory=self.output_root,
            strategy_id="fixed_vsl_80",
            run_id="actual-seed-provenance",
            traci_api=self.traci,
            process_factory=self.process_factory,
            runtime_context={"effective_random_seeds": {
                "sumo_seed": 777,
                "ramp_flow_solver_seed": 991,
            }},
        )
        session = factory(0)
        session._runtime_command = ["sumo", "--seed", "28815"]
        session._capture_effective_sumo_seed(session._runtime_command)
        provenance = session.runtime_provenance()
        self.assertEqual(provenance["effective_random_seeds"]["sumo_seed"], 28815)
        self.assertEqual(provenance["effective_random_seeds"]["ramp_flow_solver_seed"], 991)
        self.assertTrue(provenance["sumo_seed_context_mismatch"])
        self.assertEqual(self.processes, [])

    def test_runtime_provenance_marks_effective_seed_unavailable_before_start(self):
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=28815,
            output_directory=self.output_root,
            strategy_id="fixed_vsl_80",
            run_id="unknown-seed-provenance",
            traci_api=self.traci,
            process_factory=self.process_factory,
            runtime_context={"effective_random_seeds": {"sumo_seed": 777}},
        )
        session = factory(0)
        provenance = session.runtime_provenance()
        self.assertIsNone(provenance["effective_random_seeds"]["sumo_seed"])
        self.assertFalse(provenance["sumo_seed_context_mismatch"])
        self.assertEqual(self.processes, [])

    def test_command_seed_mismatch_is_rejected_before_process_launch(self):
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=28815,
            output_directory=self.output_root,
            strategy_id="fixed_vsl_80",
            run_id="mismatched-seed-provenance",
            traci_api=self.traci,
            process_factory=self.process_factory,
        )
        session = factory(0)
        with self.assertRaisesRegex(RuntimeError, "differs from configured session seed"):
            session._capture_effective_sumo_seed(["sumo", "--seed", "28816"])
        self.assertIsNone(session.runtime_provenance()["effective_random_seeds"]["sumo_seed"])
        self.assertEqual(self.processes, [])

    def test_cleanup_attempt_is_not_reported_as_verified_session_end_on_failure(self):
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=1,
            output_directory=self.output_root,
            strategy_id="fixed_vsl_80",
            run_id="cleanup-time-provenance",
            traci_api=self.traci,
            process_factory=self.process_factory,
        )
        session = factory(0)
        process = FakeProcess(["sumo"])
        process.graceful_exits = False
        process.forced_exits = False
        session.process = process
        with self.assertRaises(Exception):
            session.close()
        provenance = session.runtime_provenance()
        self.assertIsNone(provenance["session_ended_at_utc"])
        self.assertIsNotNone(provenance["cleanup_attempt_ended_at_utc"])
        self.assertFalse(provenance["cleanup_closed"])
        self.assertIsNone(provenance["effective_random_seeds"]["sumo_seed"])

    def test_runtime_provenance_does_not_serialize_callable_traci_version(self):
        self.traci.version = lambda: (1, "runtime API function")
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=1,
            output_directory=self.output_root,
            strategy_id="fixed_vsl_80",
            run_id="version-provenance-run",
            traci_api=self.traci,
            process_factory=self.process_factory,
        )
        session = factory(0)
        self.assertIsNone(session.runtime_provenance()["traci_version"])
        self.assertEqual(self.processes, [])

    def test_factory_passes_explicit_flow_override_to_each_session(self):
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=1,
            output_directory=self.output_root,
            strategy_id="fixed_vsl_100",
            run_id="override-factory",
            traci_api=self.traci,
            process_factory=self.process_factory,
            flow_file_override=self.experimental_flows,
        )
        session = factory(0)
        next_hour = factory(1)
        self.assertEqual(session.flow_file_override, self.experimental_flows.resolve())
        self.assertEqual(next_hour.flow_file_override, self.experimental_flows.resolve())
        self.assertNotEqual(session.output_directory, next_hour.output_directory)
        self.assertIn(self.experimental_flows.resolve(), session.protected_input_paths)

    def test_factory_preflight_session_construction_does_not_create_output_files(self):
        factory = SumoSessionFactory(
            sumocfg_path=self.sumocfg,
            sumo_executable=self.sumo_exe,
            seed=1,
            output_directory=self.output_root,
            strategy_id="fixed_vsl_100",
            run_id="preflight-only",
            traci_api=self.traci,
            process_factory=self.process_factory,
            flow_file_override=self.experimental_flows,
        )
        session = factory(0)
        self.assertFalse(session.output_directory.exists())
        self.assertIsNone(session.run_local_sumocfg)
        self.assertEqual(self.processes, [])
        self.assertEqual(self.traci.connections_created, [])

    def test_existing_hourly_path_collision_is_refused(self):
        session = self.session()
        session.output_directory.mkdir(parents=True)
        with self.assertRaises(FileExistsError):
            session.build_command()


if __name__ == "__main__":
    unittest.main()
