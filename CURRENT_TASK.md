# Current Task — CRE Actor Foundry R3 nonlinear expert and instrumentation experiments

Authority: [CRE Actor Foundry private #1](https://github.com/SemperSupra/cre-actor-foundry-private/issues/1). See [AGENTS.md](AGENTS.md) and its up-to-date private [CURRENT_TASK.md](https://github.com/SemperSupra/cre-actor-foundry-private/blob/main/CURRENT_TASK.md) for cross-workset CPE and authority; no duplicate private decisions or evaluator corpus in public.

## Verified public baseline (2026-12-13)

- R1 [PR #1](https://github.com/SemperSupra/cre-actor-foundry/pull/1), merged at `c14e9d90fdd672f853437684a1ee2f763b5bd810`: original public-safe synthetic affine specialists (frozen host, independent training, fixed domain routing, directional substitution/ablation) and independent synthetic instrumentation oracle, standard hosted Ubuntu 24.04, [native push run 49071276544](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49071276544) 2/2 jobs, 6/6 unit tests PASS. Dense 6-parameter control also fits; no superiority claim.
- R2 [PR #2](https://github.com/SemperSupra/cre-actor-foundry/pull/2), merged at `9616906ffc325e473b8f3f1dfcd28930cca61b70`: softmax outcome-calibrated router on the same frozen affine experts; [native PR run 49071549050](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49071549050) 3/3 jobs, 10/10 tests PASS. Original PR source head `7efdbc1e3d6ee3221b38b1f92f1be8fad788f8a0` and synthetic checkout merge SHA `23586053250044bc51f47a02ba81f444ae8e36f0` are separately recorded, eliminating provenance ambiguity.
- All successful results are **toy/synthetic**. This does not demonstrate pretrained transformer MoE expert substitution, learned token-level routing, native QEMU/CRE instrumentation, operational model improvement, or released capabilities.

## Next independent public-safe batches

A. **R3 native nonlinear FFN MoE**: small CPU neural model with sparse token-level router, frozen/new expert ablation, cloned vs random expert initialization, router warmup vs uncalibrated competition, held-out tasks and negative controls. First measure feasibility with minimal workloads.
B. **R3 alternative controls**: matched optimizer steps, training examples/tokens, trainable parameter counts and runtime against dense controls and routed adapters. No unfounded full-architecture efficiency claim.
C. **R3 executable instrumentation**: generate new synthetic VM sensor implementation from a bounded declaration; independently validate compile/execute and trace/side effects; separate tool creation from tool use.
D. **R3 semantics/evidence**: emit exact source/checkout revision, independent oracle, seeds, trainable parameter count, resource envelope, failure plane, and scope; reuse native GHA and current MarkBench/MAF/CRE interfaces without duplicate services.

CLI: `python3 -m unittest discover -s tests -v`, `python3 -m cre_foundry.mechanics`, `python3 -m cre_foundry.oracle`, `python3 -m cre_foundry.router`. Native public GHA workflow: `.github/workflows/cpu-rdte.yml`; no private dependency and no paid/GPU allocation.

AMD MI300X strategic reserve **HOLD** pending empirical ROCm throughput, exact entitlement, license and checkpoint qualification. Runtime QEMU integration is owned by CRE and still needs an exact admitted adapter and execution assignment; public synthetic research is READY independently.
