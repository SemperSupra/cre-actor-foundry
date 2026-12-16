# Sparse FFN training and controls

Run from the root with Python 3.11+ and the standard library.

```sh
python3 -m unittest discover -s tests -p test_sparse.py -v
for seed in 23 71 103; do python3 -m cre_foundry.sparse --seed "$seed"; done
```

Each run emits one JSON receipt. Check the source and checkout fields before comparing results. Local runs leave them null unless the corresponding CI variables are supplied. A zero exit establishes the execution checks only. The numerical outcomes are observations with no model acceptance threshold.

## Experiment

Each token carries a value and a noisy continuous cue. A latent variable in one of three intervals selects a regression function. Only sampling and evaluation see the interval. Cue noise of ±0.08 makes some boundary cases ambiguous. All samples are synthetic and drawn from the same distribution within each region. The initial gate deliberately favors the outer regions and gives the new middle expert a narrower interval. This is a strong prior. The test measures adaptation with that prior, not discovery from a cold router.

1. Warm two experts on the outside intervals for 12 passes over 256 examples. Independently warm a dense network with the same examples, order, passes and SGD learning rate.
2. Fork the same warm host for each intervention. Add a third expert or replace the second. Initialize from a deep copy of the first expert or a seeded random block. Keep the router fixed, unfreeze it halfway, or train it throughout. Every variant sees 12 passes over the same 384 tokens in the same order. The continued two-expert host is a control for the cost of replacement.
3. Test once per fitted variant on the same 768 reserved examples. Report mean squared error (MSE) overall, on the old outside intervals, and on the new middle interval. Also count absolute errors at most 0.1. Compare old error to the warm host to detect forgetting. The nearest-neighbor tool looks up the closest example by Euclidean distance using both training phases. It has no optimizer. It is an in-process deterministic baseline, not a configured external agent.
4. After random expansion with a live gate, zero the new block, overwrite the second with the third, or exchange their slots. Keep routing fixed and measure without retraining. The resulting errors isolate slot sensitivity. Training all active experts together does not prove that independently packaged experts compose.

Each expert has five tanh units. A unit has two input weights, a hidden bias and an output weight. A linear softmax gate on the cue uses the first logit as a fixed zero. For every token only the winning FFN runs. Its output is multiplied by its probability. SGD differentiates that product locally, holding the discrete winner fixed. All gate rows can change but only the selected block receives an expert gradient. Tests trap reads of inactive blocks and compare every scalar gradient with a central difference away from ties.

| Adaptation model | FFN scalars | Gate scalars | Extra frozen scalars | Active hidden units per token |
| --- | ---: | ---: | ---: | ---: |
| Expanded top-1 | 60 | 4 | 0 | 5 |
| Replaced or continued | 40 | 2 | 0 | 5 |
| Dense | 64 | 0 | 0 | 16 |
| Routed residual adapter | 60 | 4 | 42 | 10 |

The adapter adds a separately routed nonlinear bottleneck to the frozen warm host. Its output layer starts at zero. It is not a low-rank weight update. The 64-scalar match applies to the live adaptation stage of expanded, dense and adapter arms. Frozen schedules reduce trainable counts. Warm-up capacity and per-token compute differ. The comparison controls data, steps and learning rate. It does not equalize wall time or energy. FFN fitting and evaluation seconds are separate. The workflow records process time and peak resident memory. Small samples and repeated evaluation on one synthetic family do not establish superiority on unseen domains, transformer models or real systems.

See [learned sensor programs](proposal.md) for the separate synthetic VM experiment and its refusal and tamper controls.
