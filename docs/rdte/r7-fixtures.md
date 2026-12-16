# R7 evaluator schedules

Each evaluator seed uses the R6 paired test generator, 256 examples per region. The evaluator shuffles these 1,024 examples once per seed. The underlying examples, order, noise draws and potential failures are fixed across policies. The actor never receives the evaluator's schedule or the original token. Only attempted reads can incur a missing-reading event. Time advances with every example, including those with no read.

## Loss

The independent and persistent cases have identical 10% first-attempt masks. A retry in the independent case misses with probability 0.1. In the persistent case the first absence persists. For burst loss, the first tick is missing with probability 0.1. A lost tick is followed by another lost tick with probability 0.8. An available tick transitions to loss with probability 1/45. This gives stationary probability 0.1. A retry at a missing burst tick fails with probability 0.8 on a separate draw and never affects the next tick.

The mixed case switches between those three masks every 64 examples according to a shuffled list of 16 blocks. Each mode contributes five blocks and a uniformly chosen mode contributes one extra. Adjacent blocks can use the same mode. The burst process continues in the background when other masks are selected. Mixed loss is reused unchanged for the mixed compound cases.

## Drift

Step offsets start at zero-based tick 467 and shift by 0.025. A ramp changes linearly from zero to 0.04 across the full sequence. Signs alternate by registered seed position, positive for the first seed. Fine-only steps affect the fine reading alone. Shared shifts affect both cues, leaving their difference unchanged. The noisy zero standard also experiences the same shifts, and remains available during missing task readings. This separate reference is an assumed experimental resource. There is no clipping or change to evaluation labels.

The compound cases pair mixed loss with the shared ramp or fine-only step, and burst loss with the shared step.

## Reproduction

The Python standard library uses four independent random streams per seed, each initialized with `100 * seed + offset`.

| Offset | Use |
| --- | --- |
| 1 | Shuffle the region-ordered test examples. |
| 2 | Draw two uniforms per tick, first for initial masks and second for possible retries. The same uniforms pair conditions. |
| 3 | Choose the extra mode from independent, persistent and burst, append it to that list repeated five times, then shuffle the blocks. |
| 4 | Draw coarse reference noise uniformly in ±0.002, then fine reference noise uniformly in ±0.001 per tick. |

Run `python3 -m unittest discover -s tests -p test_scenarios.py -v` for fixture checks.
