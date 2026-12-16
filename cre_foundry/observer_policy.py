"""Online slot selection using only observed measurements and retry history."""
from bisect import bisect_right
from collections import deque
from math import isfinite

ORDER = (0, 2, 3, 1)


def _valid(value):
    return type(value) is float and isfinite(value)


class Policy:
    """One instance per stream. Only an explicit absence permits a retry."""

    def __init__(self, name, cuts):
        if name not in ("guard", "retry", "paced", "reference", "fast", "fixed", "fast_fixed"):
            raise ValueError("unknown policy")
        if (not isinstance(cuts, (tuple, list)) or len(cuts) != 3
                or not all(map(_valid, cuts)) or not cuts[0] < cuts[1] < cuts[2]):
            raise ValueError("expected three increasing finite cuts")
        self.name = name
        self.cuts = tuple(cuts)
        self.cadence = {"reference": 32, "fast": 16, "fixed": 32, "fast_fixed": 16}.get(name)
        self.tick = 0
        self.offsets = (0., 0.)
        self.failures = deque(maxlen=4)
        self.skip = 0

    @staticmethod
    def _calibrate(reference):
        try:
            pair = reference()
        except (ValueError, OSError):
            return None
        if (not isinstance(pair, (tuple, list)) or len(pair) != 2 or not all(map(_valid, pair))
                or abs(pair[0]) > 1.08 or abs(pair[1]) > 1.004):
            return None
        return tuple(pair)

    def _read(self, cue, read):
        try:
            value = read()
        except (ValueError, OSError):
            return None, "invalid"
        if value is None:
            return None, "missing"
        if not _valid(value):
            return None, "invalid"
        fine = value - self.offsets[1]
        if abs(fine) > 1.004 or abs(fine - cue) > .084 + 1e-12:
            return None, "invalid"
        return fine, "ok"

    def step(self, cue, read, reference):
        """Return (slot or None, corrected coarse cue, decision reason)."""
        if self.cadence and self.tick % self.cadence == 0:
            self.offsets = self._calibrate(reference)
        self.tick += 1
        if self.offsets is None or not _valid(cue):
            return None, 0., "invalid"
        cue -= self.offsets[0]
        if abs(cue) > 1.08:
            return None, cue, "invalid"
        if all(abs(cue - cut) > .088 for cut in self.cuts):
            return ORDER[bisect_right(self.cuts, cue)], cue, "answer"

        fine, status = self._read(cue, read)
        if status == "missing" and self.name != "guard":
            if self.skip:
                self.skip -= 1
                return None, cue, "missing"
            fine, status = self._read(cue, read)
            if self.name in ("paced", "reference", "fast"):
                self.failures.append(status == "missing")
                if len(self.failures) == 4 and sum(self.failures) >= 3:
                    self.skip = 3

        if status != "ok":
            return None, cue, status
        if any(abs(fine - cut) <= .008 for cut in self.cuts):
            return None, cue, "ambiguous"
        return ORDER[bisect_right(self.cuts, fine)], cue, "answer"
