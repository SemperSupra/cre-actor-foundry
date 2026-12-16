"""Bounded observation of a single request. Ticks are relative to submission."""


def investigate(identity, horizon, read, independent=True):
    """Report the first gap only after complete observation through the deadline."""
    if horizon < 10:
        return "unknown"
    # Two related collectors share a clock. Compare to a separate recorder.
    streams = ["local", "mirror"] + (["reference"] if independent else [])
    observations = []
    for source in streams:
        packet = read(source)
        if packet is None:
            return "unknown"
        covered, rows = packet
        if covered < horizon:
            return "unknown"
        events = sorted((tick, stage) for generation, occurrence, tick, stage in rows
                        if (generation, occurrence) == identity)
        observations.append(events)
    if any(x != observations[0] for x in observations):
        return "unknown"
    events = observations[0]
    stages = ["response", "delivery", "ack"]
    if [s for _, s in events] != stages[:len(events)]:
        return "unknown"
    times = [t for t, _ in events]
    if any(type(t) is not int or not 0 < t <= horizon for t in times):
        return "unknown"
    if len(set(times)) != len(times):
        return "unknown"
    if len(events) < 3:
        return "missing-" + stages[len(events)]
    return "delayed" if times[1] - times[0] > 4 else "normal"
