"""Actual private Entry/Motion/Store proposals with native fixture facts."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from static.movement import test_roll_completion_all_directions_candidate as fixtures
from static.movement.roll_requery_candidate import installed
import native_entry_motion as motion


class RequeryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.AllDirections.setUpClass()
    def setUp(self):
        fixtures.AllDirections.setUp(self)
        mode=installed();mode.__enter__();self.addCleanup(mode.__exit__,None,None,None)
    def case(self,sid=1107001):
        c,e=self.f.case(sid);source=c.f.terrain.player_sample
        def sample(scene,actor,map_id):
            return dict(source(scene,actor,map_id),scene=scene,actor=str(actor),map_id=map_id,
                        native_air=dict(policy='original-owned-air-fields-read-only',known=True,value=False,
                                        flags=0,forced=0,extra=0),native_transport=dict(known=True,mode=0))
        c.f.terrain.player_sample=sample
        return c,e,next(iter(c.r._entry_motion_jobs.values()))
    def move(self,c,dx=100):
        x,y,z,layer=c.f.terrain.point;c.f.terrain.point=(x+dx,y,z,layer)
    def test_all4_requery_own_latest_actual_origin_and_commit_only_one_cost(self):
        for sid in(1107001,1107002,1107003,1107004):
            with self.subTest(root=sid):
                c,e,job=self.case(sid);mp=c.store.state.powers[1];original_deadline=job['commit_deadline']
                old=copy.deepcopy(job['points']);old_ticket=job['ticket'];disk=c.store.path.read_bytes()
                self.f.answer(c);self.move(c);out=motion.poll(c.r)
                self.assertEqual(out,[]);self.assertEqual(c.store.path.read_bytes(),disk)
                self.assertNotEqual(job['ticket'],old_ticket);self.assertEqual(job['requeries'],1)
                self.assertEqual(job['points'][0]['x'],old[0]['x']+100)
                self.assertEqual(job['commit_deadline'],original_deadline)
                self.assertTrue(all(q['x']==p['x']+100 and q['y']==p['y']for p,q in zip(old,job['points'])))
                self.f.answer(c);out=motion.poll(c.r)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in out))
                self.assertEqual(c.store.state.powers[1],mp)
                self.assertFalse(c.r._entry_motion_jobs)
                event=next(v for k,v in reversed(c.events)if k=='career_motion_issued')
                self.assertTrue(event['issued_motion']);self.assertEqual(event['points'][0][0],old[0]['x']+100)
    def test_direct_owned_default_retry_also_requeries_before_any_visual(self):
        c,e,job=self.case();self.f.answer(c);self.move(c)
        self.assertEqual(c.r.accepted([job['packet']]),[])
        self.assertEqual(job['requeries'],1);self.assertIsNone(job['answer'])
    def test_air_ride_and_unknown_ground_do_not_create_requery(self):
        for field,value in(('native_air',dict(policy='original-owned-air-fields-read-only',known=True,value=True,
                                            flags=0x40000,forced=0,extra=0)),
                            ('native_air',dict(policy='original-owned-air-fields-read-only',known=False,value=None)),
                            ('native_transport',dict(known=True,mode=1))):
            with self.subTest(field=field,value=value):
                c,e,job=self.case();sample=c.f.terrain.player_sample
                c.f.terrain.player_sample=lambda *a:dict(sample(*a),**{field:value})
                self.f.answer(c);self.move(c);motion.poll(c.r)
                self.assertNotIn('requeries',job)
                event=next(v for k,v in reversed(c.events)if k=='career_motion_issued')
                self.assertFalse(event['issued_motion'])
    def test_invalid_old_ground_answer_never_qualifies_for_requery(self):
        c,e,job=self.case();self.f.answer(c);self.move(c)
        c.f.terrain.results[job['ticket']]['scene']='foreign';motion.poll(c.r)
        self.assertNotIn('requeries',job)
        event=next(v for k,v in reversed(c.events)if k=='career_motion_issued')
        self.assertFalse(event['issued_motion'])
    def test_query_retry_count_and_absolute_commit_deadline_never_extend(self):
        c,e,job=self.case();deadline=job['commit_deadline']
        for n in range(2):
            self.f.answer(c);self.move(c);motion.poll(c.r)
            self.assertEqual(job['requeries'],n+1);self.assertEqual(job['commit_deadline'],deadline)
        self.f.answer(c);self.move(c);motion.poll(c.r)
        self.assertEqual(job['requeries'],2);self.assertFalse(c.r._entry_motion_jobs)
    def test_failed_phase_writer_does_not_install_done_or_charge_again_after_requery(self):
        c,e,job=self.case();self.f.answer(c);self.move(c);motion.poll(c.r)
        self.f.answer(c);before=copy.deepcopy(c.store.state);state=copy.deepcopy(e.state)
        with patch.object(c.store,'_commit',side_effect=OSError('isolated writer')):motion.poll(c.r)
        self.assertEqual(c.store.state,before);self.assertEqual(e.state,state)
        self.assertFalse(e.authorize(job['packet']).get('done'))
        self.assertNotIn('ground_roll_committed_at',job['phase'])
        self.assertNotIn('ground_roll_scope',job['phase'])
    def test_other_career_dodge_remains_fail_closed_on_changed_origin(self):
        # Only exact8Common rolls qualify;the existing career fallback is not widened.
        from static.combat import test_entry_motion as f
        f.MotionTests.setUpClass();fixture=f.MotionTests();self.addCleanup(fixture.doCleanups)
        c,packet,job=fixture.start();fixture.answer(c,job);self.move(c);motion.poll(c.r)
        self.assertNotIn('requeries',job)
        event=next(v for k,v in reversed(c.events)if k=='career_motion_issued')
        self.assertFalse(event['issued_motion'])


if __name__=='__main__':unittest.main()
