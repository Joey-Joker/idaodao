from pathlib import Path
import copy,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from npc_terrain import TerrainBridge
from identity_context_bridge import IdentityContextBridge
from identity_performance_atlas import atlas
from identity_atlas_context import AtlasContextProvider
from types import SimpleNamespace

class ContextProviderTests(unittest.TestCase):
 def test_periodic_region_sample_does_not_reuse_old_scene_or_starve_atlas(self):
  now=[0];sent=[];answers={};revoked=[]
  def request(scene,actor,map_id,**extra):
   token='request-'+str(len(sent));sent.append((scene,actor,map_id,extra));return token
  bridge=SimpleNamespace(request=request,take=lambda token:answers.pop(token,None),revoke=lambda:revoked.append(True))
  provider=AtlasContextProvider(SimpleNamespace(enable_identity_context=lambda:bridge),clock=lambda:now[0])
  self.assertIsNone(provider.prime('one',73,10009));self.assertEqual(len(sent),1)
  answers['request-0']=dict(ok=True,region_id=1)
  self.assertEqual(provider.prime('one',73,10009),dict(ok=True,region_id=1))
  self.assertEqual(len(sent),1)
  now[0]=1;provider.prime('one',73,10009);self.assertEqual(len(sent),2)
  for _ in range(10):provider.prime('one',73,10009)
  self.assertEqual(len(sent),2)
  scope=dict(scene='one',actor=73,map_id=10009,atlas_id=151)
  self.assertIsNone(provider(scope));self.assertEqual(sent[-1][3],dict(atlas_id=151))
  answers['request-2']=dict(ok=True,actor='73',scene='one',map_id=10009,region_id=1,
      sampled_position=[1,2,3],sampled_at=1000,game_hour=9,condition_definitions=[])
  self.assertEqual(provider(scope)['sample_position'],[1,2,3])
  answers['request-1']=dict(ok=True,region_id=2)
  self.assertIsNone(provider.prime('two',73,10004));self.assertEqual(revoked,[True])
  self.assertEqual(sent[-1][:3],('two',73,10004))
  provider.close();self.assertEqual(revoked,[True,True]);self.assertEqual(provider.pending,{})

class ContextBridgeTests(unittest.TestCase):
 def setUp(self):
  self.now=100.;self.epoch=1793539200.;self.sent=[];self.actor=0x1000000043210;self.t=TerrainBridge(clock=lambda:self.now);self.t.bind(self.sent.append)
  self.b=IdentityContextBridge(self.t,wall_clock=lambda:self.epoch);self.scene='scene-a';self.map=10011
  self.t.activate(self.scene,self.actor,self.map);self.sent.clear()
 def request(self,**extra):return self.b.request(self.scene,self.actor,self.map,**extra)
 def response(self,token,**extra):
  out=dict(kind='identity_context_result',token=token,scene=self.scene,actor=str(self.actor),map_id=self.map,ok=True,
    position=[12345,67890,56,0],physical_position=[12345.5,67890.75,112.3],z_factor=2,region_id=7,
    sampled_at_ms=int(self.epoch*1000),wall_epoch=int(self.epoch),clock_snapshot=dict(schema='original-atlas-world-clock-rpm-v1',read_only=True,
    period_minutes=20,duration_seconds=1200.,segment_weights=[4]*20+[5]*4,server_offset_seconds=0))
  pending=self.b.pending.get(token,{})
  if 'achievement_areas'in pending:
   out.update(achievement_areas=copy.deepcopy(pending['achievement_areas']),reached_areas=[])
  out.update(extra);return out
 def test_request_sender_order_and_fresh_one_shot_projection(self):
  token=self.request();self.assertEqual([v['type']for v in self.sent],['identity_context_scope','identity_context_command'])
  self.assertTrue(self.b.receive(self.response(token)));out=self.b.take(token)
  self.assertEqual(out['sampled_position'],[12345,67890,56]);self.assertEqual(out['sampled_at'],int(self.epoch));self.assertTrue(0<=out['game_hour']<=24)
  self.assertIsNone(self.b.take(token))
 def test_capacity_timeout_and_no_inactive_request(self):
  tokens=[self.request()for _in in range(16)];self.assertTrue(all(tokens));self.assertIsNone(self.request())
  self.now+=2;self.assertEqual(self.b.take(tokens[0])['reason'],'identity_context_timeout');self.assertIsNotNone(self.request())
  self.t.deactivate();self.assertIsNone(self.request())
 def test_wrong_identity_types_coordinates_or_clock_rejected(self):
  token=self.request()
  for changes in(dict(actor=str(self.actor+1)),dict(scene='old'),dict(map_id=10002),dict(token='f'*32),dict(region_id=256),dict(region_id=True),
    dict(position=[12345,67890,55,0]),dict(physical_position=[float('nan'),0,0]),dict(sampled_at_ms=int((self.epoch-2)*1000)),dict(clock_snapshot={})): 
   self.assertFalse(self.b.receive(self.response(token)|changes),changes)
  self.assertTrue(self.b.receive(self.response(token)))
 def test_receipt_staleness_and_sender_rebind(self):
  token=self.request();self.b.receive(self.response(token));self.now+=1.001;self.epoch+=1.001
  self.assertEqual(self.b.take(token)['reason'],'identity_context_stale')
  token=self.request();other=[];self.t.bind(other.append)
  self.assertFalse(self.b.receive(self.response(token)));self.assertIsNone(self.b.take(token))
 def test_revoke_scope_and_scene_change(self):
  token=self.request();self.b.revoke();self.assertEqual(self.sent[-1],dict(type='identity_context_scope',payload=None));self.assertFalse(self.b.receive(self.response(token)))
  token=self.request();self.t.activate('scene-b',self.actor,self.map);self.assertFalse(self.b.receive(self.response(token)));self.assertIsNone(self.b.take(token))
 def test_native_unavailable_is_explicit_and_one_shot(self):
  token=self.request();r=self.response(token,ok=False,reason='native_region_not_loaded')
  self.assertTrue(self.b.receive(r));out=self.b.take(token);self.assertFalse(out['ok']);self.assertNotIn('region_id',out);self.assertIsNone(self.b.take(token))
 def test_special_areas_are_original_map_scoped_and_membership_is_checked(self):
  from achievement_catalog import exploration_areas
  token=self.request();areas=self.sent[-1]['payload']['achievement_areas']
  self.assertEqual(areas,exploration_areas(self.map))
  area=areas[0]
  for changes in (dict(achievement_areas=[area]),dict(reached_areas=[12345]),
                  dict(reached_areas=[area,area]),dict(reached_areas=[True])):
   self.assertFalse(self.b.receive(self.response(token,**changes)))
  self.assertTrue(self.b.receive(self.response(token,reached_areas=[area])))
  self.assertEqual(self.b.take(token)['reached_areas'],[area])
  token=self.request();self.assertTrue(self.b.receive(self.response(token,reached_areas=None)))
  self.assertIsNone(self.b.take(token)['reached_areas'])
 def test_scenic_areas_are_included_in_the_map_scoped_request(self):
  from achievement_catalog import exploration_areas
  self.map=10007;self.t.activate(self.scene,self.actor,self.map);self.sent.clear()
  token=self.request();areas=self.sent[-1]['payload']['achievement_areas']
  self.assertEqual(areas,exploration_areas(10007))
  self.assertTrue({80217,80218} <= set(areas))
  self.assertTrue(self.b.receive(self.response(token,reached_areas=[80217])))
  self.assertEqual(self.b.take(token)['reached_areas'],[80217])
 def test_atlas_scope_comes_from_original_resource_and_definitions_checked(self):
  a=atlas(151);self.map=a['map_id'];self.t.activate(self.scene,self.actor,self.map)
  token=self.request(atlas_id=151);p=self.sent[-1]['payload'];self.assertLessEqual(len(p['condition_pairs']),4)
  defs=[]
  for cid in sorted({v[0]for v in p['condition_pairs']}):
   raw=struct.pack('<7i',cid,0,0,57,1,3,0);defs.append(dict(id=cid,condition_type=57,parameters=[1,3,0],raw=raw.hex()))
  r=self.response(token,atlas_id=151,condition_pairs=p['condition_pairs'],condition_definitions=defs)
  bad=copy.deepcopy(r);bad['condition_definitions'][0]['parameters'][0]=2;self.assertFalse(self.b.receive(bad))
  self.assertTrue(self.b.receive(r));self.assertEqual(len(self.b.take(token)['condition_definitions']),len(defs))
  with self.assertRaises(ValueError):self.request(atlas_id=151,condition_pairs=[[1234,0]])
 def test_invalid_rid_and_atlas_map_rejected(self):
  with self.assertRaises(ValueError):self.b.request(self.scene,0x2000000043210,self.map)
  with self.assertRaises(ValueError):self.request(atlas_id=151)
if __name__=='__main__':unittest.main()
