"""One requested fine reading through a bounded synthetic VM sensor."""
from struct import pack, unpack

from cre_foundry.oracle import Event, execute
from cre_foundry.proposal import Proposer, observe, training_rows

REQUEST = "accumulator rises results"
SOURCE, _ = Proposer(training_rows(1)).propose(REQUEST)


def _read(value, sample_id):
    if type(value) is not float or not -1.004 <= value <= 1.004:
        raise ValueError("invalid simulated reading")
    # Positive even for +0.0 at sample zero. The first write is a sentinel.
    bits = int.from_bytes(pack(">d", value), "big")
    frame = ((sample_id + 1) << 64) | bits
    trace = execute((("set", "r0", 0), ("set", "r0", frame)))
    # An output alone cannot expose a duplicate write filtered by 'rises'.
    expected = (Event(0, "register-write", "r0", 0, 0),
                Event(1, "register-write", "r0", 0, frame))
    if (type(trace) is not tuple or len(trace) != 2
            or any(type(e) is not Event or type(e.pc) is not int
                   or type(e.before) is not int or type(e.after) is not int for e in trace)
            or trace != expected):
        raise ValueError("unexpected observation trace")
    result = observe(SOURCE, trace)
    if type(result) is not tuple or len(result) != 1 or type(result[0]) is not int:
        raise ValueError("malformed observation")
    tag, payload = divmod(result[0], 1 << 64)
    if tag != sample_id + 1 or payload != bits:
        raise ValueError("stale or changed observation")
    return unpack(">d", payload.to_bytes(8, "big"))[0]


class Observation:
    """Lazy synthetic fixture. Failed requests count and consume the one read."""

    def __init__(self, value: float, sample_id: int):
        if type(sample_id) is not int or not 0 <= sample_id < 1 << 64:
            raise ValueError("invalid sample id")
        self._sample_id = sample_id
        self._value = value
        self._calls = 0

    @property
    def calls(self):
        return self._calls

    def __call__(self) -> float:
        self._calls += 1
        if self._calls != 1:
            raise ValueError("observation already requested")
        return _read(self._value, self._sample_id)
