# R7 · Hidden loss and drift

Do correlated read failures or a shifting measurement scale invalidate the previous selective routing result? Run these independent panels with the Python standard library. The output files contain one JSON line per seed and condition. Use a fresh directory to preserve previous runs.

```sh
python3 -m unittest discover -s tests -v
out=$(mktemp -d)
for panel in loss drift compound; do
    python3 -m cre_foundry.hidden_screen "$panel" --output "$out/$panel.jsonl"
done
```

[Hosted execution](../../.github/workflows/blind-screen.yml) uses separate Ubuntu jobs. The summary arrays give passing seeds, wrong slots among answers, abstentions, and charged read attempts in that order. The JSONL records contain the seed, case, code and data hashes, per-region results and screening decisions. The runner reports a digest of the complete file. When verifying the digest, use the exact source and checkout values recorded for the job.

## What the actor can see

Each independent stream starts a fresh Python process in a temporary working directory with only the fixed worker and policy files. The process receives no inherited environment, evaluator imports, panel arguments or job information. The evaluator writes a fixed policy name and the three thresholds learned on clean fine calibration data. Then it sends one observed coarse cue at a time. There is no condition name, seed, region, true target, latent reading, outcome feedback or future example in that protocol. The worker can ask for a measurement, which returns a scalar or an explicit absence. One policy also requests a pair of observed zero references. The scorer retains the model and computes the returned slot's prediction using the corrected cue, the original x and frozen R5 weights. Labels remain in the evaluator.

The measurement requests go through the checked [finite VM sensor](r6-observation.md). Policy decisions, including abstentions, end each tick. The evaluator rejects protocol violations and hashes the observation stream and decisions separately. Replay tests change hidden information while holding the observation stream fixed. This is an experimental information boundary for trusted code. It is not a sandbox against malicious workers.

## Comparisons

Four policies see the same shuffled cases, in separate processes with reset state. The [fixture contract](r7-fixtures.md) describes the paired random streams, three loss models, hidden switching, sudden offsets and ramps.

- **Guard** keeps the R6 request and abstention bands without a retry.
- **Retry** retries one explicit absence. It cannot retry malformed or contradictory evidence.
- **Paced** suppresses three retry opportunities after at least three absences among the last four attempted retries. It then tries again. Other ticks do not consume the suppression window.
- **Reference** adds a noisy zero standard to the paced policy. It requests a pair every 32 ticks starting at zero and subtracts the latest observed offsets. Both reference reads count even though the fixture assumes this separate resource always responds. This assumption must hold for a direct interpretation of this control.

Each panel reuses ten fresh frozen hosts and the same 1,024 held-out attempts per seed across all conditions. Comparisons are paired, so conditions are not independent samples. Four regional rows follow the order old left, old right, A, B. The [R6 gates](r6-selective.md) apply per seed. The selective screen uses 0.10 loss per abstention, minimum 90% coverage per region, maximum 50% total extra reads and the original error margins. All ten seeds must pass a condition. An answered example can select the right slot and still have nonzero numerical error. Missing and invalid evidence count as refusals with unknown slot correctness. For ambiguity after a fine read, the shadow slot uses the last available correction. The uncorrected coarse fallback is a scoring comparison only.

Successful CI establishes that the experiment completed. A negative quality result remains negative. Neither the calibration resource nor the failure model has been established on a connected device.
