
import pandas as pd
from pathlib import Path


class EvaluationManager:

    def evaluate_manifest(
        self,
        manifest_path,
        output_path="results/dataset1_experiment_summary.csv",
        dataset_name="Dataset-1"
    ):

        manifest = pd.read_csv(manifest_path)

        required = [
            "script", "variant", "training_seed",
            "sumo_seed", "log", "result_status"
        ]

        missing = [c for c in required if c not in manifest.columns]

        if missing:
            raise ValueError(f"Manifest columns missing: {missing}")

        selected = manifest[
            manifest["result_status"] == "READY_TO_REUSE"
        ]

        if selected.empty:
            raise ValueError("No reusable experiments found.")

        summaries = []

        for _, record in selected.iterrows():

            log_path = Path(str(record["log"]))

            if not log_path.exists():
                raise FileNotFoundError(log_path)

            df = pd.read_csv(log_path)

            if df.empty:
                raise ValueError(f"Empty result log: {log_path}")

            if "avg_speed" not in df or "avg_vehicles" not in df:
                raise ValueError(
                    f"Required traffic metrics missing: {log_path}"
                )

            reward_column = next(
                (c for c in ["reward", "common_reward_original"]
                 if c in df.columns),
                None
            )

            action_column = next(
                (c for c in ["vsl", "fixed_vsl", "action"]
                 if c in df.columns),
                None
            )

            if reward_column is None or action_column is None:
                raise ValueError(
                    f"Reward or action column missing: {log_path}"
                )

            def average(column):
                if column not in df.columns:
                    return None

                values = pd.to_numeric(df[column], errors="coerce")
                return values.mean()

            times = (
                pd.to_numeric(df["time"], errors="coerce")
                if "time" in df.columns else pd.Series(dtype=float)
            )

            sessions = (
                int(times.diff().lt(0).sum()) + 1
                if not times.empty else None
            )

            action_values = df[action_column].value_counts().to_dict()
            speed_values = pd.to_numeric(
                df["avg_speed"], errors="coerce"
            )

            vehicle_values = pd.to_numeric(
                df["avg_vehicles"], errors="coerce"
            )

            common_reward_values = (
                1
             - (speed_values - 90).abs() / 90
             - 0.7 * (vehicle_values / 10).clip(lower=0, upper=1)
            )
            summaries.append({

                "Dataset": dataset_name,
                "Variant": record["variant"],
                "Training Seed": record["training_seed"],
                "SUMO Seed": record["sumo_seed"],
                "Script": record["script"],
                "Log": str(log_path),

                "Records": len(df),
                "Sessions": sessions,

                "Average speed": average("avg_speed"),
                "Average vehicles": average("avg_vehicles"),
                "Average occupancy": average("avg_occupancy"),
                "Average halting": average("avg_halting"),
                "Average reward": average(reward_column),
                "Average common reward": common_reward_values.mean(),

                "Action column": action_column,
                "Action distribution": str(action_values),

                "Duplicate rows": int(df.duplicated().sum())

            })

            print("Evaluated:", log_path.name)

        result = pd.DataFrame(summaries)

        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        result.to_csv(output, index=False)

        print("\n========== DATASET EVALUATION ==========")
        print("Dataset:", dataset_name)
        print("Experiments evaluated:", len(result))
        print("Summary saved:", output.resolve())

        return result


    def evaluate_network_outputs(
        self,
        results_dir="Results",
        output_dir="results"
    ):
        results_dir = Path(results_dir)
        output_dir = Path(output_dir)

        files = sorted(results_dir.glob("cF*.xlsx"))

        if not files:
            raise FileNotFoundError(
                f"No hourly Excel files found in {results_dir}"
            )

        hourly_results = []
        reference_columns = None

        for file in files:
            df = pd.read_excel(file)

            if df.empty:
                raise ValueError(f"Empty Excel file: {file.name}")

            if "TTS" not in df.columns:
                raise ValueError(f"TTS column missing: {file.name}")

            if reference_columns is None:
                reference_columns = list(df.columns)
            elif list(df.columns) != reference_columns:
                raise ValueError(
                    f"Column mismatch in {file.name}"
                )

            tts = pd.to_numeric(df["TTS"], errors="coerce")

            if tts.isna().any():
                raise ValueError(
                    f"Invalid TTS values in {file.name}"
                )

            result = {
                "File": file.name,
                "Records": len(df),
                "First TTS": tts.iloc[0],
                "Final hourly TTS": tts.iloc[-1]
            }

            for column in df.columns:
                if column.endswith("_ref"):
                    actual_column = column[:-4]

                    if actual_column not in df.columns:
                        raise ValueError(
                            f"Missing actual column for {column}"
                        )

                    reference = pd.to_numeric(
                        df[column], errors="coerce"
                    )
                    actual = pd.to_numeric(
                        df[actual_column], errors="coerce"
                    )

                    if reference.isna().any() or actual.isna().any():
                        raise ValueError(
                            f"Invalid flow values in {file.name}"
                        )

                    result[f"{column}_total"] = reference.sum()
                    result[f"{actual_column}_total"] = actual.sum()

            hourly_results.append(result)

        hourly_df = pd.DataFrame(hourly_results)

        daily = {
            "Number of hourly files": len(hourly_df),
            "Total records": int(hourly_df["Records"].sum()),
            "Daily TTS (rounded hourly)": hourly_df[
                "Final hourly TTS"
            ].sum(),
            "Average hourly TTS": hourly_df[
                "Final hourly TTS"
            ].mean()
        }

        for column in hourly_df.columns:
            if column.endswith("_ref_total"):
                actual_column = column.replace(
                    "_ref_total", "_total"
                )

                reference_total = hourly_df[column].sum()
                actual_total = hourly_df[actual_column].sum()

                daily[column] = reference_total
                daily[actual_column] = actual_total
                daily[f"{column[:-10]}_absolute_difference"] = (
                    abs(reference_total - actual_total)
                )

        daily_df = pd.DataFrame([daily])

        output_dir.mkdir(parents=True, exist_ok=True)

        hourly_path = output_dir / "generic_network_hourly_evaluation.csv"
        daily_path = output_dir / "generic_network_daily_evaluation.csv"

        hourly_df.to_csv(hourly_path, index=False)
        daily_df.to_csv(daily_path, index=False)

        print("\n========== GENERIC NETWORK EVALUATION ==========")
        print("Hourly files:", len(hourly_df))
        print("Total records:", int(hourly_df["Records"].sum()))
        print(
            "Daily TTS:",
            hourly_df["Final hourly TTS"].sum()
        )
        print("Hourly report:", hourly_path.resolve())
        print("Daily report:", daily_path.resolve())

        return hourly_df, daily_df



    def evaluate_dqn_log(
        self,
        log_path,
        output_path="results/generic_dqn_evaluation.csv"
    ):

        log_path = Path(log_path)

        if not log_path.exists():
            raise FileNotFoundError(log_path)

        df = pd.read_csv(log_path)

        if df.empty:
            raise ValueError("DQN log is empty.")

        required = ["avg_speed", "avg_vehicles"]

        missing = [column for column in required if column not in df.columns]

        if missing:
            raise ValueError(f"Required columns missing: {missing}")

        reward_column = next(
            (column for column in ["reward", "common_reward_original"]
             if column in df.columns),
            None
        )

        action_column = next(
            (column for column in ["vsl", "fixed_vsl", "action"]
             if column in df.columns),
            None
        )

        if reward_column is None:
            raise ValueError("Reward column not found.")

        if action_column is None:
            raise ValueError("Action column not found.")

        speed = pd.to_numeric(df["avg_speed"], errors="coerce")
        vehicles = pd.to_numeric(df["avg_vehicles"], errors="coerce")
        reward = pd.to_numeric(df[reward_column], errors="coerce")

        common_reward = (
            1
            - (speed - 90).abs() / 90
            - 0.7 * (vehicles / 10).clip(lower=0, upper=1)
        )

        sessions = None

        if "time" in df.columns:
            times = pd.to_numeric(df["time"], errors="coerce")
            sessions = int(times.diff().lt(0).sum()) + 1

        action_distribution = df[action_column].value_counts().to_dict()

        summary = pd.DataFrame([{
            "Log": str(log_path),
            "Records": len(df),
            "Sessions": sessions,
            "Average speed": speed.mean(),
            "Average vehicles": vehicles.mean(),
            "Average occupancy": (
                pd.to_numeric(df["avg_occupancy"], errors="coerce").mean()
                if "avg_occupancy" in df.columns else None
            ),
            "Average halting": (
                pd.to_numeric(df["avg_halting"], errors="coerce").mean()
                if "avg_halting" in df.columns else None
            ),
            "Average reward": reward.mean(),
            "Average common reward": common_reward.mean(),
            "Action column": action_column,
            "Action distribution": str(action_distribution),
            "Duplicate rows": int(df.duplicated().sum())
        }])

        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        summary.to_csv(output, index=False)

        print("\n========== GENERIC DQN EVALUATION ==========")
        print("Log:", log_path.name)
        print("Records:", len(df))
        print("Average speed:", speed.mean())
        print("Average vehicles:", vehicles.mean())
        print("Average reward:", reward.mean())
        print("Average common reward:", common_reward.mean())
        print("Summary saved:", output.resolve())

        return summary
