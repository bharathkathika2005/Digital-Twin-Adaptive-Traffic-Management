from evaluation_manager import EvaluationManager

manager = EvaluationManager()

mapping = {
    "speed": "avg_speed",
    "vehicles": "avg_vehicles",
    "reward": "reward",
    "action": "vsl"
}

manager.evaluate(
    "dqn_evaluation_batch_seed42_log.csv",
    mapping,
    "evaluation_summary_seed42.csv"
)