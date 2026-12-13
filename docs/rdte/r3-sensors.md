# R3-C — Executable instrumentation creation (synthetic only)

Owner: [CRE Actor Foundry private #1](https://github.com/SemperSupra/cre-actor-foundry-private/issues/1). Input corpus: original synthetic VM from `cre_foundry.oracle`.

## Independent execution steps

`python3 -m unittest discover -s tests -p test_synthesizer.py -v`

`python3 -m cre_foundry.synthesizer`

1. Admit a structured `SensorSpec(kind,target)` using narrow allowlists (register, memory, port addresses).
2. Generate **actual runnable Python source**, deterministically from vetted templates, with a SHA-256 source digest.
3. Re-render and compare source before any execution; modified source fails closed.
4. Execute generated source using `python -I -S -c` in a **separate disposable subprocess** with an exact synthetic event trace.
5. Verify the returned events against independently authored expected fixtures, not the generated program's own claims.
6. Negative tests reject dropped, spoofed, tampered events, unsupported vantages, out-of-range addresses, noncanonical targets and modified source.

## Provenance and limitations

This is concrete **tool creation**, beyond merely selecting a previously instantiated sensor, but deterministic template compilation is **not autonomous LLM design**. A separate Python interpreter is **not an OS-level security sandbox**; production untrusted code must use CRE's admitted isolated body/protectors. There is no live QEMU connection, no physical hardware effect, no external code execution authority, no private firmware and no sensor approval. The next R3 work should ask a candidate model to produce new sensors from a bounded capability gap, then independently compile/execute/qualify them in an admitted environment; the generator here is a safe baseline and falsification oracle.

Model Artifact Foundry remains responsible for model/artifact custody and identity; no duplicate model registry.
