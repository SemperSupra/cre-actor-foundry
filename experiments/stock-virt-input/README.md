# Stock virt fixed serial receive and transmit test

Two original small standalone teaching programs on stock AArch64 and RV64
virtual boards receive exactly 8 harmless ASCII bytes after a fixed READY
marker. The fixed matching literal must yield PASS, the explicit mismatch
must yield FAIL, and a fresh matching repeat must yield PASS. The host checks
byte equality and bounded retirement, retaining fixed input and actual
output receipts. No arbitrary commands, target firmware, network, private
input, actor or controller integration.

This is ordinary functional serial RX/TX coverage on the named stock
emulator, not complete UART conformance, electrical/timing fidelity,
production reliability, benchmarking, or operational release evidence.
