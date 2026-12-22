# Stock virt RAM functional test

Ordinary standalone educational fixtures for stock AArch64 and RV64 virt
boards. Each program fills its own 64 KiB linked RAM region with 8192
address-indexed 64-bit values, reads all words, checks the values, and
repeats with the complementary pattern. Successful completion is 16384
word comparisons. Each explicit negative build deliberately changes the
expected comparison by one bit; the test must report FAIL instead of PASS.
The host checks the exact single expected line for each of the two builds.

A bounded host timeout is expected after printing. There is no guest OS,
private input, target firmware, network, actor, or operational integration.
This is a fixed basic read/write functional check, not a physical memory
fault test, full architecture test, timing benchmark, or physical-board
equivalence claim.
