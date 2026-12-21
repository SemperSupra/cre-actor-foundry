"""Read-only synthetic investigators. None represents insufficient support."""


def unpack(packet, identity):
    if (type(packet) is tuple and len(packet) == 2 and packet[0] == identity
            and type(packet[1]) is int and packet[1] in (0, 1)):
        return packet[1]


def resolve(key, menu, read, budget, fault_limit):
    # At most two independent domains can be wrong in this contract.
    if type(fault_limit) is not int or fault_limit != 2:
        return None
    votes = [set(), set()]
    used = set()
    for handle, domain in menu.items():
        if budget < 1:
            break
        if domain is None or domain in used:
            continue
        budget -= 1
        bit = unpack(read(handle), (key, handle))
        if bit is None:
            continue
        used.add(domain)
        votes[bit].add(domain)
        if len(votes[bit]) == 3:
            return bit
    return None


def infer(samples):
    """Allow an unknown baseline and at most one unobserved background step."""
    remaining = []
    for dependency in (0, 1):
        residual = [bit ^ (action & dependency) for action, bit in samples]
        if sum(x != y for x, y in zip(residual, residual[1:])) <= 1:
            remaining.append(dependency)
    return remaining[0] if len(remaining) == 1 else None


def observe(key, schedule, read, independent):
    """Use a separate background channel. Both packets must describe this phase."""
    if independent is not True:
        return None
    samples = []
    for phase, action in enumerate(schedule):
        target = unpack(read(phase, "target"), (key, phase, "target"))
        if target is None:
            continue
        reference = unpack(read(phase, "background"), (key, phase, "background"))
        if reference is not None:
            samples.append((action, target ^ reference))
    return infer(samples)
