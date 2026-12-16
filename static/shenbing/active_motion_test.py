"""Pure grounded landing jobs: arrival requires actual post-issue native data."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_shenbing_active_motion as motion
from skill_protocol import build_cast_visual_probe

ACTOR=0x1000000001234;TARGET=0x2000000001234;SCOPE=(ACTOR,10001,'scene',0)

def context(height=500):return dict(scope=SCOPE,target=TARGET,target_is_player=False,native_height=height,powers={0:(100,200)})
def record(at,z=600,x=1000):return dict(received_at=at,sample=dict(scene='scene',actor=str(ACTOR),map_id=10001,
    position=[x,1000,int(z/2),0],physical_position=[x,1000,z],z_factor=2))
def phase():return dict(root=202663011,skill=202664037,kind='default',generation=1,flow=42,ordinal=2,shenbing_active={'route':'air'})
def begin():return motion.begin(phase(),context(),record(0),target_generation=7,now=0)
def answer(job,**changes):
    point=dict(job['point'],ok=True,physical_z=100.,wire_z=50,z_factor=2);point.update(changes)
    return dict(scene='scene',actor=str(ACTOR),map_id=10001,points=[point])
def resolved():
    job=begin();return motion.resolve(job,context(),record(.1),answer(job),target_generation=7,now=.1)

class LandingTests(unittest.TestCase):
    def test_original_operands_are_not_guessed_geometry_or_clock_units(self):
        job=resolved();self.assertEqual(job['original_motion']['Ascend'],['-1420','300','1'])
        self.assertEqual(job['wire_points'],[(1000,1000,300,0),(1000,1000,175,0),(1000,1000,50,0)])
        self.assertEqual(job['settings']['timeout_seconds'],3.)
        self.assertEqual(job['policy'],motion.POLICY)
    def test_packet_is_own_original_phase_with_native_compressed_ground_path(self):
        job=resolved();packet=build_cast_visual_probe(202664037,ACTOR,42,routine=0x101)
        actual=motion.build_packet(job,packet,0.)
        self.assertEqual(int.from_bytes(actual[16:24],'big'),ACTOR)
        self.assertEqual(actual[37],packet[37]+2)
        self.assertIn(bytes([47,0]),actual)
        with self.assertRaises(ValueError):motion.build_packet(job,build_cast_visual_probe(202664037,ACTOR+1,42,routine=0x101),0.)
    def test_old_sample_and_animation_issuance_cannot_prove_landing(self):
        job=motion.issued(resolved(),now=.2)
        old=motion.observe(job,context(),record(.1,100),target_generation=7,now=.3)
        self.assertEqual(old['state'],'await_native_ground')
        self.assertFalse(motion.permits_final_damage(old,context(),record(.1,100),target_generation=7,now=.3))
        falling=motion.observe(old,context(),record(.4,400),target_generation=7,now=.4)
        self.assertEqual(falling['state'],'await_native_ground')
        landed=motion.observe(falling,context(),record(.6,100),target_generation=7,now=.6)
        self.assertEqual(landed['state'],'landed')
        self.assertTrue(motion.permits_final_damage(landed,context(0),record(.6,100),target_generation=7,now=.6))
        self.assertFalse(motion.permits_final_damage(landed,context(100),record(.7,300),target_generation=7,now=.7))
    def test_scope_death_target_generation_timeout_drift_and_missing_ground_fail_closed(self):
        job=begin()
        for changed in (dict(target=TARGET+1),dict(scope=(ACTOR,10002,'scene',0)),dict(powers={0:(0,200)})):
            with self.assertRaises(ValueError):motion.resolve(job,dict(context(),**changed),record(.1),answer(job),target_generation=7,now=.1)
        for kwargs in(dict(target_generation=8,now=.1),dict(target_generation=7,now=3.)):
            with self.assertRaises(ValueError):motion.resolve(job,context(),record(kwargs['now']),answer(job),**kwargs)
        for result in(answer(job,ok=False),answer(job,physical_z=None),answer(job,z_factor=1),answer(job,x=1001)):
            with self.assertRaises(ValueError):motion.resolve(job,context(),record(.1),result,target_generation=7,now=.1)
        with self.assertRaises(ValueError):motion.resolve(job,context(),record(.1,x=1100),answer(job),target_generation=7,now=.1)
    def test_proposals_and_cancellation_do_not_mutate_live_job(self):
        job=begin();old=copy.deepcopy(job)
        proposed=motion.resolve(job,context(),record(.1),answer(job),target_generation=7,now=.1)
        self.assertEqual(job,old)
        staged=motion.issued(proposed,now=.2);self.assertEqual(proposed['state'],'ready_to_issue')
        cancelled=motion.cancel(staged,'scope changed');self.assertEqual(staged['state'],'await_native_ground')
        self.assertFalse(motion.permits_final_damage(cancelled,context(),record(.3),target_generation=7,now=.3))
    def test_native_receiver_stamp_and_scope_are_preserved(self):
        from npc_terrain import TerrainBridge
        terrain=TerrainBridge(clock=lambda:.5);terrain.context=dict(scene='scene',actor=str(ACTOR),map_id=10001)
        terrain.latest_player=(.4,record(.4)['sample'])
        got=motion.native_record(terrain,SCOPE);self.assertEqual(got['received_at'],.4)
        got['sample']['physical_position'][2]=0
        self.assertEqual(terrain.latest_player[1]['physical_position'][2],600)
        self.assertIsNone(motion.native_record(terrain,(ACTOR,10002,'scene',0)))

if __name__=='__main__':unittest.main()
