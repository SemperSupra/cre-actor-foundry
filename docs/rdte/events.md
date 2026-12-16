# Event timing under reset and drift

Run `python3 -m cre_foundry.event_lab timing`, then repeat with `reset` and `drift`. No external dependencies. These synthetic controls qualify a fixed rule on a known three-stage protocol. No guest or physical device runs here.

The actor sees a generation, occurrence, deadline and a read callback. Labels remain in the evaluator by interface convention. This is no isolation boundary. The first missing stage is reported through tick 10 only. Complete sequences taking over four ticks between response and delivery count as delayed. Unknown covers inconsistent, invalid or incomplete observations.

Each mode uses twelve deterministic variants per case. Reset reuses the occurrence across generations. Drift swaps normal and delayed histories on selected recorders. The reference is simulated separately but shares the fixture generator. The all-source corruption control deliberately requires reproduction of the known failure. Check wrong and unknown counts separately even when CI passes.
