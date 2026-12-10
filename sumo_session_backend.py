"""Isolated, one-hour SUMO/TraCI session backend.

This module is import-safe: importing it does not import TraCI, create output
directories, start subprocesses, or connect it to the evaluation engine. A
caller must explicitly create and start a :class:`SumoSession`.
"""

from __future__ import annotations

import hashlib
import importlib
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence
import uuid
import xml.etree.ElementTree as ET


_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_WINDOWS_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_PROCESS_SHUTDOWN_TIMEOUT_SECONDS = 5


class SessionCleanupError(RuntimeError):
    """Raised when one or more resources owned by a session remain uncleaned."""

    def __init__(self, failures: Sequence[tuple[str, BaseException]]) -> None:
        self.failures = tuple(failures)
        details = "; ".join(f"{name}: {error}" for name, error in self.failures)
        super().__init__(f"SUMO session cleanup failed ({details}).")


def _validate_integer(value: Any, name: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer.")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return value


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_component(value: str, name: str) -> str:
    if not isinstance(value, str) or not value or value in {".", ".."}:
        raise ValueError(f"{name} must be a non-empty safe path component.")
    if not _SAFE_COMPONENT.fullmatch(value):
        raise ValueError(
            f"{name} may contain only letters, digits, dot, underscore, and hyphen."
        )
    return value


def _slug_with_digest(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._-") or "strategy"
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]
    return f"{slug[:48]}_{digest}"


def _paths_overlap(left: Path, right: Path) -> bool:
    return left == right or left in right.parents or right in left.parents


def _inside(path: Path, directory: Path) -> bool:
    return path == directory or directory in path.parents


def _resolve_sumocfg_inputs(sumocfg_path: Path) -> tuple[Path, ...]:
    """Resolve and validate files the run-local config will read."""
    if not sumocfg_path.is_file():
        raise FileNotFoundError(f"SUMO configuration is not a file: {sumocfg_path}")
    try:
        root = ET.parse(sumocfg_path).getroot()
    except (OSError, ET.ParseError, UnicodeError) as exc:
        raise ValueError(f"Could not parse SUMO configuration {sumocfg_path}: {exc}") from exc

    input_node = root.find("./input")
    if input_node is None:
        raise ValueError(f"SUMO configuration has no input section: {sumocfg_path}")

    protected: list[Path] = [sumocfg_path]
    net_node = input_node.find("./net-file")
    if net_node is None or not net_node.get("value"):
        raise ValueError(f"SUMO configuration has no input/net-file: {sumocfg_path}")
    net_path = Path(net_node.get("value", "")).expanduser()
    if not net_path.is_absolute():
        net_path = sumocfg_path.parent / net_path
    protected.append(net_path.resolve())

    additional_node = input_node.find("./additional-files")
    if additional_node is None or not additional_node.get("value"):
        raise ValueError(
            f"SUMO configuration has no input/additional-files: {sumocfg_path}"
        )
    for item in additional_node.get("value", "").split(","):
        item = item.strip()
        if not item:
            continue
        path = Path(item).expanduser()
        if not path.is_absolute():
            path = sumocfg_path.parent / path
        protected.append(path.resolve())

    gui_node = root.find("./gui_only/gui-settings-file")
    if gui_node is not None and gui_node.get("value"):
        gui_path = Path(gui_node.get("value", "")).expanduser()
        if not gui_path.is_absolute():
            gui_path = sumocfg_path.parent / gui_path
        protected.append(gui_path.resolve())

    for path in protected:
        if not path.is_file():
            raise FileNotFoundError(f"SUMO input file does not exist: {path}")
    return tuple(dict.fromkeys(protected))


def _validate_original_flow_entry(sumocfg_path: Path) -> None:
    """Require one unambiguous production flow input before output setup."""
    try:
        root = ET.parse(sumocfg_path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise ValueError(
            f"Could not parse SUMO configuration {sumocfg_path}: {exc}"
        ) from exc
    node = root.find("./input/additional-files")
    if node is None or not node.get("value"):
        raise ValueError(
            "Cannot apply experimental flow override: SUMO additional-files "
            "entry is missing."
        )
    matches = [
        item.strip()
        for item in node.get("value", "").split(",")
        if Path(item.strip()).name.casefold() == "flows.flows.xml"
    ]
    if not matches:
        raise ValueError(
            "Cannot apply experimental flow override: original "
            "flows.flows.xml entry is missing from SUMO additional-files."
        )
    if len(matches) != 1:
        raise ValueError(
            "Cannot apply experimental flow override: found ambiguous "
            f"original flows.flows.xml entries ({len(matches)})."
        )


def validate_sumo_flow_file(path: str | os.PathLike[str]) -> Path:
    """Validate basic SUMO flow structure without launching SUMO.

    The checks cover the actual project format and common SUMO flow forms, but
    do not attempt full network route validation or constrain optional SUMO
    attributes.
    """
    flow_path = Path(path).expanduser().resolve()
    if not flow_path.is_file():
        raise FileNotFoundError(
            f"Experimental flow override is not a regular file: {flow_path}"
        )
    try:
        with flow_path.open("rb") as handle:
            handle.read(1)
        root = ET.parse(flow_path).getroot()
    except (OSError, ET.ParseError, UnicodeError) as exc:
        raise ValueError(
            f"Experimental flow override is unreadable or malformed XML: "
            f"{flow_path}: {exc}"
        ) from exc
    if root.tag != "routes":
        raise ValueError(
            f"Experimental flow override must have a <routes> root, found "
            f"<{root.tag}>: {flow_path}"
        )
    flows = root.findall("./flow")
    if not flows:
        raise ValueError(
            f"Experimental flow override contains no direct <flow> definitions: "
            f"{flow_path}"
        )

    seen_ids: set[str] = set()
    for index, flow in enumerate(flows):
        flow_id = flow.get("id")
        if not isinstance(flow_id, str) or not flow_id.strip():
            raise ValueError(
                f"Flow definition at index {index} is missing a non-empty id: "
                f"{flow_path}"
            )
        if flow_id in seen_ids:
            raise ValueError(
                f"Duplicate flow id {flow_id!r} at index {index}: {flow_path}"
            )
        seen_ids.add(flow_id)

        route_attributes = (
            "route", "routeDistribution", "from", "to", "via",
            "fromTaz", "toTaz", "fromJunction", "toJunction",
        )
        if not any((flow.get(name) or "").strip() for name in route_attributes):
            raise ValueError(
                f"Flow {flow_id!r} has no route, edge, junction, or TAZ "
                f"routing attribute: {flow_path}"
            )

        begin_text = flow.get("begin")
        if begin_text is None:
            raise ValueError(
                f"Flow {flow_id!r} is missing required begin time: {flow_path}"
            )
        try:
            begin = float(begin_text)
        except ValueError as exc:
            raise ValueError(
                f"Flow {flow_id!r} has invalid begin time {begin_text!r}: "
                f"{flow_path}"
            ) from exc
        if not math.isfinite(begin) or begin < 0:
            raise ValueError(
                f"Flow {flow_id!r} begin time must be finite and nonnegative: "
                f"{flow_path}"
            )

        end_text = flow.get("end")
        number_text = flow.get("number")
        if end_text is None and number_text is None:
            raise ValueError(
                f"Flow {flow_id!r} must define end or number: {flow_path}"
            )
        if end_text is not None:
            try:
                end = float(end_text)
            except ValueError as exc:
                raise ValueError(
                    f"Flow {flow_id!r} has invalid end time {end_text!r}: "
                    f"{flow_path}"
                ) from exc
            if not math.isfinite(end) or end <= begin:
                raise ValueError(
                    f"Flow {flow_id!r} end time must be finite and later than "
                    f"begin: {flow_path}"
                )
        if number_text is not None:
            try:
                number = float(number_text)
            except ValueError as exc:
                raise ValueError(
                    f"Flow {flow_id!r} has invalid number {number_text!r}: "
                    f"{flow_path}"
                ) from exc
            if not math.isfinite(number) or number <= 0 or not number.is_integer():
                raise ValueError(
                    f"Flow {flow_id!r} number must be a positive integer: "
                    f"{flow_path}"
                )
        probability_text = flow.get("probability")
        if probability_text is not None:
            try:
                probability = float(probability_text)
            except ValueError as exc:
                raise ValueError(
                    f"Flow {flow_id!r} has invalid probability "
                    f"{probability_text!r}: {flow_path}"
                ) from exc
            if not math.isfinite(probability) or not 0 <= probability <= 1:
                raise ValueError(
                    f"Flow {flow_id!r} probability must be finite and in [0, 1]: "
                    f"{flow_path}"
                )
    return flow_path


def _validate_reporting_labels(labels: Sequence[str] | None) -> tuple[str, ...] | None:
    if labels is None:
        return None
    if isinstance(labels, (str, bytes)):
        raise ValueError("reporting_labels must be a sequence of distinct labels.")
    normalized: set[str] = set()
    copied: list[str] = []
    for index, label in enumerate(labels):
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"Reporting label {index} must be a non-empty string.")
        file_token = _WINDOWS_INVALID_FILENAME_CHARS.sub("_", label).rstrip(" .")
        if not file_token:
            raise ValueError(f"Reporting label {index} is not a usable filename token.")
        key = file_token.casefold()
        if key in normalized:
            raise ValueError(
                "Reporting labels collide as output filenames on Windows: "
                f"{label!r}."
            )
        normalized.add(key)
        copied.append(label)
    return tuple(copied)


class SumoSession:
    """One hourly SUMO session using an owned, labeled TraCI connection."""

    def __init__(
        self,
        *,
        sumocfg_path: str | os.PathLike[str],
        sumo_executable: str | os.PathLike[str],
        seed: int,
        output_directory: str | os.PathLike[str],
        strategy_id: str,
        run_id: str,
        hour_index: int,
        start_simulation: bool = True,
        quit_on_end: bool = True,
        connect_retries: int = 5,
        traci_api: Any | None = None,
        process_factory: Any | None = None,
        flow_file_override: str | os.PathLike[str] | None = None,
        runtime_context: Mapping[str, Any] | None = None,
    ) -> None:
        self.sumocfg_path = Path(sumocfg_path).expanduser().resolve()
        self.sumo_executable = Path(sumo_executable).expanduser().resolve()
        self.seed = _validate_integer(seed, "seed")
        self.hour_index = _validate_integer(hour_index, "hour_index")
        if self.hour_index >= 24:
            raise ValueError("hour_index must be between 0 and 23.")
        self.strategy_id = strategy_id
        self.run_id = _safe_component(run_id, "run_id")
        self.strategy_component = _slug_with_digest(strategy_id)
        self.start_simulation = start_simulation
        self.quit_on_end = quit_on_end
        if not isinstance(start_simulation, bool) or not isinstance(quit_on_end, bool):
            raise TypeError("start_simulation and quit_on_end must be booleans.")
        self.connect_retries = _validate_integer(
            connect_retries, "connect_retries"
        )
        if self.connect_retries < 1:
            raise ValueError("connect_retries must be at least 1.")

        self.output_root = Path(output_directory).expanduser().resolve()
        if not self.output_root.exists() or not self.output_root.is_dir():
            raise ValueError(
                f"Output directory must already exist: {self.output_root}"
            )

        self.output_directory = (
            self.output_root
            / self.strategy_component
            / self.run_id
            / f"hour_{self.hour_index:02d}"
        ).resolve()
        self.protected_input_paths = _resolve_sumocfg_inputs(self.sumocfg_path)
        self.flow_file_override = None
        if flow_file_override is not None:
            _validate_original_flow_entry(self.sumocfg_path)
            try:
                override = validate_sumo_flow_file(flow_file_override)
            except FileNotFoundError:
                raise
            except (OSError, ValueError) as exc:
                raise ValueError(
                    f"Experimental flow override is invalid: {exc}"
                ) from exc
            if _paths_overlap(self.output_root, override):
                raise ValueError(
                    f"Output directory overlaps experimental flow input {override}."
                )
            self.flow_file_override = override
            self.protected_input_paths = tuple(
                dict.fromkeys((*self.protected_input_paths, override))
            )
        for source in self.protected_input_paths:
            if _paths_overlap(self.output_directory, source):
                raise ValueError(
                    f"Session output directory {self.output_directory} overlaps "
                    f"protected SUMO input {source}."
                )

        if not self.sumo_executable.is_file():
            raise FileNotFoundError(
                f"SUMO executable is not a file: {self.sumo_executable}"
            )

        self.traci_api = traci_api
        self.process_factory = process_factory or subprocess.Popen
        self.connection_label = (
            f"dtgm_{self.strategy_component[:24]}_h{self.hour_index:02d}_"
            f"{uuid.uuid4().hex}"
        )
        self.connection = None
        self.process = None
        self.run_local_sumocfg: Path | None = None
        self.detector_output_paths: tuple[Path, ...] = ()
        self.log_path: Path | None = None
        self.command: tuple[str, ...] | None = None
        self._port: int | None = None
        self._files_prepared = False
        self._started = False
        self._closed = False
        self._connection_closed = False
        self._connection_unusable_verified = False
        self.runtime_context = dict(runtime_context or {})
        self._runtime_start_attempted_at_utc: str | None = None
        self._runtime_process_launched_at_utc: str | None = None
        self._runtime_started_at_utc: str | None = None
        self._runtime_ended_at_utc: str | None = None
        self._runtime_cleanup_attempt_ended_at_utc: str | None = None
        self._runtime_simulation_start_seconds: float | None = None
        self._runtime_simulation_end_seconds: float | None = None
        self._runtime_sumo_version: str | None = None
        self._runtime_effective_sumo_seed: int | None = None
        self._runtime_process_exit_code: int | None = None
        self._runtime_command: list[str] | None = None

    def _get_traci(self):
        if self.traci_api is None:
            self.traci_api = importlib.import_module("traci")
        return self.traci_api

    def _prepare_run_files(self) -> None:
        if self._files_prepared:
            return
        if self.output_directory.exists():
            raise FileExistsError(
                f"Hourly SUMO output directory already exists: {self.output_directory}"
            )
        self.output_directory.mkdir(parents=True, exist_ok=False)

        from dqn_prepared_evaluation_support import write_run_local_sumocfg
        from simulation_dataset_input import prepare_sumo_detector_output_files

        additional_files, output_targets = prepare_sumo_detector_output_files(
            self.sumocfg_path, self.output_directory
        )
        if self.flow_file_override is not None:
            flow_indices = [
                index
                for index, item in enumerate(additional_files)
                if Path(item).name.casefold() == "flows.flows.xml"
            ]
            if not flow_indices:
                raise ValueError(
                    "Cannot apply experimental flow override: original "
                    "flows.flows.xml entry is missing from SUMO additional-files."
                )
            if len(flow_indices) != 1:
                raise ValueError(
                    "Cannot apply experimental flow override: found ambiguous "
                    f"original flows.flows.xml entries ({len(flow_indices)})."
                )
            additional_files[flow_indices[0]] = str(self.flow_file_override)
        local_config = write_run_local_sumocfg(
            self.sumocfg_path, self.output_directory, additional_files
        )

        output_paths = tuple(Path(path).expanduser().resolve() for path in output_targets)
        if len(set(output_paths)) != len(output_paths):
            raise ValueError("Detector definitions contain duplicate output paths.")
        for path in output_paths:
            if not _inside(path, self.output_directory):
                raise ValueError(
                    f"Detector output path escapes hourly output directory: {path}"
                )
            if any(_paths_overlap(path, source) for source in self.protected_input_paths):
                raise ValueError(
                    f"Detector output path overlaps protected SUMO input: {path}"
                )

        self.run_local_sumocfg = local_config.resolve()
        self.detector_output_paths = output_paths
        self.log_path = (self.output_directory / "sumo.log").resolve()
        if not _inside(self.run_local_sumocfg, self.output_directory):
            raise ValueError("Run-local SUMO configuration escaped its session folder.")
        if not _inside(self.log_path, self.output_directory):
            raise ValueError("SUMO log path escaped its session folder.")
        self._files_prepared = True

    def build_command(self) -> list[str]:
        """Prepare run-local files and return SUMO argv without launching it.

        This lower-level helper has filesystem side effects: it creates the
        hourly output directory, detector overlays and run-local SUMO config.
        Prepared-evaluation build/preflight does not call this method.
        """
        if self.command is not None:
            return list(self.command)
        self._prepare_run_files()
        traci = self._get_traci()
        self._port = traci.getFreeSocketPort()
        command = [
            str(self.sumo_executable),
            "-c",
            str(self.run_local_sumocfg),
            "--seed",
            str(self.seed),
        ]
        if self.start_simulation:
            command.append("--start")
        if self.quit_on_end:
            command.append("--quit-on-end")
        command.extend(["--remote-port", str(self._port)])
        self.command = tuple(command)
        return list(command)

    def _capture_effective_sumo_seed(self, command: Sequence[str]) -> int:
        """Validate and capture the seed actually passed to the SUMO process."""
        indices = [index for index, value in enumerate(command) if value == "--seed"]
        if len(indices) != 1 or indices[0] + 1 >= len(command):
            raise RuntimeError("SUMO command must contain exactly one --seed value.")
        raw_seed = command[indices[0] + 1]
        if not isinstance(raw_seed, str) or re.fullmatch(r"(?:0|[1-9][0-9]*)", raw_seed) is None:
            raise RuntimeError("SUMO command contains an invalid --seed value.")
        effective_seed = _validate_integer(int(raw_seed), "command --seed")
        if effective_seed != self.seed:
            raise RuntimeError(
                f"SUMO command seed {effective_seed} differs from configured session seed {self.seed}."
            )
        self._runtime_effective_sumo_seed = effective_seed
        return effective_seed

    def start(self) -> None:
        if self._started:
            raise RuntimeError("SUMO session is already started.")
        if self._closed:
            raise RuntimeError("A closed SUMO session cannot be restarted.")
        if self.process is not None or self.connection is not None:
            raise RuntimeError(
                "Previous SUMO resources still require cleanup; call close() before retrying start()."
            )

        self._runtime_start_attempted_at_utc = _utc_timestamp()
        traci = self._get_traci()
        command = self.build_command()
        self._runtime_command = list(command)
        self._capture_effective_sumo_seed(command)
        port = self._port

        process = None
        try:
            process = self.process_factory(
                command,
                cwd=str(self.sumocfg_path.parent),
                stdout=subprocess.DEVNULL,
            )
            self.process = process
            self._runtime_process_launched_at_utc = _utc_timestamp()
            traci.init(
                port=port,
                numRetries=self.connect_retries,
                host="localhost",
                label=self.connection_label,
                proc=process,
                doSwitch=False,
            )
            connection = traci.getConnection(self.connection_label)
            associated_process = getattr(connection, "_process", process)
            if associated_process is not process:
                raise RuntimeError(
                    "TraCI returned a connection owned by a different SUMO process."
                )
            self._validate_simulation_time(connection.simulation.getTime())
            try:
                version_info = connection.getVersion()
                if isinstance(version_info, (tuple, list)) and len(version_info) > 1:
                    self._runtime_sumo_version = str(version_info[1])
                elif version_info is not None:
                    self._runtime_sumo_version = str(version_info)
            except Exception:
                self._runtime_sumo_version = None
            self._runtime_simulation_start_seconds = self._validate_simulation_time(
                connection.simulation.getTime()
            )
            self._runtime_started_at_utc = _utc_timestamp()
            self.connection = connection
            self._started = True
        except BaseException as startup_error:
            self._started = False
            try:
                self._cleanup_owned_resources(traci)
            except BaseException as cleanup_error:
                # Preserve the startup failure as the raised exception while
                # retaining cleanup diagnostics and resources for close() retry.
                try:
                    startup_error.cleanup_error = cleanup_error
                except BaseException:
                    pass
                if hasattr(startup_error, "add_note"):
                    startup_error.add_note(
                        f"Additional SUMO cleanup failure: {cleanup_error}"
                    )
            else:
                self._closed = True
                self._runtime_ended_at_utc = _utc_timestamp()
                self._runtime_cleanup_attempt_ended_at_utc = self._runtime_ended_at_utc
            raise

    @staticmethod
    def _validate_simulation_time(value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("SUMO simulation time must be a finite number.")
        converted = float(value)
        if not math.isfinite(converted) or converted < 0:
            raise ValueError("SUMO simulation time must be finite and nonnegative.")
        return converted

    def simulation_time_seconds(self) -> float:
        self._require_started()
        return self._validate_simulation_time(self.connection.simulation.getTime())

    def simulation_step(self) -> None:
        self._require_started()
        self.connection.simulationStep()

    def _require_started(self) -> None:
        if not self._started or self._closed or self.connection is None:
            raise RuntimeError("SUMO session is not active.")

    def _verify_owned_connection_unregistered(self, traci, connection) -> None:
        """Verify close() removed this connection using TraCI's public API.

        TraCI Connection.close() owns its label cleanup.  Do not mutate the
        implementation's private connection pool here: its location differs
        across TraCI versions, and doing so can unregister a connection twice.
        """
        try:
            registered = traci.getConnection(self.connection_label)
        except Exception:
            # getConnection() documents an exception when a label is unknown.
            # Connection.close() returned successfully, so the owned handle is
            # closed and the public label lookup confirms it is unavailable.
            registered = None
        if registered is connection:
            raise RuntimeError(
                f"TraCI still returns the closed owned connection for label "
                f"{self.connection_label!r}."
            )
        try:
            connection.getVersion()
        except Exception:
            return
        raise RuntimeError("Closed TraCI connection remains usable after close().")

    @staticmethod
    def _stop_process(process) -> None:
        if process is None:
            return
        failures: list[tuple[str, BaseException]] = []
        try:
            if process.poll() is not None:
                return
        except BaseException as exc:
            failures.append(("initial process status check", exc))
        try:
            process.terminate()
        except BaseException as exc:
            failures.append(("graceful termination", exc))
        try:
            process.wait(timeout=_PROCESS_SHUTDOWN_TIMEOUT_SECONDS)
        except BaseException as exc:
            failures.append(("graceful termination wait", exc))
        try:
            still_running = process.poll() is None
        except BaseException as exc:
            failures.append(("post-graceful process status check", exc))
            still_running = True
        if not still_running:
            return
        try:
            process.kill()
        except BaseException as exc:
            failures.append(("forced termination", exc))
        try:
            process.wait(timeout=_PROCESS_SHUTDOWN_TIMEOUT_SECONDS)
        except BaseException as exc:
            failures.append(("forced termination wait", exc))

        try:
            if process.poll() is not None:
                return
            failures.append(("final process status check", RuntimeError("process is still running")))
        except BaseException as exc:
            failures.append(("final process status check", exc))
        raise SessionCleanupError(failures)

    def _cleanup_owned_resources(self, traci) -> None:
        errors: list[tuple[str, BaseException]] = []
        connection = self.connection
        if connection is None and not self._connection_closed:
            try:
                candidate = traci.getConnection(self.connection_label)
            except BaseException:
                candidate = None
            if candidate is not None and getattr(candidate, "_process", None) is self.process:
                connection = candidate
                self.connection = candidate

        if connection is not None:
            if not self._connection_closed:
                try:
                    # TraCI's wait=True waits on its process without a timeout.
                    # The owned process below is waited on with bounded timeouts.
                    connection.close(wait=False)
                    self._connection_closed = True
                except BaseException as exc:
                    errors.append(("TraCI connection close", exc))
            if self._connection_closed and not self._connection_unusable_verified:
                try:
                    self._verify_owned_connection_unregistered(traci, connection)
                    self._connection_unusable_verified = True
                except BaseException as exc:
                    errors.append(("TraCI connection close verification", exc))
            if self._connection_closed and self._connection_unusable_verified:
                self.connection = None

        if self.process is not None:
            try:
                self._stop_process(self.process)
                self._runtime_process_exit_code = self.process.poll()
                self.process = None
            except BaseException as exc:
                try:
                    self._runtime_process_exit_code = self.process.poll()
                except BaseException:
                    pass
                errors.append(("SUMO process shutdown", exc))

        if errors:
            raise SessionCleanupError(errors)

    def close(self) -> None:
        if self._closed:
            return
        self._started = False
        traci = self.traci_api
        if traci is None and self.connection is not None:
            raise SessionCleanupError(
                [("TraCI connection cleanup", RuntimeError("TraCI API is unavailable"))]
            )
        try:
            if self.connection is not None:
                try:
                    self._runtime_simulation_end_seconds = self._validate_simulation_time(
                        self.connection.simulation.getTime()
                    )
                except Exception:
                    pass
            self._cleanup_owned_resources(traci)
        except BaseException:
            self._closed = False
            raise
        finally:
            self._runtime_cleanup_attempt_ended_at_utc = _utc_timestamp()
        if self.connection is None and self.process is None:
            self._closed = True
            self._runtime_ended_at_utc = self._runtime_cleanup_attempt_ended_at_utc

    def runtime_provenance(self) -> dict[str, Any]:
        """Return captured runtime facts without querying or starting SUMO."""
        traci_version = None
        if self.traci_api is not None:
            for candidate in (
                getattr(self.traci_api, "__version__", None),
                getattr(self.traci_api, "version", None),
            ):
                # Some TraCI builds expose ``version`` as a callable API.
                # Do not serialize a function representation as version data.
                if isinstance(candidate, str) and candidate.strip():
                    traci_version = candidate
                    break
        effective_seeds = dict(self.runtime_context.get("effective_random_seeds", {}))
        planned_sumo_seed = effective_seeds.get("sumo_seed")
        effective_seeds["sumo_seed"] = self._runtime_effective_sumo_seed
        return {
            **self.runtime_context,
            "evaluation_session_id": f"{self.run_id}:hour_{self.hour_index:02d}",
            "hour_index": self.hour_index,
            "python_version": sys.version,
            "sumo_version": self._runtime_sumo_version,
            "traci_version": traci_version,
            "framework_version": self.runtime_context.get("framework_version") or os.environ.get("DTGM_FRAMEWORK_VERSION"),
            "source_revision": self.runtime_context.get("source_revision") or os.environ.get("DTGM_SOURCE_REVISION"),
            "session_start_attempted_at_utc": self._runtime_start_attempted_at_utc,
            "process_launched_at_utc": self._runtime_process_launched_at_utc,
            "session_started_at_utc": self._runtime_started_at_utc,
            "session_ended_at_utc": self._runtime_ended_at_utc,
            "cleanup_attempt_ended_at_utc": self._runtime_cleanup_attempt_ended_at_utc,
            "simulation_start_time_seconds": self._runtime_simulation_start_seconds,
            "simulation_end_time_seconds": self._runtime_simulation_end_seconds,
            "effective_random_seeds": effective_seeds,
            "sumo_seed_context_mismatch": (
                planned_sumo_seed is not None
                and self._runtime_effective_sumo_seed is not None
                and planned_sumo_seed != self._runtime_effective_sumo_seed
            ),
            "command_argv": None if self._runtime_command is None else list(self._runtime_command),
            "start_simulation": self.start_simulation,
            "quit_on_end": self.quit_on_end,
            "process_exit_code": self._runtime_process_exit_code,
            "cleanup_closed": self._closed,
        }


class SumoSessionFactory:
    """Create non-overlapping hourly sessions under an explicit run directory."""

    def __init__(
        self,
        *,
        sumocfg_path: str | os.PathLike[str],
        sumo_executable: str | os.PathLike[str],
        seed: int,
        output_directory: str | os.PathLike[str],
        strategy_id: str,
        reporting_labels: Sequence[str] | None = None,
        run_id: str | None = None,
        start_simulation: bool = True,
        quit_on_end: bool = True,
        connect_retries: int = 5,
        traci_api: Any | None = None,
        process_factory: Any | None = None,
        flow_file_override: str | os.PathLike[str] | None = None,
        runtime_context: Mapping[str, Any] | None = None,
    ) -> None:
        if not isinstance(strategy_id, str) or not strategy_id.strip():
            raise ValueError("strategy_id must be a non-empty string.")
        self.sumocfg_path = Path(sumocfg_path).expanduser().resolve()
        self.sumo_executable = Path(sumo_executable).expanduser().resolve()
        self.seed = _validate_integer(seed, "seed")
        self.output_directory = Path(output_directory).expanduser().resolve()
        self.strategy_id = strategy_id
        self.reporting_labels = _validate_reporting_labels(reporting_labels)
        self.run_id = run_id or uuid.uuid4().hex
        self.run_id = _safe_component(self.run_id, "run_id")
        self.start_simulation = start_simulation
        self.quit_on_end = quit_on_end
        self.connect_retries = connect_retries
        self.traci_api = traci_api
        self.process_factory = process_factory
        self.flow_file_override = flow_file_override
        self.runtime_context = dict(runtime_context or {})
        self._sessions: list[SumoSession] = []

    def __call__(self, hour_index: int) -> SumoSession:
        hour_index = _validate_integer(hour_index, "hour_index")
        if hour_index >= 24:
            raise ValueError("hour_index must be between 0 and 23.")
        if (
            self.reporting_labels is not None
            and hour_index >= len(self.reporting_labels)
        ):
            raise ValueError(
                f"No reporting label is configured for hour_index {hour_index}."
            )
        session = SumoSession(
            sumocfg_path=self.sumocfg_path,
            sumo_executable=self.sumo_executable,
            seed=self.seed,
            output_directory=self.output_directory,
            strategy_id=self.strategy_id,
            run_id=self.run_id,
            hour_index=hour_index,
            start_simulation=self.start_simulation,
            quit_on_end=self.quit_on_end,
            connect_retries=self.connect_retries,
            traci_api=self.traci_api,
            process_factory=self.process_factory,
            flow_file_override=self.flow_file_override,
            runtime_context=self.runtime_context,
        )
        self._sessions.append(session)
        return session

    def runtime_provenance(self) -> dict[str, Any]:
        """Return identity and the runtime records collected from created sessions."""
        return {
            **self.runtime_context,
            "capture_status": "captured" if self._sessions else "no_sessions_created",
            "sessions": [session.runtime_provenance() for session in self._sessions],
        }
