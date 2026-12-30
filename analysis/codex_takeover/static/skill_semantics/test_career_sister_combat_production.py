"""Real summon172/ground/socket/tickACK -> original paid DEFAULT/accept."""
import copy,struct,unittest,math
from unittest.mock import patch
from static.combat.test_basic_attack_real_routes import watch_numbers,fallback_rows,decoded_number_rows
from static.skill_semantics import test_career_sister_production as fixture
from native_dungeon_packets import _cast_layout

class SisterCombatProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ProductionTests.setUpClass();cls.profiles=fixture.ProductionTests.profiles
 ready=fixture.ProductionTests.ready;summon=fixture.ProductionTests.summon
 def route(self,f,e,root,flow,*,target=0,point=None,direction=0.):
  data=struct.pack('>4i',point[3],point[0],point[1],-987654)if point else b'';tt=2 if point else 3
  body=struct.pack('>IIHB',root,root,flow,tt)+data+struct.pack('>ffQB',direction,0.,target,0)
  raw=struct.pack('>IIQQI',28+len(body),0x172,0,e.actor,0x172)+body
  pre=f.r.preflight(0x172,raw)
  return pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
 def source(self,*,hp=None,root=11141018):
  f,e,r,tx,rx=self.summon();f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100);f.r.rng.seed(1)
  if hp is not None:
   old=f.r.boss['hp'];f.r.boss['hp']=(hp,old[1]);draft=copy.deepcopy(f.store.state)
   draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[hp,old[1]];f.store._commit(draft)
  if root!=11141018:f.effect.powers[10]=(30,100)
  f.clock.advance(.26);self.route(f,e,root,714,target=f.r.boss['actor'],direction=math.pi)
  raw=None
  for _ in range(15):
   for packet in f.skills.poll_replies():
    if(e.authorize(packet)or{}).get('kind')=='default':raw=packet;break
   if raw:break
   f.clock.advance(.1)
  self.assertIsNotNone(raw,e.last_result)
  return f,e,r,raw
 def hits(self,packets):
  out=[]
  for packet in packets:
   if int.from_bytes(packet[4:8],'big')!=0x15f:continue
   tags=_cast_layout(packet)[3]
   if 37 not in tags:continue
   from common_motion_protocol import _one
   offset=38+8*packet[32]
   for tag in tags:
    end=offset+3+18*packet[offset+2]if tag==37 else offset+2 if tag==13 else offset+17 if tag==10 else _one(packet,offset)
    if tag==37:
     self.assertEqual(packet[offset+2],1)
     row=struct.unpack('>BBBBiiiBi',packet[offset:end]);out.append(dict(actor=int.from_bytes(packet[16:24],'big'),damage=row[4],hp=row[8]))
    offset=end
  return out
 def assert_fallback_numbers(self,packets,notices,sister):
  expected=[]
  for packet in packets:
   rows=decoded_number_rows([packet])
   if int.from_bytes(packet[16:24],'big')==sister:
    for hit in rows:hit['source']=str(sister)
   expected.extend(rows)
  self.assertCountEqual(fallback_rows(notices),expected)
  self.assertTrue(all(n['payload'].get('when_native_record_missing') is True
      for n in notices if n['type']=='npc_damage_numbers'))
 def test_real_accept_one_store_two_real_actors_and_one_light_shadow_gain(self):
  f,e,r,raw=self.source();before=copy.deepcopy(f.store.state);hp=f.r.boss['hp'][0];sister=r.service.ledger()['entity']['actor']
  notices=watch_numbers(f.r,f.c.npcs.scene,e.actor,f.c.npcs.map_id)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([raw]);self.assertEqual(saves.call_count,1)
  hits=self.hits(out);self.assertEqual({h['actor']for h in hits},{e.actor,sister});self.assertEqual(len(hits),2)
  self.assertEqual(hp-f.r.boss['hp'][0],sum(h['damage']for h in hits));self.assertEqual(f.effect.powers[9],(2,100));self.assertEqual(f.effect.powers[10],(10,100))
  self.assertEqual(f.store.state.powers[0],before.powers[0]);self.assertTrue(e.authorize(raw)['done'])
  old=copy.deepcopy((f.store.state,e.state,f.effect.powers,f.r.boss));f.r.accepted([raw]);self.assertEqual((f.store.state,e.state,f.effect.powers,f.r.boss),old)
  self.assert_fallback_numbers(out,notices,sister)
 def test_actual_io_failure_keeps_original_raw_replay_safe_and_commits_once(self):
  f,e,r,raw=self.source();before=copy.deepcopy((f.store.state,e.state,f.effect.powers,f.r.boss));rng=f.r.rng.getstate();disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual phase IO failed')):out=f.r.accepted([raw])
  self.assertEqual((f.store.state,e.state,f.effect.powers,f.r.boss),before);self.assertEqual(f.r.rng.getstate(),rng);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertFalse(e.authorize(raw).get('done'));self.assertFalse(self.hits(out))
  f.clock.advance(.3) # Original bounded phase_guard backoff,not a new cast.
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([raw]);self.assertEqual(saves.call_count,1)
  self.assertEqual(len(self.hits(out)),2);self.assertEqual(f.effect.powers[10],(10,100))
 def test_actual_assist_and_inverse_are_sister_only_sources_not_double_player_hits(self):
  for root in(11141037,11141045):
   f,e,r,raw=self.source(root=root);sister=r.service.ledger()['entity']['actor'];old=f.r.boss['hp'][0]
   notices=watch_numbers(f.r,f.c.npcs.scene,e.actor,f.c.npcs.map_id)
   if root==11141045:
    self.assertFalse(f.r.accepted([raw]));job=e._xueyi_sister_command_jobs[raw]
    f.f.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job['points']])
   with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([raw]);self.assertEqual(saves.call_count,1)
   hits=self.hits(out);self.assertEqual([v['actor']for v in hits],[sister],[(k,v.get('reason'))for k,v in f.events[-4:]])
   self.assertEqual(old-f.r.boss['hp'][0],hits[0]['damage']);self.assertEqual(f.effect.powers[9],(0,100))
   self.assert_fallback_numbers(out,notices,sister)
 def test_actual_registered_superarmor_jingang_branch_never_adds_forbidden_sister_coattack(self):
  f,e,r,tx,rx=self.summon();f.r.boss['super_armor']=True;f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100);f.r.rng.seed(1);f.clock.advance(.26)
  self.route(f,e,11141026,715,target=f.r.boss['actor'],direction=math.pi);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9],(20,100));found=[]
  for _ in range(15):
   found=[p for p in f.skills.poll_replies()if(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.clock.advance(.1)
  self.assertTrue(found);out=f.r.accepted([found[0]])
  self.assertTrue(self.hits(out),[(k,v.get('reason'))for k,v in f.events[-4:]])
  self.assertTrue(all(hit['actor']==e.actor for hit in self.hits(out)));self.assertEqual(f.effect.powers[9],(20,100));self.assertEqual(f.effect.powers[10],(0,100))
 def test_sister_finishing_blow_uses_original_death_reward_once(self):
  f,e,r,raw=self.source();out=f.r.accepted([raw]);primary=next(h for h in self.hits(out)if h['actor']==e.actor)
  f,e,r,raw=self.source(hp=primary['damage']+1);boss=f.r.boss['actor']
  with patch.object(f.r,'reward_provider',wraps=f.r.reward_provider)as reward,patch.object(f.store,'_commit',wraps=f.store._commit)as saves:
   out=f.r.accepted([raw]);self.assertEqual(saves.call_count,1);self.assertEqual(reward.call_count,1)
   self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(f.store.state.travel['instance']['dead'].count(boss),1)
   f.r.accepted([raw]);self.assertEqual(reward.call_count,1);self.assertEqual(saves.call_count,1)
  hits=self.hits(out);self.assertEqual(len(hits),2);self.assertEqual(next(h['hp']for h in hits if h['actor']!=e.actor),0)

if __name__=='__main__':unittest.main(verbosity=2)
