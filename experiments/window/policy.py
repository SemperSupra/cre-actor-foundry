"""Bounded evidence consumers for the original lab fixtures."""


def classify(data, epoch, gate, motion):
    pos = 0
    for i in range(8):
        prefix = bytes([253,epoch,(252+i)%256,gate])
        if data[pos:pos+4] != prefix:
            return "unknown"
        pos += 4
        for bit,marker in ((1,65),(2,66)):
            if not gate & bit:
                if data[pos:pos+1]!=bytes([marker]):
                    return "unknown"
                pos += 1
        if data[pos:pos+1]!=b"I":
            return "unknown"
        pos += 1
    if pos!=len(data):
        return "unknown"
    if gate & 3 == 3:
        return "shared stop" if not any(motion) else "unknown"
    if motion[0]:
        return "unknown"
    return "separate" if motion[1] else "missing store"


def placement(table, host, config):
    if len(config)!=32:
        return None
    observed = [i for i in range(32) if config[i] in (0x10031af4,0x10431af4)]
    if observed==[table] and host==table:
        return table
    return None


def classify_counted(data, epoch, motion):
    """Validate the emitter's count without seeing its control register."""
    pos = 0
    observed = set()
    for i in range(8):
        if data[pos:pos+3] != bytes([253,epoch,(252+i)%256]):
            return "unknown"
        pos += 3
        start = pos
        while data[pos:pos+1] in (b"A",b"B"):
            pos += 1
        markers = data[start:pos]
        if markers not in (b"",b"B") or data[pos:pos+2] != bytes([len(markers),73]):
            return "unknown"
        observed.add(markers)
        pos += 2
    if pos!=len(data) or len(observed)!=1 or motion[0]:
        return "unknown"
    if observed=={b""}:
        return "unknown" if motion[1] else "shared stop"
    return "separate" if motion[1] else "missing store"
