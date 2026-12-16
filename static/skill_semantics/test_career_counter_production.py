"""Real guard172 -> actual NPC _attack -> Incoming/Store/Action install."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
from native_dungeon_packets import _cast_layout
import native_career_counter_owner as counter

class CounterProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def guard(self,career,*,knack=None,armor=False,hp=None,source_facts=None,boss_id=1,roll_delay=None):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  if roll_delay is not None:
   from native_offline_learning import decorate_profile
   p=decorate_profile(p)
  if knack:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p['_knack_deco_groups']=[knack];p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([knack])));p=enhance_profile(p)
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.effect.powers[9]=(0,f.effect.powers[9][1]);f.r.rng.seed(1)
  if boss_id!=1:
   f.r.index=boss_id-1;row=f.r.rows[f.r.index]
   f.r._spawn(row,dict(wire_z=10,physical_z=1000))
   point=row['position'];f.f.terrain.point=(point['x']+100,point['y'],1000,point['layer'])
   f.movement.position=(point['x']+100,point['y'],10,point['layer'])
  if hp is not None:
   before=f.r.boss['hp'];f.r.boss['hp']=(hp,before[1]);draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[hp,before[1]];f.store._commit(draft)
  f.r.boss['super_armor']=armor
  if source_facts is not None:f.r.boss['attack_facts']={'78958':source_facts}
  if roll_delay is not None:
   from native_entry_motion import poll
   f.route(1107002,849)
   self.assertTrue(e.last_result.get('accepted'),(e.last_result,f.events[-5:]))
   f.r.accepted(f.skills.poll_replies())
   job,=f.r._entry_motion_jobs.values()
   f.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,wire_z=10,physical_z=1000)for p in job['points']])
   poll(f.r)
   self.assertTrue(e._buff(e.state,e.actor,1059,f.clock()))
   f.clock.advance(roll_delay)
  root=counter.SPECS[career][0];f.route(root,850);self.assertTrue(e.last_result['accepted'],e.last_result)
  return f,e,root
 def test_ordinary_shangshan_counter_installs_original_target_buffs(self):
  from native_buff_protocol import build_buff_add,build_buff_remove
  f,e,_=self.guard(0);actor=f.r.boss['actor'];now=f.clock()
  hp_before=f.r.boss['hp'][0]
  out=f.r._attack(f.f.terrain.point)
  short=e.state['buffs'][str(actor)]['1005'];down=e.state['buffs'][str(actor)]['1001']
  self.assertEqual(short['until'],now+.65)
  self.assertEqual(down['until'],now+1.5)
  related=e.state['buffs'][str(actor)]['1049'];grapple=e.state['buffs'][str(actor)]['1006']
  self.assertEqual((related['until'],grapple['until']),(now+1.5,now+2.0))
  self.assertNotEqual(short['serial'],down['serial'])
  import struct
  visual,=[p for p in out if p[8:16]==struct.pack('>II',0x15f,18110501)]
  targets,count_at,_,tags=_cast_layout(visual)
  self.assertEqual((targets,tags),([actor],[36,37]))
  self.assertEqual(struct.unpack_from('>HH',visual,count_at-4),(850,0x101))
  from static.protocol.buff_codec_oracle import CPU,OUTPUT
  cpu=CPU(visual[12:])
  self.assertEqual(cpu.run(0x3BEFEF0),(0,len(visual)-12))
  self.assertEqual((cpu.read(OUTPUT,4),cpu.read(OUTPUT+4,8),cpu.read(OUTPUT+0x15,8)),
                   (18110501,e.actor,actor))
  self.assertEqual((cpu.read(OUTPUT+0x215,2),cpu.read(OUTPUT+0x217,2)),(850,0x101))
  turn=OUTPUT+0x21a;damage=turn+0x111
  self.assertEqual((cpu.read(OUTPUT+0x219,1),cpu.read(turn,1),cpu.read(turn+1,1)),(2,36,0))
  self.assertEqual(cpu.read(turn+2,4),int.from_bytes(visual[count_at+3:count_at+7],'big'))
  hp_after=f.r.boss['hp'][0]
  self.assertEqual((cpu.read(damage,1),cpu.read(damage+1,1),cpu.read(damage+4,4),cpu.read(damage+17,4)),
                   (37,2,hp_before-hp_after,hp_after))
  for row,duration in ((short,650),(down,1500),(related,1500),(grapple,2000)):
   self.assertIn(build_buff_add(actor,row['id'],e.actor,row['serial'],duration,statuses=((12,1),)),out)
  f.clock.advance(.66);out=e.poll()
  self.assertIn(build_buff_remove(actor,1005,short['serial']),out)
  self.assertTrue(e._buff(e.state,actor,1001,f.clock()))
  self.assertFalse(e.controlled(actor))
  x,y,z,layer=f.r.boss['physical']
  f.r.pending_height=None
  self.assertEqual(f.r._walk(f.r.boss,(x+4000,y,z,layer),e,f.clock()),[])
  self.assertIsNone(f.r.pending_height)
  f.clock.advance(.85);out=e.poll()
  self.assertIn(build_buff_remove(actor,1001,down['serial']),out)
  self.assertIn(build_buff_remove(actor,1049,related['serial']),out)
  self.assertTrue(e._buff(e.state,actor,1006,f.clock()))
  self.assertEqual(f.r._walk(f.r.boss,(x+4000,y,z,layer),e,f.clock()),[])
  self.assertIsNone(f.r.pending_height)
  f.clock.advance(.5);out=e.poll()
  self.assertIn(build_buff_remove(actor,1006,grapple['serial']),out)
  self.assertFalse(e.controlled(actor))
  f.r._walk(f.r.boss,(x+4000,y,z,layer),e,f.clock())
  self.assertEqual(f.r.pending_height['kind'],'move')
 def test_npc_category2_15_finishes_only_the_original_visual_while_downed(self):
  import struct

  for at in (.25,.9,1.51,2.01):
   with self.subTest(at=at):
    f,e,_=self.guard(0);actor=f.r.boss['actor']
    f.r._attack(f.f.terrain.point)
    f.clock.advance(at);e.poll()
    self.assertEqual(e._buff(e.state,actor,1005,f.clock()),at<.65)
    previous_store=f.store.state
    previous_powers=copy.deepcopy(f.effect.powers)
    before=f.r.flow
    rng=f.r.rng.getstate()
    frames=f.r._attack(f.f.terrain.point)
    cast,=[p for p in frames if p[8:16]==struct.pack('>II',0x15f,78959)]
    self.assertEqual(int.from_bytes(cast[16:24],'big'),actor)
    targets,_,_,tags=_cast_layout(cast)
    self.assertEqual(f.r.flow,before+1)
    if at<2:
     from static.protocol.buff_codec_oracle import CPU,OUTPUT
     native=CPU(cast[12:])
     self.assertEqual(native.run(0x3BEFEF0),(0,len(cast)-12))
     self.assertEqual((native.read(OUTPUT,4),native.read(OUTPUT+4,8)),(78959,actor))
     self.assertEqual((native.read(OUTPUT+0x215,2),native.read(OUTPUT+0x217,2),
                       native.read(OUTPUT+0x219,1)),(before+1,0x101,1))
     self.assertEqual((targets,tags),([],[36]))
     self.assertIs(f.store.state,previous_store)
     self.assertEqual(f.effect.powers,previous_powers)
     self.assertEqual(f.r.rng.getstate(),rng)
     self.assertFalse(any(p[4:8]==b'\0\0\x0d\xa3' for p in frames))
    else:
     self.assertIn(e.actor,targets)
     self.assertIn(37,tags)
     self.assertLess(f.store.state.powers[0][0],previous_store.powers[0][0])
 def test_npc_pursuit_suppression_refresh_preserves_other_control_and_original_skill_categories(self):
  import native_career_effects as effects
  from native_career_target_registry import bind
  from native_entry_runtime import _snapshot
  from native_zhenwu_visual_resources import npc_shangshan_skill_out

  f,e,_=self.guard(0);boss=f.r.boss;actor=boss['actor']
  f.r._attack(f.f.terrain.point)
  f.clock.advance(.1)
  context=_snapshot(f.r,dict(spell=0,flow=0,target=actor,observe_only=True))
  context['now']=f.clock()
  registry=bind(f.r,e,context)

  def install(action):
   plan=effects.prepare(e,(dict(target=actor,kind='control',**action),),e.fresh_state(e.scope),
                        context,registry=registry)
   effects.validate(plan)
   f.store._commit(copy.deepcopy(f.store.state))
   effects.install(plan)

  install(dict(source_root=18108001,control='knockup',seconds=.65))
  original=copy.deepcopy(e.state['status']['career_controls'][str(actor)])
  install(dict(source_root=18110001,feature='zhenwu.pursuit_control',control='suppression',seconds=1.6))
  self.assertEqual(e.state['status']['career_controls'][str(actor)],original)
  self.assertEqual(boss['career_control_until'],original['until'])
  self.assertAlmostEqual(boss['shangshan_suppression'][str(e.actor)],context['now']+1.6)
  self.assertAlmostEqual(boss['shangshan_bound_until'],context['now']+1.4)
  self.assertTrue(e.controlled(actor,include_npc_suppression=False))
  before=f.r.flow
  self.assertEqual(f.r._attack(f.f.terrain.point),[])
  self.assertEqual(f.r.flow,before)
  f.clock.advance(.7)
  self.assertFalse(e.controlled(actor,include_npc_suppression=False))
  self.assertTrue(e.controlled(actor))

  from native_all_dungeon_attacks import damage_catalog
  nodes=damage_catalog()['nodes']
  # 65033 bypasses 1005, while the original 1001 and 1006 both veto it.
  grapple=boss['shangshan_brace_until']['1006']
  self.assertEqual(npc_shangshan_skill_out(boss,nodes['65033'],f.clock()),('All',grapple))
  self.assertEqual(npc_shangshan_skill_out(boss,nodes['78959'],f.clock()),('OnlyEffect',0))
  f.clock.advance(.71)
  self.assertEqual(npc_shangshan_skill_out(boss,nodes['65033'],f.clock()),('All',grapple))
  self.assertEqual(npc_shangshan_skill_out(boss,nodes['62805'],f.clock()),('All',grapple))
  self.assertEqual(npc_shangshan_skill_out(boss,nodes['78959'],f.clock()),('OnlyEffect',0))
  f.clock.advance(.2)
  self.assertFalse(e.controlled(actor))
  for skill in (5270,70876,89860,90759):
   self.assertEqual(npc_shangshan_skill_out(boss,nodes[str(skill)],f.clock()),(None,0))
  self.assertEqual(npc_shangshan_skill_out(boss,nodes['62805'],f.clock()),('All',grapple))
  f.clock.advance(.30)
  self.assertEqual(npc_shangshan_skill_out(boss,nodes['62805'],f.clock()),(None,0))
  self.assertEqual(npc_shangshan_skill_out(boss,nodes['62805'],f.clock()),(None,0))

 def test_shangshan_brace_original_armor_blocks_foreign_control_until_expiry(self):
  from native_buff_protocol import build_buff_add,build_buff_remove
  from native_player_combat_control import superarmor

  f,e,_=self.guard(0);actor=f.r.boss['actor'];now=f.clock()
  self.assertFalse(superarmor(e,e.state,e.scope,now))
  out=f.r._attack(f.f.terrain.point)
  owned=e.state['buffs'][str(e.actor)]
  armor,bind=owned['1023'],owned['1002']
  self.assertEqual(armor['until'],now+2.)
  self.assertEqual(bind['until'],now+3.5)
  self.assertIn(build_buff_add(e.actor,1023,e.actor,armor['serial'],2000),out)
  self.assertIn(build_buff_add(e.actor,1002,e.actor,bind['serial'],3500,statuses=((12,1),)),out)
  f.clock.advance(1.99)
  self.assertTrue(superarmor(e,e.state,e.scope,f.clock()))
  for skill,source,blocked in ((1005,actor,True),(1002,actor,True),(160030,actor,True),
                              (1005,e.actor,False),(1059,actor,False)):
   with self.subTest(skill=skill,source=source):
    state=e.fresh_state(e.scope);frames=[];clone=copy.copy(e)
    old=copy.deepcopy(state['buffs'][str(e.actor)].get(str(skill)))
    clone.add_buff(state,e.actor,skill,300,frames,source=source,at=f.clock())
    actual=state['buffs'][str(e.actor)].get(str(skill))
    if blocked:
     self.assertEqual(frames,[])
     self.assertEqual(actual,old)
    else:
     self.assertTrue(frames)
     self.assertEqual(actual['source'],source)
  f.clock.advance(.02)
  self.assertFalse(superarmor(e,e.state,e.scope,f.clock()))
  frame,= [p for p in e.poll() if p==build_buff_remove(e.actor,1023,armor['serial'])]
  self.assertNotIn(frame,e.poll())
  state=e.fresh_state(e.scope)
  e.add_buff(state,e.actor,1005,300,[],source=actor,at=f.clock())
  self.assertTrue(e._buff(state,e.actor,1005,f.clock()))

 def test_real_roll_blocks_only_single_target_counter_until_native_expiry(self):
  for wait,blocked in ((.99,True),(1.01,False)):
   with self.subTest(wait=wait):
    f,e,_=self.guard(0,roll_delay=wait)
    hp=f.store.state.powers[0];target=f.r.boss['actor'];old=f.r.boss['hp']
    with patch.object(counter,'quote_attack',wraps=counter.quote_attack)as quote:f.r._attack(f.f.terrain.point)
    self.assertEqual(quote.call_count,0 if blocked else 1)
    self.assertEqual(f.r.boss['hp']==old,blocked)
    self.assertEqual(f.store.state.powers[0],hp)
    self.assertEqual(e.state['career_semantics']['0']['statuses']['shangshan_pursuit']['target'],target)
    self.assertTrue(e._buff(e.state,e.actor,180104,f.clock()))
    self.assertTrue(e._buff(e.state,e.actor,1023,f.clock()))
    self.assertEqual(e.controlled(target),not blocked)
    self.assertTrue(e._buff(e.state,target,1049,f.clock()))
    self.assertTrue(e._buff(e.state,target,1006,f.clock()))
    self.assertEqual(e._buff(e.state,target,1001,f.clock()),not blocked)
    self.assertEqual(f.r.boss['shangshan_brace_until']['1006'],f.clock()+2)
 def test_180002_requires_own_source_to_block_single_target_counter(self):
  for own in (False,True):
   with self.subTest(own=own):
    f,e,_=self.guard(0);target=f.r.boss['actor'];old=f.r.boss['hp']
    e.add_buff(e.state,e.actor,180002,1000,[],source=e.actor if own else target)
    with patch.object(counter,'quote_attack',wraps=counter.quote_attack)as quote:f.r._attack(f.f.terrain.point)
    self.assertEqual(quote.call_count,0 if own else 1)
    self.assertEqual(f.r.boss['hp']==old,own)
    self.assertTrue(e._buff(e.state,e.actor,180104,f.clock()))
 def test_actual_three_paid_guards_block_original_npc_and_only_damage_for_described_counter(self):
  for career in(0,1,8):
   f,e,root=self.guard(career);hp=f.store.state.powers[0];npc=f.r.boss['hp'];oldflow=f.r.flow
   with patch.object(f.store,'_commit',wraps=f.store._commit)as saves,patch.object(counter,'quote_attack',wraps=counter.quote_attack)as quote:
    out=f.r._attack(f.f.terrain.point)
    self.assertEqual(saves.call_count,1)
   if career==0:
    self.assertEqual(quote.call_count,1)
    args=quote.call_args.kwargs
    self.assertEqual(args['resolved_spell'],18110501)
    self.assertEqual(args['catalog_data']['nodes']['18110501']['fields'],dict(m_eLifeDamageType=8,m_nLifeDamageValue=10,
      m_fLifeDamageFactor=0.10000000149011612,m_fLifeDamageParam=0.125,m_fGongLiDamageFactor=0.0))
   self.assertEqual(f.store.state.powers[0],hp);self.assertEqual(f.r.flow,(oldflow+1)&65535)
   if career==1:self.assertEqual(f.r.boss['hp'],npc);self.assertEqual(f.effect.powers[9][0],1)
   else:self.assertLess(f.r.boss['hp'][0],npc[0])
   if career==8:self.assertEqual(f.effect.powers[9][0],20)
   self.assertTrue(out)
 def test_actual_counter_io_rolls_back_whole_original_attack_and_retry_once(self):
  f,e,root=self.guard(8);before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.r.flow,f.effect.powers));rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('actual counter IO')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((f.store.state,e.state,f.r.boss,f.r.flow,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.effect.powers[9][0],20);self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
 def test_actual_counter_kill_is_one_original_death_reward_and_no_player_revive(self):
  f,e,root=self.guard(8,hp=1);actor=f.r.boss['actor'];oldhp=f.store.state.powers[0]
  with patch.object(f.r,'reward_provider',wraps=f.r.reward_provider)as rewards,patch.object(f.store,'_commit',wraps=f.store._commit)as saves:
   out=f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1);self.assertEqual(rewards.call_count,1)
  self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(f.store.state.travel['instance']['dead'].count(actor),1);self.assertEqual(f.store.state.powers[0],oldhp)
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x533 for p in out))
 def test_registered_non_counterable_attack_keeps_damage_and_sword_unchanged(self):
  f,e,root=self.guard(1);f.r.boss['counterable']=False;hp=f.store.state.powers[0][0];f.r._attack(f.f.terrain.point)
  self.assertLess(f.store.state.powers[0][0],hp);self.assertEqual(f.effect.powers[9][0],0)
 def test_actual_shendao_wuqu_counter_installs_suppression_and_resets_talang(self):
  from native_skill_cooldowns import binding
  f,e,root=self.guard(8,knack=19103010);key=(binding(19106001)or{}).get('cd_id',19106001);f.r.cooldowns[key]=f.clock()+20
  f.r._attack(f.f.terrain.point);self.assertEqual(f.r.cooldowns[key],f.clock())
  control=e.state['status']['career_controls'][str(f.r.boss['actor'])];self.assertEqual(control['control'],'suppression');self.assertAlmostEqual(control['until'],f.clock()+1.5)
 def test_actual_counter_precedes_god_rebirth_then_expired_guard_allows_single_real_rebirth(self):
  from native_shenbing_combat import ShenbingCombat
  from native_shenbing_combat_runtime import runtime_part
  f,e,root=self.guard(1);draft=copy.deepcopy(f.store.state);draft.powers[0]=(1,draft.powers[0][1]);draft.shenbing['rows'][15]=dict(level=8,zhiliao={},zhuhun=0);draft.shenbing['qls_enabled']=1
  f.store._commit(draft);f.effect.powers[0]=draft.powers[0];scope=(e.actor,f.r.context['map_id'],f.c.npcs.scene,f.r.context['id'])
  god=ShenbingCombat(e.actor,f.store,scope_provider=lambda:scope,clock=f.clock);f.c.shenbing_combat=god
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.store.state.powers[0][0],1);self.assertEqual(god.qls.runtime.ready_at,0);self.assertIsNone(f.r.dead_at)
  f.clock.advance(3.1);before=copy.deepcopy((f.store.state,e.state,f.r.boss));rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('actual rebirth Store IO')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((f.store.state,e.state,f.r.boss),before);self.assertEqual(f.r.rng.getstate(),rng);self.assertEqual(god.qls.runtime.ready_at,0)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.store.state.powers[0][0],f.store.state.powers[0][1]//4);self.assertEqual(god.qls.runtime.ready_at,f.clock()+300)
  self.assertEqual(runtime_part(f.store.state.shenbing_runtime,'qls',actor=e.actor)['ready_at'],f.clock()+300);self.assertIsNone(f.r.dead_at)
 def test_actual_pojun_counter_uses_registered_roster_and_no_fake_secondary_boss(self):
  f,e,root=self.guard(8,knack=19103030);old=f.r.boss['hp'][0];f.r._attack(f.f.terrain.point)
  self.assertLess(f.r.boss['hp'][0],old);self.assertEqual(f.effect.powers[9][0],20);self.assertEqual(len(f.store.state.travel['instance']['hp']),1)
 def pursuit_request(self,*,ranged=False):
  from native_entry_runtime import _snapshot
  f,e,root=self.guard(0);f.r.boss['attack_is_ranged']=ranged;before=f.r.boss['hp']
  f.r._attack(f.f.terrain.point)
  if ranged:self.assertEqual(f.r.boss['hp'],before) # A real ranged attack opens pursuit without an invented near counter.
  lease=e.state['career_semantics']['0']['statuses']['shangshan_pursuit']
  raw=audit.fixture.request(root,851,f.r.boss['actor']);self.assertIsNone(f.r.preflight(0x172,raw))
  ctx=_snapshot(f.r,dict(spell=root,flow=851,target=f.r.boss['actor'],observe_only=True))
  ctx.update(root=root,flow=851,generation=e.generation+1)
  return f,e,raw,ctx,lease
 def test_paid_ruoshui_uses_original_incoming_buff_category_and_source(self):
  f,e,root=self.guard(0)
  source=f.r.boss['actor']
  for buff,attacker,allowed in ((1004,source,False),(1002,source,False),(160030,source,False),
                                (1059,source,True),(1002,e.actor,True)):
   with self.subTest(buff=buff,attacker=attacker):
    draft=copy.deepcopy(e.state);clone=copy.copy(e);packets=[]
    clone.add_buff(draft,e.actor,buff,1000,packets,source=attacker,at=f.clock())
    self.assertEqual(bool(packets),allowed)
    self.assertEqual(clone._buff(draft,e.actor,buff,f.clock()),allowed)
  f.clock.advance(.81)
  draft=copy.deepcopy(e.state);clone=copy.copy(e);packets=[]
  clone.add_buff(draft,e.actor,1004,1000,packets,source=source,at=f.clock())
  self.assertEqual(len(packets),1)

 def test_paid_roll_preserves_guard_through_private_entry_cancellation(self):
  for ranged in (False,True):
   with self.subTest(ranged=ranged):
    f,e,root=self.guard(0,roll_delay=1.01,source_facts={'attack_is_ranged':ranged})
    guard=e.state['career_semantics']['0']['statuses']['shangshan_guard']
    hp=f.store.state.powers[0];boss_hp=f.r.boss['hp'];flow=f.r.flow
    f.route(1107002,851)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertTrue(f.r._attack(f.f.terrain.point))
    self.assertEqual(f.r.flow,flow+1)
    self.assertEqual(f.store.state.powers[0],hp)
    self.assertEqual(f.r.boss['hp']==boss_hp,ranged)
    current=e.state['career_semantics']['0']['statuses']['shangshan_guard']
    self.assertEqual((current['cast_key'],current['until']),(guard['cast_key'],guard['until']))
    pursuit=counter.pursuit_source(f.r,e,e.scope)
    self.assertIsNotNone(pursuit)
    self.assertEqual((pursuit['target'],pursuit['owner_guard_flow']),(f.r.boss['actor'],850))

 def test_actual_incoming_seals_one_near_or_ranged_pursuit_source(self):
  for ranged in(False,True):
   f,e,raw,c,lease=self.pursuit_request(ranged=ranged)
   facts=counter.cast_facts(f.r,e,c);self.assertTrue(facts['pursuit_owner_eligible']);self.assertTrue(facts['pursuit_already_near'])
   self.assertEqual(lease['owner_guard_flow'],850);self.assertEqual(lease['owner_guard_generation'],e.generation)
   self.assertEqual(lease['target'],f.r.boss['actor']);self.assertEqual(lease['target_generation'],id(f.r.boss))
   markers=e.state['buffs'][str(e.actor)]
   self.assertEqual(markers['180020']['shangshan_event'],lease['original_incoming_event'])
   self.assertEqual(markers['180021']['original_lifetime_literal'],5000 if ranged else 3500)
   self.assertEqual('180104' in markers,not ranged)
   self.assertEqual('1008' in markers,not ranged)
 def test_near_counter_after_ranged_hit_refreshes_only_native_replacement(self):
  from native_buff_protocol import build_buff_remove
  f,e,_,_,lease=self.pursuit_request(ranged=True)
  buffs=e.state['buffs'][str(e.actor)]
  tag=buffs['180020'];replacement=buffs['180021']
  attacker=f.r.boss['actor'];e.add_buff(e.state,attacker,141184,10000,[],source=attacker)
  removed=e.state['buffs'][str(attacker)]['141184']
  e.add_buff(e.state,e.actor,141184,10000,[])
  f.clock.advance(.1);f.r.boss.update(attack_is_ranged=False,next_attack=f.clock());f.r.rng.seed(1)
  before=f.r.boss['hp']
  packets=f.r._attack(f.f.terrain.point)
  self.assertLess(f.r.boss['hp'][0],before[0])
  after=e.state['career_semantics']['0']['statuses']['shangshan_pursuit']
  self.assertEqual((after['original_incoming_event'],after['target'],after['until']),
                   (lease['original_incoming_event'],lease['target'],lease['until']))
  latest=e.state['buffs'][str(e.actor)]
  self.assertEqual(latest['180020'],tag)
  self.assertNotEqual(latest['180021']['serial'],replacement['serial'])
  self.assertEqual(latest['180021']['original_lifetime_literal'],3500)
  self.assertEqual(latest['1008']['original_lifetime_literal'],1740)
  self.assertIn('141184',latest)
  self.assertNotIn('141184',e.state['buffs'][str(attacker)])
  self.assertEqual(packets.count(build_buff_remove(attacker,141184,removed['serial'])),1)
 def test_pursuit_never_borrows_uninstalled_incoming_or_new_spawn_or_expired_lease(self):
  for invalid in('uninstalled','spawn','expiry','profile','newcast'):
   f,e,raw,c,lease=self.pursuit_request()
   if invalid=='uninstalled':
    next(iter(e._career_incoming_receipts.values()))['installed']=False
   elif invalid=='spawn':f.r.boss=copy.deepcopy(f.r.boss)
   elif invalid=='expiry':f.clock.advance(5.01)
   elif invalid=='profile':e.profile=copy.deepcopy(e.profile);e.profile['deco_ids']=[999999]
   else:f.r.casts[(18110001,851)]['charged']=True
   if invalid=='expiry':
    from native_buff_protocol import build_buff_remove
    self.assertNotIn('pursuit_owner_eligible',counter.cast_facts(f.r,e,c))
    markers=e.state['buffs'][str(e.actor)]
    removals=[build_buff_remove(e.actor,bid,markers[str(bid)]['serial']) for bid in (180020,180021)]
    packets=e.poll()
    self.assertEqual([packets.count(packet) for packet in removals],[1,1])
   else:
    with self.assertRaises(ValueError):counter.cast_facts(f.r,e,c)
 def test_failed_actual_incoming_never_installs_pursuit_permission(self):
  f,e,root=self.guard(0);before=copy.deepcopy((e.state,f.r.boss,f.store.state));rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('pursuit source IO')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((e.state,f.r.boss,f.store.state),before);self.assertEqual(f.r.rng.getstate(),rng)
  self.assertFalse(getattr(e,'_career_incoming_receipts',{}));self.assertNotIn('shangshan_pursuit',e.state['career_semantics']['0']['statuses'])
 def actual_pursuit(self,*,far=False):
  f,e,root=self.guard(0);f.r._attack(f.f.terrain.point);cd=copy.deepcopy(f.r.cooldowns)
  f.clock.advance(1.75)
  if far:
   x,y,z,layer=f.r.boss['physical'];f.f.terrain.point=(x+600,y,z,layer)
  out=f.route(root,851);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[3][0],f.effect.powers[3][1]);self.assertEqual(f.r.cooldowns,cd)
  self.assertNotIn('shangshan_pursuit',e.state['career_semantics']['0']['statuses'])
  packets=f.skills.poll_replies()
  raw=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and(e.authorize(p)or{}).get('kind')=='default')
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));self.assertEqual(f.r.accepted([raw]),[])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before)
  b=e._career_motion_bridge;j=next(iter(b.rows.values()))['pending'].job
  self.assertEqual(len(j.points),4)
  if far:self.assertEqual(abs(j.points[-1]['x']-j.points[0]['x']),500)
  f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in j.points])
  return f,e,raw,before,cd
 def test_actual_second_c2s_has_grounded_pursuit_fills_dingli_and_keeps_base_cd_once(self):
  from native_buff_protocol import build_buff_add
  for far in(False,True):
   f,e,raw,before,cd=self.actual_pursuit(far=far)
   with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([raw]);self.assertEqual(saves.call_count,1)
   self.assertTrue(e.authorize(raw)['done']);self.assertEqual(f.r.cooldowns,cd)
   self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
   actor=f.r.boss['actor']
   buff=e.state['buffs'][str(actor)]['1005']
   self.assertAlmostEqual(buff['until'],e.clock()+1.6)
   self.assertEqual(out.count(build_buff_add(actor,1005,e.actor,buff['serial'],1600,statuses=((12,1),))),1)
   self.assertTrue(e.controlled(actor))
   for bid,statuses in ((1002,((12,1),)),(1065,())):
    owned=e.state['buffs'][str(e.actor)][str(bid)]
    self.assertAlmostEqual(owned['until'],e.clock()+.6)
    self.assertEqual(out.count(build_buff_add(e.actor,bid,e.actor,owned['serial'],600,statuses=statuses)),1)
   self.assertEqual(tuple(f.store.state.travel['instance']['hp'][str(f.r.boss['actor'])]),f.r.boss['hp'])
   hits=[(p,_cast_layout(p))for p in out if int.from_bytes(p[4:8],'big')==0x15f and 37 in _cast_layout(p)[3]]
   self.assertEqual(len(hits),1)
   packet,layout=hits[0]
   self.assertEqual(int.from_bytes(packet[12:16],'big'),18110201)
   self.assertEqual(layout[0],[f.r.boss['actor']])
   self.assertIn(31,layout[3])
   self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified'])
   after=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));f.r.accepted([raw]);self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),after)
   f.route(18110001,852);self.assertEqual(e.generation,2);self.assertEqual(f.r.cooldowns,cd)
 def test_blocked_pursuit_emits_only_clipped_motion_without_hitting_the_attacker(self):
  from native_dungeon_tangxuanling_motion import constrain
  f,e,raw,before,cd=self.actual_pursuit(far=True)
  def clip(owner,physical_path,wire_path):
   physical,wire=constrain(owner,physical_path,wire_path)
   return physical[:2],wire[:2]
  with patch('native_dungeon_tangxuanling_motion.constrain',side_effect=clip):
   packets=f.r.accepted([raw])
  self.assertTrue(e.authorize(raw)['done'])
  self.assertEqual(f.r.boss['hp'],before[2]['hp'])
  self.assertNotIn('1005',e.state['buffs'].get(str(f.r.boss['actor']),{}))
  self.assertTrue({'1002','1065'}<=e.state['buffs'][str(e.actor)].keys())
  self.assertEqual(f.r.cooldowns,cd)
  replies=[_cast_layout(packet)for packet in packets if int.from_bytes(packet[4:8],'big')==0x15f]
  self.assertEqual(len(replies),1)
  self.assertIn(31,replies[0][3])
  self.assertNotIn(37,replies[0][3])
 def test_actual_pursuit_checks_height_before_consuming_original_incoming(self):
  from skill_support import build_cast_failure
  f,e,root=self.guard(0);f.r._attack(f.f.terrain.point)
  f.clock.advance(1.75)
  x,y,z,layer=f.r.boss['physical'];f.f.terrain.point=(x+600,y,z+301,layer)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns))
  self.assertIn(build_cast_failure(root,853),f.route(root,853))
  self.assertIn('高差',e.last_result['reason'])
  self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
  f.f.terrain.point=(x+600,y,z+300,layer)
  f.route(root,853)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[3][0],f.effect.powers[3][1])
  self.assertEqual(f.r.cooldowns,before[3])
 def test_ruoshui_restores_dingli_after_a_ranged_hit_from_full(self):
  from native_career_self_conditions import KEY
  f,e,_=self.guard(0);f.r.boss['attack_is_ranged']=True
  before,max_dp=f.effect.powers[3];self.assertEqual(before,max_dp)
  f.r._attack(f.f.terrain.point)
  statuses=e.state['career_semantics']['0']['statuses']
  self.assertTrue(statuses['shangshan_guard']['restored'])
  self.assertFalse(statuses['shangshan_guard']['triggered'])
  self.assertEqual(f.effect.powers[3],(max_dp//2,max_dp))
  self.assertNotIn(KEY,e.state['status'])
 def test_actual_shangshan_counter_uses_original_500cm_boundary(self):
  cases=((301,None,True,True),(401,False,True,True),(500,False,True,True),
         (500,None,True,True),(501,False,False,False),(501,None,False,True),(500,True,False,True))
  for distance,ranged,countered,pursuit in cases:
   with self.subTest(distance=distance,ranged=ranged):
    facts=None if ranged is None else {'attack_is_ranged':ranged}
    f,e,_=self.guard(0,source_facts=facts)
    x,y,z,layer=f.r.boss['physical'];point=(x+distance,y,z,layer)
    f.f.terrain.point=point
    f.movement.position=(point[0],point[1],f.movement.position[2],layer)
    actor_hp=f.store.state.powers[0];boss_hp=f.r.boss['hp'][0]
    f.r._attack(point)
    state=e.state['career_semantics']['0']['statuses'];guard=state['shangshan_guard']
    self.assertTrue(guard['restored'])
    self.assertEqual(f.store.state.powers[0],actor_hp)
    self.assertEqual(guard['triggered'],countered)
    self.assertEqual(f.r.boss['hp'][0]<boss_hp,countered)
    self.assertEqual('shangshan_pursuit' in state,pursuit)
    buffs=e.state.get('buffs',{}).get(str(e.actor),{})
    self.assertEqual('180020' in buffs,pursuit)
    self.assertEqual(e.controlled(f.r.boss['actor']),countered)
 def test_paid_shangshan_near_counter_prevents_original_dingli_break(self):
  from native_career_self_conditions import KEY
  f,e,_=self.guard(0);before=f.effect.powers[3]
  f.r._attack(f.f.terrain.point)
  statuses=e.state['career_semantics']['0']['statuses']
  self.assertTrue(statuses['shangshan_guard']['triggered'])
  self.assertEqual(statuses['shangshan_pursuit']['target'],f.r.boss['actor'])
  self.assertEqual(f.effect.powers[3],before)
  self.assertNotIn(KEY,e.state['status'])
 def test_paid_shangshan_pursuit_ends_ruoshui_before_original_guard_timeout(self):
  f,e,root=self.guard(0);f.r.boss['attack_is_ranged']=True;f.r._attack(f.f.terrain.point)
  ready=f.c.fashion_summons.cooldowns.get((e.actor,0),f.clock())
  f.clock.advance(max(0,ready-f.clock())+.001)
  f.route(root,851);self.assertTrue(e.last_result['accepted'],e.last_result)
  f.clock.advance(.1);f.r.boss['next_attack']=f.clock();f.r.rng.seed(1)
  before,flow=f.store.state.powers[0][0],f.r.flow
  f.r._attack(f.f.terrain.point)
  self.assertEqual(f.r.flow,(flow+1)&65535)
  self.assertLess(f.store.state.powers[0][0],before)
  statuses=e.state['career_semantics']['0']['statuses']
  self.assertNotIn('shangshan_guard',statuses)
  self.assertNotIn('shangshan_pursuit',statuses)
 def test_actual_pursuit_phase_io_replays_same_raw_without_motion_or_extra_resource(self):
  from native_career_phase_guard import poll
  f,e,raw,before,cd=self.actual_pursuit(far=True);rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('pursuit phase IO')):self.assertEqual(f.r.accepted([raw]),[])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
  self.assertFalse(e.authorize(raw).get('done'));self.assertIn(raw,e._career_phase_retries)
  f.clock.advance(.26);self.assertEqual(poll(e),[raw])
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([raw]);self.assertEqual(saves.call_count,1)
  self.assertTrue(e.authorize(raw)['done']);self.assertEqual(f.r.cooldowns,cd);self.assertTrue(out)
  self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
  saved=f.r.boss['hp'];f.r.accepted([raw]);self.assertEqual(f.r.boss['hp'],saved)
 def test_registered_non_counterable_near_zw_guard_does_not_invent_counter_or_pursuit(self):
  f,e,root=self.guard(0);f.r.boss['counterable']=False;hp=f.r.boss['hp'];f.r._attack(f.f.terrain.point)
  self.assertEqual(f.r.boss['hp'],hp);self.assertNotIn('shangshan_pursuit',e.state['career_semantics']['0']['statuses'])
 def test_actual_original_npc_miss_never_grants_counter_or_pursuit(self):
  import native_career_incoming as incoming
  for career in(0,1,8):
   f,e,root=self.guard(career);f.r.rng.seed(15);hp=f.r.boss['hp'];before=copy.deepcopy(f.effect.powers)
   real=incoming.Controller.quote_damage;observed=[]
   def quote(ctl,*a,**kw):observed.extend(ctl.attack_quote['hits']);return real(ctl,*a,**kw)
   with patch.object(incoming.Controller,'quote_damage',new=quote):out=f.r._attack(f.f.terrain.point)
   self.assertTrue(observed);self.assertTrue(all(h['hit']is False for h in observed))
   self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers,before)
   self.assertNotIn('shangshan_pursuit',e.state['career_semantics'][str(career)]['statuses'])
   self.assertTrue(out)

if __name__=='__main__':unittest.main(verbosity=2)
