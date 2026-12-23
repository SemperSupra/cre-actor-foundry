"""Fixed-purpose stock serial input teaching test; no target or actor."""
import argparse
import hashlib
import json
import os
import selectors
import subprocess
import time
from pathlib import Path

def sha(b):
    return hashlib.sha256(b).hexdigest()

def exact_read(stream, expected, deadline):
    output = bytearray()
    with selectors.DefaultSelector() as selection:
        selection.register(stream, selectors.EVENT_READ)
        while len(output) < len(expected):
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selection.select(remaining):
                raise RuntimeError("fixed serial read timed out")
            chunk = os.read(stream.fileno(), 1024)
            if not chunk:
                raise RuntimeError("serial early EOF")
            output.extend(chunk)
    if output != expected:
        raise RuntimeError("unexpected fixed serial output")
    return bytes(output)

def run_case(arch, emulator, build, base, label, supplied, expected):
    folder=base / label
    folder.mkdir()
    cmd=[emulator,"-machine","virt","-accel","tcg","-m","128M","-smp","1",
         "-display","none","-monitor","none","-serial","stdio","-nic","none","-no-reboot"]
    cmd+=["-cpu","cortex-a57"] if arch=="arm64" else ["-bios","none"]
    cmd+=["-kernel",str(build)]
    with (folder/"stderr.txt").open("wb") as error:
        deadline=time.monotonic()+8
        proc=subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=error)
        try:
            ready=exact_read(proc.stdout,b"READY\n",deadline)
            (folder/"ready.bin").write_bytes(ready)
            (folder/"input.bin").write_bytes(supplied)
            proc.stdin.write(supplied)
            proc.stdin.flush()
            observed=exact_read(proc.stdout,expected,deadline)
            (folder/"result.bin").write_bytes(observed)
            proc.terminate()
            proc.wait(timeout=2)
            if proc.stdout.read() or proc.returncode not in (0,-15):
                raise RuntimeError("unexpected trailing data or host retirement")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=2)
            proc.stdin.close()
            proc.stdout.close()
    return {"case":label, "ready":ready.decode(), "input":supplied.decode(),
            "observed":observed.decode(), "host_exit":proc.returncode}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--arch",choices=("arm64","rv64"),required=True)
    arch=parser.parse_args().arch
    tools="aarch64-linux-gnu" if arch=="arm64" else "riscv64-linux-gnu"
    emulator="qemu-system-aarch64" if arch=="arm64" else "qemu-system-riscv64"
    address="0x40080000" if arch=="arm64" else "0x80000000"
    src=Path(__file__).with_name(arch+".S")
    base=Path("receipt")
    base.mkdir()
    obj=base/"guest.o"
    elf=base/"guest.elf"
    subprocess.run([tools+"-as","-o",str(obj),str(src)],check=True)
    subprocess.run([tools+"-ld","-Ttext="+address,"-o",str(elf),str(obj)],check=True)
    result={"arch":arch,"source_sha256":sha(src.read_bytes()),"elf_sha256":sha(elf.read_bytes()),
            "checkout":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "qemu":subprocess.check_output([emulator,"--version"],text=True).splitlines()[0],
            "rows":[]}
    for label,supplied,expected in (("matching",b"abc123!\n",b"PASS\n"),
                                   ("mismatch",b"abc123?\n",b"FAIL\n"),
                                   ("repeat",b"abc123!\n",b"PASS\n")):
        result["rows"].append(run_case(arch,emulator,elf,base,label,supplied,expected))
        (base/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    main()
