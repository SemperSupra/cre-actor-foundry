import unittest
from unittest.mock import Mock

from cre_foundry.retry import MissingReading, Request, channel, missing, trial
from cre_foundry.selective import dispatch


class RetryTests(unittest.TestCase):
    def test_returned_sample_or_malformed_evidence_cannot_trigger_retry(self):
        second = Mock(side_effect=AssertionError("unexpected retry"))
        req = Request(lambda: .03, second)
        self.assertEqual(req(), .03)
        with self.assertRaises(ValueError):
            req()
        for error in (ValueError("stale"), OSError("unspecified failure")):
            req = Request(Mock(side_effect=error), second)
            with self.assertRaises(type(error)):
                req()
            self.assertEqual((req.calls, req.initial_missing), (1, 0))
        cuts = (-.33, 0., .33)
        bad = Request(lambda: .5, second)
        self.assertEqual(dispatch('guard', None, .1, 0., cuts, cuts, bad).reason, 'inconsistent')
        second.assert_not_called()

    def test_only_one_second_attempt_even_on_failure(self):
        req = Request(missing, missing)
        with self.assertRaises(MissingReading):
            req()
        with self.assertRaises(ValueError):
            req()
        self.assertEqual((req.calls, req.initial_missing, req.recovered), (2, 1, 0))

    def test_recovered_observation_still_enters_guard(self):
        cuts = (-.33, 0., .33)
        req = channel("independent", .001, 4, True, False)
        result = dispatch('guard', None, .2, .02, cuts, cuts, req)
        self.assertEqual((req.calls, req.recovered, result.slot, result.reason),
                         (2, 1, None, "fine_band"))

    def test_unrequested_missing_sample_is_free(self):
        from cre_foundry.compose import prepare, assemble
        host, _, a, b, _ = prepare(71)
        req = channel("persistent", .1, 42, True, True)
        cuts = (-.33, 0., .33)
        dispatch("guard", assemble(host, [a, b]), .2, .6, cuts, cuts, req)
        self.assertEqual((req.calls, req.initial_missing), (0, 0))

    def test_paired_conservation(self):
        rec = trial(2609)
        self.assertTrue(all(rec['checks'].values()))
        arms = rec['arms']
        for i in range(4):
            single, repeat, stuck = (arms[k]['rows'][i] for k in
                                      ('missing_10', 'independent', 'persistent'))
            for field in ('wrong', 'unavailable', 'mse', 'answered', 'risk', 'fallback'):
                self.assertEqual(single[field], stuck[field])
            self.assertEqual(stuck['retries'], single['unavailable'])
            self.assertEqual(repeat['reads'], stuck['reads'])
            self.assertEqual(repeat['unavailable'] + repeat['recovered'], single['unavailable'])
            self.assertGreaterEqual(repeat['answered'], single['answered'])
