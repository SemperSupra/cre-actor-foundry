# Measuring capacity from examples

A workload may draw from one local resource or both. The investigator receives two solved examples and the per-unit resource requirements. It must determine which measurements it needs, report how many whole work units fit and return a reusable calculation. It receives no rule name, test identity, launch configuration or expected result. The host checks evidence and owns cleanup as in the [resource diagnosis](investigation.md).

## Reproduce

Run as an ordinary Linux user in the same environment as the first investigation.

```sh
python3 -B -m unittest discover -s tests -p 'test_capacity*.py' -v
python3 -B -m cre_foundry.capacity gamma
python3 -B -m cre_foundry.capacity delta
```

The actor searches 12 expressions. A single input can be rounded down or up after division by the amount needed. Two such inputs can be combined with a minimum or maximum. Two examples deliberately reverse the limiting resource, with fractional ratios in both. Each expression has a distinct pair of outputs. Underconstrained or conflicting examples require an unknown answer. Malformed or untrusted evidence is also rejected.

Only three whole-unit calculations can be admitted for reuse. They count CPU slots, memory slots or the smaller of the two. The actor can skip an input if the minimum is already zero. Prior observations may include irrelevant information. Requests must match the two strict read-only sensor definitions. The host separately counts feasible units by repeated subtraction using actual thread and RAM observations. It verifies all measured values, arithmetic, read costs, explanations and clean shutdown. Tests inject an incorrect count, wrong formula and unsupported explanation. No source text is evaluated.

Each panel includes five blind tasks with new allocations and changed demands. The first accepted program for each rule then runs on a separate fresh process without the learner. The three replays are independently metered on that process. Gamma has four CPU slots and two memory slots. Delta has two CPU slots and three memory slots. The limiting resource must change between panels. Tests substitute each one-sided result and require its rejection on the opposite panel. Inspect the JSON trials, controls and reuse results. The rule and host observations appear only in evaluator output. A complete run records six retired machines per panel.

The examples identify a rule within an intentionally tiny, fully specified language. This measures bounded program induction and reuse of a derived observation. No new QMP primitive, installed extension, trained-model transfer, throughput result or guest behavior follows from this experiment.
