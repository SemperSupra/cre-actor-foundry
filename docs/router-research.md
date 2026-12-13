# R2 — Outcome-calibrated router research

Source owner: [CRE Actor Foundry private #1](https://github.com/SemperSupra/cre-actor-foundry-private/issues/1). This is a **public synthetic model-mechanics exercise**, not a transformer research reproduction.

## Purpose

Observe the difference between:
1. hand-coded domain routing (R1);
2. a frozen uniform router with independently trained specialists (negative control);
3. an outcome-calibrated softmax router over the same frozen experts.

The router sees the **synthetic domain label**. Each domain receives a separate three-logit row. Each row is trained by differentiating mean squared output error through softmax, while preserving all specialist and host weights. The test data use disjoint RNG seeds. Report probabilities and held-out MSE by domain, with wrong-domain and missing-input controls.

## Scope constraints

- Not the TNG *Bring Your Own Expert* reproduction. No native transformer, top-k routing or token-level activations.
- Not a cold-start comparison: the experts are trained before router calibration.
- No measurable advantage over an equivalently expressive dense model is claimed. R1's dense control also fits.
- The task-domain label makes routing easier than unknown real workloads.
- Router output is a research receipt, not a model approval.

## Research hypotheses for a later native MoE DOE

- Copying a high-use pretrained expert and router row mitigates cold-start collapse relative to random initialization.
- A brief new-expert-only training period before router competition can improve adoption.
- Router-only calibration after composition can recover joint-domain performance, but may trade off general capabilities.
- MoE expert expansion should be compared to *routed* LoRA/MoA and external tool actors, not only naive adapter addition/weight averaging.

Reproduce with `python3 -m cre_foundry.router --seed 23`; independent CI oracle `python3 -m unittest discover -s tests -p test_router.py -v`.
