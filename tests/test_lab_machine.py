"""Cross-check measurements without giving the actor launch parameters."""

import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from cre_foundry.lab_machine import Machine, _observe


class LaboratoryTests(unittest.TestCase):
    def test_witness_requires_mapping_and_unique_threads(self):
        with tempfile.TemporaryDirectory() as name:
            proc = Path(name)
            ram = proc / "backing"
            with ram.open("wb") as file:
                file.truncate(64 << 20)
            for tid, thread in enumerate(("CPU 1/TCG", "CPU 0/TCG", "lab")):
                path = proc / "task" / str(tid)
                path.mkdir(parents=True)
                (path / "comm").write_text(thread + "\n")
            maps = proc / "maps"
            line = f"10000000-14000000 rw-s 00000000 00:01 {ram.stat().st_ino} {ram}\n"
            maps.write_text(line)
            self.assertEqual(_observe(proc, ram), {"cpu": 2, "ram_mib": 64})
            for bad in ("", line * 2, line.replace("14000000", "12000000"),
                        line.replace("rw-s", "rw-p")):
                maps.write_text(bad)
                with self.assertRaises(RuntimeError):
                    _observe(proc, ram)
            maps.write_text(line)
            (proc / "task/2/comm").write_text("CPU 0/TCG\n")
            with self.assertRaises(RuntimeError):
                _observe(proc, ram)

    def test_permitted_commands_only_and_no_stale_replies(self):
        m = Machine(2, 128)
        m._process, m._socket = Mock(), Mock()
        m._process.poll.return_value = None
        for bad in ("quit", "cont", "qmp_capabilities", None):
            with self.assertRaises(ValueError):
                m.query(bad)
        m._socket.sendall.assert_not_called()
        m._stream = io.BytesIO(b'{"event":"STOP"}\n{"return":[],"id":1}\n'
                               b'{"return":[],"id":1}\n')
        self.assertEqual(m.query("query-cpus-fast"), [])
        with self.assertRaises(RuntimeError):
            m.query("query-memory-size-summary")

    @patch("cre_foundry.lab_machine.socket.socket")
    @patch("cre_foundry.lab_machine.subprocess.Popen")
    def test_setup_failure_still_reaps_and_removes(self, popen, connect):
        child = popen.return_value
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("lab", 3), -9]
        child.returncode = -9
        connect.return_value.makefile.return_value = io.BytesIO(b"")
        m = Machine(1, 64)
        with self.assertRaises(RuntimeError):
            with m:
                self.fail("unexpected admission")
        child.terminate.assert_called_once()
        child.kill.assert_called_once()
        self.assertTrue(m.retired)
        self.assertFalse(Path(m._tmp.name).exists())
        connect.return_value.close.assert_called_once()

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("qemu-system-x86_64"),
                         "requires Linux and QEMU")
    def test_native_paused_machine(self):
        m = Machine(2, 128)
        with m:
            self.assertEqual(m.witness(), {"cpu": 2, "ram_mib": 128})
            self.assertEqual(len(m.query("query-cpus-fast")), 2)
            self.assertEqual(m.query("query-memory-size-summary")["base-memory"], 128 << 20)
            self.assertRegex(m.version, r"^\d+\.\d+\.\d+$")
        self.assertTrue(m.retired)
        self.assertFalse(Path(m._tmp.name).exists())
        with self.assertRaises(RuntimeError):
            m.witness()
