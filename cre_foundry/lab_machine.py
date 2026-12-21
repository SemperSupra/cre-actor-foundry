"""One disposable, paused Q35 process and two independent observation paths."""

import json
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time


def _observe(proc, ram):
    """Measure live MTTCG threads and the backing file's mapped extent."""
    cpus = []
    for path in (proc / "task").glob("*/comm"):
        try:
            match = re.fullmatch(r"CPU (\d+)/TCG", path.read_text().strip())
        except FileNotFoundError:  # unrelated helper thread exited
            continue
        if match:
            cpus.append(int(match[1]))
    if not cpus or sorted(cpus) != list(range(len(cpus))):
        raise RuntimeError("incomplete or duplicate MTTCG thread evidence")

    stat = ram.stat()
    extents = []
    for line in (proc / "maps").read_text().splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) != 6 or fields[5] != str(ram):
            continue
        address, perms, offset, _, inode, _ = fields
        if int(inode) != stat.st_ino or perms != "rw-s":
            raise RuntimeError("unexpected RAM mapping")
        start, end = (int(value, 16) for value in address.split("-"))
        extents.append((int(offset, 16), end - start))
    size = 0
    for offset, length in sorted(extents):
        if offset != size or length <= 0:
            raise RuntimeError("noncontiguous RAM backing")
        size += length
    if not size or size != stat.st_size or size % (1 << 20):
        raise RuntimeError("RAM backing size unverified")
    return {"cpu": len(cpus), "ram_mib": size >> 20}


class Machine:
    """No guest media, external endpoint, running guest or mutable QMP operation."""

    platform = ("qemu-system-x86_64", "q35")

    def __init__(self, cpu, ram_mib):
        if (type(cpu) is not int or cpu not in range(1, 5)
                or type(ram_mib) is not int or ram_mib not in (64, 96, 128, 192, 256)):
            raise ValueError("outside the laboratory allocation")
        self.cpu, self.ram_mib = cpu, ram_mib
        self.retired = False
        self._process = self._socket = self._stream = self._tmp = None
        self._seq = 0

    def _fixture(self, root):
        return []

    def __enter__(self):
        if self._tmp is not None:
            raise RuntimeError("machine is single-use")
        self._tmp = tempfile.TemporaryDirectory(prefix="cre-", dir="/tmp")
        try:
            root = Path(self._tmp.name)
            endpoint = root / "qmp"
            self._ram = root / "ram"
            self._ram.touch(mode=0o600)
            self._process = subprocess.Popen([
                self.platform[0], "-no-user-config", "-nodefaults",
                "-name", "lab,debug-threads=on", "-S", "-display", "none",
                "-monitor", "none", "-serial", "none", "-parallel", "none",
                "-nic", "none", "-accel", "tcg,thread=multi",
                "-machine", self.platform[1]+",memory-backend=labram",
                "-smp", str(self.cpu), "-m", str(self.ram_mib),
                "-object", f"memory-backend-file,id=labram,size={self.ram_mib}M,"
                           f"mem-path={self._ram},share=on",
                *self._fixture(root),
                "-qmp", f"unix:{endpoint},server=on,wait=off",
            ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            deadline = time.monotonic() + 10
            self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self._socket.settimeout(5)
            while True:
                self._alive()
                try:
                    self._socket.connect(str(endpoint))
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    if time.monotonic() >= deadline:
                        raise TimeoutError("no local QMP listener")
                    time.sleep(.025)
            self._stream = self._socket.makefile("rb")
            version = self._message()["QMP"]["version"]["qemu"]
            self.version = ".".join(str(version[k]) for k in ("major", "minor", "micro"))
            self._exchange("qmp_capabilities")
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def _alive(self):
        if self._process is None or self._process.poll() is not None:
            raise RuntimeError("no live machine")

    def _message(self):
        line = self._stream.readline(65537)
        if not line.endswith(b"\n") or len(line) > 65536:
            raise RuntimeError("invalid QMP frame")
        return json.loads(line)

    def _exchange(self, command):
        self._seq += 1
        self._socket.sendall(json.dumps({"execute": command, "id": self._seq}).encode() + b"\n")
        for _ in range(16):
            msg = self._message()
            if "event" in msg:
                continue
            if (type(msg.get("id")) is not int or msg["id"] != self._seq
                    or "return" not in msg or "error" in msg):
                raise RuntimeError("failed or mismatched QMP reply")
            return msg["return"]
        raise RuntimeError("QMP event limit exceeded")

    def query(self, command):
        if type(command) is not str or command not in ("query-cpus-fast", "query-memory-size-summary"):
            raise ValueError("unsupported observation")
        self._alive()
        return self._exchange(command)

    def witness(self):
        self._alive()
        observed = _observe(Path("/proc") / str(self._process.pid), self._ram)
        self._alive()
        return observed

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if self._process is not None:
                self._process.terminate()
                try:
                    self._process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._process.kill()
                    self._process.wait(timeout=3)
                self.retired = self._process.returncode is not None
                if not self.retired:
                    raise RuntimeError("child not reaped")
        finally:
            if self._stream is not None:
                self._stream.close()
            if self._socket is not None:
                self._socket.close()
            self._tmp.cleanup()
