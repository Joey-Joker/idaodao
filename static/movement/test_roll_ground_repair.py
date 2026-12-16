"""Merged production code only;no candidate installs or modified authority."""
from pathlib import Path
import sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from static.movement import test_roll_completion_all_directions_candidate as completion
from static.movement import test_roll_requery_candidate as ground
from static.movement import test_roll_distance_candidate as distance


def setup(self):
    self.f=completion.fixtures.RollCompletionRepairTests()
    self.f.profiles=completion.fixtures.RollCompletionRepairTests.profiles
    self.addCleanup(self.f.doCleanups)
    original=completion.fixtures.audit.fixture.RuntimeTests.setUp
    def fresh(f):original(f);f.c.npcs.scene='a'*32
    mode=patch.object(completion.fixtures.audit.fixture.RuntimeTests,'setUp',fresh)
    mode.start();self.addCleanup(mode.stop)


class CompletionRepair(completion.AllDirections):
    setUp=setup


class GroundRepair(ground.RequeryTests):
    setUp=setup
    def test_native_sample_loss_in_requery_fails_closed_without_new_exception(self):
        import native_entry_motion as motion
        from native_roll_ground import requery
        c,e,job=self.case();self.f.answer(c)
        with patch.object(motion,'sample',side_effect=ValueError('native sample expired')):
            self.assertFalse(requery(c.r,job['phase'],{'scope':job['scope']}))


class DistanceRepair(distance.DistanceTests):
    setUp=setup


if __name__=='__main__':unittest.main()
