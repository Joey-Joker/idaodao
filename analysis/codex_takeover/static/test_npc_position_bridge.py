"""Physics samples must match current role/scene and cannot outlive their age."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from npc_terrain import TerrainBridge

class PositionBridgeTests(unittest.TestCase):
    def setUp(self):
        self.now=0;self.sent=[];self.b=TerrainBridge(lambda:self.now);self.b.bind(self.sent.append)
        self.b.activate('scene',123,10001)
        self.sample=dict(kind='npc_player_sample',scene='scene',actor='123',map_id=10001,
            position=[271650,361088,5488,0],physical_position=[271650.5,361088.0,10976.607421875],z_factor=2)
    def issue(self):return self.b.request('scene',123,10001,[dict(key='a',x=1,y=2,layer=0)],3)
    def test_sample_age_identity_copy_and_units(self):
        self.assertTrue(self.b.receive(self.sample));result=self.b.player_sample('scene',123,10001)
        result['position'][0]=0;self.assertEqual(self.b.player_sample('scene',123,10001)['position'][0],271650)
        self.assertIsNone(self.b.player_sample('other',123,10001));self.assertIsNone(self.b.player_sample('scene',124,10001))
        self.now=1.01;self.assertIsNone(self.b.player_sample('scene',123,10001))
    def test_wrong_actor_scene_or_inconsistent_coordinates_rejected(self):
        for key,value in [('actor','124'),('scene','old'),('map_id',10050),('position',[271650,361088,10976,0]),('z_factor',True)]:
            sample=copy.deepcopy(self.sample);sample[key]=value;self.assertFalse(self.b.receive(sample))
        sample=copy.deepcopy(self.sample);sample['physical_position'][2]=float('nan');self.assertFalse(self.b.receive(sample))
    def test_same_context_forces_fresh_sample_but_preserves_height_job(self):
        request=self.issue();self.b.receive(self.sample);self.b.activate('scene',123,10001)
        self.assertIsNone(self.b.player_sample('scene',123,10001));self.assertIn(request,self.b.waiting)
        self.assertEqual(self.sent[-1]['type'],'npc_scene_context')
    def test_scene_change_cancels_height_jobs_and_stale_samples(self):
        request=self.issue();self.b.receive(self.sample);self.b.activate('new',124,10001)
        self.assertNotIn(request,self.b.waiting);self.assertFalse(self.b.receive(self.sample))
        self.b.deactivate();self.assertIsNone(self.b.context)
    def test_abandoned_expired_jobs_do_not_exhaust_queue(self):
        for _ in range(128):self.assertIsNotNone(self.issue())
        self.assertIsNone(self.issue());self.now=9;self.assertIsNotNone(self.issue());self.assertEqual(len(self.b.waiting),1)
    def test_late_binding_replays_current_context(self):
        b=TerrainBridge();b.activate('early',123,10001);messages=[];self.assertTrue(b.bind(messages.append))
        self.assertEqual(messages[0],dict(type='npc_scene_context',payload=dict(scene='early',actor='123',map_id=10001)))

if __name__=='__main__':unittest.main()
