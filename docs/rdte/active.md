# When the actor needs a better example

More machine readings cannot tell us whether the task requires a memory reservation. Two original demonstrations are consistent with 0, 8 and 16 MiB deducted once per machine. This new actor knows those possibilities but does not know which applies. It sees two solved examples, a menu of unsolved examples, per-unit costs and any supplied readings. The evaluator alone sees the case, expected result and launch parameters.

## Run

Use the [guestless setup](investigation.md) and [earlier capacity control](capacity.md).

```sh
python3 -B -m unittest discover -s tests -p 'test_active*.py' -v
python3 -B -m cre_foundry.active epsilon
python3 -B -m cre_foundry.active zeta
```

The actor may ask for one solved hypothetical example. It predicts each menu answer under all surviving rules and selects an example only when each possible answer identifies a unique rule. The menu order changes across cases. No rule label or reserve value is supplied. The actor can then request missing read-only CPU and RAM measurements, up to two total including prior evidence. Separate isolated interpreters run the original control and the new actor. The control receives the initial demonstrations and the same final machine values. Only the new policy can acquire an extra example. This comparison measures the combined benefit of a wider rule set and that extra information.

The reservation is a synthetic workload rule. QEMU provides the actual base RAM and CPU count. There is no guest, no memory consumption experiment and no claim that QEMU itself reserves the hypothesized amount. The evaluator computes whole units by repeated subtraction and verifies host observations and retirement independently.

## Read the results

Each panel includes four allocations, a fresh machine with more memory and four controls. For an unavailable answer, a menu with no distinguishing example, an inconsistent answer or a suppressed sensor response the actor must return unknown. A suppressed reading is charged and withheld by the evaluator. Known cases require the correct reservation and capacity. Charges for the question, supplied readings and new requests are reported separately. The JSON includes the evaluator's hidden fields after decisions are complete.

The system operates in a closed set of three known rules with an evaluator that can sometimes answer a hypothetical question. The rule family, finite menu, lack of noisy but plausible wrong answers and guestless resource task limit generalization. Keep the 18 cases separate from the earlier panels. Baseline comparisons use the same underlying observations and should not be added as independent trials.
