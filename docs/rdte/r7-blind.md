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

## R7-B · Hidden timing and cost

These two follow-up panels ask whether the earlier fixed step phase favored a particular reference interval. They pair the same observations under a fine-only step and a shared step. `phase_clean` has no missing task readings. `phase_mixed` uses the hidden switching mask. For each transport and step type the same streams go to four policies.

| Policy | Reference interval | Explicit missing-reading retry |
| --- | ---: | --- |
| reference | 32 | Paced |
| fast | 16 | Paced |
| fixed | 32 | Always once |
| fast_fixed | 16 | Always once |

The additional profiles retain the same request grammar and thresholds. Only the evaluator knows the hidden step time. Calibration costs two attempts each time. Shortening the interval from 32 to 16 raises that charge from 64 to 128 attempts per 1,024 decisions, before counting any task measurements or retries. The per-seed cap stays at 512.

```sh
out=$(mktemp -d)
python3 -m cre_foundry.hidden_screen phase_clean --output "$out/phase_clean.jsonl"
python3 -m cre_foundry.hidden_screen phase_mixed --output "$out/phase_mixed.jsonl"
```

These panels use 16 fresh seeds, separate from the original three panels. All 16 must pass a condition. With a 32-tick cycle, take the sixteen two-tick phase bins in a permutation generated with seed 73129. For each seed initialize a new generator with `100 * seed + 5`, draw a cycle from 0 through 15, and then one of the two ticks in its bin. Add 256 to the resulting tick. This spreads the hidden changes across the reference cycle and keeps them away from either end of the stream.

For each policy, `onset` is the evaluator's step tick and `refresh` is the first reference at or after it. The fields `before_step`, `lag_errors` and `after_refresh` divide wrong-slot answers into disjoint periods. A reference at the onset is measured before the actor decides on that tick. The evaluator computes these fields only after the worker exits. Compare coverage, cost and charged error alongside wrong slots. The records from paired arms must not be added as independent samples.
