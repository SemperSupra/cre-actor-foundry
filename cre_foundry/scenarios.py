"""Evaluator-only paired schedules. Never send a Sample to a routing actor."""
from dataclasses import dataclass
import random

from cre_foundry.sparse import Token

SEEDS = (3607, 3701, 3803, 3907, 4001, 4111, 4201, 4303, 4409, 4513)
PHASE_SEEDS = (4603, 4703, 4801, 4903, 5003, 5101, 5209, 5303,
               5407, 5501, 5603, 5701, 5801, 5903, 6007, 6101)
PHASE_PANELS = {"phase_clean": ("fine_step", "shared_step"),
                "phase_mixed": ("mixed_step", "mixed_shared")}


def step_tick(seed):
    if seed in SEEDS:
        return 467
    bins = list(range(16))
    random.Random(73129).shuffle(bins)
    rng = random.Random(100*seed+5)
    return 256 + 32*rng.randrange(16) + 2*bins[PHASE_SEEDS.index(seed)] + rng.randrange(2)


PANELS = {
    "loss": ("clean", "iid", "persistent", "burst", "mixed"),
    "drift": ("fine_step", "shared_step", "shared_ramp"),
    "compound": ("mixed_ramp", "mixed_step", "burst_step"),
}


@dataclass(frozen=True)
class Sample:
    token: Token
    cue: float
    fine: float
    lost: tuple[bool, bool]
    reference: tuple[float, float]


def _losses(seed):
    """Advance the latent process every tick regardless of actor requests."""
    draws = random.Random(100*seed+2)
    order = random.Random(100*seed+3)
    modes = ["iid", "persistent", "burst"]
    blocks = modes*5 + [order.choice(modes)]
    order.shuffle(blocks)
    probability = .10
    for mode in blocks:
        for _ in range(64):
            u, v = draws.random(), draws.random()
            burst = u < probability
            probability = .80 if burst else 1/45
            outcomes = {"clean": (False, False), "iid": (u < .10, v < .10),
                        "persistent": (u < .10, u < .10), "burst": (burst, v < .80)}
            outcomes["mixed"] = outcomes[mode]
            yield outcomes


def schedule(seed, case, groups):
    """Pair a frozen R6 test set across conditions, with hidden per-tick effects."""
    phase = seed in PHASE_SEEDS
    seeds = PHASE_SEEDS if phase else SEEDS
    panels = PHASE_PANELS if phase else PANELS
    if type(seed) is not int or seed not in seeds:
        raise ValueError("unregistered seed")
    if not any(case in cases for cases in panels.values()):
        raise ValueError("unregistered condition")
    if len(groups) != 4 or any(len(g) != 256 or any(t.region != i for t, _ in g)
                               for i, g in enumerate(groups)):
        raise ValueError("expected four ordered regions of 256 test examples")
    items = [item for group in groups for item in group]
    random.Random(100*seed+1).shuffle(items)
    reference = random.Random(100*seed+4)
    sign = 1 if seeds.index(seed) % 2 == 0 else -1
    onset = step_tick(seed)
    loss = case.split("_")[0] if case in PANELS["compound"] or case == "mixed_shared" else case
    if case in PANELS["drift"]:
        loss = "clean"
    rows = []
    for tick, ((token, z), mask) in enumerate(zip(items, _losses(seed), strict=True)):
        bias = 0.
        if (case.endswith("_step") or case == "mixed_shared") and tick >= onset:
            bias = sign*.025
        elif case.endswith("_ramp"):
            bias = sign*.04*tick/(len(items)-1)
        coarse_bias = 0. if case in ("fine_step", "mixed_step") else bias
        zero = (reference.uniform(-.002, .002) + coarse_bias,
                reference.uniform(-.001, .001) + bias)
        rows.append(Sample(token, token.cue+coarse_bias, z+bias, mask[loss], zero))
    return rows
