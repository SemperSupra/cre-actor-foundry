# R6 · Selective observation and abstention

When can a router skip a second measurement? This screen uses the frozen networks and paired synthetic data from [R5](r5-composition.md). It tests the number of requests needed for a routing decision. Both measurements exist in the fixture. The second one is exposed to the policy only through a counted [VM observation](r6-observation.md).

```sh
python3 -m unittest discover -s tests -v
python3 -m cre_foundry.selective
python3 -m cre_foundry.selective --stress
```

Add `--seed 1103` for one run. Each line is a JSON receipt. The process fails on structural errors. Read the quality flags even when the process succeeds. Arrays are ordered old left, old right, A, B.

## Policy and measurement cost

Each seed fits both sets of thresholds from the same 4,096 labeled calibration observations. The underlying coarse and fine readings have bounded noise of ±0.08 and ±0.004 around one latent value. The selector has access to the fitted boundaries, the original inputs and an optional callback. Only measurement requests on test cases count toward the read cap. The extra calibration data and precision are assumptions.

| Policy | Rule |
| --- | --- |
| `coarse` | Use only the original cue and coarse calibration. |
| `fine` | Request the second reading on every example and use fine calibration. |
| `refuse` | Use the cue with fine-calibrated boundaries. Abstain within 0.088 of any boundary. |
| `query` | In that band, request the fine reading and use it to pick the slot. Outside, use the cue with the same fine boundaries. |
| `guard` | As for query, but abstain when a requested fine reading is within 0.008 of any boundary. |
| `missing_01`, `missing_10` | Apply guard with 1% and 10% simulated read loss. Failed attempts count and require abstention. |

The coarse and fine values can differ by at most 0.084. Outside the 0.088 request band they must therefore pick the same slot using the same cuts. The exact agreement between query and fine is a check on the implementation under bounded noise. It cannot establish the same guarantee for another channel. The 0.008 abstention band is a separate choice, applied only after a read.

## Panels

- Primary uses seeds 1103, 1201, 1301, 1409, 1511 with 1,024 held-out attempts per region.
- Stress uses seeds 1601, 1709, 1801, 1901, 2003, 2111, 2203, 2309, 2411, 2503 with 256 attempts per region. A separate generator seeded with `10*seed+9` draws once per test example in region order. Both loss rates use the same draws, so losses are nested. The comparison of panel pass rates also changes seeds. Avoid interpreting it as an isolated sample-size effect.

## Reading the results

`wrong` counts wrong expert selections among answers, independently of numerical prediction error. For abstentions, `avoided` and `withheld` count wrong and correct selections by the always-answer control at the last available precision. The coarse-only refusal arm uses the original coarse control. A failed read is `unavailable`, with no assumed fine answer. Counts must reconcile to all attempts.

`mse` is the mean squared error over answers, null if empty. `risk` sums squared error over answers and adds 0.10 per abstention, divided by all attempts. The refusal price is an experimental assumption. `fallback` instead scores the original coarse control on each withheld case. The latter is a counterfactual and never replaces an abstention during execution.

- `full` requires all attempts answered and the original R5 bounds met in each region. Old errors may exceed the warm host by at most 0.01 and each new error may exceed its standalone reference by at most 0.01. Each new expert must also improve on the warm host by at least 0.05.
- `selective` applies those limits to all-attempt risk, requires coverage of at least 90% in every region, and allows at most 50% fine reads across the seed.
- `coarse_fallback` applies the numerical limits to the fallback counterfactual. This cannot qualify a refusal policy by itself.

Every seed must pass for a positive panel result. No production or real device claim follows from the screen.
