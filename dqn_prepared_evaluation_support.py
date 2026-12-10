"""Safe, non-SUMO helpers for prepared-data DQN policy evaluation."""

from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import re
import uuid
import xml.etree.ElementTree as ET

from prepared_dataset_io import (
    _canonical_config_hash,
    load_prepared_dataset_with_metadata,
)
from dataset_registry import (
    load_effective_dataset_config,
    verify_prepared_dataset_source,
)


EXPECTED_ACTIONS = [60, 80, 100, 120]
EXPECTED_STATE_SIZE = 2
EXPECTED_HIDDEN_LAYERS = [32, 32]
EXPECTED_REWARD = {
    "target_speed": 90.0,
    "congestion_normalization": 10.0,
    "congestion_weight": 0.7,
}


def load_effective_configuration(config_path, base_dir):
    """Load dataset config using run_pipeline.load_configuration semantics."""
    return load_effective_dataset_config(config_path, base_dir)


def validate_evaluation_contract(simulation_config):
    """Reject a model/simulation contract that differs from reward-v2."""
    if not isinstance(simulation_config, dict):
        raise ValueError("simulation_config must be a JSON object.")
    vsl = simulation_config.get("vsl")
    if not isinstance(vsl, dict) or vsl.get("actions") != EXPECTED_ACTIONS:
        raise ValueError(
            f"Expected VSL actions {EXPECTED_ACTIONS}; found "
            f"{vsl.get('actions') if isinstance(vsl, dict) else vsl!r}."
        )
    state = simulation_config.get("state")
    expected_state = {
        "vehicle_count_normalization": 10.0,
        "speed_normalization": 120.0,
    }
    if state != expected_state:
        raise ValueError(
            f"Reward-v2 evaluation requires state normalization "
            f"{expected_state}; found {state!r}."
        )
    reward = simulation_config.get("reward")
    if reward != EXPECTED_REWARD:
        raise ValueError(
            f"Reward-v2 evaluation requires reward definition "
            f"{EXPECTED_REWARD}; found {reward!r}."
        )
    dqn = simulation_config.get("original_dqn")
    if not isinstance(dqn, dict) or dqn.get("hidden_layer_sizes") != EXPECTED_HIDDEN_LAYERS:
        found = dqn.get("hidden_layer_sizes") if isinstance(dqn, dict) else dqn
        raise ValueError(
            f"Expected DQN hidden layers {EXPECTED_HIDDEN_LAYERS}; found {found!r}."
        )
    if len(vsl["actions"]) != 4:
        raise ValueError("The trained policy requires exactly four output actions.")
    return {
        "state_size": EXPECTED_STATE_SIZE,
        "hidden_layer_sizes": list(EXPECTED_HIDDEN_LAYERS),
        "action_size": len(vsl["actions"]),
        "actions": list(vsl["actions"]),
    }


def load_validated_evaluation_payload(
    payload_path,
    dataset_config_path,
    simulation_config_path,
    base_dir,
):
    """Load payload and verify its provenance without opening the workbook."""
    dataset_config = load_effective_configuration(dataset_config_path, base_dir)
    with Path(simulation_config_path).open("r", encoding="utf-8-sig") as handle:
        simulation_config = json.load(handle)
    if not isinstance(simulation_config, dict):
        raise ValueError("simulation_config.json must contain a JSON object.")

    resolved_payload = Path(payload_path).expanduser().resolve()
    if not resolved_payload.is_file():
        raise FileNotFoundError(
            f"Prepared dataset payload is not a regular file: {resolved_payload}"
        )
    records, labels, metadata = load_prepared_dataset_with_metadata(resolved_payload)
    for field, expected in (
        ("dataset_config_sha256", _canonical_config_hash(dataset_config, "dataset_config")),
        ("simulation_config_sha256", _canonical_config_hash(simulation_config, "simulation_config")),
    ):
        if metadata[field] != expected:
            raise ValueError(
                f"Prepared payload {field} mismatch: stored {metadata[field]}, "
                f"effective configuration {expected}."
            )
    dataset_id = metadata.get("dataset_id")
    if not isinstance(dataset_id, str) or not re.fullmatch(r"[0-9a-f]{64}", dataset_id):
        raise ValueError(
            "Prepared payload dataset_id must be a 64-character lowercase SHA-256 identifier."
        )
    verify_prepared_dataset_source(dataset_config, dataset_id)
    return records, labels, metadata, dataset_config, simulation_config


def expected_state_dict_shapes(state_size=2, hidden_layer_sizes=(32, 32), action_size=4):
    """Return the exact linear-layer tensor shapes used by dqn_agent.DQN."""
    shapes = {}
    previous = state_size
    module_index = 0
    for hidden_size in hidden_layer_sizes:
        shapes[f"network.{module_index}.weight"] = (hidden_size, previous)
        shapes[f"network.{module_index}.bias"] = (hidden_size,)
        previous = hidden_size
        module_index += 2  # each Linear is followed by ReLU
    shapes[f"network.{module_index}.weight"] = (action_size, previous)
    shapes[f"network.{module_index}.bias"] = (action_size,)
    return shapes


def validate_state_dict_shapes(state_dict, architecture=None):
    """Validate a model state dictionary without constructing or training it."""
    architecture = architecture or {
        "state_size": EXPECTED_STATE_SIZE,
        "hidden_layer_sizes": EXPECTED_HIDDEN_LAYERS,
        "action_size": len(EXPECTED_ACTIONS),
    }
    expected = expected_state_dict_shapes(
        architecture["state_size"],
        tuple(architecture["hidden_layer_sizes"]),
        architecture["action_size"],
    )
    if not isinstance(state_dict, dict):
        raise ValueError("Model checkpoint model_state_dict must be a mapping.")
    actual_keys = set(state_dict)
    expected_keys = set(expected)
    if actual_keys != expected_keys:
        raise ValueError(
            "Model state-dictionary keys do not match the configured DQN "
            f"architecture; missing={sorted(expected_keys - actual_keys)}, "
            f"unexpected={sorted(actual_keys - expected_keys)}."
        )
    invalid = {}
    for name, expected_shape in expected.items():
        value = state_dict[name]
        shape = tuple(value.shape) if hasattr(value, "shape") else tuple(value) if isinstance(value, (list, tuple)) else None
        if shape != expected_shape:
            invalid[name] = {"expected": expected_shape, "actual": shape}
    if invalid:
        raise ValueError(f"Model tensor dimensions are incompatible: {invalid}.")
    return expected


def load_inference_policy(model_path, simulation_config):
    """Load only policy weights; no DQNAgent, replay memory, or optimizer."""
    import torch
    from dqn_agent import DQN

    architecture = validate_evaluation_contract(simulation_config)
    path = Path(model_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Trained DQN model is not a regular file: {path}")
    try:
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    except TypeError as exc:
        raise RuntimeError(
            "This PyTorch version does not support safe weights_only model loading."
        ) from exc
    except Exception as exc:
        raise ValueError(f"Could not safely load trained model {path}: {exc}") from exc
    if not isinstance(checkpoint, dict) or "model_state_dict" not in checkpoint:
        raise ValueError("Trained model file has no model_state_dict.")
    state_dict = checkpoint["model_state_dict"]
    validate_state_dict_shapes(state_dict, architecture)
    policy = DQN(
        architecture["state_size"],
        architecture["action_size"],
        tuple(architecture["hidden_layer_sizes"]),
    )
    try:
        policy.load_state_dict(state_dict, strict=True)
    except Exception as exc:
        raise ValueError(f"Trained model weights do not load into the configured DQN: {exc}") from exc
    policy.eval()
    return policy


def select_greedy_action(policy, state):
    """Select the policy argmax without exploration or training APIs."""
    import torch

    with torch.no_grad():
        state_tensor = torch.as_tensor(state, dtype=torch.float32).unsqueeze(0)
        return int(torch.argmax(policy(state_tensor), dim=1).item())


def plan_evaluation_run(output_root, dataset_id, uuid_factory=uuid.uuid4):
    """Plan a unique evaluation path without creating any files or folders."""
    if not isinstance(dataset_id, str) or not re.fullmatch(r"[0-9a-f]{64}", dataset_id):
        raise ValueError("dataset_id must be a 64-character lowercase SHA-256 identifier.")
    root = Path(output_root).expanduser().resolve()
    run_id = f"{dataset_id}_{uuid_factory().hex}"
    run_dir = root / run_id
    output_dir = run_dir / "simulation_outputs"
    if run_dir.exists() or output_dir.exists():
        raise FileExistsError(f"Evaluation run path already exists: {run_dir}")
    return run_dir, output_dir


def assert_output_isolated(run_dir, model_path, payload_path):
    """Ensure evaluation outputs cannot be placed inside protected inputs."""
    run_dir = Path(run_dir).resolve()
    protected_paths = [
        Path(model_path).expanduser().resolve().parent,
        Path(model_path).expanduser().resolve().parent.parent,
        Path(payload_path).expanduser().resolve().parent,
    ]
    for protected in protected_paths:
        if (
            run_dir == protected
            or protected in run_dir.parents
            or run_dir in protected.parents
        ):
            raise ValueError(
                f"Evaluation output path {run_dir} overlaps protected input "
                f"directory {protected}."
            )


def write_run_local_sumocfg(original_sumocfg, output_dir, additional_files):
    """Write an isolated SUMO config with resolved inputs and local logging."""
    source_path = Path(original_sumocfg).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"SUMO configuration is not a file: {source_path}")
    root = ET.parse(source_path).getroot()

    net_node = root.find("./input/net-file")
    if net_node is None or not net_node.get("value"):
        raise ValueError(f"SUMO configuration has no input/net-file: {source_path}")
    net_path = Path(net_node.get("value"))
    if not net_path.is_absolute():
        net_path = source_path.parent / net_path
    net_path = net_path.resolve()
    if not net_path.is_file():
        raise FileNotFoundError(f"SUMO network file does not exist: {net_path}")
    net_node.set("value", str(net_path))

    additional_node = root.find("./input/additional-files")
    if additional_node is None:
        raise ValueError(f"SUMO configuration has no input/additional-files: {source_path}")
    resolved_additional = []
    for item in additional_files:
        path = Path(item).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"SUMO additional file does not exist: {path}")
        resolved_additional.append(str(path))
    if not resolved_additional:
        raise ValueError("The run-local SUMO configuration requires additional files.")
    additional_node.set("value", ",".join(resolved_additional))

    gui_node = root.find("./gui_only/gui-settings-file")
    if gui_node is not None and gui_node.get("value"):
        gui_path = Path(gui_node.get("value"))
        if not gui_path.is_absolute():
            gui_path = source_path.parent / gui_path
        gui_node.set("value", str(gui_path.resolve()))

    report_node = root.find("./report")
    if report_node is None:
        report_node = ET.SubElement(root, "report")
    log_node = report_node.find("./log")
    if log_node is None:
        log_node = ET.SubElement(report_node, "log")
    log_node.set("value", str(output_dir / "sumo.log"))

    target = output_dir / "evaluation.sumocfg"
    with target.open("xb") as handle:
        ET.ElementTree(root).write(
            handle, encoding="utf-8", xml_declaration=True
        )
    return target


class EvaluationMetrics:
    """Small accumulator for policy-evaluation summary metrics."""

    def __init__(self, dataset_id, model_filename):
        self.dataset_id = dataset_id
        self.model_filename = model_filename
        self.decisions = 0
        self.vehicle_sum = 0.0
        self.speed_sum = 0.0
        self.reward_sum = 0.0
        self.action_counts = Counter()
        self.vsl_counts = Counter()
        self.duration_seconds = 0.0

    def record(self, vehicle_count, speed, reward, action, vsl):
        values = (vehicle_count, speed, reward)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("Evaluation metrics must be finite numeric values.")
        self.decisions += 1
        self.vehicle_sum += float(vehicle_count)
        self.speed_sum += float(speed)
        self.reward_sum += float(reward)
        self.action_counts[str(action)] += 1
        self.vsl_counts[str(vsl)] += 1

    def add_duration(self, seconds):
        if not math.isfinite(float(seconds)) or float(seconds) < 0:
            raise ValueError("Simulation duration must be finite and nonnegative.")
        self.duration_seconds += float(seconds)

    def to_dict(self):
        count = self.decisions
        return {
            "dataset_id": self.dataset_id,
            "model_filename": self.model_filename,
            "average_vehicle_count": self.vehicle_sum / count if count else None,
            "average_vehicle_speed": self.speed_sum / count if count else None,
            "average_reward": self.reward_sum / count if count else None,
            "action_distribution": dict(sorted(self.action_counts.items())),
            "vsl_distribution_km_h": dict(sorted(self.vsl_counts.items())),
            "evaluation_decisions": count,
            "simulation_duration_seconds": self.duration_seconds,
        }


def write_evaluation_summary(output_dir, metrics):
    """Create the summary exactly once in the unique output directory."""
    path = Path(output_dir) / "evaluation_summary.json"
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(metrics.to_dict(), handle, indent=2, allow_nan=False)
        handle.write("\n")
    return path
