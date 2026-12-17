"""Falsify a single-fault claim. Never infer independence from agreement."""


def sample(reply, key, handle, kind):
    if (type(reply) is tuple and len(reply) == 4 and
            reply[:3] == (key, handle, kind) and
            type(reply[3]) is int and reply[3] in (0, 1)):
        return reply[3]


def decide(key, menu, ask, cap, paired, warranted):
    """Paired mode assumes at most one pair changes bias within its window."""
    seen = set()
    values = []
    changes = []
    left = cap
    for h, domain in menu.items():
        if left < (2 if paired else 1):
            break
        if domain in seen or domain is None:
            continue
        v = sample(ask(h, "read"), key, h, "read")
        left -= 1
        if v is None:
            continue
        if paired:
            c = sample(ask(h, "zero"), key, h, "zero")
            left -= 1
            if c is None:
                continue
            changes.append(c)
            v ^= c
        seen.add(domain)
        values.append(v)
    conflict = (sum(changes) >= 2 if paired else
                min(values.count(0), values.count(1)) >= 2)
    if warranted is not True:
        return None, conflict
    if paired:
        return (values[0] if len(values) >= 2 and len(set(values)) == 1
                else None), conflict
    if not conflict:
        for bit in (0, 1):
            if values.count(bit) >= 2:
                return bit, False
    return None, conflict


def coupling(key, handles, perturb, read):
    """One reversible toggle, four before and four after observations."""
    def scan(phase):
        return {h: sample(read(h, phase), key, h, phase) for h in handles}

    before = scan("before")
    perturb(True)
    try:
        after = scan("after")
    finally:
        perturb(False)
    return {h for h in handles if before[h] is not None and
            after[h] is not None and before[h] != after[h]}
