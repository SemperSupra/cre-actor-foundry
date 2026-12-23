"""Fixed standalone serial-output performance pilot. No actor integration."""
import argparse
import hashlib
import json
import os
import random
import selectors
import shutil
import statistics
import subprocess
import time
from pathlib import Path

def sha(data):
    return hashlib.sha256(data).hexdigest()

def one(arch, mode, emulator, build, directory):
    count = {"short": 256, "long": 4096}[mode]
    expected = b"0123456789abcdef\n" * count + b"DONE\n"
    command = [emulator, "-machine", "virt", "-accel", "tcg", "-m", "128M",
               "-smp", "1", "-display", "none", "-monitor", "none",
               "-serial", "stdio", "-nic", "none", "-no-reboot"]
    command += ["-cpu", "cortex-a57"] if arch == "arm64" else ["-bios", "none"]
    command += ["-kernel", str(build)]
    directory.mkdir(parents=True)
    data = bytearray()
    first = last = None
    with (directory / "stderr.txt").open("wb") as err:
        start = time.monotonic_ns()
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=err)
        deadline = start + 8_000_000_000
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while len(data) < len(expected):
                    remaining = (deadline-time.monotonic_ns()) / 1e9
                    if remaining <= 0 or not selector.select(remaining):
                        raise RuntimeError("serial timeout")
                    chunk = os.read(process.stdout.fileno(), 65536)
                    if not chunk:
                        raise RuntimeError("unexpected EOF")
                    observed = time.monotonic_ns()
                    if first is None:
                        first = observed
                    data.extend(chunk)
                    last = observed
            if data != expected:
                raise RuntimeError("byte mismatch")
            process.terminate()
            process.wait(timeout=2)
            data.extend(process.stdout.read())
            if data != expected:
                raise RuntimeError("unexpected bytes after complete sequence")
            if process.returncode not in (0, -15):
                raise RuntimeError("unexpected host retirement")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            process.stdout.close()
            (directory / "serial.bin").write_bytes(data)
        retired = time.monotonic_ns()
    return {"mode":mode, "bytes":len(data), "sha256":sha(data),
            "first_read_ns":first-start, "complete_read_ns":last-start,
            "read_span_ns":last-first, "retired_ns":retired-start,
            "returncode":process.returncode}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--arch", choices=("arm64","rv64"), required=True)
    parser.add_argument("--allocation", type=int, choices=range(1,5), required=True)
    args = parser.parse_args()
    arch = args.arch
    emulator = "qemu-system-aarch64" if arch == "arm64" else "qemu-system-riscv64"
    tools = "aarch64-linux-gnu" if arch == "arm64" else "riscv64-linux-gnu"
    address = "0x40080000" if arch == "arm64" else "0x80000000"
    src = Path(__file__).with_name(arch + ".S")
    out = Path("receipt")
    out.mkdir(exist_ok=True)
    build = {}
    hashes = {}
    for mode,count in (("short",256), ("long",4096)):
        obj = out / (mode + ".o")
        elf = out / (mode + ".elf")
        subprocess.run([tools+"-as", "--defsym", f"COUNT={count}", "-o", str(obj), str(src)], check=True)
        subprocess.run([tools+"-ld", "-Ttext="+address, "-o", str(elf), str(obj)], check=True)
        build[mode] = elf
        hashes[mode] = sha(elf.read_bytes())
    # Balanced orders, randomized before all trials by recorded deterministic seed.
    seed = 2026122300 + args.allocation
    orders = ["SL","LS","SL","LS"]
    random.Random(seed).shuffle(orders)
    cpu = Path("/proc/cpuinfo").read_text().splitlines()
    model = next((line.split(":",1)[1].strip() for line in cpu if line.startswith("model name")), "UNKNOWN")
    cgroup = Path("/sys/fs/cgroup/cpu.max")
    doc = {"arch":arch, "allocation":args.allocation, "seed":seed, "orders":orders,
           "checkout":subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip(),
           "qemu":subprocess.check_output([emulator,"--version"],text=True).splitlines()[0],
           "emulator_sha256":sha(Path(shutil.which(emulator)).read_bytes()),
           "source_sha256":sha(src.read_bytes()), "elf_sha256":hashes,
           "cpu_model":model, "logical_cpus":os.cpu_count(),
           "cpu_max":cgroup.read_text().strip() if cgroup.exists() else "UNKNOWN",
           "rows":[]}
    # Persist a progress receipt after every completed guest; no selective repeat.
    for block,order in enumerate(orders,1):
        for slot,letter in enumerate(order,1):
            mode = {"S":"short","L":"long"}[letter]
            row = one(arch,mode,emulator,build[mode],out / f"b{block}s{slot}")
            row.update(block=block,slot=slot)
            doc["rows"].append(row)
            (out / "result.json").write_text(json.dumps(doc,indent=2)+"\n")
    ratios=[]
    for block in range(1,5):
        pair={r["mode"]:r for r in doc["rows"] if r["block"]==block}
        ratios.append(pair["long"]["complete_read_ns"]/pair["short"]["complete_read_ns"])
    doc["block_ratios"]=ratios
    doc["allocation_median_ratio"]=statistics.median(ratios)
    (out / "result.json").write_text(json.dumps(doc,indent=2)+"\n")
    print(json.dumps(doc,sort_keys=True))
    print("SCOPE: exact serial bytes; matched host wall time pilot, no native or physical hardware claim")

if __name__ == "__main__":
    main()
