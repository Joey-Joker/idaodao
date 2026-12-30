"""Full temporary Entry/terrain/phase transactions for offline6m geometry."""
from pathlib import Path
import copy,math,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from static.movement import test_roll_completion_all_directions_candidate as fixtures
from static.movement.roll_distance_candidate import installed
import native_entry_motion as motion


class DistanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.AllDirections.setUpClass()
    def setUp(self):
        fixtures.AllDirections.setUp(self);mode=installed();mode.__enter__()
        self.addCleanup(mode.__exit__,None,None,None)
    def test_all8_endpoints600_typed_default_retains_behavior_and_one70_cost(self):
        for sid in sorted(motion.ROLLS):
            with self.subTest(root=sid):
                c,e=self.f.case(sid);job=next(iter(c.r._entry_motion_jobs.values()))
                points=job['points'];dx=points[-1]['x']-points[0]['x'];dy=points[-1]['y']-points[0]['y']
                self.assertAlmostEqual(math.hypot(dx,dy),600,delta=1)
                expected=motion.ROLLS[sid][1]
                self.assertAlmostEqual(dx,600*math.cos(expected),delta=1)
                self.assertAlmostEqual(dy,600*math.sin(expected),delta=1)
                before=c.store.state.powers[1];self.f.answer(c);motion.poll(c.r)
                event=next(v for k,v in reversed(c.events)if k=='career_motion_issued')
                self.assertEqual(event['distance'],600);self.assertTrue(event['issued_motion'])
                self.assertEqual(event['behavior'],motion.ROLLS[sid][0]);self.assertEqual(c.store.state.powers[1],before)
                self.assertEqual(job['phase']['ground_roll_committed_at'],c.r.clock())
                self.assertEqual(job['phase']['ground_roll_scope'],job['scope'])
                self.assertNotIn('endpoint',c.store.state.travel)
    def test_invalid_height_still_rejects_motion_in_longer_variant(self):
        c,e=self.f.case(1107005);job=next(iter(c.r._entry_motion_jobs.values()));self.f.answer(c)
        c.f.terrain.results[job['ticket']]['points'][2]['physical_z']+=1000
        before=copy.deepcopy(c.store.state.travel);motion.poll(c.r)
        event=next(v for k,v in reversed(c.events)if k=='career_motion_issued')
        self.assertFalse(event['issued_motion']);self.assertEqual(c.store.state.travel['location'],before['location'])
        self.assertNotIn('ground_roll_committed_at',job['phase'])
        self.assertNotIn('ground_roll_scope',job['phase'])
    def test_other_career_fallback_stays300(self):
        from static.combat import test_entry_motion as f
        f.MotionTests.setUpClass();fixture=f.MotionTests();self.addCleanup(fixture.doCleanups)
        c,packet,job=fixture.start();points=job['points']
        self.assertAlmostEqual(math.dist((points[0]['x'],points[0]['y']),(points[-1]['x'],points[-1]['y'])),300,delta=1)


if __name__=='__main__':unittest.main()
