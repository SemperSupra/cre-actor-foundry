"""One fixed-budget online decision stream, with no evaluator imports."""
from bisect import bisect_right
import json
import math
import sys

ORDER = (0, 2, 3, 1)


def valid(value, limit):
    return type(value) is float and math.isfinite(value) and abs(value) <= limit


class Router:
    def __init__(self, mode, cuts):
        if mode not in ("fixed", "boundary"):
            raise ValueError("unrecognized policy")
        if (len(cuts) != 3 or not all(valid(x, 1.) for x in cuts)
                or not cuts[0] < cuts[1] < cuts[2]):
            raise ValueError("bad cutoffs")
        self.cuts = cuts
        self.mode = mode
        self.offset = (0., 0.)
        self.last = -32
        self.remaining = 512

    def refresh(self, tick, ask):
        self.remaining -= 2
        pair = ask("reference")
        if (type(pair) is not list or len(pair) != 2 or not valid(pair[0], 1.08)
                or not valid(pair[1], 1.004)):
            return False
        self.offset, self.last = pair, tick
        return True

    def distance(self, value):
        return min(abs(value - cut) for cut in self.cuts)

    def step(self, tick, raw, ask):
        # Keep two attempts for every future periodic pair, even after losses.
        reserve = 2 * (31 - tick // 32)
        if tick % 32 == 0 and not self.refresh(tick, ask):
            return None, raw - self.offset[0], "no_reference"
        cue = raw - self.offset[0]
        if not valid(cue, 1.08):
            return None, cue, "invalid"
        if self.distance(cue) > .088:
            return ORDER[bisect_right(self.cuts, cue)], cue, "answer"
        for _ in range(2):
            if self.remaining <= reserve:
                return None, cue, "budget"
            self.remaining -= 1
            reading = ask("read")
            if reading is not None:
                break
        if reading is None:
            return None, cue, "missing"
        if not valid(reading, 1.004):
            return None, cue, "invalid"
        fine = reading - self.offset[1]
        if not valid(fine, 1.004) or abs(fine - cue) > .084 + 1e-12:
            return None, cue, "invalid"
        if (self.mode == "boundary" and tick - self.last >= 8
                and .008 < self.distance(fine) <= .033):
            if self.remaining - reserve < 2:
                return None, cue, "budget"
            if not self.refresh(tick, ask):
                return None, cue, "no_reference"
            cue, fine = raw - self.offset[0], reading - self.offset[1]
            if (not valid(cue, 1.08) or not valid(fine, 1.004)
                    or abs(fine - cue) > .084 + 1e-12):
                return None, cue, "invalid"
        if self.distance(fine) <= .008:
            return None, cue, "ambiguous"
        return ORDER[bisect_right(self.cuts, fine)], cue, "answer"


def exchange(request):
    print(json.dumps(request), flush=True)
    return json.loads(input())


if __name__ == "__main__":
    actor = Router(*json.loads(input()))
    for tick, line in enumerate(sys.stdin):
        print(json.dumps(actor.step(tick, json.loads(line), exchange), allow_nan=False), flush=True)
