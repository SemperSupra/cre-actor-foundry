# Current Task — R4 native MoE and generated-instrumentation qualification

Authority: [CRE Actor Foundry private #1](https://github.com/SemperSupra/cre-actor-foundry-private/issues/1). Read [AGENTS.md](AGENTS.md) and current private [CURRENT_TASK.md](https://github.com/SemperSupra/cre-actor-foundry-private/blob/main/CURRENT_TASK.md); do not duplicate private decision authority.

## Public-safe accepted synthetic increments

- **R1** [PR #1](https://github.com/SemperSupra/cre-actor-foundry/pull/1) merged `c14e9d90fdd672f853437684a1ee2f763b5bd810`; [native run 49071276544](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49071276544): 2/2 jobs SUCCESS, six unit tests, affine expert training/composition/ablation plus synthetic VM fixed sensors.
- **R2** [PR #2](https://github.com/SemperSupra/cre-actor-foundry/pull/2) merged `9616906ffc325e473b8f3f1dfcd28930cca61b70`; [native corrected run 49071549050](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49071549050): 3/3 jobs and ten tests, continuous softmax routing over frozen affine specialists with supplied domain labels. Separate original PR source and checkout SHAs in receipts.
- **R3-A** [PR #4](https://github.com/SemperSupra/cre-actor-foundry/pull/4) merged `86c025e58ca08d2c773c051f66d665e81397cd2b`; [native run 49072136583](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49072136583): three seed jobs SUCCESS, nonlinear two-layer FFN independently trained specialist models and feature-conditioned learned soft router. Test top-1 at inference only; not transformer or token top-k sparse *training*. MSE held-out approximately 0.0045–0.0053 versus uniform approximately 0.44–0.51. Input context nearly perfectly identifies the family; no generality claim.
- **R3-C** [PR #5](https://github.com/SemperSupra/cre-actor-foundry/pull/5) merged `2cf71a9b7705e0a538c760be7102e2c1dab8ca86`; [native run 49072139005](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49072139005): 1/1 job SUCCESS, four unit tests and nine receipt checks. Three newly generated deterministic executable read-only sensors with independent synthetic event oracle and modified-code / spoof / tamper / drop / invalid-target negatives. Not an LLM-generated arbitrary new vantage, secure OS sandbox, native QEMU or hardware qualification.
- **R3 integrated**: `.github/workflows/integrated-rdte.yml` is the all-test qualification gate; see its most recent native run for actual accepted result. All studies use public-safe original synthetic data and standard free-tier Ubuntu 24.04 GHA.

## CPE — next independent READY work

1. **R4-A native transformer MoE**: exact-pinned small open license model or custom CPU architecture with actual sparse *token routing*, trainable expert FFNs, cloned vs random expert initialization, frozen-then-unfrozen router, and expert interference/ablation. Existing E0/E1/E2-tiny fixtures are controls, not proof.
2. **R4-B DOE controls**: match optimizer, examples, trainable parameter counts, wall-time/cost and held-out task envelope for dense, routed LoRA/adapters and external-tool actors, using existing Model Spelunker/MarkBench contracts.
3. **R4-C CRE instrumentation creation**: use a model to propose a sensor from a genuine visibility gap; compile and execute in admitted isolated CRE body and compare independent causal observations, including withheld tasks, protector non-bypass and expected failures.
4. **R4-D expert package compatibility**: minimal package points to authoritative Model Artifact Foundry immutable artifact identity, rights, local hydration, host/router/version/qualification and rollback without a duplicate registry.
5. **R4-E model scaling readiness**: benchmark actual free-tier CPU/GPU throughput first. AMD MI300X strategic reserve HOLD pending exact entitlement and measured ROCm viability.

The live connected QEMU target admission remains with [CRE DLE #4](https://github.com/mark-e-deyoung/ghidra-tools/issues/4). Do not treat synthetic code, native GHA success or model-generated proposals as actual firmware/system effects or promotion rights. Work on R4-A/B/D while that dependent path is unavailable.

CLI: `python3 -m unittest discover -s tests -v`. CI and docs in `.github/workflows/` and `docs/rdte/`.
