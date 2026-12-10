"""Default-deny orchestration for the eight shared evaluation strategies.

Preparation runs the F7 suite preflight, creates fresh isolated empty output
roots, and builds all eight prepared-input handoffs. It does not load DQN
weights or start SUMO. Policy loading and evaluation are separate API calls,
each requiring an explicit per-invocation authorization argument.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import json
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from evaluation_suite_manifest import (
    DQN_STRATEGY_IDS,
    EXPECTED_STRATEGY_IDS,
    EvaluationSuitePlan,
    SuiteManifestError,
    SuiteManifestStore,
    SuitePreflightError,
    evaluation_suite_plan_from_manifest,
    preflight_suite,
)
from shared_evaluation_prepared_input import (
    PreparedSharedEvaluation,
    build_prepared_shared_evaluation,
    execute_prepared_shared_evaluation,
    load_verified_inference_policy,
)
from shared_sumo_evaluation_engine import EvaluationSchedule


class SuitePreparationError(RuntimeError):
    """The suite passed initial validation but a prepared handoff failed."""


class SuitePolicyVerificationDisabled(RuntimeError):
    """Raised when checkpoint loading was not explicitly authorized."""


class SuitePolicyVerificationError(RuntimeError):
    """One or more inference policies could not be verified before execution."""


class SuiteExecutionDisabled(RuntimeError):
    """Raised unless suite execution is explicitly authorized on this call."""


class SuiteExecutionError(RuntimeError):
    """A strategy failed or produced an incomplete result; later strategies stop."""


@dataclass
class PreparedEvaluationSuite:
    """Preflighted suite plus its eight unexecuted prepared handoffs."""

    plan: EvaluationSuitePlan
    manifest_store: SuiteManifestStore
    handoffs: Mapping[str, PreparedSharedEvaluation]
    policies_verified: bool = False
    execution_started: bool = False
    _verification_attempted: bool = field(default=False, repr=False)

    @property
    def suite_id(self) -> str:
        return self.manifest_store.manifest["suite_id"]

    def require_complete_handoffs(self) -> None:
        if tuple(self.handoffs) != EXPECTED_STRATEGY_IDS:
            raise SuiteManifestError(
                "Prepared suite must contain exactly eight handoffs in canonical order."
            )
        for strategy_id, prepared in self.handoffs.items():
            if not isinstance(prepared, PreparedSharedEvaluation):
                raise SuiteManifestError(
                    f"Strategy {strategy_id!r} does not contain a validated prepared handoff."
                )
            if prepared.assembly.strategy_id != strategy_id:
                raise SuiteManifestError(
                    f"Prepared handoff strategy mismatch: expected {strategy_id!r}, "
                    f"found {prepared.assembly.strategy_id!r}."
                )
            if prepared.assembly._executed:
                raise SuiteManifestError(
                    f"Prepared handoff {strategy_id!r} has already been executed."
                )


def _production_schedule(plan: EvaluationSuitePlan) -> EvaluationSchedule:
    if plan.schedule is not None:
        return plan.schedule
    return EvaluationSchedule(
        hours=24,
        step_length_seconds=plan.simulation_config["step_length"],
        decision_interval_seconds=plan.simulation_config["decision_interval_seconds"],
    )


def _strategy_plan_map(plan: EvaluationSuitePlan) -> dict[str, Any]:
    ids = tuple(entry.strategy_id for entry in plan.strategies)
    if ids != EXPECTED_STRATEGY_IDS:
        raise SuiteManifestError(
            "Orchestration requires exactly the canonical eight strategy plans."
        )
    return {entry.strategy_id: entry for entry in plan.strategies}


def _create_fresh_output_roots(plan: EvaluationSuitePlan) -> None:
    """Materialize only the already-preflighted empty paths required by builder."""
    session_base = Path(plan.session_output_base).expanduser().resolve()
    session_base.mkdir(parents=False, exist_ok=False)
    try:
        for entry in plan.strategies:
            output_root = Path(entry.output_root).expanduser().resolve()
            output_root.mkdir(parents=True, exist_ok=False)
    except BaseException:
        # These paths belong to this new suite, but leave them as evidence of a
        # failed preparation instead of cleaning or reusing a partially built run.
        raise


def prepare_evaluation_suite(
    plan: EvaluationSuitePlan,
    *,
    traffic_group_calculator: Any,
    manifest_store: SuiteManifestStore | None = None,
) -> PreparedEvaluationSuite:
    """Validate and construct all eight handoffs without loading weights/SUMO.

    The F7 preflight is completed before any output directory is created or any
    handoff is built. Prepared-input construction can instantiate session
    objects for validation, but it never calls ``SumoSession.start()``.
    """
    if not callable(getattr(traffic_group_calculator, "calculate", None)):
        raise SuiteManifestError("traffic_group_calculator must expose calculate(prepared_data, row).")
    store = manifest_store or SuiteManifestStore.create(plan)
    if store.manifest.get("suite_status") != "pending":
        raise SuiteManifestError("Suite preparation requires a newly created pending manifest.")
    strategies = _strategy_plan_map(plan)

    # F7 owns strategy, checkpoint-hash, provenance, demand, schedule, and
    # output-collision validation. No build or process path is reached on error.
    preflight_suite(plan, store)
    try:
        _create_fresh_output_roots(plan)
    except BaseException as exc:
        store.mark_handoff_failed(EXPECTED_STRATEGY_IDS[0], exc)
        raise SuitePreparationError(
            f"Could not create fresh suite output roots: {exc}"
        ) from exc

    schedule = _production_schedule(plan)
    prepared: dict[str, PreparedSharedEvaluation] = {}
    for strategy_id in EXPECTED_STRATEGY_IDS:
        entry = strategies[strategy_id]
        dqn_strategy = strategy_id in DQN_STRATEGY_IDS
        try:
            # Each strategy gets a distinct Generator initialized from the same
            # suite solver seed, preserving solver formulas while pairing the
            # stochastic ramp-flow search across controllers.
            solver_rng = np.random.default_rng(plan.ramp_flow_solver_seed)
            handoff = build_prepared_shared_evaluation(
                payload_path=plan.payload_path,
                reporting_labels_path=plan.reporting_labels_path,
                dataset_config=plan.dataset_config,
                network_config=plan.network_config,
                traffic_group_config=plan.traffic_group_config,
                simulation_config=plan.simulation_config,
                traffic_group_calculator=traffic_group_calculator,
                strategy_id=strategy_id,
                output_root=entry.output_root,
                session_output_base=plan.session_output_base,
                run_id=entry.run_id,
                project_root=plan.project_root,
                controller_registry_path=(plan.controller_registry_path if dqn_strategy else None),
                checkpoint_path=(entry.checkpoint_path if dqn_strategy else None),
                expected_checkpoint_sha256=(entry.checkpoint_sha256 if dqn_strategy else None),
                schedule=schedule,
                flow_file_override=plan.flow_file_override,
                simplex_random_source=solver_rng,
                runtime_provenance_context={
                    "suite_id": plan.suite_id,
                    "controller_id": strategy_id,
                    "controller_type": "dqn" if dqn_strategy else "fixed_vsl",
                    "checkpoint_path": None if entry.checkpoint_path is None else str(entry.checkpoint_path),
                    "checkpoint_sha256": entry.checkpoint_sha256,
                    "checkpoint_seed": entry.checkpoint_seed,
                    "effective_random_seeds": {
                        "sumo_seed": plan.simulation_config.get("random_seed"),
                        "ramp_flow_solver_seed": plan.ramp_flow_solver_seed,
                    },
                    "seed_policy": {
                        "sumo_seed_reset_each_hour": plan.sumo_seed_reset_each_hour,
                        "ramp_flow_rng_independence_policy": plan.ramp_flow_rng_independence_policy,
                        "replication_policy": plan.replication_policy,
                    },
                },
            )
            if not isinstance(handoff, PreparedSharedEvaluation):
                raise SuiteManifestError("Prepared-input builder returned an invalid handoff type.")
            if handoff.assembly.strategy_id != strategy_id:
                raise SuiteManifestError(
                    f"Prepared-input builder returned strategy {handoff.assembly.strategy_id!r} "
                    f"for requested {strategy_id!r}."
                )
            prepared[strategy_id] = handoff
            store.mark_handoff_prepared(strategy_id)
        except BaseException as exc:
            store.mark_handoff_failed(strategy_id, exc)
            raise SuitePreparationError(
                f"Prepared handoff failed for strategy {strategy_id!r}; the entire suite is blocked."
            ) from exc

    if tuple(prepared) != EXPECTED_STRATEGY_IDS:
        # Defensive invariant: never return a partially populated suite.
        raise SuitePreparationError("Suite preparation did not construct every expected strategy.")
    result = PreparedEvaluationSuite(plan, store, prepared)
    result.require_complete_handoffs()
    return result


def verify_suite_inference_policies(
    prepared_suite: PreparedEvaluationSuite,
    *,
    allow_checkpoint_loading: bool = False,
) -> PreparedEvaluationSuite:
    """Load and verify all four DQN policies before any SUMO can start.

    Ordinary preparation/dry-run never calls this function. Passing literal
    ``True`` explicitly authorizes checkpoint loading only; it does not
    authorize simulation execution.
    """
    if allow_checkpoint_loading is not True:
        raise SuitePolicyVerificationDisabled(
            "Checkpoint loading is disabled. Pass allow_checkpoint_loading=True "
            "only for a separately authorized pre-execution policy check."
        )
    prepared_suite.require_complete_handoffs()
    store = prepared_suite.manifest_store
    if prepared_suite._verification_attempted:
        raise SuiteManifestError("Policy verification may be attempted only once per prepared suite.")
    prepared_suite._verification_attempted = True
    store.start_policy_verification()
    current_strategy = EXPECTED_STRATEGY_IDS[0]
    last_dqn_strategy = next(
        strategy_id for strategy_id in EXPECTED_STRATEGY_IDS
        if strategy_id in DQN_STRATEGY_IDS
    )
    try:
        for strategy_id in EXPECTED_STRATEGY_IDS:
            current_strategy = strategy_id
            if strategy_id not in DQN_STRATEGY_IDS:
                continue
            last_dqn_strategy = strategy_id
            handoff = prepared_suite.handoffs[strategy_id]
            verified = load_verified_inference_policy(handoff)
            if verified is not handoff:
                raise SuiteManifestError(
                    f"Verified loader returned a different handoff for {strategy_id!r}."
                )
        store.finish_policy_verification()
        prepared_suite.policies_verified = True
        return prepared_suite


    except BaseException as exc:
        # Release any in-memory policy references. This does not alter files or
        # save weights, and still occurs before any simulation is authorized.
        cleanup_errors: list[str] = []
        for strategy_id in DQN_STRATEGY_IDS:
            try:
                prepared_suite.handoffs[strategy_id].assembly.controller.close()
            except BaseException as cleanup_error:
                cleanup_errors.append(f"{strategy_id}: {cleanup_error}")
        if cleanup_errors and hasattr(exc, "add_note"):
            exc.add_note(
                "Policy cleanup errors: " + "; ".join(cleanup_errors)
            )
        # A failure after the final DQN load (for example, while persisting
        # the completed transition) must still be attributed to a DQN policy.
        failed_strategy = (
            current_strategy if current_strategy in DQN_STRATEGY_IDS else last_dqn_strategy
        )
        try:
            store.fail_policy_verification(failed_strategy, exc)
        except BaseException as status_error:
            if hasattr(exc, "add_note"):
                exc.add_note(f"Could not persist policy-verification failure status: {status_error}")
        prepared_suite.policies_verified = False
        raise SuitePolicyVerificationError(
            f"Policy verification failed for {failed_strategy!r}; zero SUMO sessions may start."
        ) from exc


def prepare_evaluation_suite_from_manifest(
    manifest: Mapping[str, Any],
    *,
    suite_id: str,
    suite_root: str | Path,
    session_output_base: str | Path,
    strategy_output_roots: Mapping[str, str | Path],
    run_ids: Mapping[str, str],
    traffic_group_calculator: Any,
) -> PreparedEvaluationSuite:
    """Rebase an enriched approved manifest into a fresh runtime suite.

    The source document is an approval/preflight input, not the runtime
    manifest for the new attempt. All eight destination roots and run IDs must
    be explicit; the ordinary SuiteManifestStore and preflight then enforce
    no-overwrite, current-input hashes, approvals, and output isolation.
    """
    plan = evaluation_suite_plan_from_manifest(manifest)
    expected_ids = set(EXPECTED_STRATEGY_IDS)
    if not isinstance(strategy_output_roots, Mapping) or set(strategy_output_roots) != expected_ids:
        raise SuiteManifestError("strategy_output_roots must explicitly map all eight expected strategies.")
    if not isinstance(run_ids, Mapping) or set(run_ids) != expected_ids:
        raise SuiteManifestError("run_ids must explicitly map all eight expected strategies.")
    if not isinstance(suite_id, str) or not suite_id.strip():
        raise SuiteManifestError("A new non-empty suite_id is required for the runtime suite.")
    strategies = tuple(
        replace(
            entry,
            run_id=run_ids[entry.strategy_id],
            output_root=strategy_output_roots[entry.strategy_id],
        )
        for entry in plan.strategies
    )
    if any(not isinstance(run_id, str) or not run_id.strip() for run_id in run_ids.values()):
        raise SuiteManifestError("Every runtime run_id must be a non-empty string.")
    rebased_plan = replace(
        plan,
        suite_id=suite_id,
        suite_root=suite_root,
        session_output_base=session_output_base,
        strategies=strategies,
    )
    return prepare_evaluation_suite(
        rebased_plan,
        traffic_group_calculator=traffic_group_calculator,
    )


def _read_strategy_summary(prepared: PreparedSharedEvaluation) -> Mapping[str, Any]:
    summary_path = (
        prepared.assembly.output_root
        / "evaluation_results_v1"
        / "strategy_summary.json"
    )
    if not summary_path.is_file():
        raise SuiteManifestError(f"Strategy summary was not published: {summary_path}")
    try:
        with summary_path.open("r", encoding="utf-8") as handle:
            summary = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise SuiteManifestError(f"Could not read strategy summary {summary_path}: {exc}") from exc
    if not isinstance(summary, Mapping):
        raise SuiteManifestError(f"Strategy summary must be a JSON object: {summary_path}")
    return summary


def execute_evaluation_suite(
    prepared_suite: PreparedEvaluationSuite,
    *,
    allow_execution: bool = False,
) -> Mapping[str, Any]:
    """Execute all eight in canonical order only after explicit authorization.

    This function is a future execution path. It was not called by F8 tests or
    implementation work. On any strategy failure it records the failure and
    stops; remaining strategies retain ``not_started`` status.
    """
    if allow_execution is not True:
        raise SuiteExecutionDisabled(
            "Suite execution is disabled. Pass allow_execution=True only at the "
            "separately authorized execution invocation."
        )
    prepared_suite.require_complete_handoffs()
    prepared_suite.manifest_store.require_execution_ready()
    if not prepared_suite.policies_verified:
        raise SuiteManifestError("All four DQN policies must be verified before execution.")
    if prepared_suite.execution_started:
        raise SuiteManifestError("A prepared evaluation suite can execute only once.")
    prepared_suite.execution_started = True

    results: dict[str, Any] = {}
    for strategy_id in EXPECTED_STRATEGY_IDS:
        handoff = prepared_suite.handoffs[strategy_id]
        prepared_suite.manifest_store.mark_strategy_running(strategy_id)
        try:
            result = execute_prepared_shared_evaluation(
                handoff,
                allow_execution=True,
            )
            summary = _read_strategy_summary(handoff)
            prepared_suite.manifest_store.mark_strategy_completed(strategy_id, summary)
            results[strategy_id] = result
        except BaseException as exc:
            try:
                prepared_suite.manifest_store.mark_strategy_failed(strategy_id, exc)
            except BaseException as status_error:
                if hasattr(exc, "add_note"):
                    exc.add_note(f"Could not persist suite failure status: {status_error}")
            raise SuiteExecutionError(
                f"Strategy {strategy_id!r} failed or was incomplete; later strategies were not started."
            ) from exc

    prepared_suite.manifest_store.mark_suite_completed()
    return results


__all__ = [
    "PreparedEvaluationSuite",
    "SuiteExecutionDisabled",
    "SuiteExecutionError",
    "SuitePolicyVerificationDisabled",
    "SuitePolicyVerificationError",
    "SuitePreparationError",
    "execute_evaluation_suite",
    "prepare_evaluation_suite",
    "prepare_evaluation_suite_from_manifest",
    "verify_suite_inference_policies",
]
