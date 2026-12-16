# Learned synthetic transition sensors

Run `python3 -m cre_foundry.proposal` for JSON or `python3 -m unittest discover -s tests -p test_proposal.py -v` for regression checks. Both use the standard library and the existing synthetic VM. Exit zero requires both partitions and every control to pass.

Each pair of programs has identical terminal values and per-target write counts. A terminal snapshot cannot distinguish the requested transitions. A three-word request names a stream, transition and desired output. Five categorical naive Bayes heads learn the three instructions plus a two-event test stream and expected test vector. The interpreter accepts only selection, comparison with the previous matching write, and emission. It consumes at most 64 synthetic events. There is no host code evaluation.

Each fit uses 18 of 27 compositions. The withheld triples satisfy `(stream + transition + output) % 3 == split` with zero-based indices. The receipt includes both trajectories, proposed programs, generated checks, observed values and training digests. The hand-derived paired outputs are independent of the model and its self-tests. A control deliberately rotates the stream labels for both the sensor and its test. A passing self-test alongside a failing independent witness is required for every such control. Five invalid requests are scored separately.

## Development evidence

- The initial exploratory fit assumed equal class support. Two equality requests shared a test vector, tying the leading scores for two other requests. The candidate stopped on an ambiguous prediction. The corrected estimator uses per-label support, Laplace smoothing and a uniform class prior.
- The next exploratory run matched 8 of 9 witnesses. The second program writes port 1 at PCs 4, 12, 20, 28 and 36 with values 22, 22, 21, 28 and 26. The original witness put the first fall at 12. The trace and instruction offsets independently put it at 20. A regression test preserves this correction.
- Split 0 stays exploratory. With the estimator fixed, split 1 retrains from scratch, shifts the nine withheld combinations and introduces two different histories. The partitions share vocabulary and some training examples. They do not constitute 18 independent trials.

This measures composition within a fixed vocabulary and a read-only synthetic instruction set. The caller supplies the gap. It does not demonstrate autonomous gap discovery, new primitive invention, a general code model, OS isolation or connected device behavior.
