import os
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from cre_foundry.blind import POLICIES, run_actor, validate
from cre_foundry.scenarios import Sample
from cre_foundry.sparse import Token

CUTS = [-.33, 0., .33]


def item(cue, fine, lost=(False, False)):
    return Sample(Token(.2, cue, .3, 0), cue, fine, lost, (0., 0.))


class IsolationTests(TestCase):
    def test_wire_carries_only_observations(self):
        tape = []
        samples = [item(.6, .59), item(.02, .014, (True, False))]
        decisions, _ = run_actor("reference", CUTS, samples, audit=tape)
        self.assertEqual(tape, [["reference", CUTS], .6, [0., 0.], .02, None, .014])
        self.assertEqual([d.slot for d in decisions], [1, 3])
        self.assertEqual([d.attempts for d in decisions], [0, 2])

    def test_hidden_changes_are_unobservable(self):
        a = [item(.61, .54), item(.04, .02), item(-.6, -.55)]
        b = [replace(s, token=Token(-1., .99, 73., 3),
                     fine=-.4 if i != 1 else s.fine,
                     lost=(i != 1, True)) for i, s in enumerate(a)]
        for p in POLICIES:
            with patch.dict(os.environ, CASE="one", SEED="111"):
                first = run_actor(p, CUTS, a)
            with patch.dict(os.environ, CASE="another", SEED="222"):
                self.assertEqual(first, run_actor(p, CUTS, b))

    def test_future_observations_cannot_change_a_prefix(self):
        prefix = [item(-.04, -.03, (True, True))]*4
        a, _ = run_actor("paced", CUTS, prefix + [item(-.5, -.52)])
        b, _ = run_actor("paced", CUTS, prefix + [item(.5, .52)])
        self.assertEqual(a[:4], b[:4])
        self.assertNotEqual(a[4], b[4])
        # Each stream starts with fresh retry history.
        c, _ = run_actor("paced", CUTS, [item(.04, .012, (True, False))])
        self.assertEqual(c[0].attempts, 2)

    def test_protocol_rejects_malformed_results(self):
        for msg in ([], [True, .1, "answer"], [None, .1, "answer"], [4, .1, "answer"],
                    [0, .1, "invalid"], [1, float("nan"), "answer"], [None, .1, "ok"]):
            with self.assertRaises(ValueError):
                validate(msg)
