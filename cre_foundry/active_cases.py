"""Private-to-evaluator fields for two public synthetic investigation panels."""

# CPUs, MiB, unit CPUs, unit MiB, reserve MiB, prior metric, condition.
# Restoration changes only the initial allocation's RAM, on a fresh machine.
_PANELS = {
    "epsilon": (
        (4, 96, 1, 32, 8, None, "normal"),
        (2, 64, 1, 32, 16, "ram_mib", "normal"),
        (3, 128, 2, 32, 0, "cpu", "normal"),
        (2, 192, 1, 48, 8, None, "normal"),
        (4, 192, 1, 32, 8, None, "restored"),
        (3, 96, 1, 24, 16, "cpu", "unavailable"),
        (4, 64, 1, 16, 8, None, "ambiguous"),
        (2, 128, 1, 48, 0, "ram_mib", "contradiction"),
        (3, 256, 1, 80, 16, None, "lost_sensor"),
    ),
    "zeta": (
        (3, 64, 1, 32, 16, "cpu", "normal"),
        (4, 128, 1, 32, 8, None, "normal"),
        (2, 96, 1, 48, 0, "ram_mib", "normal"),
        (4, 256, 2, 64, 16, None, "normal"),
        (3, 192, 1, 32, 16, "cpu", "restored"),
        (4, 96, 1, 24, 0, "ram_mib", "contradiction"),
        (2, 256, 2, 96, 8, None, "lost_sensor"),
        (4, 192, 2, 64, 8, None, "unavailable"),
        (3, 128, 1, 48, 16, "cpu", "ambiguous"),
    ),
}


def solve(row, reserve_mib):
    """Count complete joint allocations after deducting a single machine reserve."""
    cpu, ram = row["cpu"], row["ram_mib"]
    cores, memory = row["unit_cpu"], row["unit_ram_mib"]
    if (type(reserve_mib) is not int or reserve_mib < 0
            or any(type(n) is not int or n <= 0 for n in (cpu, ram, cores, memory))):
        raise ValueError("invalid resource input")
    ram -= reserve_mib
    count = 0
    while cpu >= cores and ram >= memory:
        cpu -= cores
        ram -= memory
        count += 1
    return count


def _menu(index, ambiguous):
    # These are hypothetical demonstrations. No extra QEMU machines are launched.
    if ambiguous:
        rows = [(2, 128, 1, 16), (4, 160, 2, 40), (3, 192, 1, 32)]
    else:
        ram = 64 + 8 * (index % 3)
        rows = [(12, ram, 1, 8), (6, 96, 1, 24), (5, 88, 1, 20)]
    shift = index % len(rows)
    return [dict(cpu=c, ram_mib=r, unit_cpu=u, unit_ram_mib=m)
            for c, r, u, m in rows[shift:] + rows[:shift]]


def cases(panel):
    """Produce fresh objects. Do not send evaluator fields to the actor."""
    if panel not in _PANELS:
        raise ValueError("unregistered panel")
    result = []
    for i, (cpu, ram, cores, memory, reserve, prior, condition) in enumerate(_PANELS[panel]):
        menu = _menu(i + int(panel == "zeta"), condition == "ambiguous")
        result.append(dict(cpu=cpu, ram_mib=ram, unit_cpu=cores, unit_ram_mib=memory,
                           reserve_mib=reserve, prior=prior, condition=condition, menu=menu))
    return result
