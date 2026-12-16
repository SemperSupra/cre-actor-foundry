import unittest

from cre_foundry.blind import PHASE_POLICIES, run_actor
from cre_foundry.hidden_screen import trials
from cre_foundry.precision import paired
from cre_foundry.scenarios import PHASE_SEEDS, schedule, step_tick


class TimingTests(unittest.TestCase):
    def test_blind_phase_balance(self):
        ticks = [step_tick(s) for s in PHASE_SEEDS]
        self.assertTrue(all(256 <= t < 768 for t in ticks))
        self.assertCountEqual([t % 32 // 2 for t in ticks], range(16))
        self.assertEqual(step_tick(5407), 679)
        self.assertEqual(step_tick(5603), 377)

    def test_fixed_cost_and_hidden_timing_prefix(self):
        seed = PHASE_SEEDS[0]
        groups = paired(10*seed+8, 256)
        a = schedule(seed, 'fine_step', groups)
        b = schedule(seed, 'shared_step', groups)
        t = step_tick(seed)
        self.assertEqual(a[:t], b[:t])
        self.assertNotEqual(a[t], b[t])
        for mode in PHASE_POLICIES:
            seen, other = [], []
            x, first = run_actor(mode, [-.33, 0., .33], a[:t], audit=seen)
            y, second = run_actor(mode, [-.33, 0., .33], b[:t], audit=other)
            self.assertEqual((x, first, seen), (y, second, other))
            period = 16 if mode in ('fast', 'fast_fixed') else 32
            self.assertEqual(sum(r.references for r in x), 2*((t+period-1)//period))

    def test_charge_attempts_and_partition_wrong_slots(self):
        for rec in trials("phase_mixed", 5701):
            for name, result in rec["arms"].items():
                rows = result['rows']
                reference_cost = 128 if name in ('fast', 'fast_fixed') else 64
                self.assertEqual(sum(r['references'] for r in rows), reference_cost)
                self.assertEqual(result['read_rate'], (reference_cost+sum(r['fine'] for r in rows))/1024)
                self.assertEqual(sum(r['wrong'] for r in rows), sum(result[k] for k in
                                 ('before_step', 'lag_errors', 'after_refresh')))
                self.assertEqual(result['refresh'] % (2048//reference_cost), 0)
                self.assertGreaterEqual(result['refresh'], result['onset'])
                if name in ('fixed', 'fast_fixed'):
                    self.assertTrue(all(r['retries'] == r['initial_missing'] for r in rows))
