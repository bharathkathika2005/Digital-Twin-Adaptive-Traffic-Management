"""Inference-only controller contracts for the four DT-GM DQN families.

This module deliberately does not load checkpoints or construct any of the
training-oriented DQNAgent classes. A caller injects a policy/network object
after its own authorized preflight and checkpoint validation.
"""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
import hashlib
import json
import math
from numbers import Real
from pathlib import Path
import re
from typing import Any, Mapping, Protocol, Sequence


VSL_ACTIONS_KMH = (60, 80, 100, 120)
DECISION_INTERVAL_SECONDS = 60
REQUIRED_CHECKPOINT_KEYS = {
    "model_state_dict",
    "target_model_state_dict",
    "optimizer_state_dict",
    "epsilon",
    "train_steps",
}
OPTIONAL_CHECKPOINT_KEYS = {"buffer_size"}
_VERIFIED_POLICY_SEAL = object()


@dataclass(frozen=True)
class TrafficObservation:
    """Traffic measurements available at one controller decision boundary."""

    vehicle_count: float
    mean_speed_kmh: float
    occupancy_raw: float
    average_halting: float
    maximum_halting: float

    def validated_values(self) -> tuple[float, float, float, float, float]:
        values = (
            self.vehicle_count,
            self.mean_speed_kmh,
            self.occupancy_raw,
            self.average_halting,
            self.maximum_halting,
        )
        names = (
            "vehicle_count", "mean_speed_kmh", "occupancy_raw",
            "average_halting", "maximum_halting",
        )
        converted = []
        for name, value in zip(names, values):
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"Observation field {name} must be numeric.")
            numeric = float(value)
            if not math.isfinite(numeric):
                raise ValueError(f"Observation field {name} must be finite.")
            if numeric < 0:
                raise ValueError(f"Observation field {name} cannot be negative.")
            converted.append(numeric)
        return tuple(converted)


@dataclass
class EvaluationTransitionContext:
    """Previous-decision context kept separate from current traffic data."""

    previous_state: tuple[float, ...] | None = None
    previous_selected_action: int | None = None
    previously_applied_vsl_kmh: float | None = None
    previous_mean_speed_kmh: float | None = None
    previous_rewarded_vsl_kmh: float | None = None
    previous_demand_row_index: int | None = None


class EvaluationController(Protocol):
    """Small inference contract; rewards and training are outside this API."""

    family_id: str

    def validate_spec(self, spec: Mapping[str, Any]) -> None: ...

    def build_state(self, observation: TrafficObservation) -> tuple[float, ...]: ...

    def select_action(self, state: Sequence[float]) -> int: ...

    def close(self) -> None: ...


class _BaseDQNAdapter:
    family_id = ""
    algorithm_id = ""
    state_features: tuple[tuple[str, float], ...] = ()
    hidden_layers: tuple[int, ...] = ()
    reward_contract_id = ""
    state_size = 0

    def __init__(self, policy: Any | None = None):
        self._policy = None
        # Greedy evaluation never explores; this is informational and is not
        # consulted to select actions.
        self.epsilon = 0.0
        self._loaded_checkpoint_path: str | None = None
        self._loaded_checkpoint_sha256: str | None = None
        self._verified_policy_seal = None
        if policy is not None:
            self.inject_policy(policy)

    def validate_spec(self, spec: Mapping[str, Any]) -> None:
        """Check registry semantics against this adapter, not tensor size alone."""
        if not isinstance(spec, Mapping):
            raise ValueError(f"Controller spec for {self.family_id} must be an object.")
        if spec.get("family_id") != self.family_id:
            raise ValueError(
                f"Expected family_id {self.family_id!r}; found {spec.get('family_id')!r}."
            )
        expected_architecture = {
            "input_size": self.state_size,
            "hidden_layers": list(self.hidden_layers),
            "output_size": len(VSL_ACTIONS_KMH),
        }
        expected_features = [
            {"name": name, "divisor": divisor, "upper_clip": 1.0}
            for name, divisor in self.state_features
        ]
        expected_values = {
            "algorithm_id": self.algorithm_id,
            "architecture": expected_architecture,
            "state_features": expected_features,
            "actions_kmh": list(VSL_ACTIONS_KMH),
            "reward_contract_id": self.reward_contract_id,
            "decision_interval_seconds": DECISION_INTERVAL_SECONDS,
        }
        for field, expected in expected_values.items():
            if spec.get(field) != expected:
                raise ValueError(
                    f"Controller {self.family_id!r} has invalid {field}: "
                    f"expected {expected!r}, found {spec.get(field)!r}."
                )
        if "checkpoint_path" not in spec:
            raise ValueError(
                f"Controller {self.family_id!r} must declare checkpoint_path explicitly."
            )
        checkpoint_path = spec["checkpoint_path"]
        if checkpoint_path is not None and (
            not isinstance(checkpoint_path, str) or not checkpoint_path.strip()
        ):
            raise ValueError(
                f"Controller {self.family_id!r} checkpoint_path must be a non-empty "
                "path or null when no checkpoint has been explicitly selected."
            )
        if "checkpoint_sha256" not in spec:
            raise ValueError(
                f"Controller {self.family_id!r} must declare checkpoint_sha256 explicitly."
            )
        checkpoint_sha256 = spec["checkpoint_sha256"]
        if checkpoint_path is None and checkpoint_sha256 is not None:
            raise ValueError(
                f"Controller {self.family_id!r} cannot declare checkpoint_sha256 "
                "without an explicitly selected checkpoint_path."
            )
        if checkpoint_path is not None and (
            not isinstance(checkpoint_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", checkpoint_sha256)
        ):
            raise ValueError(
                f"Controller {self.family_id!r} requires a lowercase SHA-256 "
                "checkpoint_sha256 when checkpoint_path is configured."
            )

    def build_state(self, observation: TrafficObservation) -> tuple[float, ...]:
        values = observation.validated_values()
        raw = dict(zip(
            ("vehicle_count", "mean_speed_kmh", "occupancy_raw",
             "average_halting", "maximum_halting"),
            values,
        ))
        state = tuple(
            min(raw[name] / divisor, 1.0)
            for name, divisor in self.state_features
        )
        if len(state) != self.state_size or not all(math.isfinite(x) for x in state):
            raise ValueError(f"Built state for {self.family_id} is invalid.")
        return state

    def inject_policy(self, policy: Any) -> None:
        if not callable(policy):
            raise ValueError("Injected policy must be callable.")
        eval_method = getattr(policy, "eval", None)
        if callable(eval_method):
            eval_method()
        parameters = getattr(policy, "parameters", None)
        if callable(parameters):
            for parameter in parameters():
                requires_grad = getattr(parameter, "requires_grad_", None)
                if callable(requires_grad):
                    requires_grad(False)
        self._policy = policy

    def build_policy_network(self):
        """Construct this family's policy-only MLP without a training agent."""
        import torch

        state_size = self.state_size
        hidden_layers = self.hidden_layers
        action_size = len(VSL_ACTIONS_KMH)

        class PolicyNetwork(torch.nn.Module):
            def __init__(self):
                super().__init__()
                layers = []
                previous_size = state_size
                for hidden_size in hidden_layers:
                    layers.extend((
                        torch.nn.Linear(previous_size, hidden_size),
                        torch.nn.ReLU(),
                    ))
                    previous_size = hidden_size
                layers.append(torch.nn.Linear(previous_size, action_size))
                self.network = torch.nn.Sequential(*layers)

            def forward(self, inputs):
                return self.network(inputs)

        return PolicyNetwork()

    @staticmethod
    def action_to_vsl(action_index: int) -> int:
        if isinstance(action_index, bool) or not isinstance(action_index, int):
            raise ValueError("Action index must be an integer.")
        if action_index < 0 or action_index >= len(VSL_ACTIONS_KMH):
            raise ValueError(
                f"Action index {action_index} is outside 0..{len(VSL_ACTIONS_KMH) - 1}."
            )
        return VSL_ACTIONS_KMH[action_index]

    def select_action(self, state: Sequence[float]) -> int:
        """Return deterministic argmax; never calls a training API."""
        if self._policy is None:
            raise RuntimeError(f"No policy has been injected for {self.family_id}.")
        if isinstance(state, (str, bytes)) or not isinstance(state, Sequence):
            raise ValueError("State must be a numeric sequence.")
        if len(state) != self.state_size:
            raise ValueError(
                f"{self.family_id} requires {self.state_size} state values; "
                f"received {len(state)}."
            )
        clean_state = []
        for index, value in enumerate(state):
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError(f"State value {index} must be numeric.")
            numeric = float(value)
            if not math.isfinite(numeric):
                raise ValueError(f"State value {index} must be finite.")
            clean_state.append(numeric)

        policy = self._policy
        torch = None
        try:
            import torch as torch_module
            if isinstance(policy, torch_module.nn.Module):
                torch = torch_module
        except ImportError:
            pass

        if torch is not None:
            inference_context = getattr(torch, "inference_mode", torch.no_grad)
            context = inference_context()
            policy_input = torch.as_tensor(
                clean_state, dtype=torch.float32
            ).unsqueeze(0)
        else:
            # Callable test/custom policies may provide their own inference
            # context; otherwise they receive an immutable plain tuple.
            inference_context = getattr(policy, "inference_mode", None)
            context = inference_context() if callable(inference_context) else nullcontext()
            policy_input = tuple(clean_state)

        with context:
            output = policy(policy_input)
        scores = _scores_from_policy_output(output)
        if len(scores) != len(VSL_ACTIONS_KMH):
            raise ValueError(
                f"Policy must return {len(VSL_ACTIONS_KMH)} action scores; "
                f"received {len(scores)}."
            )
        if not all(math.isfinite(value) for value in scores):
            raise ValueError("Policy action scores must be finite numeric values.")
        action_index = max(range(len(scores)), key=scores.__getitem__)
        self.action_to_vsl(action_index)
        return action_index

    def action_index_to_vsl(self, action_index: int) -> int:
        return self.action_to_vsl(action_index)

    def close(self) -> None:
        """Release the injected policy reference; no checkpoint is saved."""
        self._policy = None


def _scores_from_policy_output(output: Any) -> list[float]:
    if hasattr(output, "detach"):
        output = output.detach()
    if hasattr(output, "cpu"):
        output = output.cpu()
    if hasattr(output, "tolist"):
        output = output.tolist()
    if not isinstance(output, (list, tuple)):
        raise ValueError("Policy output must be a one-dimensional score vector.")
    if len(output) == 1 and isinstance(output[0], (list, tuple)):
        output = output[0]
    if not output or any(isinstance(item, (list, tuple)) for item in output):
        raise ValueError("Policy output must contain one action-score vector.")
    scores = []
    for index, value in enumerate(output):
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError(f"Policy score {index} must be numeric.")
        numeric = float(value)
        if not math.isfinite(numeric):
            raise ValueError(f"Policy score {index} must be finite.")
        scores.append(numeric)
    return scores


class OriginalDQNAdapter(_BaseDQNAdapter):
    family_id = "original"
    algorithm_id = "DQN"
    state_features = (("vehicle_count", 10.0), ("mean_speed_kmh", 120.0))
    hidden_layers = (32, 32)
    reward_contract_id = "reward_v2"
    state_size = 2


class ImprovedDQNAdapter(_BaseDQNAdapter):
    family_id = "improved"
    algorithm_id = "DoubleDQN"
    state_features = (
        ("vehicle_count", 10.0), ("mean_speed_kmh", 120.0),
        ("occupancy_raw", 100.0), ("average_halting", 10.0),
    )
    hidden_layers = (64, 64)
    reward_contract_id = "reward_v2"
    state_size = 4


class StabilityAwareDQNAdapter(_BaseDQNAdapter):
    family_id = "stability_aware"
    algorithm_id = "DoubleDQN"
    state_features = (
        ("vehicle_count", 10.0), ("mean_speed_kmh", 120.0),
        ("occupancy_raw", 100.0), ("average_halting", 10.0),
    )
    hidden_layers = (64, 64)
    reward_contract_id = "stability_aware"
    state_size = 4


class AdaptiveCongestionDQNAdapter(_BaseDQNAdapter):
    family_id = "adaptive_congestion"
    algorithm_id = "DoubleDQN"
    state_features = (
        ("vehicle_count", 23.0), ("mean_speed_kmh", 120.0),
        ("occupancy_raw", 0.1391), ("maximum_halting", 10.0),
    )
    hidden_layers = (64, 64)
    reward_contract_id = "stability_aware"
    state_size = 4


ADAPTER_TYPES = {
    "original": OriginalDQNAdapter,
    "improved": ImprovedDQNAdapter,
    "stability_aware": StabilityAwareDQNAdapter,
    "adaptive_congestion": AdaptiveCongestionDQNAdapter,
}


def validate_evaluation_registry(registry: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """Validate all four distinct family entries without selecting a checkpoint."""
    if not isinstance(registry, Mapping) or registry.get("schema_version") != 1:
        raise ValueError("Evaluation controller registry schema_version must be 1.")
    entries = registry.get("families")
    if not isinstance(entries, list):
        raise ValueError("Evaluation controller registry families must be a list.")
    validated: dict[str, Mapping[str, Any]] = {}
    for spec in entries:
        if not isinstance(spec, Mapping):
            raise ValueError("Each evaluation family entry must be an object.")
        family_id = spec.get("family_id")
        if not isinstance(family_id, str):
            raise ValueError(f"Evaluation family_id must be a string; found {family_id!r}.")
        adapter_type = ADAPTER_TYPES.get(family_id)
        if adapter_type is None:
            raise ValueError(f"Unknown evaluation controller family: {family_id!r}.")
        if family_id in validated:
            raise ValueError(f"Duplicate evaluation controller family: {family_id!r}.")
        adapter_type().validate_spec(spec)
        validated[family_id] = spec
    missing = sorted(set(ADAPTER_TYPES) - set(validated))
    if missing:
        raise ValueError(f"Evaluation controller registry is missing families: {missing}.")
    return validated


def load_evaluation_registry(registry_path: str | Path) -> tuple[dict[str, Any], Path]:
    """Read and validate registry JSON; this never reads checkpoint contents."""
    path = Path(registry_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Evaluation controller registry is not a file: {path}")
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            registry = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read evaluation controller registry {path}: {exc}") from exc
    validate_evaluation_registry(registry)
    return registry, path


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise ValueError(f"Could not read checkpoint file {path}: {exc}") from exc
    return digest.hexdigest()


def _validate_checkpoint_state_dict(policy, state_dict, family_id: str) -> None:
    from collections.abc import Mapping as MappingABC

    if not isinstance(state_dict, MappingABC):
        raise ValueError(
            f"Checkpoint for family {family_id!r} model_state_dict must be a mapping."
        )
    expected = policy.state_dict()
    expected_keys = set(expected)
    actual_keys = set(state_dict)
    if actual_keys != expected_keys:
        raise ValueError(
            f"Checkpoint keys for family {family_id!r} do not match its policy network; "
            f"missing={sorted(expected_keys - actual_keys)}, "
            f"unexpected={sorted(actual_keys - expected_keys)}."
        )
    invalid_shapes = {}
    for name, expected_tensor in expected.items():
        candidate = state_dict[name]
        shape = tuple(candidate.shape) if hasattr(candidate, "shape") else None
        expected_shape = tuple(expected_tensor.shape)
        if shape != expected_shape:
            invalid_shapes[name] = {"expected": expected_shape, "actual": shape}
    if invalid_shapes:
        raise ValueError(
            f"Checkpoint tensor dimensions for family {family_id!r} are incompatible: "
            f"{invalid_shapes}."
        )


def load_evaluation_controller(
    registry_path: str | Path,
    family_id: str,
    *,
    checkpoint_path: str | Path | None = None,
    checkpoint_sha256: str | None = None,
    adapter: EvaluationController | None = None,
) -> EvaluationController:
    """Load one pinned policy network and inject it into its family adapter.

    The family contract comes from the registry. A checkpoint can be pinned in
    the registry or explicitly selected with both ``checkpoint_path`` and
    ``checkpoint_sha256``; explicit selections are not written to the registry.
    Relative registry paths resolve from the registry directory; explicit
    relative paths resolve from the current directory. Only the model_state_dict
    field is loaded; target-network and optimizer metadata are ignored.
    """
    registry, resolved_registry_path = load_evaluation_registry(registry_path)
    specs = validate_evaluation_registry(registry)
    if not isinstance(family_id, str):
        raise ValueError(f"Evaluation controller family_id must be a string; found {family_id!r}.")
    adapter_type = ADAPTER_TYPES.get(family_id)
    if adapter_type is None:
        raise ValueError(f"Unknown evaluation controller family: {family_id!r}.")
    spec = specs[family_id]
    if (checkpoint_path is None) != (checkpoint_sha256 is None):
        raise ValueError(
            "Explicit checkpoint selection requires both checkpoint_path and "
            "checkpoint_sha256."
        )
    if checkpoint_path is not None:
        if not isinstance(checkpoint_sha256, str) or not re.fullmatch(
            r"[0-9a-f]{64}", checkpoint_sha256
        ) or checkpoint_sha256 in {"0" * 64, "f" * 64}:
            raise ValueError(
                "Explicit checkpoint_sha256 must be a non-placeholder lowercase "
                "SHA-256 digest."
            )
        spec = dict(spec)
        spec["checkpoint_path"] = str(checkpoint_path)
        spec["checkpoint_sha256"] = checkpoint_sha256
    configured_path = spec.get("checkpoint_path")
    if configured_path is None:
        raise ValueError(
            f"Controller family {family_id!r} needs an explicitly selected "
            "checkpoint_path before loading."
        )
    expected_sha256 = spec["checkpoint_sha256"]
    checkpoint_path = Path(configured_path).expanduser()
    if not checkpoint_path.is_absolute():
        checkpoint_path = resolved_registry_path.parent / checkpoint_path
    checkpoint_path = checkpoint_path.resolve()
    if not checkpoint_path.exists():
        raise FileNotFoundError(
            f"Checkpoint for family {family_id!r} does not exist: {checkpoint_path}"
        )
    if not checkpoint_path.is_file():
        raise ValueError(
            f"Checkpoint for family {family_id!r} is not a regular file: {checkpoint_path}"
        )
    actual_sha256 = _sha256_file(checkpoint_path)
    if actual_sha256 != expected_sha256:
        raise ValueError(
            f"Checkpoint SHA-256 mismatch for family {family_id!r}: expected "
            f"{expected_sha256}, found {actual_sha256}."
        )

    if adapter is None:
        adapter = adapter_type()
    elif not isinstance(adapter, adapter_type) or getattr(adapter, "family_id", None) != family_id:
        raise ValueError(
            f"Injected adapter does not match checkpoint family {family_id!r}."
        )
    if getattr(adapter, "_policy", None) is not None:
        raise ValueError(
            f"Injected adapter for family {family_id!r} already has a policy."
        )
    adapter.validate_spec(spec)
    policy = adapter.build_policy_network()
    import torch

    try:
        # Hash and deserialize through the same open file handle. This both
        # rechecks immediately before loading and avoids validating one path
        # target then deserializing a different target after path replacement.
        with checkpoint_path.open("rb") as checkpoint_file:
            final_digest = hashlib.sha256()
            for chunk in iter(lambda: checkpoint_file.read(1024 * 1024), b""):
                final_digest.update(chunk)
            final_sha256 = final_digest.hexdigest()
            if final_sha256 != expected_sha256:
                raise ValueError(
                    f"Checkpoint SHA-256 mismatch for family {family_id!r} "
                    f"immediately before loading: expected {expected_sha256}, "
                    f"found {final_sha256}."
                )
            checkpoint_file.seek(0)
            checkpoint = torch.load(
                checkpoint_file, map_location="cpu", weights_only=True
            )
    except ValueError:
        raise
    except TypeError as exc:
        raise RuntimeError(
            "This PyTorch version does not support safe weights_only checkpoint loading."
        ) from exc
    except Exception as exc:
        raise ValueError(
            f"Could not safely load checkpoint for family {family_id!r} "
            f"from {checkpoint_path}: {exc}"
        ) from exc

    from collections.abc import Mapping as MappingABC
    if not isinstance(checkpoint, MappingABC):
        raise ValueError(
            f"Checkpoint for family {family_id!r} must use the source-verified "
            "training checkpoint mapping."
        )
    checkpoint_keys = set(checkpoint)
    missing_wrapper_keys = REQUIRED_CHECKPOINT_KEYS - checkpoint_keys
    unexpected_wrapper_keys = checkpoint_keys - REQUIRED_CHECKPOINT_KEYS - OPTIONAL_CHECKPOINT_KEYS
    if missing_wrapper_keys or unexpected_wrapper_keys:
        raise ValueError(
            f"Checkpoint wrapper for family {family_id!r} has unsupported fields; "
            f"missing={sorted(missing_wrapper_keys)}, "
            f"unexpected={sorted(unexpected_wrapper_keys)}."
        )
    state_dict = checkpoint["model_state_dict"]
    _validate_checkpoint_state_dict(policy, state_dict, family_id)
    try:
        policy.load_state_dict(state_dict, strict=True)
    except Exception as exc:
        raise ValueError(
            f"Could not strictly load checkpoint for family {family_id!r}: {exc}"
        ) from exc
    policy.eval()
    adapter.inject_policy(policy)
    adapter._loaded_checkpoint_path = str(checkpoint_path)
    adapter._loaded_checkpoint_sha256 = actual_sha256
    adapter._verified_policy_seal = _VERIFIED_POLICY_SEAL
    return adapter
