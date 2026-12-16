# Independent timing bounds

Run `python3 -m cre_foundry.bounds_lab recovery`, then repeat with `windows` and `recorder`. The previous three-collector policy runs separately for comparison. The new policy receives one primary pair and can request one additional packet. It selects by declared clock domain and advertised interval width. This is a fixed policy with evaluator labels withheld by interface convention.

Tick 10 is inclusive. A response or delivery strictly later counts as absent by the deadline. The actor can use retrospective coverage through tick 14. Latency over four ticks counts as delayed. Intervals spanning the boundary require abstention. The recorder panel deliberately retains an incorrect result when the supposedly independent clock supplies plausible false bounds. Passing CI means that failure was reproduced. No native device behavior is asserted.
