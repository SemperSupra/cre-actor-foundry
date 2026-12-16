"""Paired intervention control. Requires a stable XOR bias over each pair."""


def investigate(menu, request, budget):
    # A missing read costs one. Never begin a pair that cannot finish.
    used = 0
    for handle, _ in menu:
        if used + 2 > budget:
            break
        observed = request(handle, "measure")
        used += 1
        if observed is None:
            continue
        calibration = request(handle, "known-zero")
        used += 1
        if calibration is not None:
            return observed ^ calibration
    return None
