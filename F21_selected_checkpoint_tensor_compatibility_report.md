# F21 — Selected Checkpoint Tensor Compatibility Report

## Result

All three owner-approved seed-123 checkpoints loaded safely with PyTorch `weights_only=True`. Each checkpoint has the expected training-wrapper structure, and its policy state dictionary matched the corresponding adapter architecture by key and shape. `load_state_dict(..., strict=True)` succeeded for all three.

The Original DQN checkpoint was not opened. No policy action was requested and no SUMO simulation or model evaluation was performed.

## Pre-load checks

| Family | Exact file | Size | SHA-256 before load | F19 match | Path status |
|---|---|---:|---|---|---|
| Improved | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_model_seed123.pth` | 86,469 bytes | `5d9c3aecbccbcabfc6a0c445371eb3112ae60bdefd772446699952dbbd434602` | Match | Exact regular file; no ambiguity |
| Stability-aware | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed123.pth` | 86,721 bytes | `01b45db9466bcb92a2e6b4f5c00145f46211c9fd0ce175632d2a0b312db56bcf` | Match | Exact regular file; no ambiguity |
| Adaptive-congestion | `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_model_seed123.pth` | 86,865 bytes | `4342d66ba129658e7b7c0e2478d867a0cd3c8060da45b74fd188ca5920181a49` | Match | Exact regular file; no ambiguity |

All three hashes were recalculated again after loading and still matched. This verifies the files were unchanged during the inspection. The reported modification times also remain consistent with F19: Improved 2026-11-08 18:14:13.164 UTC, Stability-aware 2026-11-10 08:12:19.269 UTC, Adaptive-congestion 2026-11-10 13:27:46.869 UTC.

The active registry was read for its family contracts and was not edited. Explicit checkpoint paths/hashes used for this verification existed only in the in-memory verification procedure; no registry assignment was made.

## Loading method and inspected wrapper

Installed PyTorch version: `2.11.0+cpu`. Its `torch.load` signature supports `weights_only`. Each of the three files was loaded once using:

```python
torch.load(path, map_location="cpu", weights_only=True)
```

No unrestricted pickle mode, `weights_only=False`, custom object allowlist, or alternative deserializer was used. The loaded top-level object for each file was a dictionary with these keys and value types:

| Key | Type |
|---|---|
| `epsilon` | `float` |
| `model_state_dict` | `OrderedDict` |
| `optimizer_state_dict` | `dict` |
| `target_model_state_dict` | `OrderedDict` |
| `train_steps` | `int` |

There were no missing required wrapper keys or unexpected wrapper keys. `buffer_size` is optional in the source loader and was absent in all three files. Only the policy `model_state_dict` was used for architecture compatibility; optimizer and target-network weights were not applied to the evaluation policy.

## Policy tensor keys, shapes, and dtypes

Each checkpoint had the same six policy parameters. All were `torch.float32`:

| State-dictionary key | Shape |
|---|---:|
| `network.0.weight` | `(64, 4)` |
| `network.0.bias` | `(64,)` |
| `network.2.weight` | `(64, 64)` |
| `network.2.bias` | `(64,)` |
| `network.4.weight` | `(4, 64)` |
| `network.4.bias` | `(4,)` |

The family-specific key sets and tensor shapes matched the architectures constructed by `ImprovedDQNAdapter`, `StabilityAwareDQNAdapter`, and `AdaptiveCongestionDQNAdapter`. There were no missing or unexpected policy keys. Strict state-dictionary loading returned no missing or unexpected keys for each checkpoint.

| Family | Expected architecture | Observed architecture tensors | Strict load | Compatibility verdict |
|---|---|---|---|---|
| Improved | 4 inputs → 64 → 64 → 4 outputs; ReLU after hidden layers | Six keys above; all shapes/dtypes matched | Passed | **COMPATIBLE** |
| Stability-aware | 4 inputs → 64 → 64 → 4 outputs; ReLU after hidden layers | Six keys above; all shapes/dtypes matched | Passed | **COMPATIBLE** |
| Adaptive-congestion | 4 inputs → 64 → 64 → 4 outputs; ReLU after hidden layers | Six keys above; all shapes/dtypes matched | Passed | **COMPATIBLE** |

## Adapter compatibility

Source-defined adapter contracts were validated against the registry before loading:

- **Improved:** four inputs: vehicle count divided by 10, mean speed divided by 120 km/h, occupancy divided by 100, and average halting divided by 10; values are upper-clipped at 1.0. Output dimension is four.
- **Stability-aware:** same four input fields and normalization as Improved; output dimension is four.
- **Adaptive-congestion:** vehicle count divided by 23, mean speed divided by 120 km/h, occupancy divided by 0.1391, and interval maximum halting divided by 10; output dimension is four.
- All three map action indices in order to `[60, 80, 100, 120]` km/h. Their loaded policy networks were placed in evaluation mode and injected into the corresponding family adapter.

The verification did not call `select_action`, feed a traffic observation, execute a controller loop, or assess any policy's traffic performance. Adapter compatibility here means the verified architecture and declared interface align; it does not validate behavior against SUMO.

## Per-checkpoint findings

### Improved DQN

- File: `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_improved_model_seed123.pth`
- Hash matched F19 before and after load.
- Wrapper keys and value types matched the safe loader contract.
- Six float32 policy tensors matched the Improved architecture.
- Strict load succeeded; no missing/unexpected keys.
- Verdict: **COMPATIBLE**.

### Stability-aware DQN

- File: `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_stability_aware_model_seed123.pth`
- Hash matched F19 before and after load.
- Wrapper keys and value types matched the safe loader contract.
- Six float32 policy tensors matched the Stability-aware architecture.
- Strict load succeeded; no missing/unexpected keys.
- Verdict: **COMPATIBLE**.

### Adaptive-congestion DQN

- File: `C:\Users\bhara\DTGM_Project\DTGM_Agent\SCENARIO-II\dqn_vsl_adaptive_congestion_model_seed123.pth`
- Hash matched F19 before and after load.
- Wrapper keys and value types matched the safe loader contract.
- Six float32 policy tensors matched the Adaptive-congestion architecture.
- Strict load succeeded; no missing/unexpected keys.
- Verdict: **COMPATIBLE**.

## Remaining blockers and limits

- The Original DQN checkpoint was explicitly not approved and was not loaded. Its compatibility remains unverified.
- This task verifies tensor/architecture compatibility, not the owner's final approval of seed selection, dataset/demand suitability, or research evaluation readiness.
- The registry remains unchanged; its four DQN checkpoint assignments are not activated by this report.
- No policy inference or SUMO execution occurred, so no traffic-performance conclusion can be drawn.

## Safety record

Loaded exactly the three explicitly approved files listed in this report, each with `weights_only=True`. Did not open or load the Original checkpoint. Did not run training, evaluation, SUMO, TraCI, duarouter, tests, simulation, or the full pipeline. Did not modify any checkpoint, registry, manifest, model, or historical artifact. Only this requested report was created.
