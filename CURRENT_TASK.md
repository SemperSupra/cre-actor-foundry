# Current task — first blind investigation

## Unfamiliar subsystem milestone

Start with the [blind block investigation and independent controls](docs/rdte/subsystem.md). Verify the typed measurement, resource evidence and retirement independently. Count false claims separately from abstention. Preserve all earlier controls. A guestless laboratory result does not confer runtime admission or model qualification.


## First autonomous investigation

Start with the [guestless QEMU investigation](docs/rdte/investigation.md). Give the actor a resource goal and withhold the condition. Check selected measurements, numerical diagnosis, abstention controls, independent host observations and cleanup. The rule-based baseline uses two existing sensors. Then run the [derived capacity experiment](docs/rdte/capacity.md) to infer what should be measured from solved examples and reuse the validated program on a fresh machine.

For an unfamiliar reservation rule, [ask for a distinguishing example](docs/rdte/active.md) before requesting measurements. Check the restored controls and the cost of each question.

Keep [R8 reliability](docs/rdte/r8.md) and [R12 small transformer training](docs/rdte/r12.md) in parallel. Compare them on their own evidence. The [workflow](.github/workflows/investigation.yml) runs eight independent jobs.

Authority: [CRE Actor Foundry private #1](https://github.com/SemperSupra/cre-actor-foundry-private/issues/1). Read [AGENTS.md](AGENTS.md) and current private [CURRENT_TASK.md](https://github.com/SemperSupra/cre-actor-foundry-private/blob/main/CURRENT_TASK.md); do not duplicate private decision authority.

## Public-safe accepted synthetic increments

- **R1** [PR #1](https://github.com/SemperSupra/cre-actor-foundry/pull/1) merged `c14e9d90fdd672f853437684a1ee2f763b5bd810`; [native run 49071276544](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49071276544): 2/2 jobs SUCCESS, six unit tests, affine expert training/composition/ablation plus synthetic VM fixed sensors.
- **R2** [PR #2](https://github.com/SemperSupra/cre-actor-foundry/pull/2) merged `9616906ffc325e473b8f3f1dfcd28930cca61b70`; [native corrected run 49071549050](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49071549050): 3/3 jobs and ten tests, continuous softmax routing over frozen affine specialists with supplied domain labels. Separate original PR source and checkout SHAs in receipts.
- **R3-A** [PR #4](https://github.com/SemperSupra/cre-actor-foundry/pull/4) merged `86c025e58ca08d2c773c051f66d665e81397cd2b`; [native run 49072136583](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49072136583): three seed jobs SUCCESS, nonlinear two-layer FFN independently trained specialist models and feature-conditioned learned soft router. Test top-1 at inference only; not transformer or token top-k sparse *training*. MSE held-out approximately 0.0045–0.0053 versus uniform approximately 0.44–0.51. Input context nearly perfectly identifies the family; no generality claim.
- **R3-C** [PR #5](https://github.com/SemperSupra/cre-actor-foundry/pull/5) merged `2cf71a9b7705e0a538c760be7102e2c1dab8ca86`; [native run 49072139005](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49072139005): 1/1 job SUCCESS, four unit tests and nine receipt checks. Three newly generated deterministic executable read-only sensors with independent synthetic event oracle and modified-code / spoof / tamper / drop / invalid-target negatives. Not an LLM-generated arbitrary new vantage, secure OS sandbox, native QEMU or hardware qualification.
- **R3 integrated**: `.github/workflows/integrated-rdte.yml` is the all-test qualification gate; see its most recent native run for actual accepted result. All studies use public-safe original synthetic data and standard free-tier Ubuntu 24.04 GHA.

## R4 implementation and evidence

[Training experiments](docs/rdte/r4-sparse.md) exercise one FFN per token during SGD, warm-host expansion and replacement, and controlled baselines. [Sensor experiments](docs/rdte/proposal.md) learn finite programs and checks for specified synthetic gaps. Run both via the README. Verify the source revision, tested checkout, all nine [experiment jobs](.github/workflows/sparse-qualification.yml) and the [regression suite](.github/workflows/integrated-rdte.yml). Use the owning work record for accepted revisions.

## R5 individual and combined performance

Reproduce the [frozen-host and measurement experiments](docs/rdte/r5-composition.md). Inspect every region and seed. Conditions are frozen for this screen. A successful CI job with a false quality decision preserves a negative result. Do not select or promote any model based on the job conclusion.

## R6 selective measurement

Read the [decision rules](docs/rdte/r6-selective.md) and [sensor contract](docs/rdte/r6-observation.md). Compare the primary, stress and retry panels against the original per-region limits. Account for all abstentions and failed readings. Inspect `full` and `selective` for each seed separately. A job success establishes execution integrity only.

## R7 blind experiments

Read the [blinding protocol](docs/rdte/r7-blind.md) and [fixture definitions](docs/rdte/r7-fixtures.md). Preserve the distinction between an observed measurement and a hidden condition. Check all five panel digests, the per-seed decisions, charged reference attempts and previous regression jobs. Verify residual errors against the timing of the latest available reference without feeding that timing analysis back to the worker.

Leave artifact custody, runtime admission and task qualification with their existing owners. No production deployment or real target testing follows from this screen.
