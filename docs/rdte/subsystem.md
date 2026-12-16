# Blind block diagnosis and independent controls

The investigator must explain whether a named synthetic storage backend meets a writable-capacity requirement. Previously it had CPU and memory measurements. A bounded learner receives solved observations from several query families and induces typed paths for size and access. It only accepts a unique match. A separate validator challenges the program on new examples and misleading fields before reuse. No generated source is executed. The evaluator provides the goal, permitted queries, example vocabulary and device identity.

The native exercise uses unprivileged Linux and distribution QEMU as in [the first investigation](investigation.md). It starts a paused Q35 process with two blank temporary raw files, no running guest and no network. The actor never receives the expected label, launch arguments, host data or filenames. It sees only the projected readings and required byte count. One read-only block query is charged per machine. The evaluator checks the selected backend against the file length and open descriptor access flags of its own child. Five unattached controls record agreement or disagreement separately. No finding is accepted from these controls. The five scored processes each attach the specimen to a virtio block device and require complete agreement between QMP, requested configuration and host evidence before the actor receives the reading. Each process must exit. Fresh machines cover read-only, undersized, both, restored and surplus allocations. This checks configuration, without attempting guest writes or claiming application performance.

## Execute

Run from the public root. [Eight independent jobs](../../.github/workflows/subsystem.yml) emit JSON and SHA-256, with checkout, resource use and job identity separate from deterministic data.

```sh
python3 -B -m unittest discover -s tests -p test_subsystem.py -v
for p in A B C; do python3 -B -m cre_foundry.corroborate "$p"; done
python3 -B -m cre_foundry.projection D
python3 -B -m cre_foundry.block_lab
for p in F G; do python3 -B -m cre_foundry.scale "$p"; done
python3 -B -m cre_foundry.projection H
```

- A tests plausible incorrect demonstrations. B changes the reservation to 4, 12 or 14 MiB, outside the worker's hypotheses. C tests shared errors and missing corroboration. Each condition reuses twelve synthetic allocations with two supplied resource values. The one-answer policy uses the previous isolated worker. The second check prices an additional solved example with smaller units. The witness policy then checks simulated usable memory when answers agree. Unknown, wrong and correct are separate. A correct capacity with a wrong reservation is still a false claim. Rows contain actual reserve and capacity, claimed reserve and capacity, second answer, usable memory and the three decisions. Shared false sources can agree.
- D challenges field discovery under renamed and ambiguous evidence. E applies the frozen projection to actual QEMU output. H reopens a data-only projection in a fresh interpreter, checks two held-out fixtures and rejects changed bytes. A trusted expected digest and compatible schema are assumed.
- F increases total feed-forward width from 6 to 48 in the causal pilot. Train CPU and RAM margin retrieval first, then storage. G starts from the same sparse checkpoint, comparing a frozen model, replacement of branch 1, two extra hidden units per branch as a residual adapter, and twelve extra units per branch as expansion. Expansion shares the existing gate. Replacement updates only when selected. The direct symbolic control receives the feature definitions. Each pair of counts gives old correct out of 768 and new correct out of 384. Seeds reuse the same test split. Wall time, trainable parameters and compute differ. These tiny networks are separate from the rule-based investigator.

## A second investigation prompted by the first

The initial paired run found a real discrepancy. With no attached device, three backends configured as writable reported writable policy via QMP while their host descriptors were read-only. Thus writable policy alone could incorrectly imply readiness. See [the paired run](https://github.com/SemperSupra/cre-actor-foundry/actions/runs/49904080402).

Run `python3 -B -m cre_foundry.association` on the same Linux setup. Four calibration machines vary attachment and configured access independently. The learner receives string field names and PCI-derived calibration labels. The first run failed to select a unique presence indicator. An extra calibration process changes only the connected device identifier on a matched configuration. The learner also receives the names of fields whose values changed. Only their intersection with the attachment predictors can qualify, with a unique result and independent admission of the expected typed operation on the QMP device association field. No field values from the intervention are supplied to the actor. A distractor disk remains connected throughout. Each fresh trial uses one block query and one separate PCI query. Neither filenames nor the requested launch state enter the scored worker. Linux independently checks backing length and actual descriptor mode. Both QMP queries share an emulator and cannot be treated as independent hardware witnesses.

Four fresh pairs vary only the virtual attachment within each pair. A machine is ready for this narrow configuration check when the device is present, reported writable and large enough. A finding requires the host checks to pass. The original size and access policy is replayed on the same observations. Four additional packet mutations test a stale marker, missing PCI inventory, missing association and explicit disagreement. Freshness is supplied by the harness. The marker test does not establish a general stale-event detector. No guest I/O, arbitrary programs or installed tools are involved.
