from pathlib import Path
import subprocess
import sys

from prepared_dataset_io import (
    _canonical_config_hash,
    load_prepared_dataset_with_metadata,
)
from dataset_registry import verify_prepared_dataset_source


class SimulationRunner:
    """
    Explicit simulation launcher.

    This class never launches SUMO unless execution is deliberately authorized
    at construction or by passing allow_execution=True to run(). The module
    itself has no executable main block.
    """

    def __init__(self, script_name, *, allow_execution=False):
        self.script_name = Path(script_name)
        self.allow_execution = allow_execution

    def _resolve_script_path(self):
        script_path = self.script_name
        if not script_path.is_absolute():
            script_path = (Path(__file__).resolve().parent / script_path).resolve()

        if not script_path.is_file():
            raise FileNotFoundError(f"Simulation script does not exist: {script_path}")
        return script_path

    @staticmethod
    def _validate_payload_path(
        prepared_dataset_path, dataset_config, simulation_config
    ):
        try:
            payload_path = Path(prepared_dataset_path).expanduser().resolve()
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            raise ValueError(
                "Prepared dataset payload path must be a valid filesystem path."
            ) from exc

        if not payload_path.exists():
            raise FileNotFoundError(
                f"Prepared dataset payload does not exist: {payload_path}"
            )
        if not payload_path.is_file():
            raise ValueError(
                f"Prepared dataset payload is not a regular file: {payload_path}"
            )

        try:
            # The loader checks payload structure; the shared verifier checks
            # current source bytes against the recorded dataset identity.
            _, _, metadata = load_prepared_dataset_with_metadata(payload_path)
        except (OSError, ValueError) as exc:
            raise ValueError(
                f"Invalid prepared dataset payload {payload_path}: {exc}"
            ) from exc
        if dataset_config is None:
            raise ValueError(
                "Prepared-dataset execution requires the effective dataset_config "
                "for source-provenance verification."
            )
        if simulation_config is None:
            raise ValueError(
                "Prepared-dataset execution requires the effective "
                "simulation_config for provenance verification."
            )
        for field, config, config_name in (
            ("dataset_config_sha256", dataset_config, "dataset_config"),
            ("simulation_config_sha256", simulation_config, "simulation_config"),
        ):
            if metadata[field] != _canonical_config_hash(config, config_name):
                raise ValueError(
                    f"Prepared payload {field} does not match the supplied "
                    f"effective {config_name}."
                )
        verify_prepared_dataset_source(
            dataset_config, metadata.get("dataset_id")
        )
        return payload_path

    @staticmethod
    def _validate_output_dir(output_dir, *, allow_not_created=False):
        try:
            output_path = Path(output_dir).expanduser().resolve()
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            raise ValueError("Simulation output directory must be a valid path.") from exc
        if allow_not_created:
            if output_path.exists():
                raise ValueError(
                    f"Planned simulation output directory already exists: {output_path}"
                )
            return output_path
        if not output_path.exists() or not output_path.is_dir():
            raise ValueError(f"Simulation output directory does not exist: {output_path}")
        if any(output_path.iterdir()):
            raise ValueError(f"Simulation output directory is not empty: {output_path}")
        return output_path

    def _build_command(
        self, script_path, prepared_dataset_path=None, output_dir=None,
        *, allow_not_created_output_dir=False, dataset_config=None,
        simulation_config=None
    ):
        command = [sys.executable, str(script_path)]

        if prepared_dataset_path is not None:
            if output_dir is None:
                raise ValueError("Prepared-dataset mode requires --output-dir.")
            payload_path = self._validate_payload_path(
                prepared_dataset_path, dataset_config, simulation_config
            )
            output_path = self._validate_output_dir(
                output_dir, allow_not_created=allow_not_created_output_dir
            )
            command.extend(["--prepared-dataset", str(payload_path)])
            command.extend(["--output-dir", str(output_path)])
        elif output_dir is not None:
            raise ValueError("--output-dir is only valid with a prepared dataset payload.")

        return command

    def build_command(
        self, prepared_dataset_path=None, output_dir=None,
        *, allow_not_created_output_dir=False, dataset_config=None,
        simulation_config=None
    ):
        """Validate inputs and return the subprocess argument list."""
        script_path = self._resolve_script_path()
        return self._build_command(
            script_path, prepared_dataset_path, output_dir,
            allow_not_created_output_dir=allow_not_created_output_dir,
            dataset_config=dataset_config,
            simulation_config=simulation_config,
        )

    def run(
        self, allow_execution=None, prepared_dataset_path=None, output_dir=None,
        *, dataset_config=None, simulation_config=None
    ):
        authorized = self.allow_execution if allow_execution is None else allow_execution
        if authorized is not True:
            raise PermissionError(
                "Simulation blocked. Call run(allow_execution=True) only "
                "when you explicitly intend to launch the simulation."
            )

        script_path = self._resolve_script_path()
        command = self._build_command(
            script_path, prepared_dataset_path, output_dir,
            dataset_config=dataset_config,
            simulation_config=simulation_config,
        )

        print("\nStarting simulation script:", script_path.name)
        result = subprocess.run(
            command,
            cwd=str(script_path.parent),
            check=False,
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"Simulation script failed with exit code {result.returncode}"
            )

        print("\nSimulation script completed successfully.")
        return result.returncode
