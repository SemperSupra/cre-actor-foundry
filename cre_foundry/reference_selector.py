"""One faulty external domain per epoch, if explicitly warranted.

A menu maps opaque handles to failure domains. None marks a local source.
Only availability and disagreement penalties persist between epochs.
"""


class Selector:
    def __init__(self, adaptive=True, spread=False):
        self.adaptive = adaptive
        self.spread = spread
        self.penalty = {}

    def decide(self, epoch, menu, request, budget, max_faults):
        if type(max_faults) is not int or max_faults != 1 or budget < 2:
            return None
        pending = [h for h in menu if menu[h] is not None]
        votes = {}
        attempted = set()
        for remaining in range(budget, 0, -1):
            eligible = [h for h in pending if menu[h] not in votes]
            if not eligible or len({menu[h] for h in eligible} | set(votes)) < 2:
                break
            if remaining == 1 and not votes:
                break
            if self.adaptive:
                handle = min(eligible, key=lambda h: (
                    self.spread and menu[h] in attempted,
                    self.penalty.get(h, 0), menu[h] in attempted))
            else:
                handle = eligible[0]
            domain = menu[handle]
            attempted.add(domain)
            pending.remove(handle)
            packet = request(handle)
            if (not isinstance(packet, tuple) or len(packet) != 3 or
                    packet[:2] != (epoch, handle) or type(packet[2]) is not int or
                    packet[2] not in (0, 1)):
                self.penalty[handle] = 2
                continue
            bit = packet[2]
            self.penalty[handle] = 0
            votes[domain] = (handle, bit)
            if sum(value == bit for _, value in votes.values()) >= 2:
                for other, value in votes.values():
                    if value != bit:
                        self.penalty[other] = 1
                return bit
        return None
