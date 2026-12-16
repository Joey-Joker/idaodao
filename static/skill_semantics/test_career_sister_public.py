"""Actual public WorldMob owner + original source NPC + TempStore/socket."""
import copy,socket,struct,random,math,unittest
from unittest.mock import patch
from static.combat import test_entry_world as public_fixture
from static.combat import audit_normal_skill_routes as audit
from native_career_sister_owner import SisterOwner
from native_career_mechanic_dispatch import Builder
from native_entry_world import snapshot
from native_local_server import wire
import native_career_sister_combat as combat

class SisterPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):public_fixture.WorldEntryTests.setUpClass();cls.profile=audit.load_profiles(130)[11]
 def ready(self,root=11141018):
  p=copy.deepcopy(self.profile);p['_description_semantics_enabled']=True
  x=public_fixture.WorldEntryTests()
  with patch.object(public_fixture.fixture.RuntimeTests,'profile',p):x.setUp()
  x.c.npcs.scene='a'*32;x.f.spawn()
  self.addCleanup(x.doCleanups);w=x.w;e=x.skills.entry_skills;f=x.f;c=x.c
  c.role=dict(actor_id=e.actor,career=11,model='00000002');c.session_nonce='sister-public-real-fixture'
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.1)
  facts=snapshot(w,dict(spell=11141068,flow=29,target=0,observe_only=True));facts.update(root=11141068,flow=29,now=f.clock(),generation=e.generation+1,ordinal=0,event_id='summon:29',accepted=True)
  e.state=e.fresh_state(facts['scope']);e.scope=facts['scope'];s=SisterOwner(w,e,tx,facts,old_scene_released=True);c.sister_owner=s
  j=s.begin_summon(facts);f.terrain.results[j.ticket]=dict(scene=s.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=500)for q in j.points]);g=s.ground(j)
  b=Builder(e.profile,e.state,s.augment(facts,ground=g));b.add('cast');batch=b.finish();q=s.prepare_actions(batch,s.augment(facts,ground=g),batch.apply_to_state(e.state),ground=g)
  w.store._commit(q.after_store_state);s.install_after_store(q,committed_store=w.store.state);r=s.send_packet(tx,q.packets[0]);self.assertEqual(rx.recv(4096),wire(q.packets[0]))
  q=s.prepare_transport(r);w.store._commit(q.after_store_state);s.install_after_store(q,committed_store=w.store.state)
  from native_career_sister_runtime import SisterRuntime
  c.npcs.map_id=w.map_id;c.world_mobs=w;c.dungeon=None
  c.sister_runtime=SisterRuntime(c,tx,lambda *a,**kw:None);c.sister_runtime.scene_loaded(w.map_id);c.sister_runtime.service=s
  x.effect.powers[9]=(0,100);x.effect.powers[10]=(0,100)
  if root!=11141018:x.effect.powers[10]=(30,100)
  # Real public preflight,Skills and paid original issued DEFAULT.
  flow=88;target=f.target();request=public_fixture.fixture.request(root,flow,target,direction=0.)
  pre=w.preflight(0x172,request);self.assertIsNone(pre);w.accepted(x.skills.handle_request(0x172,request)or[])
  found=[]
  for _ in range(15):
   found=[q for q in x.skills.poll_replies()if(e.authorize(q)or{}).get('kind')=='default']
   if found:break
   f.clock.now+=.1
  self.assertTrue(found,e.last_result);raw=found[0];phase=e.authorize(raw)
  facts=snapshot(w,dict(spell=root,flow=flow,target=target,observe_only=True));facts.update(root=root,flow=flow,generation=e.generation,ordinal=phase['ordinal'],event_id='public-sister-hit',now=f.clock())
  return x,w,e,s,raw,phase,facts
 def test_original_public_npc_sister_quote_and_common_action_installs_real_source_death(self):
  import native_career_action_owner as actions
  x,w,e,s,raw,phase,c=self.ready();mob=w.state['mobs'][c['target']];mob['hp']=(1,mob['hp'][1]);w.entries[mob['point_id']]['hp']=mob['hp'];w.rng.seed(1)
  before=copy.deepcopy((w.state,e.state,w.store.state));rng=w.rng.getstate()
  p=combat.prepare(s,raw,c)
  self.assertEqual((w.state,e.state,w.store.state),before);self.assertEqual(w.rng.getstate(),rng)
  b=Builder(e.profile,e.state,s.augment(c));draft=combat.absorb(p,b)
  ctx=dict(c,powers=dict(b.powers),store_draft=draft,world_draft=p.world_after,_career_original_rng_after=p.rng_after)
  action=actions.prepare_actions(w,e,b.actions,b.state,ctx,cooldowns=w.cooldowns);action=combat.compose_action(p,action)
  actions.validate(action,cooldowns=w.cooldowns);w.store._commit(action.after_store_state);out=actions.install_after_store(action,cooldowns=w.cooldowns,committed_store=w.store.state)
  self.assertEqual(out['quotes'][0]['damage_plan']['caster'],s.ledger()['entity']['actor']);self.assertEqual(out['after_world_state']['mobs'][p.target.actor]['hp'],tuple(p.quote['new_hp']))
  self.assertFalse(out['after_world_state']['mobs'][p.target.actor]['alive']);self.assertEqual(len(out['after_world_state']['deaths']),1)
 def test_public_staged_primary_keeps_exact_actual_original_hp_dingli(self):
  from world_mob_combat import _mob,_context,apply_quote
  from native_career_phase_sources import caster
  from native_dungeon_damage import quote_attack,POLICY
  import native_career_action_owner as actions
  x,w,e,s,raw,phase,c=self.ready();target=w.state['mobs'][c['target']]
  player,_,_=caster(e,w._caster(w._sample()),e.stage_row(phase['root'],phase['skill']))
  # The actual source profile may kill this112HP original mob immediately.
  # A real blocked primary is still positive and leaves it alive for sister.
  rng=random.Random(1)
  q=quote_attack(phase['skill'],player,_mob(target,_context(w.state),generation=target['generation'],service_actor_ids=w.c.npcs.by_actor),policy=POLICY,rng=rng,aggregate_combo=False)
  if q['killed']:
   self.assertIsNone(combat.prepare(s,raw,c,primary_quote=q));return
  receipt='actual-public-primary';wrapped=dict(context=_context(w.state),receipt=receipt,target=target['actor'],generation=target['generation'],template_id=target['template_id'],expected_position=tuple(target['physical_position']),damage_plan=q,death_token=None)
  world,_=apply_quote(w.state,wrapped)
  p=combat.prepare(s,raw,c,primary_quote=q,world_draft=world,rng_continuation=rng.getstate())
  self.assertEqual(p.quote['expected_hp'],q['new_hp']);self.assertEqual(p.quote['expected_dingli'],q['new_dingli'])
 def test_actual_public_accept_appends_sister_only_for_original_selected_target(self):
  from native_dungeon_packets import _cast_layout
  x,w,e,s,raw,phase,c=self.ready();w.rng.seed(1);selected_actor=c['target'];before=copy.deepcopy(w.state)
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:out=w.accepted([raw]);self.assertEqual(saves.call_count,1)
  source=s.ledger()['entity']['actor'];sister=[v for v in out if int.from_bytes(v[4:8],'big')==0x15f and int.from_bytes(v[16:24],'big')==source and 37 in _cast_layout(v)[3]]
  self.assertEqual(len(sister),1,x.events[-2:]);self.assertEqual(_cast_layout(sister[0])[0],[selected_actor])
  self.assertEqual(x.effect.powers[9],(2,100));self.assertEqual(x.effect.powers[10],(10,100));self.assertLess(w.state['mobs'][selected_actor]['hp'][0],before['mobs'][selected_actor]['hp'][0])
  after=copy.deepcopy((w.state,e.state,w.store.state));w.accepted([raw]);self.assertEqual((w.state,e.state,w.store.state),after)
 def test_public_assist_inverse_preserve_true_sister_caster_and_source_permission(self):
  from native_dungeon_packets import _cast_layout
  for root in(11141037,11141045):
   x,w,e,s,raw,phase,c=self.ready(root);w.rng.seed(1);before=copy.deepcopy(e.profile);source=s.ledger()['entity']['actor']
   if root==11141045:
    self.assertFalse(w.accepted([raw]));job=e._xueyi_sister_command_jobs[raw]
    w.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=500)for p in job['points']])
   with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:out=w.accepted([raw]);self.assertEqual(saves.call_count,1)
   actual=[v for v in out if int.from_bytes(v[4:8],'big')==0x15f and 37 in _cast_layout(v)[3]]
   self.assertTrue(actual,x.events[-4:]);self.assertTrue(all(int.from_bytes(v[16:24],'big')==source for v in actual))
   self.assertEqual(e.profile,before);self.assertNotIn(11141019,e.profile['skills']);self.assertEqual(x.effect.powers[9],(0,100))

if __name__=='__main__':unittest.main(verbosity=2)
