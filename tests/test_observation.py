import math
import unittest
from dataclasses import replace
from struct import pack
from unittest.mock import patch

from cre_foundry import observation as sensor
from cre_foundry.oracle import Event, execute
from cre_foundry.proposal import training_rows


class ObservationTests(unittest.TestCase):
    def test_withheld_program_and_exact_round_trip(self):
        self.assertNotIn(sensor.REQUEST, {" ".join(words) for words, _ in training_rows(1)})
        self.assertEqual(sensor.SOURCE, "select register-write r0\nwhen gt\nemit after")
        for value in (0., -0., 1.004, -1.004, math.ulp(0.), -math.pi/10):
            for sid in (0, 73, 2**64-1):
                self.assertEqual(pack(">d", sensor.Observation(value, sid)()), pack(">d", value))

    def test_lazy_and_one_shot(self):
        with patch.object(sensor, "execute", wraps=execute) as vm:
            read = sensor.Observation(.125, 3)
            self.assertEqual((vm.call_count, read.calls), (0, 0))
            self.assertEqual(read(), .125)
            self.assertEqual((vm.call_count, read.calls), (1, 1))
            with self.assertRaises(ValueError):
                read()
            self.assertEqual((vm.call_count, read.calls), (1, 2))

    def test_invalid_inputs(self):
        for sid in (-1, True, 2**64, 1.0, None):
            with self.assertRaises(ValueError):
                sensor.Observation(0., sid)
        for value in (True, None, "1", math.nan, math.inf, -1.005, 1.005):
            read = sensor.Observation(value, 3)
            with self.assertRaises(ValueError):
                read()
            self.assertEqual(read.calls, 1)
            with self.assertRaisesRegex(ValueError, "already"):
                read()

    def test_stale_duplicate_missing_or_changed_trace(self):
        head = Event(0, "register-write", "r0", 0, 0)
        tail = Event(1, "register-write", "r0", 0, 4 << 64)
        for trace in (None, (), (head,), (head, tail, tail), (tail, head),
                      (head, replace(tail, after=3 << 64)), (head, replace(tail, after=tail.after+1)),
                      (head, replace(tail, target="r1")), (head, replace(tail, pc=True))):
            with patch.object(sensor, "execute", return_value=trace), self.assertRaises(ValueError):
                sensor.Observation(0., 3)()

    def test_output_witness(self):
        frame = 4 << 64
        for result in (None, (), (frame, frame), (3 << 64,), (frame+1,), (float(frame),)):
            with patch.object(sensor, "observe", return_value=result), self.assertRaises(ValueError):
                sensor.Observation(0., 3)()
