"""飞鸿真实双socket队伍、各自Store、攻击退出与失败重试。"""
import copy,math,struct,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from static.skill_semantics import test_career_team_effects as fx
from static.skill_semantics import audit_description_forms as audit
import native_conglong_team_source as source
import native_career_tick_owner as ticks


class ConglongTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fx.TeamEffectTests.setUpClass();cls.profiles=fx.TeamEffectTests.profiles
 peer=fx.TeamEffectTests.peer
 ready=fx.TeamEffectTests.ready
 advance=fx.TeamEffectTests.advance
 cast=fx.TeamEffectTests.cast
 attack=fx.TeamEffectTests.attack
 def team(self,group=11111043):
  self.ready(group=group,career=3,source_career=10);self.cast(source.ROOT)
 def context(self):
  f,w,e=self.target;c=ticks._snapshot(w,e);c['now']=e.clock();return c
 def sources(self,variant='pojun'):
  f,w,e=self.target;return source.sources(w,e,self.context(),variant)
 def pvp_sources(self,peer):
  f,w,e=peer;ctx=ticks._snapshot(w,e);ctx['now']=e.clock()
  relation=NS(source=w.c.team.lease,source_snapshot=NS(context=ctx,profile=e.profile,state=e.state),
              service=NS(registry=self.registry))
  return source.pvp_qisha_sources(relation)
 def route_target(self,flow):
  f,w,e=self.target;raw=audit.request(13121001,flow,w.boss['actor'],actor=e.actor,direction=math.pi)
  pre=w.preflight(0x172,raw)
  return pre if pre is not None else w.accepted(f.skills.handle_request(0x172,raw)or[])
 def test_real_other_career_ward_and_successful_skill_exits_without_reentry(self):
  self.team();before=copy.deepcopy(self.source[2].state);hp=self.target[1].store.state.powers[0]
  self.assertTrue(self.sources());self.assertEqual(self.attack().damage_remaining,0)
  self.assertEqual(self.target[1].store.state.powers[0],hp)
  self.route_target(8501);self.assertTrue(self.target[2].last_result['accepted'],self.target[2].last_result)
  self.assertFalse(self.sources());self.advance(.4);self.assertFalse(self.sources())
  self.assertEqual(self.source[2].state,before)
 def test_failed_recipient_cast_keeps_ward_then_success_retires_it(self):
  self.team();f,w,e=self.target;before=copy.deepcopy((e.state,w.store.state,f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('陌雾退出失败')):self.route_target(8502)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.store.state,f.effect.powers),before)
  self.assertTrue(self.sources());self.route_target(8502);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertFalse(self.sources())
 def test_failed_source_and_receiver_store_leave_both_unchanged(self):
  self.ready(group=11111043,career=3,source_career=10);f,w,e=self.source
  with patch.object(w.store,'_commit',side_effect=OSError('陌雾来源失败')):audit.route(f,source.ROOT,8503)
  self.assertFalse(e.last_result['accepted']);w.c.team.refresh_effects();self.assertFalse(self.sources())
  self.cast(source.ROOT);f,w,e=self.target;before=copy.deepcopy((e.state,w.store.state,f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('陌雾受击失败')):
   with self.assertRaises(OSError):self.attack()
  self.assertEqual((e.state,w.store.state,f.effect.powers),before)
  self.assertTrue(self.sources())
 def test_failed_qisha_source_store_is_not_published_then_retry_publishes(self):
  self.ready(group=11111044,career=3,source_career=10);f,w,e=self.source
  before=copy.deepcopy((e.state,w.store.state,f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('七杀来源Store失败')):
   audit.route(f,source.ROOT,8504)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual((e.state,w.store.state,f.effect.powers),before)
  w.c.team.refresh_effects();self.assertFalse(self.sources('qisha'))
  audit.route(f,source.ROOT,8504);self.assertTrue(e.last_result['accepted'],e.last_result)
  w.c.team.refresh_effects();self.assertEqual(len(self.sources('qisha')),1)
 def test_teammate_qisha_amplifies_only_npc_damage_for20seconds(self):
  self.team(11111044);initial=self.sources('qisha');self.assertEqual(len(initial),1)
  self.assertEqual(initial[0]['until']-initial[0]['created'],20)
  self.advance(19.999);facts=dict(self.context(),target_is_player=False)
  values=source.damage_values(self.target[1],self.target[2],facts,{'damage_multiplier':1.},self.target[2].state)
  self.assertEqual(values['damage_multiplier'],1.2)
  remaining=initial[0]['until']-self.target[2].clock()
  self.advance(remaining);facts=dict(self.context(),target_is_player=False)
  self.assertFalse(self.sources('qisha'))
  base={'damage_multiplier':1.}
  self.assertEqual(source.damage_values(self.target[1],self.target[2],facts,base,self.target[2].state),base)
 def test_teammate_qisha_actual_npc_quote_is1point2_and_survives_attacking(self):
  import native_career_phase_bridge as phase
  self.team(11111044);f,w,e=self.target;before=copy.deepcopy(self.source[2].state)
  seen=[];original=phase.quote_player;hp=w.boss['hp'][0]
  def capture(prepared,*args,**kwargs):
   result=original(prepared,*args,**kwargs)
   if prepared.controller.actor==e.actor:seen.append((prepared.math,result))
   return result
  with patch.object(phase,'quote_player',side_effect=capture):
   self.route_target(8505);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1)
  self.assertTrue(seen)
  self.assertTrue(all(value.damage_factor==1.2 for value,result in seen),seen)
  self.assertLess(w.boss['hp'][0],hp)
  self.assertTrue(self.sources('qisha'));self.assertEqual(self.source[2].state,before)
 def test_qisha_recipient_store_failure_keeps_source_then_same_flow_retries(self):
  self.team(11111044);f,w,e=self.target;before=copy.deepcopy((e.state,w.store.state,f.effect.powers))
  source_before=copy.deepcopy(self.source[2].state);disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('七杀队友攻击Store失败')):self.route_target(8506)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual((e.state,w.store.state,f.effect.powers),before)
  self.assertEqual(w.store.path.read_bytes(),disk);self.assertTrue(self.sources('qisha'))
  self.route_target(8506);self.assertTrue(e.last_result['accepted'],e.last_result)
  audit.pump(f,1);self.assertTrue(self.sources('qisha'))
  self.assertEqual(self.source[2].state,source_before)
 def test_own_qisha_with_teammate_qisha_commits_npc_damage_after_teammate_leaves(self):
  import native_career_phase_bridge as phase
  self.now=100.;self.registry=fx.Registry(clock=lambda:self.now)
  self.source=self.peer(fx.fixture.ACTOR,career=10,group=11111044)
  self.target=self.peer(fx.fixture.ACTOR+1,career=10,group=11111044)
  leader=self.source[1].c.team;receiver=self.target[1].c.team
  self.registry.create(leader.lease);receiver.answer(leader.invite(self.target[2].actor),True)
  leader.poll_replies();receiver.poll_replies();self.cast(source.ROOT)
  f,w,e=self.target
  raw=audit.request(source.ROOT,8509,w.boss['actor'],actor=e.actor,direction=math.pi)
  pre=w.preflight(0x172,raw)
  if pre is None:w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1);w.c.team.refresh_effects()
  current=self.sources('qisha');self.assertEqual(len(current),1)
  self.assertEqual(current[0]['actor'],self.source[2].actor)
  for peer in(self.source,self.target):
   self.assertEqual(peer[2].profile['id'],10)
   self.assertIn(11111044,peer[2].profile['_knack_deco_groups'])
   self.assertLess(peer[2].clock(),peer[2].state['career_semantics']['10']['statuses']['mowu_qisha']['until'])
  own=copy.deepcopy(e.state['career_semantics']['10']['statuses']['mowu_qisha'])
  source_before=copy.deepcopy((self.source[2].state,self.source[1].store.state,self.source[0].effect.powers))
  hp=w.boss['hp'][0];seen=[];original=phase.quote_player
  def leave(prepared,*args,**kwargs):
   result=original(prepared,*args,**kwargs);self.assertIs(prepared.controller,e)
   if not seen:self.assertTrue(self.sources('qisha'))
   seen.append((prepared.math.damage_factor,'conglong_team_damage_sources'in prepared.facts,
                result,saves.call_count,w.store.path.read_bytes()))
   self.source[1].c.team.detach()
   return result
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:
   with patch.object(phase,'quote_player',side_effect=leave):
    raw=audit.request(11126001,8510,w.boss['actor'],actor=e.actor,direction=math.pi)
    pre=w.preflight(0x172,raw)
    if pre is None:w.accepted(f.skills.handle_request(0x172,raw)or[])
    self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1)
   self.assertTrue(seen)
   self.assertTrue(all(factor==1.2 and not dependency and result['damage']>0
                       for factor,dependency,result,commits,disk in seen),seen)
   self.assertGreater(saves.call_count,seen[0][3])
  self.assertNotEqual(w.store.path.read_bytes(),seen[0][4]);self.assertLess(w.boss['hp'][0],hp)
  self.assertEqual(w.store.state.travel['instance']['hp'][str(w.boss['actor'])],list(w.boss['hp']))
  self.assertFalse(self.sources('qisha'));self.assertTrue(self.source[1].c.team.detached)
  self.assertEqual(e.state['career_semantics']['10']['statuses']['mowu_qisha'],own)
  self.assertEqual((self.source[2].state,self.source[1].store.state,self.source[0].effect.powers),source_before)
  hits=[value for name,value in f.events if name=='dungeon_player_hit']
  self.assertTrue(hits);self.assertTrue(all(value['spell']==11126001 for value in hits))
  self.assertEqual(hp-w.boss['hp'][0],sum(value['damage']for value in hits))
  self.assertFalse([value for name,value in f.events if name=='career_description_phase_exception'])
  self.assertFalse(e._career_phase_retries)
 def test_qisha_source_leaves_after_outgoing_quote_rolls_back_then_retry_has_no_bonus(self):
  import native_career_phase_bridge as phase
  self.team(11111044);f,w,e=self.target;initial=self.sources('qisha')
  self.assertEqual(len(initial),1);original=phase.quote_player;snapshots=[];seen=[]
  source_before=copy.deepcopy(self.source[2].state)
  def leave(prepared,*args,**kwargs):
   result=original(prepared,*args,**kwargs)
   self.assertIs(prepared.controller,e);self.assertGreater(result['damage'],0)
   seen.append((prepared.math.damage_factor,copy.deepcopy(prepared.facts['conglong_team_damage_sources'])))
   # 费用已提交；此处记录尚未提交伤害的事务边界。
   before=copy.deepcopy((e.state,e.serial,e.scope,e.generation,w.boss,w.store.state,
                        f.effect.powers,w.rng.getstate(),w.cooldowns))
   snapshots.append((before,w.store.path.read_bytes(),saves.call_count))
   self.source[1].c.team.detach()
   return result
  with patch.object(w.store,'_commit',wraps=w.store._commit)as saves:
   with patch.object(phase,'quote_player',side_effect=leave):
    self.route_target(8507);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1)
   self.assertEqual(len(seen),1);self.assertEqual(seen[0][0],1.2);self.assertEqual(seen[0][1],initial)
   before,disk,commits=snapshots[0];self.assertEqual(saves.call_count,commits)
  self.assertEqual((e.state,e.serial,e.scope,e.generation,w.boss,w.store.state,
                    f.effect.powers,w.rng.getstate(),w.cooldowns),before)
  self.assertEqual(w.store.path.read_bytes(),disk);self.assertFalse(self.sources('qisha'))
  self.assertEqual(self.source[2].state,source_before)
  errors=[value for name,value in f.events if name=='career_description_phase_exception']
  self.assertEqual(len(errors),1,errors)
  self.assertEqual((errors[0]['root'],errors[0]['flow']),(13121001,8507))
  self.assertEqual(errors[0]['error'],'从龙陌雾队友来源在伤害提交前改变')
  self.assertTrue(errors[0]['store_unchanged']);self.assertFalse(errors[0]['retry'])
  self.assertIsNone(e.pending);self.assertFalse(e._career_phase_retries)
  self.assertFalse([value for name,value in f.events if name=='dungeon_player_hit'])
  # 来源失效终止旧动作；等原冷却后通过新请求重试，仍处于原20秒窗口。
  f.clock.advance(max(0,w.cooldowns[w._cd_key(13121001)]-f.clock())+.01)
  self.assertLess(f.clock(),initial[0]['until']);retry_seen=[];hp=w.boss['hp'][0]
  def capture(prepared,*args,**kwargs):
   result=original(prepared,*args,**kwargs)
   retry_seen.append((prepared.math.damage_factor,prepared.facts.get('conglong_team_damage_sources',()),result))
   return result
  with patch.object(phase,'quote_player',side_effect=capture):
   self.route_target(8508);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1)
  self.assertTrue(retry_seen)
  self.assertTrue(all(factor==1. and not sources for factor,sources,result in retry_seen),retry_seen)
  self.assertLess(w.boss['hp'][0],hp)
  hits=[value for name,value in f.events if name=='dungeon_player_hit']
  self.assertEqual(hp-w.boss['hp'][0],sum(value['damage']for value in hits))
  self.assertEqual(len([value for name,value in f.events if name=='career_description_phase_exception']),1)
 def test_no_ward_after_leave_stale_expire_or_outside_layer(self):
  for mode in('leave','stale','expired','layer','outside'):
   self.team()
   if mode=='leave':self.source[1].c.team.detach()
   elif mode=='stale':self.advance(1.01,publish=False)
   elif mode=='expired':self.advance(8)
   else:
    point=self.source[0].f.terrain.point
    self.source[0].f.terrain.point=(*point[:3],point[3]+1)if mode=='layer'else(point[0]+3001,*point[1:])
    self.source[1].c.team.refresh_effects()
   self.assertFalse(self.sources());self.doCleanups()
 def test_qisha_twenty_seconds_do_not_grant_wuchen_immunity_and_no_pvp_source(self):
  self.team(11111044);self.assertFalse(self.sources());current=self.sources('qisha');self.assertEqual(len(current),1)
  self.assertEqual(current[0]['until']-current[0]['created'],20)
  self.assertGreater(self.attack().damage_remaining,0)
  self.assertEqual(self.pvp_sources(self.target),())
  self.assertEqual(self.pvp_sources(self.source),())
  point=self.source[0].f.terrain.point
  self.source[0].f.terrain.point=(point[0]+3001,*point[1:])
  self.source[1].c.team.refresh_effects()
  self.assertFalse(self.pvp_sources(self.target))
  # NPC受击仍正常，七杀不提供无尘免伤；倍率由出手方伤害报价覆盖。
  f,w,e=self.target;ctx=dict(self.context(),target_is_player=False)
  self.assertEqual(source.damage_values(w,e,ctx,{},e.state),{})
 def test_teammate_qisha_does_not_amplify_a_real_player_combat_quote(self):
  from static.skill_semantics import test_player_combat_session as combat_fixture
  from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
  from native_role_store import save_roles
  from build_create_role_probe import cs
  import native_player_combat_damage as combat_damage
  x=combat_fixture.PlayerCombatSessionTests()
  combat_fixture.PlayerCombatSessionTests.setUp(x,careers=(0,0))
  try:
   role=dict(x.b.role,actor_id=x.b.role['actor_id']+1,career=10,name='陌雾队友')
   save_roles(x.f.root/'offline_roles.json',[x.a.role,x.b.role,role])
   caster=combat_fixture.ConnectionOwner(x,role,10200);x.addCleanup(caster.close)
   x.a.request(0x23bd,b'\x01')
   team_id=x.a.call(lambda:x.a.c.team.team_id)
   x.a.request(0x232f,struct.pack('>Q',caster.role['actor_id'])+cs(caster.role['name'].encode()))
   caster.request(0x2332,struct.pack('>iQQi',0,x.a.role['actor_id'],team_id,0))
   self.assertEqual(caster.call(lambda:caster.c.team.team_id),team_id)
   select_knack(x,61203,11111044,owner=caster)
   buff=combat_fixture.skill_request(11128001,901,0,
       actor=caster.role['actor_id'],direction=0.)
   caster.dispatch(buff);caster.call(lambda:caster.c.team.refresh_effects())
   result=caster.call(lambda:caster.e.last_result)
   self.assertTrue(result['accepted'],(result,caster.events[-10:]))
   x.flush(2,extra=(caster,))
   x.duel()
   x.advance(.1,extra=(caster,))
   seen=[];original=combat_damage.quote
   def capture(*args,**kwargs):
    with patch.object(source,'pvp_qisha_sources',return_value=()):
     baseline=original(*args,**dict(kwargs,rng=copy.deepcopy(kwargs['rng'])))
    actual=original(*args,**kwargs)
    seen.append((baseline,actual))
    return actual
   with patch('native_player_combat_receiver.damage.quote',capture):
    hp=x.b.state()['hp'][0];x.cast(902);x.flush(5,extra=(caster,))
   self.assertLess(x.b.state()['hp'][0],hp,x.b.events[-8:])
   (baseline,actual),=seen
   self.assertEqual(actual['conglong_mowu_sources'],())
   self.assertEqual(actual['incoming_damage'],baseline['incoming_damage'])
  finally:x.doCleanups()
 def test_source_revoke_between_incoming_quote_and_store_rolls_back(self):
  import native_career_incoming as incoming
  self.team();f,w,e=self.target;before=copy.deepcopy((e.state,w.store.state,f.effect.powers))
  original=incoming.Controller.quote_damage
  def leave(ctl,*args,**kw):
   out=original(ctl,*args,**kw);self.source[1].c.team.detach();return out
  with patch.object(incoming.Controller,'quote_damage',leave):
   with self.assertRaisesRegex(ValueError,'陌雾'):self.attack()
  self.assertEqual((e.state,w.store.state,f.effect.powers),before)

if __name__=='__main__':unittest.main(verbosity=2)
