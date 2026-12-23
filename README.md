<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/wordmark-dark.svg">
  <img src="brand/wordmark-light.svg" width="460" alt="CRE-actor Foundry">
</picture>

# CRE-actor Foundry — public CPU-first workbench

[Brand assets and favicon guide](brand/README.md)


## Unfamiliar subsystem milestone

Start with the [blind block investigation and independent controls](docs/rdte/subsystem.md). Verify the typed measurement, resource evidence and retirement independently. Count false claims separately from abstention. Preserve all earlier controls. A guestless laboratory result does not confer runtime admission or model qualification.


## First autonomous investigation

Start with the [guestless QEMU investigation](docs/rdte/investigation.md). Give the actor a resource goal and withhold the condition. Check selected measurements, numerical diagnosis, abstention controls, independent host observations and cleanup. The rule-based baseline uses two existing sensors. Then run the [derived capacity experiment](docs/rdte/capacity.md) to infer what should be measured from solved examples and reuse the validated program on a fresh machine.

For an unfamiliar reservation rule, [ask for a distinguishing example](docs/rdte/active.md) before requesting measurements. Check the restored controls and the cost of each question.

Keep [R8 reliability](docs/rdte/r8.md) and [R12 small transformer training](docs/rdte/r12.md) in parallel. Compare them on their own evidence. The [workflow](.github/workflows/investigation.yml) runs eight independent jobs.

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

## R7 hidden failure conditions

[Run the blinded loss, drift and compound experiments](docs/rdte/r7-blind.md). The actor sees one observation at a time. The evaluator retains condition labels and scores every decision and abstention. [Five public jobs](.github/workflows/blind-screen.yml) run the three original panels and two hidden-timing follow-ups, with up to three jobs in parallel.

## R6 selective observation

[Compare the costs of always routing, requesting a fine measurement and withholding an answer](docs/rdte/r6-selective.md). Run `python3 -m cre_foundry.selective`, `python3 -m cre_foundry.selective --stress` and `python3 -m cre_foundry.retry`. Each emits one JSON record per seed. The experiment measures requests to a synthetic VM. It makes no claim about hardware.

## R5 independent composition

[Compare two separately trained specialists on a frozen host](docs/rdte/r5-composition.md). Run `python3 -m cre_foundry.compose` and `python3 -m cre_foundry.precision`. The latter pairs two simulated measurement precisions. Inspect each JSON `quality` result independently of CI success.

## R4 CPU experiments

- [Sparse token training and matched controls](docs/rdte/r4-sparse.md) cover three seeds, 12 intervention combinations and dense, residual adapter and nearest-neighbor comparisons. Run `python3 -m cre_foundry.sparse --seed 23`.
- [Learned sensor proposals](docs/rdte/proposal.md) use a finite synthetic event language and independent expected outputs. Run `python3 -m cre_foundry.proposal`.
- [Independent jobs](.github/workflows/sparse-qualification.yml) report source, checkout, process timing and memory. Numerical comparisons are exploratory.

Model Artifact Foundry remains the authority for artifact identity, licensing, custody and hydration. This repository does not mint a competing model registry or approve releases.

## R3 independent experimental batches

Two additional [owner-scoped](https://github.com/SemperSupra/cre-actor-foundry-private/issues/1) public-safe experimental branches have been natively qualified and merged:

- **Nonlinear feature-routed neural specialists:** [R3-A](docs/rdte/r3-nonlinear.md), [PR #4](https://github.com/SemperSupra/cre-actor-foundry/pull/4), three native seeds [run 49072136583](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49072136583). Each specialist is a small trainable two-layer FFN, and the router chooses using a continuous feature rather than being directly passed a family label. Hard top-1 inference is evaluated, but training routing remains soft/differentiable.
- **Executable sensor code generation:** [R3-C](docs/rdte/r3-sensors.md), [PR #5](https://github.com/SemperSupra/cre-actor-foundry/pull/5), [native run 49072139005](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49072139005). Deterministic generated code runs in an interpreter subprocess; external fixed fixtures reject spoof/tamper/omit. This is **not** LLM-driven autonomous instrumentation generation or native QEMU runtime.

Reproduce all scopes with `python3 -m unittest discover -s tests -v`; run each receipt command with `python3 -m cre_foundry.nonlinear --seed 23` and `python3 -m cre_foundry.synthesizer`. [Full integration CI](.github/workflows/integrated-rdte.yml) asserts all source-adjacent tests together. No paid/cloud GPU or private inputs used.
