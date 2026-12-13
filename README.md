# CRE Actor Foundry — public CPU-first workbench

Authority and continuation: [private CRE Actor Foundry #1](https://github.com/SemperSupra/cre-actor-foundry-private/issues/1). Read [AGENTS.md](AGENTS.md), then [CURRENT_TASK.md](CURRENT_TASK.md).

This repository contains **original synthetic, public-safe experiments** for studying whether expertise can be trained, replaced and composed in bounded mechanisms. It does **not** contain private CRE targets, firmware, training corpora, checkpoint weights or inference credentials.

## Reproduce

Python 3.11+ standard library only; no install step or external services:

```sh
python3 -m unittest discover -s tests -v
python3 -m cre_foundry.mechanics --seed 23
python3 -m cre_foundry.oracle
```

[CI](.github/workflows/cpu-rdte.yml) runs the mechanics and instrumentation lanes as separate jobs on standard public `ubuntu-24.04` runners, max two jobs concurrently, fail-fast disabled, 10-minute cap. Each outputs a machine-readable JSON receipt including both the original source-head SHA and the checked-out SHA (different on pull requests).

### Mechanics

Three affine experts (6 trainable parameters total) with **hard-coded semantic routing**. The baseline expert is trained once; two new experts are trained independently from that same frozen initialization. Held-out data measure each alone, their composition, native-slot-like *naive replacement*, ablation and a directional substitution matrix. A **six-parameter** dense linear control is fit on the combined training data. This control is capacity matched **but optimizer/compute is not matched**. These measurements **do not** establish transformer MoE expert substitutability or learned routing, and the synthetic domain tags make routing artificially easy.

### Instrumentation

An original synthetic register/memory/port VM. Declaratively specified sensors observe instrumented traces; separately hand-authored expected fixtures validate results. Tampered, omitted, spoofed, wrong-target and unsupported-vantage controls must fail closed. No actual QEMU, device execution, model-generated instrumentation or protector bypass is involved.

## Next experimental fronts

- Learned router with cold-start ablation; clone-warm-start vs random and frozen-vs-calibrated router.
- Matched optimizer, data and training-compute controls; small PyTorch MoE only after stdlib baseline native qualification.
- Real QEMU CRE target integration through CRE-owned fixtures with independent oracles and provenance; do not copy private source into hosted public jobs.
- Adapter routing vs native expansion vs conventional external tool actor; all compare against actual executed task outcomes.

Model Artifact Foundry remains the authority for artifact identity, licensing, custody and hydration. This repository does not mint a competing model registry or approve releases.
