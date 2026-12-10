
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
import re


class ResultGenerator:

    def generate_comparison(
        self,
        summary_file="results/dataset1_experiment_summary.csv",
        output_dir="results"
    ):

        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)

        df = pd.read_csv(summary_file)

        required = [
            "Variant",
            "Training Seed",
            "SUMO Seed",
            "Script",
            "Average speed",
            "Average vehicles",
            "Average common reward"
        ]

        missing = [c for c in required if c not in df.columns]

        if missing:
            raise ValueError(f"Missing columns: {missing}")

        # Identify fixed VSL levels separately
        def identify_controller(row):

            if row["Variant"] == "Fixed VSL":

                match = re.search(
                    r"fixed_VSL_(\d+)",
                    str(row["Script"]),
                    re.IGNORECASE
                )

                if match:
                    return f"Fixed VSL {match.group(1)}"

            return row["Variant"]

        df["Controller"] = df.apply(
            identify_controller,
            axis=1
        )

        # Keep alternative SUMO seed results separate
        df["SUMO Configuration"] = df["SUMO Seed"].apply(
            lambda x: (
                "SUMO 28816"
                if str(x).strip() == "28816"
                else "Default SUMO"
            )
        )

        df.to_csv(
            output / "experiment_comparison.csv",
            index=False
        )

        # Aggregate results across training seeds
        metrics = [
            "Average speed",
            "Average vehicles",
            "Average common reward"
        ]

        grouped = df.groupby(
            ["Controller", "SUMO Configuration"]
        )

        summary = grouped.agg(
            Experiments=("Average common reward", "count"),
            **{
                "Average speed": ("Average speed", "mean"),
                "Speed std": ("Average speed", "std"),
                "Average vehicles": ("Average vehicles", "mean"),
                "Vehicles std": ("Average vehicles", "std"),
                "Average common reward": (
                    "Average common reward", "mean"
                ),
                "Reward std": ("Average common reward", "std")
            }
        ).reset_index()

        summary = summary.sort_values(
            "Average common reward",
            ascending=False
        )

        summary.to_csv(
            output / "controller_rankings.csv",
            index=False
        )

        # Experiment-level graphs
        for metric in metrics:

            plt.figure(figsize=(15, 7))

            labels = (
                df["Controller"].astype(str)
                + " | "
                + df["Training Seed"].astype(str)
                + " | "
                + df["SUMO Configuration"].astype(str)
            )

            plt.bar(labels, df[metric])

            plt.title(metric + " by Experiment")
            plt.ylabel(metric)
            plt.xticks(rotation=65, ha="right")
            plt.tight_layout()

            filename = (
                metric.lower()
                .replace(" ", "_")
                .replace("-", "_")
                + "_by_experiment.png"
            )

            plt.savefig(output / filename, dpi=200)
            plt.close()

        # Controller-level common reward graph
        plt.figure(figsize=(12, 7))

        labels = (
            summary["Controller"].astype(str)
            + " | "
            + summary["SUMO Configuration"].astype(str)
        )

        plt.bar(
            labels,
            summary["Average common reward"]
        )

        plt.title("Average Common Reward by Controller")
        plt.ylabel("Average Common Reward")
        plt.xticks(rotation=60, ha="right")
        plt.tight_layout()

        plt.savefig(
            output / "controller_common_reward_comparison.png",
            dpi=200
        )

        plt.close()

        # Generate a cautious decision report
        default_results = summary[
            summary["SUMO Configuration"] == "Default SUMO"
        ]

        repeated = default_results[
            default_results["Experiments"] >= 2
        ]

        report = []

        report.append("DATASET-1 CONTROLLER COMPARISON")
        report.append("=" * 45)
        report.append(
            f"Total experiments: {len(df)}"
        )

        report.append(
            "\nBest individual experiment:"
        )

        best = df[
            df["SUMO Configuration"] == "Default SUMO"
        ].sort_values(
            "Average common reward",
            ascending=False
        ).iloc[0]

        report.append(
            f"{best['Controller']} | "
            f"Training Seed: {best['Training Seed']} | "
            f"Common Reward: {best['Average common reward']:.6f}"
        )

        report.append(
            "\nBest repeated-seed controller:"
        )

        if not repeated.empty:

            best_group = repeated.sort_values(
                "Average common reward",
                ascending=False
            ).iloc[0]

            report.append(
                f"{best_group['Controller']} | "
                f"Experiments: {int(best_group['Experiments'])} | "
                f"Mean Common Reward: "
                f"{best_group['Average common reward']:.6f}"
            )

        else:
            report.append("No repeated-seed controller available.")

        report.append(
            "\nNote: Single-seed and repeated-seed results "
            "should not be treated as equally strong evidence."
        )

        report.append(
            "SUMO 28816 results are kept separate from default "
            "SUMO results."
        )

        report_path = output / "dataset1_final_decision.txt"

        report_path.write_text(
            "\n".join(report),
            encoding="utf-8"
        )

        print("\nRESULT GENERATION COMPLETED")
        print("Experiments:", len(df))
        print("\nController rankings:")
        print(summary.to_string(index=False))
        print("\nFiles saved in:", output.resolve())
        print("Decision report:", report_path)



    def generate_generic_report(
        self,
        dqn_file="results/generic_dqn_evaluation.csv",
        network_daily_file="results/generic_network_daily_evaluation.csv",
        network_hourly_file="results/generic_network_hourly_evaluation.csv",
        output_dir="results"
    ):

        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)

        dqn = pd.read_csv(dqn_file)
        daily = pd.read_csv(network_daily_file)
        hourly = pd.read_csv(network_hourly_file)

        if dqn.empty or daily.empty or hourly.empty:
            raise ValueError("One or more evaluation reports are empty.")

        dqn_required = [
            "Records",
            "Average speed",
            "Average vehicles",
            "Average reward",
            "Average common reward"
        ]

        daily_required = [
            "Number of hourly files",
            "Total records",
            "Daily TTS (rounded hourly)",
            "Average hourly TTS"
        ]

        missing_dqn = [
            c for c in dqn_required if c not in dqn.columns
        ]

        missing_daily = [
            c for c in daily_required if c not in daily.columns
        ]

        if missing_dqn or missing_daily:
            raise ValueError(
                f"DQN missing columns: {missing_dqn}; "
                f"Network missing columns: {missing_daily}"
            )

        dqn_result = dqn.iloc[0]
        network_result = daily.iloc[0]

        summary = pd.DataFrame([{
            "DQN records": dqn_result["Records"],
            "DQN sessions": dqn_result.get("Sessions"),
            "DQN average speed": dqn_result["Average speed"],
            "DQN average vehicles": dqn_result["Average vehicles"],
            "DQN average reward": dqn_result["Average reward"],
            "DQN average common reward": (
                dqn_result["Average common reward"]
            ),
            "Hourly network files": (
                network_result["Number of hourly files"]
            ),
            "Network records": network_result["Total records"],
            "Daily TTS": (
                network_result["Daily TTS (rounded hourly)"]
            ),
            "Average hourly TTS": (
                network_result["Average hourly TTS"]
            )
        }])

        summary_path = output / "generic_final_summary.csv"
        report_path = output / "generic_final_report.txt"

        summary.to_csv(summary_path, index=False)

        lines = [
            "GENERIC DIGITAL TWIN EVALUATION REPORT",
            "=" * 50,
            "",
            "1. DQN EVALUATION",
            f"Records: {dqn_result['Records']}",
            f"Sessions: {dqn_result.get('Sessions')}",
            f"Average speed: {dqn_result['Average speed']:.4f}",
            f"Average vehicles: {dqn_result['Average vehicles']:.4f}",
            f"Average reward: {dqn_result['Average reward']:.4f}",
            (
                "Average common reward: "
                f"{dqn_result['Average common reward']:.4f}"
            ),
            "",
            "2. NETWORK EVALUATION",
            (
                "Hourly files: "
                f"{network_result['Number of hourly files']}"
            ),
            f"Total records: {network_result['Total records']}",
            (
                "Daily TTS (rounded hourly): "
                f"{network_result['Daily TTS (rounded hourly)']}"
            ),
            (
                "Average hourly TTS: "
                f"{network_result['Average hourly TTS']:.4f}"
            ),
            "",
            "3. TRAFFIC FLOW COMPARISON",
        ]

        difference_columns = [
            c for c in daily.columns
            if c.endswith("_absolute_difference")
        ]

        for column in difference_columns:
            lines.append(
                f"{column}: {network_result[column]}"
            )

        lines.extend([
            "",
            "4. SOURCE REPORTS",
            f"DQN: {dqn_file}",
            f"Network daily: {network_daily_file}",
            f"Network hourly: {network_hourly_file}",
            "",
            "Note: Daily TTS is calculated from rounded hourly values.",
            (
                "Provenance caution: DQN and network reports are combined "
                "from separately supplied existing artifacts. Confirm that "
                "they represent the same simulation run before treating "
                "their metrics as a matched experiment."
            )
        ])

        report_path.write_text(
            "\n".join(lines),
            encoding="utf-8"
        )

        print("\nGENERIC REPORT GENERATION COMPLETED")
        print("Summary:", summary_path.resolve())
        print("Report:", report_path.resolve())

        return summary


if __name__ == "__main__":

    generator = ResultGenerator()
    generator.generate_comparison()
