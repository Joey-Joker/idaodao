"""太白完整当前说明：真实成长/诀要与生产施放，临时Store。"""
import copy,random,unittest
from types import SimpleNamespace
from unittest.mock import patch
from career_profiles import load_profiles
from native_growth_profile import compose_profile
from native_career_enhancements import enhance_profile
from knack_state import catalog
from static.combat import audit_normal_skill_routes as fixture
from native_career_cast_bridge import PRECAST_TOLERANCE
import native_taibai_mechanics as tb

# 客户端预输入容差对应的毫秒数。
margin = round(PRECAST_TOLERANCE * 1000)

class CurrentDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(130)
 def ready(self,groups=(),*,sword=0,common=False):
  p=dict(copy.deepcopy(self.profiles[1]),_description_semantics_enabled=True)
  growth=SimpleNamespace(cultivation={'jingmai':{'nodes':[{'channel':1,'position':0,'level':1},{'channel':1,'position':5,'level':1}]}},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},equipped=[])
  ids=[next((o['iKnackID']for o in catalog().options(1,slot)if o['iSkillDecoID']in groups),0)for slot in range(6)]
  growth.cultivation['knack']={'active':0,'pages':[{'name':'审计','is_default':0,'knack_ids':ids}]}
  p=compose_profile(p,growth);self.assertEqual(set(p['_knack_deco_groups']),set(groups))
  if common:
   from native_offline_learning import decorate_profile
   p=decorate_profile(p)
  f=fixture.RouteCase(enhance_profile(p));self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+100,y,z,l);f.r.boss['wire']=(x+100,y,10,l)
  f.effect.powers[9]=(sword,5);return f,e
 def pump(self,f,seconds):
  for _ in range(round(seconds/.05)):
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
   f.r.accepted(f.skills.poll_replies());f.clock.advance(.05)
 def cast(self,f,e,root,flow=1):
  out=f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual((e.last_result['spell'],e.last_result['flow']),(root,flow));return out
 def hits(self,f,root):return[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root]
 def powers(self,f,changes):
  draft=copy.deepcopy(f.store.state);draft.powers.update({i:v for i,v in changes.items()if i in(0,1,4)});f.store._commit(draft);f.effect.powers.update(changes)
 def prepare_fenglei_finisher(self,f,*,elite,hp,maximum):
  from native_skill_cooldowns import binding
  source_max=f.store.state.powers[0][1]
  self.powers(f,{0:(source_max//2,source_max),4:(0,1000)})
  f.r.boss['row']=copy.deepcopy(f.r.boss['row'])
  f.r.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE'if elite else'ET_NORMAL'
  f.r.boss['hp']=(hp,maximum)
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[hp,maximum];f.store._commit(draft)
  return binding(tb.FENGLEI)['cd_id']
 def attack(self,f,e):
  import native_career_incoming as incoming
  f.r.boss['attack_is_ranged']=True;f.r.rng=random.Random(1);seen=[];original=incoming.Controller.quote_damage
  def capture(controller,*args,**kw):
   result=original(controller,*args,**kw);seen.append(result);return result
  with patch.object(incoming.Controller,'quote_damage',capture):f.r._attack(tuple(f.f.terrain.point))
  self.assertEqual(len(seen),1);self.assertGreater(seen[0].original_damage,0);return seen[0]
 def test_actual_tianfeng_five_inputs_empowerment_completion_and_cooldowns(self):
  import native_career_phase_bridge as bridge
  for groups,empowered,factor in(((),False,1),((),True,2),((16122200,),True,4)):
   f,e=self.ready(groups);seen=[];original=bridge.bind_math
   def capture(values,**kw):
    m=original(values,**kw);seen.append(m.damage_factor);return m
   if empowered:self.cast(f,e,tb.WUHEN,900);self.pump(f,.4)
   f.r.cooldowns[tb.FEIYAN]=f.clock()+30;before=f.r.cooldowns[tb.FEIYAN]
   with patch.object(bridge,'bind_math',capture):
    for n in range(5):
     self.cast(f,e,tb.TIANFENG,n+1);self.pump(f,.1)
     self.assertEqual(len(self.hits(f,tb.TIANFENG)),n+1);self.assertEqual(f.effect.powers[9][0],int(n==4))
     boss=f.r.boss;actor=str(boss['actor']);states=e.state['buffs'][actor]
     self.assertEqual(e.state['status']['career_controls'][actor]['control'],'airborne'if n==4 else'suppression')
     for buff in ('1005','1049'):
      self.assertTrue(states[buff]['native'])
      self.assertEqual(states[buff]['original_lifetime_literal'],(1000,900,1000,1200,1200)[n])
     self.assertAlmostEqual(boss['shangshan_suppression'][str(e.actor)],states['1005']['until'])
     self.assertAlmostEqual(boss['shangshan_brace_until']['1049'],states['1049']['until'])
     if n==4:
      self.assertEqual(states['1004']['original_lifetime_literal'],800)
      self.assertEqual(states['1004']['group'],1004)
     else:self.assertNotIn('1004',states)
     self.pump(f,.8)
   self.assertEqual(set(seen),{factor});self.assertEqual([h['resolved']for h in self.hits(f,tb.TIANFENG)],list(range(16101101,16101502,100)))
   self.assertEqual(f.r.cooldowns[tb.FEIYAN],before-(6.5 if empowered else 0))
   self.doCleanups()
 def test_actual_tianfeng_each_original_public_group_zero_boundary(self):
  from skill_support import build_cast_failure
  f,e=self.ready()
  packets=self.cast(f,e,tb.TIANFENG,6410)
  first=16101101
  phases=[int.from_bytes(p[12:16],'big') for p in packets if p[4:8]==bytes.fromhex('0000015f')
          and int.from_bytes(p[12:16],'big') in (tb.TIANFENG,first)]
  self.assertEqual(phases,[tb.TIANFENG,first])
  self.assertEqual([hit['resolved'] for hit in self.hits(f,tb.TIANFENG)],[first])
  for index, milliseconds in enumerate((667,433,533,767)):
   installed=f.clock()
   actor_buffs=e.state['buffs'][str(e.actor)]
   bind_ms=(900,833,800,1000)[index]
   combo_ms=(903,833,800,1000)[index]
   self.assertAlmostEqual(actor_buffs['1002']['until']-installed,bind_ms/1000)
   self.assertAlmostEqual(actor_buffs['1066']['until']-installed,combo_ms/1000)
   self.assertGreater(actor_buffs['1002']['until'],installed+milliseconds/1000)
   self.assertAlmostEqual(e.pending['next_at']-installed,milliseconds/1000)
   f.clock.now=installed+(milliseconds-1)/1000
   generation=e.generation;disk=f.store.path.read_bytes();flow=6411+index*2
   self.assertIn(build_cast_failure(tb.TIANFENG,flow),f.route(tb.TIANFENG,flow))
   self.assertEqual(e.generation,generation);self.assertEqual(f.store.path.read_bytes(),disk)
   f.clock.now=installed+milliseconds/1000
   self.cast(f,e,tb.TIANFENG,flow+1)
   self.assertEqual(len(self.hits(f,tb.TIANFENG)),index+2)
  actor_buffs=e.state['buffs'][str(e.actor)]
  self.assertEqual([actor_buffs[k]['original_lifetime_literal'] for k in ('1002','1066')],[1600,1600])
  self.assertEqual([h['resolved']for h in self.hits(f,tb.TIANFENG)],list(range(16101101,16101502,100)))
  self.assertEqual(f.effect.powers[9],(1,5))
 def test_actual_tianfeng_charges_original_public_groups_and_gates_successors(self):
  from cooldown_protocol import CooldownRow,decode_cooldown
  from skill_support import build_cast_failure

  for follow,delay in ((tb.FENGLEI,1450),(tb.YANHUI,800)):
   with self.subTest(follow=follow):
    f,e=self.ready()
    summons=f.r.c.fashion_summons
    for ordinal,duration in enumerate((667,433,533,767,1450),1):
     paid=f.clock()
     child=16101001+100*ordinal
     packets=self.cast(f,e,tb.TIANFENG,6450+ordinal)
     f.r.accepted(f.skills.poll_replies())
     rows=[row for packet in packets if packet[4:8]==bytes.fromhex('00004269')
           for row in decode_cooldown(packet)[1] if row.type==0 and row.id in (0,9)]
     expected=[CooldownRow(0,0,duration,duration)]
     if ordinal==5:expected.append(CooldownRow(0,9,800,800))
     self.assertCountEqual(rows,expected)
     for row in expected:
      self.assertEqual(summons.shared_group_sources[(e.actor,row.id)],(child,paid+row.total/1000,row.total))
     if ordinal<5:f.clock.now=paid+duration/1000
    self.assertEqual(f.effect.powers[9],(1,5))
    snapshot=dict(summons.shared_group_sources)
    f.clock.now=paid+(delay-margin-1)/1000
    before=(e.generation,f.store.path.read_bytes())
    self.assertIn(build_cast_failure(follow,6460),f.route(follow,6460))
    self.assertIn('公共调息',e.last_result['reason'])
    self.assertEqual((e.generation,f.store.path.read_bytes()),before)
    self.assertEqual(summons.shared_group_sources,snapshot)
    f.clock.now=paid+(delay-margin)/1000
    self.cast(f,e,follow,6461)
    self.doCleanups()
 def test_actual_empowered_tianfeng_releases_without_contact_still_reduce_feiyan(self):
  f,e=self.ready();self.cast(f,e,tb.WUHEN,900);self.pump(f,.4)
  f.r.cooldowns[tb.FEIYAN]=130
  x,y,z,l=f.f.terrain.point
  next_phase=e._next_entry_phase
  def leave_after_payment():
   f.r.boss.update(physical=(x+3100,y,z,l),wire=(x+3100,y,10,l))
   return next_phase()
  for ordinal,ready_at in enumerate((129,128,127,126,123.5),1):
   if ordinal in (1,5):
    with patch.object(e,'_next_entry_phase',side_effect=leave_after_payment) as release:
     self.cast(f,e,tb.TIANFENG,ordinal)
    release.assert_called_once()
   else:self.cast(f,e,tb.TIANFENG,ordinal)
   self.pump(f,.1)
   self.assertEqual(f.r.cooldowns[tb.FEIYAN],ready_at)
   f.r.boss.update(physical=(x+100,y,z,l),wire=(x+100,y,10,l))
   self.pump(f,.8)
  self.assertEqual([hit['resolved']for hit in self.hits(f,tb.TIANFENG)],[16101201,16101301,16101401])
 def test_actual_tianfeng_slow_first_payment_keeps_hold_and_full_continuation_window(self):
  from native_skill_cooldowns import binding
  from skill_support import build_cast_failure
  for elapsed,accepted in ((.666,False),(.667,True),(2.99,True),(3.,False)):
   with self.subTest(elapsed=elapsed):
    f,e=self.ready();original=f.store._commit
    def slow_save(draft):
     if save_cost.call_count==1:
      self.assertTrue(draft.travel['instance']['casts'][-1].endswith(':cost'))
      f.clock.advance(2.4)
     return original(draft)
    with patch.object(f.store,'_commit',side_effect=slow_save) as save_cost:
     self.cast(f,e,tb.TIANFENG,951)
    self.assertEqual(save_cost.call_count,2)
    installed=f.clock();cd=f.r.cooldowns[binding(tb.TIANFENG)['cd_id']]
    self.assertEqual([hit['resolved']for hit in self.hits(f,tb.TIANFENG)],[16101101])
    self.assertAlmostEqual(e.pending['next_at']-installed,.667)
    self.assertEqual(f.r.c.fashion_summons.shared_group_sources[(e.actor,0)],(16101101,installed+.667,667))
    f.clock.now=installed+elapsed
    before=e.generation,f.store.path.read_bytes()
    packets=f.route(tb.TIANFENG,952)
    if accepted:
     self.assertEqual((e.last_result['flow'],e.last_result['accepted']),(952,True),e.last_result)
     f.r.accepted(f.skills.poll_replies())
     self.assertEqual([hit['resolved']for hit in self.hits(f,tb.TIANFENG)],[16101101,16101201])
    else:
     self.assertIn(build_cast_failure(tb.TIANFENG,952),packets)
     self.assertEqual((e.generation,f.store.path.read_bytes()),before)
    self.assertEqual(f.r.cooldowns[binding(tb.TIANFENG)['cd_id']],cd)
    self.assertEqual(f.effect.powers[9],(0,5))
    self.doCleanups()
 def test_actual_tianfeng_slow_later_payments_keep_the_five_qisha_releases(self):
  import native_career_phase_bridge as bridge
  from native_skill_cooldowns import binding
  f,e=self.ready((16122200,));self.cast(f,e,tb.WUHEN,953);self.pump(f,.4)
  feiyan_cd=f.r.cooldowns[tb.FEIYAN]=f.clock()+100
  cd_key=binding(tb.TIANFENG)['cd_id'];first_cd=None;factors=[]
  original_bind=bridge.bind_math;original_save=f.store._commit
  def damage_factor(values,**kwargs):
   result=original_bind(values,**kwargs);factors.append(result.damage_factor);return result
  for index,delay in enumerate((0,2.4,0,0,13.)):
   def slow_save(draft):
    if save_cost.call_count==1:
     self.assertTrue(draft.travel['instance']['casts'][-1].endswith(':cost'))
     f.clock.advance(delay)
    return original_save(draft)
   factors.clear()
   with patch.object(f.store,'_commit',side_effect=slow_save) as save_cost, patch.object(bridge,'bind_math',damage_factor):
    self.cast(f,e,tb.TIANFENG,954+index)
   self.assertEqual(save_cost.call_count,2)
   if index==0:first_cd=f.r.cooldowns[cd_key]
   self.assertEqual(set(factors),{4.})
   self.assertEqual(len(self.hits(f,tb.TIANFENG)),index+1)
   self.pump(f,.9)
   self.assertEqual(f.r.cooldowns[cd_key],first_cd)
   self.assertEqual(f.r.cooldowns[tb.FEIYAN],feiyan_cd-((index+1)if index<4 else 6.5))
   self.assertEqual(f.effect.powers[9],(int(index==4),5))
  self.assertEqual([hit['resolved']for hit in self.hits(f,tb.TIANFENG)],list(range(16101101,16101502,100)))
  before=copy.deepcopy((f.r.boss['hp'],f.effect.powers,f.r.cooldowns))
  f.route(tb.TIANFENG,958);self.pump(f,.9)
  self.assertEqual((f.r.boss['hp'],f.effect.powers,f.r.cooldowns),before)
 def test_actual_tianfeng_same_reply_hit_store_failure_retries_paid_phase_once(self):
  f,e=self.ready()
  original=f.store._commit
  before_hp=f.r.boss['hp']
  def fail_hit(draft):
   if store.call_count==2:raise OSError('天峰首式受方保存暂缓')
   self.assertTrue(draft.travel['instance']['casts'][-1].endswith(':cost'))
   return original(draft)
  with patch.object(f.store,'_commit',side_effect=fail_hit) as store:
   self.cast(f,e,tb.TIANFENG,959)
  self.assertEqual(store.call_count,2)
  self.assertEqual(f.r.boss['hp'],before_hp)
  self.assertEqual(self.hits(f,tb.TIANFENG),[])
  source=f.clock()
  buffs=e.state['buffs'][str(e.actor)]
  self.assertAlmostEqual(buffs['1002']['until'],source+.9)
  self.assertAlmostEqual(buffs['1066']['until'],source+.903)
  receipt,=[r for r in f.r.context['casts'] if r.startswith('entry:')]
  self.assertTrue(receipt.endswith(':cost'))
  f.clock.now=source+.249
  f.r.accepted(f.skills.poll_replies())
  self.assertEqual(f.r.boss['hp'],before_hp)
  f.clock.now=source+.251
  f.r.accepted(f.skills.poll_replies())
  self.assertEqual([hit['resolved'] for hit in self.hits(f,tb.TIANFENG)],[16101101])
  self.assertLess(f.r.boss['hp'][0],before_hp[0])
  self.assertEqual([r for r in f.r.context['casts'] if r.endswith(':cost')],[receipt])
  self.assertEqual(e.state['buffs'][str(e.actor)]['1066'],buffs['1066'])
  self.pump(f,.1)
  self.assertEqual(len(self.hits(f,tb.TIANFENG)),1)

 def test_actual_tianfeng_uses_original_target_tag_on_all_four_npc_followups(self):
  from skill_support import build_cast_failure
  for ordinal in range(2,6):
   with self.subTest(ordinal=ordinal):
    f,e=self.ready()
    for index in range(1,ordinal):
     self.cast(f,e,tb.TIANFENG,6700+index)
     self.pump(f,.8)
    actor=f.r.boss['actor']
    e.add_buff(e.state,actor,161140,2000,[],source=actor)
    until=e.state['buffs'][str(actor)]['161140']['until']
    before=(e.generation,f.store.path.read_bytes(),f.r.boss['hp'],copy.deepcopy(e.state['combos']))
    flow=6700+ordinal
    self.assertIn(build_cast_failure(tb.TIANFENG,flow),f.route(tb.TIANFENG,flow))
    self.assertEqual(e.last_result['reason'],'original_NeedsStatusFunc_blocked')
    self.assertEqual((e.generation,f.store.path.read_bytes(),f.r.boss['hp'],e.state['combos']),before)
    self.assertEqual(len(self.hits(f,tb.TIANFENG)),ordinal-1)
    f.clock.now=until
    self.cast(f,e,tb.TIANFENG,flow+10)
    self.assertEqual([hit['resolved'] for hit in self.hits(f,tb.TIANFENG)],list(range(16101101,16101102+100*(ordinal-1),100)))
    self.doCleanups()

 def test_actual_yuntai_three_inputs_reduce_huifeng_by_one_one_two_and_one_sword(self):
  f,e=self.ready();f.r.cooldowns[tb.HUIFENG]=130
  for n,cd in enumerate((129,128,126)):
   self.cast(f,e,tb.YUNTAI,n+1);self.pump(f,.9);self.assertEqual(f.r.cooldowns[tb.HUIFENG],cd);self.assertEqual(f.effect.powers[9][0],int(n==2))
  self.assertEqual([h['resolved']for h in self.hits(f,tb.YUNTAI)],[16105101,16105201,16105301])
 def test_actual_yuntai_slow_first_and_second_payments_keep_selected_combo_and_rewards(self):
  f,e=self.ready();f.r.cooldowns[tb.HUIFENG]=130;commit=f.store._commit
  for index,(delay,reduction)in enumerate(((3.25,1),(3.25,2),(0.,4)),1):
   def slow_save(draft):
    if draft.travel['instance']['casts'][-1].endswith(':cost'):f.clock.advance(delay)
    return commit(draft)
   with patch.object(f.store,'_commit',side_effect=slow_save) as save:
    self.cast(f,e,tb.YUNTAI,961+index)
   self.assertEqual(save.call_count,2 if index<3 else 1)
   self.assertEqual(len(self.hits(f,tb.YUNTAI)),min(index,2))
   self.pump(f,.9)
   self.assertEqual([h['resolved']for h in self.hits(f,tb.YUNTAI)],
                    [16105101,16105201,16105301][:index])
   self.assertEqual(f.r.cooldowns[tb.HUIFENG],130-reduction)
   self.assertEqual(f.effect.powers[9],(int(index==3),5))
  hp=f.r.boss['hp'];f.route(tb.YUNTAI,964);self.pump(f,.9)
  self.assertEqual((f.r.boss['hp'],f.effect.powers[9],f.r.cooldowns[tb.HUIFENG]),(hp,(1,5),126))
 def test_actual_wuhen_counter_and_wuqu_exactly_one_recast_preserves_cd(self):
  from native_skill_cooldowns import binding
  f,e=self.ready((16122100,));self.cast(f,e,tb.WUHEN);cd=f.r.cooldowns[binding(tb.WUHEN)['cd_id']]
  self.assertEqual(self.attack(f,e).damage_remaining,0);self.assertEqual(f.effect.powers[9],(1,5));self.pump(f,1.55)
  self.cast(f,e,tb.WUHEN,2);self.assertEqual(f.r.cooldowns[binding(tb.WUHEN)['cd_id']],cd)
  before=copy.deepcopy(e.state);f.route(tb.WUHEN,3);self.assertEqual(e.state,before)
  self.pump(f,3.1);q=self.attack(f,e);self.assertEqual(q.damage_remaining,q.original_damage)
 def test_actual_wuhen_wuqu_late_recast_blocks_for_one_and_a_half_seconds(self):
  from native_skill_cooldowns import binding
  f,e=self.ready((16122100,));self.cast(f,e,tb.WUHEN)
  deadline=f.r.cooldowns[binding(tb.WUHEN)['cd_id']]
  self.pump(f,.1);f.clock.advance(19.8)
  self.cast(f,e,tb.WUHEN,2)
  self.assertEqual(f.r.cooldowns[binding(tb.WUHEN)['cd_id']],deadline)
  self.pump(f,.1);f.clock.advance(1.39)
  self.assertEqual(self.attack(f,e).damage_remaining,0)
  f.clock.advance(.02)
  after=self.attack(f,e);self.assertEqual(after.damage_remaining,after.original_damage)
 def test_actual_wuhen_wuqu_expired_recast_preserves_initial_cd_and_state(self):
  f,e=self.ready((16122100,));self.cast(f,e,tb.WUHEN);self.pump(f,.1)
  f.clock.advance(120-f.clock())
  before=copy.deepcopy((e.state,f.r.cooldowns))
  f.route(tb.WUHEN,2)
  self.assertEqual((e.state,f.r.cooldowns),before)
 def cast_wuhen_with_slow_save(self,f,e,flow,delay):
  original=f.store._commit
  def slow_save(draft):
   if draft.travel['instance']['casts'][-1].endswith(':cost'):f.clock.advance(delay)
   return original(draft)
  with patch.object(f.store,'_commit',side_effect=slow_save) as save:
   self.cast(f,e,tb.WUHEN,flow)
  self.assertEqual(save.call_count,2)
  return f.clock()
 def test_actual_wuhen_slow_cast_save_keeps_full_initial_counter_window(self):
  for delay in (.8,3.2):
   with self.subTest(delay=delay):
    f,e=self.ready()
    installed=self.cast_wuhen_with_slow_save(f,e,905,delay)
    f.clock.advance(2.95)
    self.assertEqual(self.attack(f,e).damage_remaining,0)
    self.assertEqual(f.effect.powers[9],(1,5))
    self.assertAlmostEqual(e.state['career_semantics']['1']['statuses']['wuhen']['until'],installed+3)
    f.route(tb.WUHEN,905)
    f.clock.advance(.06)
    attack=self.attack(f,e)
    self.assertEqual(attack.damage_remaining,attack.original_damage)
    self.assertEqual(f.effect.powers[9],(1,5))
    self.doCleanups()
 def test_actual_wuhen_wuqu_slow_first_save_keeps_twenty_second_admission(self):
  from native_skill_cooldowns import binding
  for elapsed,accepted in ((19.9,True),(20,False)):
   with self.subTest(elapsed=elapsed):
    f,e=self.ready((16122100,))
    installed=self.cast_wuhen_with_slow_save(f,e,906,.8)
    cd=f.r.cooldowns[binding(tb.WUHEN)['cd_id']]
    mark=e.state['buffs'][str(e.actor)][str(tb.WUHEN_SECOND_BUFF)]
    self.assertAlmostEqual(mark['until'],installed+20)
    self.pump(f,.1)
    f.clock.now=installed+elapsed
    before=e.generation,f.store.path.read_bytes()
    packets=f.route(tb.WUHEN,907)
    if accepted:
     self.assertEqual((e.last_result['flow'],e.last_result['accepted']),(907,True),e.last_result)
    else:
     rejected=[p for p in packets if (int.from_bytes(p[4:8],'big'),int.from_bytes(p[12:16],'big'),
                                     int.from_bytes(p[16:18],'big'))==(0x17d,tb.WUHEN,907)]
     self.assertEqual(len(rejected),1)
     self.assertEqual((e.generation,f.store.path.read_bytes()),before)
    self.assertEqual(f.r.cooldowns[binding(tb.WUHEN)['cd_id']],cd)
    self.doCleanups()
 def test_actual_wuhen_wuqu_slow_second_save_keeps_one_and_a_half_seconds(self):
  from native_skill_cooldowns import binding
  f,e=self.ready((16122100,));self.cast(f,e,tb.WUHEN,908);self.pump(f,1.55)
  cd=f.r.cooldowns[binding(tb.WUHEN)['cd_id']]
  installed=self.cast_wuhen_with_slow_save(f,e,909,1.7)
  f.clock.advance(1.45)
  self.assertEqual(self.attack(f,e).damage_remaining,0)
  self.assertEqual(f.effect.powers[9],(1,5))
  statuses=e.state['career_semantics']['1']['statuses']
  self.assertTrue(statuses['wuhen']['counter_only'])
  self.assertAlmostEqual(statuses['wuhen']['until'],installed+1.5)
  self.assertNotIn('wuhen_recast',statuses)
  f.clock.advance(.06)
  attack=self.attack(f,e)
  self.assertEqual(attack.damage_remaining,attack.original_damage)
  self.assertEqual(f.r.cooldowns[binding(tb.WUHEN)['cd_id']],cd)
 def test_actual_wuhen_wuqu_recast_fenglei_uses_ordinary_action_time(self):
  f,e=self.ready((16122100,));self.cast(f,e,tb.WUHEN)
  self.pump(f,1.55);self.cast(f,e,tb.WUHEN,2)
  self.pump(f,.9);self.cast(f,e,tb.FENGLEI,3)
  self.assertEqual(e.pending['plan']['stages'][0]['hold'],.8)
  self.pump(f,.1)
  self.assertEqual(self.attack(f,e).damage_remaining,0)
  e.cancel('interrupted')
  attack=self.attack(f,e);self.assertEqual(attack.damage_remaining,attack.original_damage)
 def test_actual_feiyan_sword_counts_repeat_factor_cost_and_root_cd(self):
  from native_skill_cooldowns import binding
  import native_career_phase_bridge as bridge
  for sword,count in enumerate((2,3,4,6,11),1):
   f,e=self.ready(sword=sword);seen=[];original=bridge.bind_math
   def capture(values,**kw):
    m=original(values,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,tb.FEIYAN);self.pump(f,count*.85+.2)
   self.assertEqual(len(self.hits(f,tb.FEIYAN)),count);self.assertEqual(f.effect.powers[9],(0,5));self.assertEqual(seen[0],1);self.assertEqual(set(seen),{1,.25})
   self.assertEqual(f.r.cooldowns[binding(tb.FEIYAN)['cd_id']],100+e.row(tb.FEIYAN)['cdLength']/1000-sword);self.doCleanups()
 def test_actual_fenglei_wuhen_and_canglong_range_additions_and_hold(self):
  for source,distance in((None,500),(tb.WUHEN,900),(tb.CANGLONG,900)):
   f,e=self.ready()
   if source:self.cast(f,e,source,900);self.pump(f,.5 if source==tb.CANGLONG else .4)
   x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+distance,y,z,l);f.r.boss['wire']=(x+distance,y,10,l)
   with patch.object(e,'install_entry',wraps=e.install_entry) as install:
    self.cast(f,e,tb.FENGLEI)
   stage=install.call_args.args[0]['stages'][0]
   self.assertEqual(stage['row']['selection']['distanceMax'],500+(500 if source else 0))
   self.assertEqual(stage['hold'],.4 if source==tb.WUHEN else .8);self.pump(f,1)
   self.assertEqual(len(self.hits(f,tb.FENGLEI)),1);self.doCleanups()
 def test_actual_xp_original_budget_costs_five_hundred_once(self):
  f,e=self.ready();self.powers(f,{4:(1000,1000)});self.cast(f,e,tb.XP);stages=e.pending['plan']['stages'];self.pump(f,10)
  self.assertEqual(f.effect.powers[4],(500,1000));self.assertGreater(len(self.hits(f,tb.XP)),1)
  self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception']);self.assertEqual(len(self.hits(f,tb.XP)),sum(bool(s['row']['words'][24])for s in stages))
 def test_private_paid_xp_root_repeat_and_automatic_share_the_original_group0(self):
  from skill_support import build_cast_failure
  f,e=self.ready();self.powers(f,{4:(500,1000)});self.cast(f,e,tb.XP,980)
  combat=f.r.c.fashion_summons
  group=combat.shared_group_sources[(e.actor,0)]
  own_cd=f.r.cooldowns[f.r._cd_key(tb.XP)]
  self.assertEqual(group[::2],(16400001,555));self.assertEqual(e.pending['next_at'],group[1])
  f.clock.now=group[1]-margin/1000-.001
  self.assertIn(build_cast_failure(tb.XP,981),f.route(tb.XP,981))
  self.assertEqual(e.pending['index'],1)
  f.clock.now=group[1]+.001
  self.cast(f,e,tb.XP,982)
  self.assertTrue(e.last_result['continuation']);self.assertEqual(e.pending['index'],2)
  self.assertEqual(e.pending['plan']['flow'],980)
  self.assertEqual(f.store.state.powers[4],(0,1000));self.assertEqual(f.r.cooldowns[f.r._cd_key(tb.XP)],own_cd)
  second=combat.shared_group_sources[(e.actor,0)]
  self.assertEqual(second[::2],(16400002,533))
  f.clock.now=second[1]+.001
  f.r.accepted(f.skills.poll_replies())
  self.assertEqual(e.pending['index'],3)
  self.assertEqual(f.route(tb.XP,983),[]);self.assertTrue(e.last_result['already_released'])
  self.assertEqual(e.pending['index'],3);self.assertNotIn((tb.XP,983),f.r.casts)
  self.assertEqual([h['resolved'] for h in self.hits(f,tb.XP)],[16400001,16400002,16400003])
 def test_actual_passive_exact_external_attack_and_critical_modifiers_for_current_sword(self):
  import native_career_phase_bridge as bridge
  for sword in(0,1,5):
   f,e=self.ready(sword=sword);seen=[];original=bridge.bind_math;profile=copy.deepcopy(e.profile)
   def capture(values,**kw):
    m=original(values,**kw);seen.append((m.external_attack_factor,m.internal_attack_factor,m.crit_rate_add));return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,tb.POXUE);self.pump(f,.1)
   self.assertEqual(set(seen),{(1+.02*sword,1,.01*sword)});self.assertEqual(e.profile,profile);self.doCleanups()
 def test_actual_yuluo_two_inputs_all_knacks_one_cd_and_current_second_damage(self):
  import native_career_phase_bridge as bridge
  from native_skill_cooldowns import binding
  damage=[]
  for groups in((),(16113100,),(16113200,),(16113300,)):
   f,e=self.ready(groups);self.cast(f,e,tb.YULUO);cd=f.r.cooldowns[binding(tb.YULUO)['cd_id']];self.pump(f,.65 if groups==(16113100,)else .9)
   self.assertEqual(len(self.hits(f,tb.YULUO)),1);self.cast(f,e,tb.YULUO,2);self.pump(f,.9)
   self.assertEqual([h['resolved']for h in self.hits(f,tb.YULUO)],[16113101,16113201]);self.assertEqual(f.r.cooldowns[binding(tb.YULUO)['cd_id']],cd)
   self.assertEqual(f.effect.powers[9][0],1);damage.append(self.hits(f,tb.YULUO)[-1]['damage']);self.doCleanups()
  self.assertAlmostEqual(damage[2]/damage[0],1.35,delta=.002);self.assertEqual(damage[3],damage[0])
 def test_canglong_shared_group_packet_and_followup_boundaries(self):
  from cooldown_protocol import decode_cooldown
  for groups,gcd0 in (((),500),((16103100,),400)):
   declared={0:gcd0,9:300}
   if not groups:declared[3]=900
   # 后手消耗的组和系数来自各自的门派原始行。
   for skill,ready_ms in ((tb.FENGLEI,gcd0),(tb.HUIFENG,gcd0*4//5),
                         (tb.YANHUI,300),(tb.POXUE,400 if groups else 900),(tb.WUHEN,0)):
    with self.subTest(groups=groups,skill=skill):
     f,e=self.ready(groups);start=f.clock()
     packets=self.cast(f,e,tb.CANGLONG)
     rows=[r for p in packets if int.from_bytes(p[4:8],'big')==0x4269
           for r in decode_cooldown(p)[1] if r.type==0]
     self.assertCountEqual([(r.id,r.left,r.total) for r in rows],[(g,ms,ms) for g,ms in declared.items()])
     if ready_ms:
      self.pump(f,.1)
      f.clock.advance(start+(ready_ms-margin-1)/1000-f.clock())
      before=copy.deepcopy((e.state,f.effect.powers,f.r.cooldowns))
      f.route(skill,52)
      self.assertFalse(e.last_result['accepted'])
      self.assertIn('苍龙出水公共调息',e.last_result['reason'])
      self.assertEqual((e.state,f.effect.powers,f.r.cooldowns),before)
      f.clock.advance(start+(ready_ms-margin)/1000-f.clock())
     self.cast(f,e,skill,53)
     self.doCleanups()
 def test_canglong_failed_payment_and_replay_do_not_start_or_extend_groups(self):
  from cooldown_protocol import decode_cooldown
  f,e=self.ready((16103100,))
  def groups(packets):
   return [r for p in packets if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1] if r.type==0]
  with patch.object(f.store,'_commit',side_effect=OSError('苍龙写入失败')):
   self.assertEqual(groups(f.route(tb.CANGLONG,61)),[])
  self.assertFalse(e.last_result['accepted'])
  self.cast(f,e,tb.HUIFENG,62)
  self.pump(f,.9)
  start=f.clock()
  self.assertTrue(groups(self.cast(f,e,tb.CANGLONG,63)))
  self.pump(f,.25)
  self.assertEqual(groups(f.route(tb.CANGLONG,63)),[])
  f.clock.advance(start+.4-f.clock())
  self.cast(f,e,tb.FENGLEI,64)
 def test_actual_canglong_wuqu_distance_and_hit_cd_qisha_reset_and_pojun_total_three(self):
  from native_skill_cooldowns import binding
  damage=[];paths=[];dingli=[]
  for groups in((),(16103100,),(16103200,),(16103300,)):
   f,e=self.ready(groups);f.r.boss['dingli']=(1000000,1000000)
   f.r.cooldowns[tb.FENGLEI]=130;self.cast(f,e,tb.CANGLONG);initial=f.r.cooldowns[binding(tb.CANGLONG)['cd_id']];self.pump(f,.15)
   self.assertEqual(f.r.cooldowns[binding(tb.CANGLONG)['cd_id']],initial-(2 if groups==(16103100,)else 0))
   if groups==(16103200,):self.assertLessEqual(f.r.cooldowns[tb.FENGLEI],f.clock())
   dingli.append(1000000-f.r.boss['dingli'][0])
   path=f.f.terrain.calls[0]['points'];paths.append(path[-1]['x']-path[0]['x']);damage.append(self.hits(f,tb.CANGLONG)[0]['damage']);self.doCleanups()
  self.assertGreater(dingli[0],0);self.assertEqual(dingli[1],(3*dingli[0]+1)//2);self.assertEqual(damage[1],damage[0])
  self.assertEqual(paths[:2],[1700,1700]);self.assertAlmostEqual(damage[3]/damage[0],3,delta=.002)
 def test_actual_fenglei_wuqu_range_edges(self):
  for groups,reach in (((),500),((16107100,),700)):
   for distance in (reach,reach+1):
    f,e=self.ready(groups);x,y,z,l=f.f.terrain.point
    f.r.boss['physical']=(x+distance,y,z,l);f.r.boss['wire']=(x+distance,y,10,l)
    f.route(tb.FENGLEI,1)
    self.assertEqual(e.last_result['accepted'],distance==reach,e.last_result)
    self.pump(f,.9)
    self.assertEqual(len(self.hits(f,tb.FENGLEI)),int(distance==reach),(groups,distance))
    self.doCleanups()
 def test_actual_fenglei_wuqu_range_broken_suppression_and_qisha_recast_once(self):
  from native_skill_cooldowns import binding
  from native_career_effects import controlled
  f,e=self.ready((16107100,));x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+600,y,z,l);f.r.boss['wire']=(x+600,y,10,l);f.r.boss['dingli']=(1,10000)
  self.cast(f,e,tb.FENGLEI);self.pump(f,.1);self.assertGreater(self.hits(f,tb.FENGLEI)[0]['damage'],0)
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'suppression')
  self.assertTrue(controlled(e,f.r.boss['actor']))
  f.clock.advance(2)
  self.assertFalse(controlled(e,f.r.boss['actor']))
  f,e=self.ready((16107100,));f.r.boss['dingli']=(0,10000)
  self.cast(f,e,tb.FENGLEI);self.pump(f,.1)
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'suppression')
  f,e=self.ready((16107100,));f.r.boss['dingli']=(100000,100000);self.cast(f,e,tb.FENGLEI);self.pump(f,.1)
  self.assertGreater(f.r.boss['dingli'][0],0)
  self.assertNotIn(str(f.r.boss['actor']),e.state['status'].get('career_controls',{}))
  f,e=self.ready((16107200,));f.r.boss['super_armor']=True;self.cast(f,e,tb.FENGLEI);cd=f.r.cooldowns[binding(tb.FENGLEI)['cd_id']];self.pump(f,1)
  self.cast(f,e,tb.FENGLEI,2);self.pump(f,.9);self.assertEqual(len(self.hits(f,tb.FENGLEI)),2);self.assertEqual(f.r.cooldowns[binding(tb.FENGLEI)['cd_id']],cd)
  before=copy.deepcopy((e.state,f.effect.powers));f.route(tb.FENGLEI,3);self.assertEqual((e.state,f.effect.powers),before)
 def test_actual_fenglei_qisha_thirty_confirmed_npc_hits_are_consumed_once(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready((16107200,));self.cast(f,e,tb.FENGLEI);self.pump(f,1)
  for n in range(29):self.cast(f,e,tb.YUNTAI,10+n);self.pump(f,.85)
  self.assertEqual(e.state['career_semantics']['1']['statuses']['jianshi']['layers'],30)
  seen=[];original=bridge.bind_math
  def capture(values,**kw):
   m=original(values,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,tb.FENGLEI,100);self.pump(f,.1)
  self.assertEqual(set(seen),{3});self.assertEqual(e.state['career_semantics']['1']['statuses']['jianshi']['layers'],1)
 def test_actual_fenglei_drinking_elite_kill_heal_xp_reset_and_pojun_fill_and_resets(self):
  from native_skill_cooldowns import binding
  f,e=self.ready((16107300,));maximum=f.store.state.powers[0][1];self.powers(f,{0:(10000,maximum),4:(0,1000)})
  f.r.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE';f.r.boss['hp']=(100,700000)
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[100,700000];f.store._commit(draft)
  for root in(tb.WUHEN,tb.YANHUI):f.r.cooldowns[binding(root)['cd_id']]=130
  self.cast(f,e,tb.FENGLEI);self.pump(f,.1)
  self.assertEqual(f.effect.powers[0][0],10000+maximum//10);self.assertEqual(f.effect.powers[4],(50,1000));self.assertEqual(f.effect.powers[9],(5,5))
  for root in(tb.WUHEN,tb.YANHUI,tb.FENGLEI):self.assertLessEqual(f.r.cooldowns[binding(root)['cd_id']],f.clock())
 def test_actual_full_health_elite_finisher_rewards_without_low_health_drinking(self):
  import native_career_phase_bridge as bridge
  f,e=self.ready();maximum=f.store.state.powers[0][1];cooldown=self.prepare_fenglei_finisher(f,elite=True,hp=100,maximum=100)
  seen=[];original=bridge.bind_math
  def capture(values,**kw):
   math=original(values,**kw);seen.append((math.damage_factor,math.crit_rate_add));return math
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,tb.FENGLEI);self.pump(f,.1)
  hit,=self.hits(f,tb.FENGLEI)
  self.assertEqual(set(seen),{(1,.01)})
  self.assertEqual(hit['hp'],(0,100));self.assertEqual(f.effect.powers[0][0],maximum//2+maximum//10)
  self.assertEqual(f.effect.powers[4],(50,1000));self.assertLessEqual(f.r.cooldowns[cooldown],f.clock())
 def test_actual_nonelite_and_nonlethal_fenglei_hits_do_not_grant_finisher_rewards(self):
  for elite,hp,maximum in((False,100,100),(True,700000,700000)):
   with self.subTest(elite=elite,hp=hp):
    f,e=self.ready();cooldown=self.prepare_fenglei_finisher(f,elite=elite,hp=hp,maximum=maximum)
    before=f.effect.powers[0],f.effect.powers[4]
    self.cast(f,e,tb.FENGLEI);self.pump(f,.1)
    hit,=self.hits(f,tb.FENGLEI)
    self.assertGreater(hit['damage'],0)
    self.assertEqual(hit['hp'][0]==0,not elite)
    self.assertEqual((f.effect.powers[0],f.effect.powers[4]),before)
    self.assertGreater(f.r.cooldowns[cooldown],f.clock())
    self.doCleanups()
 def test_actual_elite_finisher_store_failure_retries_reward_once_and_replay_is_idempotent(self):
  f,e=self.ready();maximum=f.store.state.powers[0][1];cooldown=self.prepare_fenglei_finisher(f,elite=True,hp=100,maximum=100)
  self.cast(f,e,tb.FENGLEI)
  raw=[p for p,phase in e.issued.items() if phase['skill']==tb.FENGLEI and phase['kind']=='default']
  self.assertEqual(len(raw),1)
  self.assertEqual(len(f.f.terrain.calls),1)
  self.assertFalse(self.hits(f,tb.FENGLEI))
  for q in f.f.terrain.calls:
   if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in q['points']])
  before=copy.deepcopy((f.r.boss,f.r.rng.getstate(),f.r.store.state,e.state,e.serial,f.r.cooldowns,f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Taibai elite finisher Store failure'))as save:
   self.assertEqual(f.r.accepted(raw),[])
   self.assertTrue(save.called)
  self.assertEqual((f.r.boss,f.r.rng.getstate(),f.r.store.state,e.state,e.serial,f.r.cooldowns,f.effect.powers),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  after=copy.deepcopy((f.r.boss,f.r.store.state,e.state,e.serial,f.r.cooldowns,f.effect.powers))
  self.assertEqual(after[0]['hp'],(0,100));self.assertEqual(after[-1][0][0],maximum//2+maximum//10)
  self.assertEqual(after[-1][4],(50,1000));self.assertLessEqual(after[4][cooldown],f.clock())
  f.r.accepted(retry)
  self.assertEqual((f.r.boss,f.r.store.state,e.state,e.serial,f.r.cooldowns,f.effect.powers),after)
 def test_actual_canglong_one_second_window_only_amplifies_yuluo_second(self):
  import native_career_phase_bridge as bridge
  for timely,expected in((True,2.25),(False,1.5)):
   f,e=self.ready();self.cast(f,e,tb.YULUO);self.pump(f,.9);self.cast(f,e,tb.CANGLONG,900);self.pump(f,.5 if timely else 1.2)
   seen=[];original=bridge.bind_math
   def capture(values,**kw):
    m=original(values,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,tb.YULUO,2);self.pump(f,.9)
   self.assertEqual(set(seen),{expected});self.doCleanups()
 def test_actual_huifeng_wuqu_cd_qisha_double_npc_and_feiyan_reduction(self):
  from native_skill_cooldowns import binding
  damage=[]
  for groups in((),(16108100,),(16108200,)):
   f,e=self.ready(groups);f.r.cooldowns[tb.FEIYAN]=130;self.cast(f,e,tb.HUIFENG);self.pump(f,.1);damage.append(self.hits(f,tb.HUIFENG)[0]['damage'])
   self.assertEqual(f.r.cooldowns[binding(tb.HUIFENG)['cd_id']],100+(5 if groups==(16108100,)else 6))
   self.assertEqual(f.r.cooldowns[tb.FEIYAN],129 if groups==(16108200,) else 130)
   self.doCleanups()
  self.assertAlmostEqual(damage[2]/damage[0],2,delta=.002)
  f,e=self.ready((16107100,16108200));f.r.boss['dingli']=(1,10000);self.cast(f,e,tb.FENGLEI);self.pump(f,.8)
  original=copy.deepcopy(e.state['status']['career_controls'][str(f.r.boss['actor'])])
  self.assertEqual(original['control'],'suppression')
  self.cast(f,e,tb.HUIFENG,2);self.pump(f,.1);row=e.state['status']['career_controls'][str(f.r.boss['actor'])]
  self.assertEqual(row,original)
 def test_actual_yanhui_wuqu_retains_up_to_two_pojun_reduces_twenty_and_no_damage(self):
  from native_skill_cooldowns import binding
  for groups,sword,remaining in(((),3,0),((16112100,),3,2),((16112100,),2,2),((16112100,),1,1),((16112100,),0,0),((16112100,),5,2),((16112300,),3,0)):
   f,e=self.ready(groups,sword=sword);self.cast(f,e,tb.YANHUI);self.assertEqual(f.effect.powers[9],(remaining,5));self.pump(f,.9)
   self.assertEqual(f.r.cooldowns[binding(tb.YANHUI)['cd_id']],100+e.row(tb.YANHUI)['cdLength']/1000-(20 if groups==(16112300,)else 0))
   self.assertFalse(self.hits(f,tb.YANHUI));self.assertTrue(f.f.terrain.calls);self.doCleanups()
 def test_actual_wuhen_pojun_five_sword_twenty_two_hits_tenth_repeat_and_final_immunity_cleanup(self):
  import native_career_phase_bridge as bridge
  from native_career_sequence_immunity import active
  f,e=self.ready((16122300,),sword=5);self.cast(f,e,tb.WUHEN,900);self.pump(f,.4)
  seen=[];original=bridge.bind_math
  def capture(values,**kw):
   m=original(values,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):
   self.cast(f,e,tb.FEIYAN);self.pump(f,3)
   lease=next(v for v in e.state['status']['career_effect_leases'].values()if v['source']==tb.FEIYAN)
   self.assertTrue(active(e,lease,f.clock()));self.pump(f,4.)
  self.assertEqual(len(self.hits(f,tb.FEIYAN)),22);self.assertEqual(set(seen),{1,.1});self.assertEqual(f.effect.powers[9],(0,5))
  self.assertFalse([v for v in e.state['status']['career_effect_leases'].values()if v['source']==tb.FEIYAN]);self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
 def test_actual_empowered_poxue_fills_sword_and_locks_npc_attack_four_seconds(self):
  from native_career_target_conditions import values
  f,e=self.ready();self.cast(f,e,tb.POXUE);self.pump(f,.1);v=values(e,f.r.boss['actor'])
  self.assertEqual(v['movement_speed_percent'],-30);self.assertTrue(v['disable_qinggong']);self.assertTrue(v['disable_control_output'])
  f,e=self.ready();self.cast(f,e,tb.WUHEN,900);self.pump(f,.4);self.cast(f,e,tb.POXUE);self.pump(f,.1)
  self.assertEqual(f.effect.powers[9],(5,5));self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'seal_move_and_skills')
  self.assertEqual(f.r._attack(tuple(f.f.terrain.point)),[]);self.pump(f,4.1);self.assertFalse(e.controlled(f.r.boss['actor']))
 def test_actual_empowered_fenglei_store_failure_preserves_wuhen_sword_cd_then_retry(self):
  f,e=self.ready();self.cast(f,e,tb.WUHEN,900);self.pump(f,.4);before=copy.deepcopy((e.state,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Fenglei actual cast Store')):f.route(tb.FENGLEI,1)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.cast(f,e,tb.FENGLEI,2);self.pump(f,.1);self.assertEqual(f.effect.powers[9],(1,5));self.assertNotIn('wuhen',e.state['career_semantics']['1']['statuses']);self.assertEqual(len(self.hits(f,tb.FENGLEI)),1)

 def test_actual_yuluo_pojun_original_range_additions_on_both_inputs(self):
  for groups in((),(16113300,)):
   f,e=self.ready(groups);x,y,z,l=f.f.terrain.point;f.r.boss['physical']=(x+700,y,z,l);f.r.boss['wire']=(x+700,y,10,l)
   self.cast(f,e,tb.YULUO);self.assertEqual(e.pending['plan']['stages'][0]['row']['selection']['range'],700 if groups else 300);self.pump(f,.9)
   self.assertEqual(len(self.hits(f,tb.YULUO)),int(bool(groups)))
   f.r.boss['physical']=(x+1000,y,z,l);f.r.boss['wire']=(x+1000,y,10,l)
   self.cast(f,e,tb.YULUO,2);self.assertEqual(e.pending['plan']['stages'][0]['row']['selection']['range'],1100 if groups else 900);self.pump(f,.9)
   self.assertEqual(len(self.hits(f,tb.YULUO)),2*int(bool(groups)));self.doCleanups()
 def test_actual_canglong_yuluo_transfer_requires_paid_first_and_expires_or_other_cast_revokes(self):
  import native_career_missing_damage as repair
  for mode in('uncommitted','expired','other_cast'):
   f,e=self.ready()
   if mode=='uncommitted':
    commit=f.store._commit
    def fail_hit(draft):
     if not draft.travel['instance']['casts'][-1].endswith(':cost'):raise OSError('雨落首式暂缓保存')
     return commit(draft)
    with patch.object(f.store,'_commit',side_effect=fail_hit) as save:self.cast(f,e,tb.YULUO)
    self.assertEqual(save.call_count,2)
    self.assertFalse(self.hits(f,tb.YULUO))
    f.clock.advance(.9)
   else:self.cast(f,e,tb.YULUO);self.pump(f,.9)
   self.cast(f,e,tb.CANGLONG,900);self.pump(f,.1)
   if mode=='expired':self.pump(f,2.2)
   elif mode=='other_cast':self.cast(f,e,tb.WUHEN,901);self.pump(f,.1)
   self.assertFalse(repair.allows_recast(e,e.scope,tb.YULUO));self.doCleanups()
 def test_actual_canglong_yuluo_transfer_and_second_store_failures_retry_without_free_cd_or_sword(self):
  import native_career_missing_damage as repair
  from native_skill_cooldowns import binding
  f,e=self.ready();self.cast(f,e,tb.YULUO);cd=f.r.cooldowns[binding(tb.YULUO)['cd_id']];self.pump(f,.9)
  for root,flow in((tb.CANGLONG,900),(tb.YULUO,2)):
   before=copy.deepcopy((e.state,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()));disk=f.store.path.read_bytes()
   with patch.object(f.store,'_commit',side_effect=OSError('Canglong Yuluo transfer Store')):f.route(root,flow)
   self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
   self.cast(f,e,root,flow+10);self.pump(f,.5 if root==tb.CANGLONG else .9)
  self.assertEqual([h['resolved']for h in self.hits(f,tb.YULUO)],[16113101,16113201]);self.assertEqual(f.effect.powers[9],(1,5));self.assertEqual(f.r.cooldowns[binding(tb.YULUO)['cd_id']],cd)
  self.assertFalse(repair.allows_recast(e,e.scope,tb.YULUO))

if __name__=='__main__':unittest.main()
