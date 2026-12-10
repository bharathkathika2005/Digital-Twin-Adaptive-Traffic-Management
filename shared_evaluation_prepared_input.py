"""Safe prepared-payload and controller selection handoff for shared evaluation.

This module validates inputs and builds an unexecuted shared-evaluation
assembly. Its DQN path calls the pinned inference-only checkpoint loader only
after validating file SHA-256 and family configuration. Importing this module
does not load weights, start SUMO, create output directories, or invoke the
evaluation engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from dataset_registry import verify_prepared_dataset_source
from dqn_evaluation_controllers import (
    ADAPTER_TYPES,
    _VERIFIED_POLICY_SEAL,
    _sha256_file,
    load_evaluation_controller,
    load_evaluation_registry,
    validate_evaluation_registry,
)
from prepared_dataset_io import (
    _canonical_config_hash,
    load_prepared_dataset_with_metadata,
)
from shared_sumo_evaluation_engine import EvaluationSchedule
from shared_evaluation_assembler import (
    FIXED_STRATEGIES,
    SharedEvaluationAssembly,
    SharedEvaluationExecutionDisabled,
    build_shared_evaluation,
    run_shared_evaluation_assembly,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_CHECKPOINT_PLACEHOLDERS = {"0" * 64, "f" * 64}
_PREPARED_HANDOFF_SEAL = object()


class PreparedEvaluationInputError(ValueError):
    """Raised when prepared data or a selected strategy fails preflight."""


@dataclass(frozen=True)
class PreparedSharedEvaluation:
    """Validated assembly plus provenance; constructing this does not execute it."""

    assembly: SharedEvaluationAssembly
    metadata: Mapping[str, Any]
    payload_path: Path
    reporting_labels_path: Path | None
    controller_spec: Mapping[str, Any] | None = None
    controller_registry_path: Path | None = None
    _verification_seal: object | None = field(default=None, repr=False, compare=False)

    @property
    def executed(self) -> bool:
        return self.assembly._executed


def _effective_dataset_config(
    dataset_config: Mapping[str, Any], project_root: str | Path
) -> dict[str, Any]:
    """Resolve dataset paths with load_effective_dataset_config semantics."""
    if not isinstance(dataset_config, Mapping):
        raise PreparedEvaluationInputError("dataset_config must be a mapping.")
    effective = dict(dataset_config)
    root = Path(project_root).expanduser().resolve()
    source_value = effective.get("file_path")
    if not isinstance(source_value, str) or not source_value.strip():
        raise PreparedEvaluationInputError("dataset_config.file_path must be explicit.")
    source = Path(source_value).expanduser()
    if not source.is_absolute():
        source = root / source
    effective["file_path"] = str(source.resolve())

    labels_value = effective.get("reporting_labels_file_path")
    if isinstance(labels_value, str) and labels_value.strip():
        labels_path = Path(labels_value).expanduser()
        if not labels_path.is_absolute():
            labels_path = root / labels_path
        effective["reporting_labels_file_path"] = str(labels_path.resolve())

    # Match the established effective-config contract for Excel workbooks.
    if source.suffix.lower() == ".xlsx":
        effective.pop("detector_id_column", None)
        effective.pop("reporting_label_column", None)
        if effective.get("reporting_labels_file_path") is None:
            effective.pop("reporting_labels_file_path", None)
    return effective


def _resolve_reporting_labels_path(
    explicit_path: str | Path | None,
    effective_dataset_config: Mapping[str, Any],
) -> Path | None:
    configured_value = effective_dataset_config.get("reporting_labels_file_path")
    configured_path = None
    if isinstance(configured_value, str) and configured_value.strip():
        configured_path = Path(configured_value).expanduser().resolve()
        if not configured_path.is_file():
            raise FileNotFoundError(
                f"Configured reporting-label source is not a regular file: {configured_path}"
            )

    if explicit_path is None:
        if configured_path is not None:
            raise PreparedEvaluationInputError(
                "An explicit reporting_labels_path is required for the configured "
                "separate reporting-label source."
            )
        # Excel labels are carried in the schema-v1 payload from its timestamp sheet.
        return None

    supplied = Path(explicit_path).expanduser().resolve()
    if not supplied.is_file():
        raise FileNotFoundError(
            f"Reporting-label source is not a regular file: {supplied}"
        )
    if configured_path is None:
        raise PreparedEvaluationInputError(
            "A separate reporting_labels_path was supplied, but dataset_config "
            "does not configure a separate reporting-label source."
        )
    if supplied != configured_path:
        raise PreparedEvaluationInputError(
            "reporting_labels_path does not match dataset_config." 
            "reporting_labels_file_path."
        )
    return supplied


def _validate_payload_provenance(
    payload_path: str | Path,
    dataset_config: Mapping[str, Any],
    simulation_config: Mapping[str, Any],
    project_root: str | Path,
):
    path = Path(payload_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Prepared dataset payload is not a regular file: {path}")
    effective_dataset = _effective_dataset_config(dataset_config, project_root)
    if not isinstance(simulation_config, Mapping):
        raise PreparedEvaluationInputError("simulation_config must be a mapping.")
    records, labels, metadata = load_prepared_dataset_with_metadata(path)
    expected_hashes = {
        "dataset_config_sha256": _canonical_config_hash(
            effective_dataset, "dataset_config"
        ),
        "simulation_config_sha256": _canonical_config_hash(
            dict(simulation_config), "simulation_config"
        ),
    }
    for name, expected in expected_hashes.items():
        if metadata.get(name) != expected:
            raise PreparedEvaluationInputError(
                f"Prepared payload {name} mismatch: stored {metadata.get(name)!r}, "
                f"effective configuration {expected!r}."
            )
    identity = verify_prepared_dataset_source(
        effective_dataset, metadata.get("dataset_id")
    )
    return path, records, labels, metadata, effective_dataset, identity


def _selected_dqn_spec(
    *,
    strategy_id: str,
    controller: Any,
    controller_registry_path: str | Path,
    checkpoint_path: str | Path | None,
    expected_checkpoint_sha256: str | None,
    project_root: str | Path,
) -> dict[str, Any]:
    adapter_type = ADAPTER_TYPES.get(strategy_id)
    if adapter_type is None or not isinstance(controller, adapter_type):
        expected_name = adapter_type.__name__ if adapter_type else "a supported DQN adapter"
        raise PreparedEvaluationInputError(
            f"Strategy {strategy_id!r} requires {expected_name}; received "
            f"{type(controller).__name__}."
        )
    if getattr(controller, "family_id", None) != strategy_id:
        raise PreparedEvaluationInputError(
            f"Controller family does not match selected strategy {strategy_id!r}."
        )
    if checkpoint_path is None:
        raise PreparedEvaluationInputError(
            f"DQN strategy {strategy_id!r} requires an explicitly selected checkpoint_path."
        )
    if not isinstance(expected_checkpoint_sha256, str) or not _SHA256.fullmatch(
        expected_checkpoint_sha256
    ) or expected_checkpoint_sha256 in _CHECKPOINT_PLACEHOLDERS:
        raise PreparedEvaluationInputError(
            "DQN strategy requires an explicit non-placeholder lowercase "
            "checkpoint SHA-256 digest."
        )

    try:
        registry, _resolved_registry = load_evaluation_registry(controller_registry_path)
        family_specs = validate_evaluation_registry(registry)
    except (OSError, TypeError, ValueError) as exc:
        raise PreparedEvaluationInputError(
            f"Evaluation controller registry is invalid: {exc}"
        ) from exc
    if strategy_id not in family_specs:
        raise PreparedEvaluationInputError(
            f"Evaluation controller registry has no family {strategy_id!r}."
        )
    spec = dict(family_specs[strategy_id])

    selected_path = Path(checkpoint_path).expanduser()
    if not selected_path.is_absolute():
        selected_path = Path(project_root).expanduser().resolve() / selected_path
    selected_path = selected_path.resolve()
    if not selected_path.exists():
        raise FileNotFoundError(
            f"Selected checkpoint for family {strategy_id!r} does not exist: {selected_path}"
        )
    if not selected_path.is_file():
        raise PreparedEvaluationInputError(
            f"Selected checkpoint for family {strategy_id!r} is not a regular file: "
            f"{selected_path}"
        )

    actual_hash = _sha256_file(selected_path)
    if actual_hash != expected_checkpoint_sha256:
        raise PreparedEvaluationInputError(
            f"Checkpoint SHA-256 mismatch for family {strategy_id!r}: expected "
            f"{expected_checkpoint_sha256}, found {actual_hash}."
        )
    spec["checkpoint_path"] = str(selected_path)
    spec["checkpoint_sha256"] = expected_checkpoint_sha256
    try:
        controller.validate_spec(spec)
    except (TypeError, ValueError) as exc:
        raise PreparedEvaluationInputError(
            f"Selected checkpoint/controller contract is incompatible with "
            f"family {strategy_id!r}: {exc}"
        ) from exc
    # The assembler interprets relative paths from project_root; this absolute
    # path is deliberately retained so verification and later loading are pinned.
    return spec


def build_prepared_shared_evaluation(
    *,
    payload_path: str | Path,
    reporting_labels_path: str | Path | None,
    dataset_config: Mapping[str, Any],
    network_config: Mapping[str, Any],
    traffic_group_config: Mapping[str, Any],
    simulation_config: Mapping[str, Any],
    traffic_group_calculator: Any,
    strategy_id: str,
    output_root: str | Path,
    session_output_base: str | Path,
    run_id: str,
    project_root: str | Path,
    controller: Any | None = None,
    controller_registry_path: str | Path | None = None,
    checkpoint_path: str | Path | None = None,
    expected_checkpoint_sha256: str | None = None,
    schedule: EvaluationSchedule | None = None,
    flow_file_override: str | Path | None = None,
    **assembler_options: Any,
) -> PreparedSharedEvaluation:
    """Load, provenance-check and assemble prepared input without execution.

    Fixed-VSL controllers are constructed from ``strategy_id`` when omitted.
    DQN strategies require an explicit checkpoint path and expected file SHA-256.
    This function deliberately does not load checkpoint weights. The supplied
    DQN adapter is used as the assembler dependency after its family contract
    and explicitly selected checkpoint bytes are verified. A later, separately
    authorized inference-loading stage must inject the selected policy before
    execution.
    """
    root = Path(project_root).expanduser().resolve()
    if "controller_spec" in assembler_options:
        raise PreparedEvaluationInputError(
            "controller_spec is derived from the validated family registry and "
            "cannot be supplied or overridden by the caller."
        )
    path, records, labels, metadata, effective_dataset, _identity = (
        _validate_payload_provenance(
            payload_path,
            dataset_config,
            simulation_config,
            root,
        )
    )
    resolved_labels_path = _resolve_reporting_labels_path(
        reporting_labels_path, effective_dataset
    )

    controller_spec = None
    resolved_registry_path = None
    if strategy_id in FIXED_STRATEGIES:
        from shared_sumo_evaluation_engine import FixedVSLController

        if controller is not None and not isinstance(controller, FixedVSLController):
            raise PreparedEvaluationInputError(
                f"Fixed-VSL strategy {strategy_id!r} cannot use a DQN controller."
            )
        if checkpoint_path is not None or expected_checkpoint_sha256 is not None:
            raise PreparedEvaluationInputError(
                "Fixed-VSL strategies do not accept DQN checkpoint selections."
            )
        if controller_registry_path is not None:
            raise PreparedEvaluationInputError(
                "Fixed-VSL strategies do not need a DQN controller registry."
            )
        controller = controller or FixedVSLController(FIXED_STRATEGIES[strategy_id])
    else:
        if strategy_id not in ADAPTER_TYPES:
            raise PreparedEvaluationInputError(
                f"Unsupported evaluation strategy {strategy_id!r}."
            )
        registry_path = controller_registry_path or (
            root / "evaluation_controller_registry.json"
        )
        resolved_registry_path = Path(registry_path).expanduser().resolve()
        adapter_contract = controller or ADAPTER_TYPES[strategy_id]()
        controller_spec = _selected_dqn_spec(
            strategy_id=strategy_id,
            controller=adapter_contract,
            controller_registry_path=registry_path,
            checkpoint_path=checkpoint_path,
            expected_checkpoint_sha256=expected_checkpoint_sha256,
            project_root=root,
        )
        if getattr(adapter_contract, "_policy", None) is not None:
            raise PreparedEvaluationInputError(
                "Prepared handoff accepts only an uninitialized DQN adapter; "
                "policy weights must be loaded in a separately authorized stage."
            )
        controller = adapter_contract

    try:
        assembly = build_shared_evaluation(
            prepared_data=records,
            reporting_labels=labels,
            dataset_id=metadata["dataset_id"],
            dataset_config=effective_dataset,
            network_config=network_config,
            traffic_group_config=traffic_group_config,
            simulation_config=simulation_config,
            traffic_group_calculator=traffic_group_calculator,
            strategy_id=strategy_id,
            controller=controller,
            controller_spec=controller_spec,
            output_root=output_root,
            session_output_base=session_output_base,
            run_id=run_id,
            project_root=root,
            schedule=schedule,
            flow_file_override=flow_file_override,
            **assembler_options,
        )
    except Exception as exc:
        raise PreparedEvaluationInputError(
            f"Could not assemble prepared shared evaluation: {exc}"
        ) from exc
    return PreparedSharedEvaluation(
        assembly=assembly,
        metadata=dict(metadata),
        payload_path=path,
        reporting_labels_path=resolved_labels_path,
        controller_spec=(
            MappingProxyType(dict(controller_spec))
            if controller_spec is not None
            else None
        ),
        controller_registry_path=resolved_registry_path,
        _verification_seal=_PREPARED_HANDOFF_SEAL,
    )


def load_verified_inference_policy(
    prepared_evaluation: PreparedSharedEvaluation,
) -> PreparedSharedEvaluation:
    """Load and inject a verified DQN policy without executing its assembly.

    Fixed-VSL assemblies pass through unchanged. DQN loads require the exact
    unexecuted handoff object returned by build_prepared_shared_evaluation().
    """
    if type(prepared_evaluation) is not PreparedSharedEvaluation:
        raise PreparedEvaluationInputError(
            "Expected a PreparedSharedEvaluation returned by the prepared-input handoff."
        )
    if prepared_evaluation._verification_seal is not _PREPARED_HANDOFF_SEAL:
        raise PreparedEvaluationInputError(
            "Prepared evaluation was not issued by the validated input handoff."
        )
    assembly = prepared_evaluation.assembly
    if not isinstance(assembly, SharedEvaluationAssembly):
        raise PreparedEvaluationInputError(
            "Prepared evaluation does not contain a valid shared assembly."
        )
    if assembly._executed:
        raise PreparedEvaluationInputError(
            "Cannot load a DQN policy after the evaluation assembly has executed."
        )
    strategy_id = assembly.strategy_id
    if strategy_id in FIXED_STRATEGIES:
        if prepared_evaluation.controller_spec is not None:
            raise PreparedEvaluationInputError(
                "Fixed-VSL prepared evaluation unexpectedly contains a DQN checkpoint spec."
            )
        return prepared_evaluation
    if strategy_id not in ADAPTER_TYPES:
        raise PreparedEvaluationInputError(
            f"Unsupported prepared evaluation strategy {strategy_id!r}."
        )
    adapter_type = ADAPTER_TYPES[strategy_id]
    controller = assembly.controller
    if not isinstance(controller, adapter_type) or controller.family_id != strategy_id:
        raise PreparedEvaluationInputError(
            f"Prepared evaluation controller does not match family {strategy_id!r}."
        )
    if getattr(controller, "_policy", None) is not None:
        raise PreparedEvaluationInputError(
            f"Prepared evaluation family {strategy_id!r} already has an injected policy."
        )
    spec = prepared_evaluation.controller_spec
    if not isinstance(spec, Mapping):
        raise PreparedEvaluationInputError(
            f"Prepared evaluation family {strategy_id!r} has no verified checkpoint spec."
        )
    try:
        controller.validate_spec(spec)
    except (TypeError, ValueError) as exc:
        raise PreparedEvaluationInputError(
            f"Prepared checkpoint contract is invalid for family {strategy_id!r}: {exc}"
        ) from exc
    registry_path = prepared_evaluation.controller_registry_path
    if registry_path is None:
        raise PreparedEvaluationInputError(
            f"Prepared evaluation family {strategy_id!r} has no controller registry path."
        )
    checkpoint_path = Path(spec["checkpoint_path"]).expanduser().resolve()
    if not checkpoint_path.is_file():
        raise FileNotFoundError(
            f"Selected checkpoint for family {strategy_id!r} is not a regular file: "
            f"{checkpoint_path}"
        )
    expected_hash = spec["checkpoint_sha256"]
    if (
        not isinstance(expected_hash, str)
        or not _SHA256.fullmatch(expected_hash)
        or expected_hash in _CHECKPOINT_PLACEHOLDERS
    ):
        raise PreparedEvaluationInputError(
            f"Prepared checkpoint hash for family {strategy_id!r} is missing or invalid."
        )

    try:
        loaded_controller = load_evaluation_controller(
            registry_path,
            strategy_id,
            checkpoint_path=checkpoint_path,
            checkpoint_sha256=expected_hash,
            adapter=controller,
        )
    except Exception as exc:
        raise PreparedEvaluationInputError(
            f"Could not load verified inference policy for family {strategy_id!r}: {exc}"
        ) from exc
    if loaded_controller is not controller:
        raise PreparedEvaluationInputError(
            f"Checkpoint loader returned a different adapter for family {strategy_id!r}."
        )
    if (
        getattr(controller, "_loaded_checkpoint_path", None) != str(checkpoint_path)
        or getattr(controller, "_loaded_checkpoint_sha256", None) != expected_hash
        or getattr(controller, "_verified_policy_seal", None) is not _VERIFIED_POLICY_SEAL
        or controller.epsilon != 0.0
    ):
        raise PreparedEvaluationInputError(
            f"Loaded policy for family {strategy_id!r} failed inference provenance checks."
        )
    return prepared_evaluation


def _validate_execution_selection(
    prepared_evaluation: PreparedSharedEvaluation,
    *,
    require_loaded_policy: bool,
) -> None:
    """Validate mutable assembly selections against the sealed handoff contract."""
    assembly = prepared_evaluation.assembly
    strategy_id = assembly.strategy_id
    if strategy_id in FIXED_STRATEGIES:
        if prepared_evaluation.controller_spec is not None:
            raise PreparedEvaluationInputError(
                "Fixed-VSL evaluation cannot carry a DQN checkpoint selection."
            )
        from shared_sumo_evaluation_engine import FixedVSLController

        controller = assembly.controller
        expected_speed = FIXED_STRATEGIES[strategy_id]
        if (
            not isinstance(controller, FixedVSLController)
            or controller.fixed_vsl_kmh != expected_speed
        ):
            raise PreparedEvaluationInputError(
                f"Fixed-VSL strategy {strategy_id!r} has an inconsistent controller."
            )
        return
    adapter_type = ADAPTER_TYPES.get(strategy_id)
    if adapter_type is None:
        raise PreparedEvaluationInputError(
            f"Unsupported prepared evaluation strategy {strategy_id!r}."
        )
    controller = assembly.controller
    if not isinstance(controller, adapter_type) or controller.family_id != strategy_id:
        raise PreparedEvaluationInputError(
            f"Prepared evaluation controller does not match strategy {strategy_id!r}."
        )
    spec = prepared_evaluation.controller_spec
    if not isinstance(spec, Mapping):
        raise PreparedEvaluationInputError(
            f"Prepared evaluation strategy {strategy_id!r} has no checkpoint selection."
        )
    try:
        controller.validate_spec(spec)
    except (TypeError, ValueError) as exc:
        raise PreparedEvaluationInputError(
            f"Prepared evaluation controller contract is invalid: {exc}"
        ) from exc
    if require_loaded_policy:
        expected_path = str(Path(spec["checkpoint_path"]).expanduser().resolve())
        if (
            getattr(controller, "_policy", None) is None
            or getattr(controller, "_loaded_checkpoint_path", None) != expected_path
            or getattr(controller, "_loaded_checkpoint_sha256", None)
            != spec["checkpoint_sha256"]
            or getattr(controller, "_verified_policy_seal", None)
            is not _VERIFIED_POLICY_SEAL
            or getattr(controller, "epsilon", None) != 0.0
        ):
            raise PreparedEvaluationInputError(
                f"Strategy {strategy_id!r} has not received its verified inference policy."
            )
    elif getattr(controller, "_policy", None) is not None and (
        getattr(controller, "_verified_policy_seal", None) is not _VERIFIED_POLICY_SEAL
    ):
        raise PreparedEvaluationInputError(
            f"Strategy {strategy_id!r} has an unverified injected policy."
        )


def execute_prepared_shared_evaluation(
    prepared_evaluation: PreparedSharedEvaluation,
    *,
    allow_execution: bool = False,
) -> Any:
    """Execute a validated assembly only after explicit caller authorization.

    Preparation is performed with build_prepared_shared_evaluation(). DQN users
    then call load_verified_inference_policy(); fixed-VSL users skip that step.
    Dry-run calls leave the assembly, filesystem, checkpoint loader, and SUMO
    untouched. Set allow_execution=True only from an explicitly authorized
    execution caller; the existing assembler execution gate owns lifecycle and
    output publication.
    """
    if type(prepared_evaluation) is not PreparedSharedEvaluation:
        raise PreparedEvaluationInputError(
            "Expected a PreparedSharedEvaluation returned by the prepared-input handoff."
        )
    if prepared_evaluation._verification_seal is not _PREPARED_HANDOFF_SEAL:
        raise PreparedEvaluationInputError(
            "Prepared evaluation was not issued by the validated input handoff."
        )
    assembly = prepared_evaluation.assembly
    if not isinstance(assembly, SharedEvaluationAssembly):
        raise PreparedEvaluationInputError(
            "Prepared evaluation does not contain a valid shared assembly."
        )
    if assembly._executed:
        raise RuntimeError("A prepared shared evaluation can be executed only once.")
    _validate_execution_selection(
        prepared_evaluation, require_loaded_policy=allow_execution is True
    )
    if allow_execution is not True:
        raise SharedEvaluationExecutionDisabled(
            "Prepared shared evaluation is in dry-run mode. Pass "
            "allow_execution=True only from a separately authorized execution caller."
        )
    return run_shared_evaluation_assembly(assembly, allow_execution=True)


def sha256_file(path: str | Path) -> str:
    """Return the actual SHA-256 of a selected checkpoint file without loading it."""
    return _sha256_file(Path(path).expanduser().resolve())

