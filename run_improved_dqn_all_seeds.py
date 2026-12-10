"""Resume-safe Improved DQN multi-seed runner for the Geneva Motorway SUMO project.

Place this file in the Scenario-II project folder and run:
    python .\\run_improved_dqn_all_seeds.py

Behavior:
- Uses training seeds 21, 42, and 123; SUMO seed remains unchanged in the
  individual training/evaluation scripts (expected: 28815).
- Skips a seed's training only when its model exists AND its training CSV has
  at least EXPECTED_RECORDS data rows.
- Skips evaluation only when its evaluation CSV has at least EXPECTED_RECORDS
  data rows.
- If training is complete but evaluation is incomplete, it backs up the
  partial evaluation CSV and runs evaluation only.
- If a training run appears interrupted (partial log/checkpoint), it stops
  rather than silently overwriting potentially useful progress.
- Creates a missing seed-specific script from an existing seed-specific
  template, changing the DQN seed and seed-specific file names without
  changing SUMO_SEED.
"""

from __future__ import annotations

import csv
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


# --------------------------- USER CONFIGURATION ---------------------------
SEEDS = [21, 42, 123]
EXPECTED_RECORDS = 1392  # 24 SUMO sessions x 58 logged decision records
EXPECTED_SUMO_SEED = 28815  # Informational; this runner does not modify it.

TRAINING_SCRIPT_PATTERN = "DT_GM_DQN_improved_training_seed{seed}.py"
EVALUATION_SCRIPT_PATTERN = "DT_GM_DQN_improved_evaluation_seed{seed}.py"
MODEL_PATTERN = "dqn_vsl_improved_model_seed{seed}.pth"
CHECKPOINT_PATTERN = "dqn_vsl_improved_checkpoint_seed{seed}.pth"
TRAINING_LOG_PATTERN = "dqn_training_log_improved_seed{seed}.csv"
EVALUATION_LOG_PATTERN = "dqn_evaluation_improved_seed{seed}_log.csv"
# -------------------------------------------------------------------------


PROJECT_DIR = Path(__file__).resolve().parent


def say(message: str = "") -> None:
    print(message, flush=True)


def data_row_count(csv_path: Path) -> int:
    """Return CSV data-row count, excluding the header; return 0 if unusable."""
    if not csv_path.is_file() or csv_path.stat().st_size == 0:
        return 0
    try:
        with csv_path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            try:
                next(reader)  # header
            except StopIteration:
                return 0
            return sum(1 for row in reader if row and any(cell.strip() for cell in row))
    except (OSError, UnicodeError, csv.Error) as exc:
        say(f"WARNING: Could not read {csv_path.name}: {exc}")
        return 0


def file_is_valid(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 1024


def training_artifacts(seed: int) -> tuple[Path, Path, Path, Path]:
    return (
        PROJECT_DIR / MODEL_PATTERN.format(seed=seed),
        PROJECT_DIR / CHECKPOINT_PATTERN.format(seed=seed),
        PROJECT_DIR / TRAINING_LOG_PATTERN.format(seed=seed),
        PROJECT_DIR / TRAINING_SCRIPT_PATTERN.format(seed=seed),
    )


def evaluation_artifacts(seed: int) -> tuple[Path, Path]:
    return (
        PROJECT_DIR / EVALUATION_LOG_PATTERN.format(seed=seed),
        PROJECT_DIR / EVALUATION_SCRIPT_PATTERN.format(seed=seed),
    )


def training_is_complete(seed: int) -> bool:
    model, _checkpoint, log, _script = training_artifacts(seed)
    return file_is_valid(model) and data_row_count(log) >= EXPECTED_RECORDS


def evaluation_is_complete(seed: int) -> bool:
    log, _script = evaluation_artifacts(seed)
    return data_row_count(log) >= EXPECTED_RECORDS


def retarget_script(source_text: str, seed: int) -> str:
    """Change seed-specific identifiers while deliberately preserving SUMO_SEED."""
    updated = re.sub(
        r"(?i)seed[_-]?(21|42|123)",
        f"seed{seed}",
        source_text,
    )

    # Replace common DQN/random seed assignments, but never SUMO_SEED.
    assignment_names = r"(?:SEED|TRAINING_SEED|DQN_SEED|RANDOM_SEED)"
    updated = re.sub(
        rf"(?im)^(\s*{assignment_names}\s*=\s*)\d+(\s*(?:#.*)?)$",
        rf"\g<1>{seed}\g<2>",
        updated,
    )
    return updated


def make_seed_script_if_missing(seed: int, kind: str) -> Path:
    """Create a per-seed script from an existing per-seed template if needed."""
    if kind == "training":
        target = PROJECT_DIR / TRAINING_SCRIPT_PATTERN.format(seed=seed)
        pattern = TRAINING_SCRIPT_PATTERN
    elif kind == "evaluation":
        target = PROJECT_DIR / EVALUATION_SCRIPT_PATTERN.format(seed=seed)
        pattern = EVALUATION_SCRIPT_PATTERN
    else:
        raise ValueError(f"Unknown script kind: {kind}")

    if target.is_file():
        return target

    # Prefer the canonical Seed 42 template; fall back to Seed 21, then any
    # available seed-specific script. No script is generated from a log file.
    template = None
    for candidate_seed in (42, 21, 123):
        candidate = PROJECT_DIR / pattern.format(seed=candidate_seed)
        if candidate.is_file() and candidate != target:
            template = candidate
            break

    if template is None:
        raise FileNotFoundError(
            f"Cannot create {target.name}: no existing {kind} template was found."
        )

    source = template.read_text(encoding="utf-8-sig")
    target.write_text(retarget_script(source, seed), encoding="utf-8")
    say(f"Created {target.name} from {template.name} for seed {seed}.")
    return target


def run_script(script: Path, label: str) -> None:
    if not script.is_file():
        raise FileNotFoundError(f"Required script not found: {script.name}")
    say(f"\n>>> {label}")
    say(f">>> Running: {script.name}")
    subprocess.run([sys.executable, str(script)], cwd=str(PROJECT_DIR), check=True)


def backup_partial_evaluation(log_path: Path, seed: int) -> None:
    if not log_path.exists():
        return
    rows = data_row_count(log_path)
    if rows >= EXPECTED_RECORDS:
        return
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = log_path.with_name(
        f"{log_path.stem}_partial_backup_seed{seed}_{timestamp}{log_path.suffix}"
    )
    shutil.copy2(log_path, backup)
    # The evaluation script creates a fresh output CSV. Keep the partial data
    # in the backup, and remove the incomplete active file to avoid appending.
    log_path.unlink()
    say(f"Backed up {rows} partial evaluation records to {backup.name}.")


def handle_seed(seed: int) -> None:
    say("\n" + "=" * 72)
    say(f"IMPROVED DQN — SEED {seed}")
    say("=" * 72)

    model, checkpoint, training_log, _ = training_artifacts(seed)
    eval_log, _ = evaluation_artifacts(seed)

    train_rows = data_row_count(training_log)
    eval_rows = data_row_count(eval_log)

    # Training stage
    if training_is_complete(seed):
        say(
            f"TRAINING: COMPLETE — model found and {train_rows}/{EXPECTED_RECORDS} "
            "training records found. Skipping training."
        )
    else:
        if train_rows > 0 or checkpoint.exists() or model.exists():
            raise RuntimeError(
                f"Seed {seed} training is not verifiably complete. Found "
                f"{train_rows} training records; model={model.exists()}, "
                f"checkpoint={checkpoint.exists()}.\n"
                "To protect existing progress, the runner will not overwrite or "
                "restart this training automatically. Check its checkpoint/log first."
            )

        say("TRAINING: NOT STARTED — starting a fresh training run.")
        training_script = make_seed_script_if_missing(seed, "training")
        run_script(training_script, f"TRAINING SEED {seed}")

        train_rows = data_row_count(training_log)
        if not training_is_complete(seed):
            raise RuntimeError(
                f"Seed {seed} training script exited, but completion could not be "
                f"verified. Model exists={model.exists()}, training records="
                f"{train_rows}/{EXPECTED_RECORDS}. Evaluation will not start."
            )
        say(f"TRAINING VERIFIED: {train_rows} records and model saved.")

    # Evaluation stage
    if evaluation_is_complete(seed):
        say(
            f"EVALUATION: COMPLETE — {eval_rows}/{EXPECTED_RECORDS} records found. "
            "Skipping evaluation."
        )
        return

    say(
        f"EVALUATION: INCOMPLETE — found {eval_rows}/{EXPECTED_RECORDS} records. "
        "Running evaluation using the saved model (no retraining)."
    )
    backup_partial_evaluation(eval_log, seed)
    evaluation_script = make_seed_script_if_missing(seed, "evaluation")
    run_script(evaluation_script, f"EVALUATION SEED {seed}")

    eval_rows = data_row_count(eval_log)
    if not evaluation_is_complete(seed):
        raise RuntimeError(
            f"Seed {seed} evaluation is not complete: found "
            f"{eval_rows}/{EXPECTED_RECORDS} records. The runner stopped here "
            "and will not move to the next seed. Run this master script again "
            "after checking the evaluation script/log."
        )
    say(f"EVALUATION VERIFIED: {eval_rows} records.")


def main() -> int:
    say("IMPROVED DQN — RESUME-SAFE MULTI-SEED TRAINING AND EVALUATION")
    say(f"Project directory: {PROJECT_DIR}")
    say(f"Training seeds: {', '.join(map(str, SEEDS))}")
    say(f"Expected records per completed stage: {EXPECTED_RECORDS}")
    say(f"Expected fixed SUMO seed: {EXPECTED_SUMO_SEED} (not changed by this runner)")

    for seed in SEEDS:
        handle_seed(seed)

    say("\n" + "=" * 72)
    say("ALL REQUESTED SEEDS HAVE VERIFIED TRAINING AND EVALUATION RESULTS.")
    say("=" * 72)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        say("\nINTERRUPTED BY USER. Saved files have been left in place.")
        say("Run this same master command again; completed stages will be skipped.")
        raise SystemExit(130)
    except subprocess.CalledProcessError as exc:
        say(f"\nA child script exited with code {exc.returncode}.")
        say("Correct the reported issue, then run this same master command again.")
        raise SystemExit(exc.returncode or 1)
    except Exception as exc:
        say(f"\nSTOPPED SAFELY: {exc}")
        raise SystemExit(1)
