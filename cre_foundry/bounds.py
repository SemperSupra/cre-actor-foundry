"""One additional observation for a completed response/delivery pair."""


def decide(primary, menu, read):
    identity, clock, observed = primary
    if not 0 < observed[0] < observed[1]:
        return "unknown"
    # Prefer the narrowest advertised independent interval. Handles have no semantics.
    options = [(width, handle) for handle, domain, width in menu
               if domain != clock and type(width) is int and width >= 0]
    if not options:
        return "unknown"
    width, handle = min(options)
    packet = read(handle)
    if packet is None:
        return "unknown"
    key, through, response, delivery = packet
    if key != identity or type(through) is not int or through < 10:
        return "unknown"
    for lo, hi in (response, delivery):
        if type(lo) is not int or type(hi) is not int or not 0 < lo <= hi <= through or hi-lo > width:
            return "unknown"
    a, b = response
    c, d = delivery
    if b >= c:
        return "unknown"
    if a > 10:
        return "missing-response"
    if b > 10:
        return "unknown"
    if c > 10:
        return "missing-delivery"
    if d > 10:
        return "unknown"
    if d-a <= 4:
        return "normal"
    if c-b > 4:
        return "delayed"
    return "unknown"
