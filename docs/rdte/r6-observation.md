# Requesting an extra synthetic reading

Use `Observation(value, sample_id)` as the zero-argument callback. The fixture accepts an unsigned 64-bit sample identifier. It defers reading the simulated binary64 value until the callback runs. The first call either returns the exact value in [−1.004, 1.004] or raises `ValueError`. Failed calls count. Further calls raise `ValueError` without executing the VM again. Inspect `calls` to count requests.

The [finite proposer](proposal.md) learns once from split 1 with the request `accumulator rises results` withheld. Two synthetic register writes carry a zero sentinel followed by a positive integer combining the sample identifier plus one and the binary64 payload. The interpreter runs the learned three-instruction sensor. The fixture checks the complete VM trace and separately checks the sensor output against the requested sample and the original bits. Trace checking matters because a duplicate write may disappear when the sensor filters for rising values.

The experiment charges one request per attempted callback. The underlying fine value already exists in the simulated paired fixture. This measures the cost of invoking the synthetic observation path. It provides no evidence about physical sensor precision, hardware latency, authentication or data availability on a connected target.

Run `python3 -m unittest discover -s tests -p test_observation.py -v` from the workbench root.
