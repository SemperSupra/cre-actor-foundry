import concurrent.futures
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from paired_trial import measure_pair, persist_once


class Trials(unittest.TestCase):
    def test_overlap(self):
        for trial in range(3):
            barrier = threading.Barrier(2, timeout=5)
            def actor(i):
                t = time.perf_counter_ns()
                barrier.wait()
                time.sleep(0.025)  # Span coarse timer ticks even on older Windows runtimes.
                return dict(lane=i, start=t, end=time.perf_counter_ns(), value=i*i)
            records, overlaps = measure_pair(actor, (2, 3))
            self.assertTrue(overlaps)
            self.assertEqual([r["value"] for r in records], [4,9])
            print(json.dumps({"trial":trial,"duration_ns":[r["end"]-r["start"] for r in records]}))

    def test_controls(self):
        def adjacent(i):
            return dict(lane=i,start=i,end=i+1)
        self.assertFalse(measure_pair(adjacent, (1,2))[1])
        with self.assertRaises(ValueError):
            measure_pair(adjacent, (2,2))
        with self.assertRaises(ValueError):
            measure_pair(lambda i: adjacent(1-i), (0,1))
        with self.assertRaises(ValueError):
            measure_pair(lambda i: dict(lane=i,start=2,end=1),(0,1))

    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"trial.json"
            def publish(i):
                try:
                    persist_once(path,dict(test=i))
                    return i
                except FileExistsError:
                    return None
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                winners = [v for v in pool.map(publish,range(8)) if v is not None]
            self.assertEqual(winners, [json.loads(path.read_text())["test"]])
            data = path.read_bytes()
            self.assertIsNone(publish(9))
            self.assertEqual(data,path.read_bytes())
            with self.assertRaises(ValueError):
                persist_once(Path(tmp)/"invalid",dict(x=float("nan")))
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
