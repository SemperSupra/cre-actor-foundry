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
