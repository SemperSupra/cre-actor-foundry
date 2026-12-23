# Stock virt console functional and performance pilot

This standalone experiment uses original teaching programs on stock QEMU
AArch64 and RV64 virt boards. Each sends a deterministic 17-byte text line
256 or 4096 times, then a 5-byte DONE marker. The host checks every byte
from a normal serial stream and bounds each fresh guest process.

Prespecified design: 4 independent hosted allocations per architecture;
4 within-allocation pairs, 2 short-long and 2 long-short with seeded
order. Unit of replication for between-allocation inference is allocation,
not the 8 repeated guest invocations. Outcome is host monotonic time from
Popen to host receipt of the complete verified output. First observation
and last observation also recorded; times include startup, scheduling and
host pipe overhead, not guest or hardware UART timestamps. No selective
retry; missing/incomplete allocation is reported separately.

Primary summary: each allocation's median of 4 paired long/short total
wall-time ratios. Report each of the 4 independent ratios per architecture
and a descriptive median/range; do not make a confirmatory inference off
this small pilot. No native baseline, physical UART baud/conformance suite,
cross-architecture causal comparison, full-system virtualization-tax or
production suitability claim. No actor/controller, target, private input,
or guest network.
