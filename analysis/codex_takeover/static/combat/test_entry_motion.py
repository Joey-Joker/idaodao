from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/mall')]
import audit_normal_skill_routes as audit
import native_entry_motion as motion
from native_dungeon_packets import _cast_layout
from emulate_empty_actor import CPU

class MotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def start(self,career=9,root=20004001):
        c=audit.RouteCase(self.profiles[career]);self.addCleanup(c.close)
        c.route(root,2);self.assertTrue(c.skills.entry_skills.last_result['accepted'])
        packet=next(p for p in c.skills.poll_replies()if int.from_bytes(p[4:8],'big')==0x15f)
        disk=c.store.path.read_bytes();out=c.r.accepted([packet]);self.assertFalse(out)
        self.assertEqual(c.store.path.read_bytes(),disk)
        job=next(iter(c.r._entry_motion_jobs.values()));return c,packet,job
    def answer(self,c,job,*,step=0):
        c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,
            wire_z=c.f.terrain.wire_z,physical_z=c.f.terrain.point[2]+(step if i==2 else 0))for i,p in enumerate(job['points'])])
    def test_all_four_normal_moves_wait_ground_then_decode_native31_without_saving_endpoint(self):
        for career,root in((3,13117001),(9,20004001),(11,11141034),(13,11160301)):
            c,packet,job=self.start(career,root);before=copy.deepcopy(c.store.state.travel);self.answer(c,job)
            out=motion.poll(c.r);visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
            tags=_cast_layout(visual)[3];self.assertTrue({31,59,58}.issubset(tags))
            cpu=CPU(visual[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12))
            self.assertEqual(c.store.state.travel['location'],before['location'])
            self.assertEqual(c.f.terrain.point[0:2],(job['begin']['physical_position'][0],job['begin']['physical_position'][1]))
            disk=c.store.path.read_bytes();self.assertEqual(c.r.accepted([packet]),[]);self.assertEqual(c.store.path.read_bytes(),disk)
            self.assertFalse(c.r._entry_motion_jobs)
    def test_untrusted_step_or_timeout_sends_clip_without_movement_or_false_position_proof(self):
        for mode in('step','timeout'):
            c,packet,job=self.start()
            if mode=='step':self.answer(c,job,step=1000)
            else:c.clock.advance(1.6)
            out=motion.poll(c.r);visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
            self.assertNotIn(31,_cast_layout(visual)[3])
            event=next(v for k,v in c.events if k=='career_motion_issued')
            self.assertFalse(event['issued_motion']);self.assertFalse(event['native_position_verified'])
    def test_scene_or_death_revokes_pending_ground_query(self):
        for mode in('scene','death','new'):
            c,packet,job=self.start();self.answer(c,job)
            if mode=='scene':c.c.npcs.scene='f'*32
            elif mode=='death':
                state=copy.deepcopy(c.store.state);state.powers[0]=(0,state.powers[0][1]);c.store._commit(state)
            else:c.skills.entry_skills.cancel('new_normal_cast')
            self.assertEqual(motion.poll(c.r),[]);self.assertFalse(c.r._entry_motion_jobs)
    def test_phase_io_failure_bounded_retry_and_no_partial_ledger(self):
        c,packet,job=self.start();self.answer(c,job);disk=c.store.path.read_bytes();state=copy.deepcopy(c.skills.entry_skills.state)
        with patch.object(c.r,'_commit',side_effect=OSError('isolated save lock')):
            for _ in range(3):self.assertEqual(motion.poll(c.r),[]);c.clock.advance(.6)
        self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.skills.entry_skills.state,state)
        out=motion.poll(c.r);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
        self.assertFalse(c.r._entry_motion_jobs)

if __name__=='__main__':unittest.main()
