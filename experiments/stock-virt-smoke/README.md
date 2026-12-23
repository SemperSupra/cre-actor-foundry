# Stock QEMU virt functional smoke checks

Two independent standard system-emulator tests use original small teaching
programs on the stock virtual ARM64 and RISC-V boards. Each guest executes
an arithmetic operation, stores and reads a word in RAM, compares its
result and emits exactly one fixed console result. No target firmware,
private input, external network, actor/controller, tracing or integration.

The public workflow builds each fixture using distro cross-binutils, runs
stock QEMU TCG with no guest network and a bounded host timeout, and checks
the explicit guest result. A host timeout is expected because the tiny
guest waits after printing; it is not evidence of shutdown functionality.
Failure, missing output, unexpected output duplication or non-timeout
termination fails the check. Output, tool versions and input hashes are
retained as public test artifacts. Run both jobs separately; no shared
mutable state.

This checks ordinary CPU/RAM and serial-console functionality only, not a
particular physical board, timing fidelity, standards conformance, or
operational compatibility.
