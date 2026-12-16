import math
import unittest
from unittest.mock import Mock

from cre_foundry.observer_policy import Policy


CUTS = [-.33, 0., .33]


def forbidden():
    raise AssertionError("unrequested measurement")


class PolicyTests(unittest.TestCase):
    def test_validation_and_input_copy(self):
        for cuts in ([], [0., 0., 1.], [1., 0., -1.], [False, .1, .2], [-1., 0., math.inf]):
            with self.assertRaises(ValueError):
                Policy("guard", cuts)
        with self.assertRaises(ValueError):
            Policy("other", CUTS)
        cuts = CUTS.copy()
        p = Policy("guard", cuts)
        cuts.clear()
        for cue, slot in ((-.9, 0), (-.18, 2), (.15, 3), (.88, 1)):
            self.assertEqual(p.step(cue, forbidden, forbidden), (slot, cue, "answer"))

    def test_closed_bands_and_guard(self):
        p = Policy("guard", CUTS)
        for sign in (-1, 1):
            cue = sign * .088
            self.assertEqual(p.step(cue, lambda: None, forbidden), (None, cue, "missing"))
            outside = math.nextafter(cue, sign * 1.)
            self.assertEqual(p.step(outside, forbidden, forbidden)[2], "answer")
            self.assertEqual(p.step(0., lambda: sign * .008, forbidden),
                             (None, 0., "ambiguous"))
            self.assertEqual(p.step(0., lambda: sign * .009, forbidden)[0],
                             2 if sign < 0 else 3)

    def test_bad_evidence_never_triggers_retry(self):
        for name in ("guard", "retry", "paced"):
            p = Policy(name, CUTS)
            for cue in (None, False, math.nan, math.inf, 1.081):
                self.assertEqual(p.step(cue, forbidden, forbidden)[2], "invalid")
            for bad in (False, "0.01", math.nan, math.inf, .085, ValueError(), OSError()):
                read = Mock(side_effect=[bad])
                self.assertEqual(p.step(0., read, forbidden), (None, 0., "invalid"))
                read.assert_called_once_with()

    def test_retry_history_counts_attempts_only(self):
        for name in ("paced", "reference"):
            p = Policy(name, CUTS)
            ref = (lambda: (0., 0.)) if name == "reference" else forbidden
            # A recovered ambiguous reading is a successful acquisition.
            for second in (None, None, None, 0.):
                read = Mock(side_effect=[None, second])
                self.assertEqual(p.step(0., read, ref)[2],
                                 "missing" if second is None else "ambiguous")
                self.assertEqual(read.call_count, 2)
            for _ in range(3):
                self.assertEqual(p.step(.6, forbidden, ref)[2], "answer")
                self.assertEqual(p.step(0., lambda: .015, ref)[2], "answer")
                read = Mock(side_effect=[None])
                self.assertEqual(p.step(0., read, ref)[2], "missing")
                read.assert_called_once_with()
            # Rolling window becomes two failures and two successes.
            for _ in range(2):
                read = Mock(side_effect=[None, -.02])
                self.assertEqual(p.step(0., read, ref), (2, 0., "answer"))
                self.assertEqual(read.call_count, 2)

    def test_fixed_retry_has_no_suppression_or_third_attempt(self):
        p = Policy("retry", CUTS)
        for _ in range(9):
            read = Mock(side_effect=[None, None])
            self.assertEqual(p.step(0., read, forbidden)[2], "missing")
            self.assertEqual(read.call_count, 2)

    def test_reference_cadence_corrects_both_channels_without_clipping(self):
        p = Policy("reference", CUTS)
        ref = Mock(side_effect=[(.02, -.03), (-.02, .03), (-.002, .001)])
        for tick in range(64):
            offset = .02 if tick < 32 else -.02
            fine = -.04 if tick < 32 else .02
            self.assertEqual(p.step(offset, lambda: fine, ref), (2, 0., "answer"))
            self.assertEqual(ref.call_count, tick // 32 + 1)
        self.assertEqual(p.step(1.08, forbidden, ref)[2], "invalid")
        self.assertEqual(ref.call_count, 3)

    def test_bad_reference_fails_until_refresh(self):
        for bad in (None, (math.nan, .1), (False, 0.), (.1,), ValueError()):
            p = Policy("reference", CUTS)
            ref = Mock(side_effect=[bad, (0., 0.)])
            for _ in range(32):
                self.assertEqual(p.step(.2, forbidden, ref)[2], "invalid")
            self.assertEqual(p.step(.2, forbidden, ref), (3, .2, "answer"))

    def test_identical_observations_hide_unqueried_values(self):
        def replay(unseen):
            policy = Policy("paced", CUTS)
            first = policy.step(.5, lambda: unseen, forbidden)
            read = Mock(side_effect=[None, -.04, unseen])
            second = policy.step(.01, read, forbidden)
            return first, second, read.call_count

        self.assertEqual(replay(None), replay(.081))

    def test_inconsistent_retry_is_not_an_absent_reading(self):
        p = Policy("paced", CUTS)
        for followup in (None, None, .02, .10):
            result = p.step(0., Mock(side_effect=[None, followup]), forbidden)
        self.assertEqual(result[2], "invalid")
        read = Mock(side_effect=[None, -.02])
        self.assertEqual(p.step(0., read, forbidden), (2, 0., "answer"))
        self.assertEqual(read.call_count, 2)
