"""回风前方范围与诀要：真实公共施法和单Store；仅临时存档。"""
import copy,math,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_area_owner as fixture
from native_knack_effects import expand_groups
from native_career_enhancements import enhance_profile
from native_dungeon_damage import TYPE_WIRES
import native_career_area_owner as area

ROOT=16108001;FEIYAN=16106001


class HuifengContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ActualOwnerTests.setUpClass()
 def ready(self,group=None,*,count=2):
  helper=fixture.ActualOwnerTests();self.addCleanup(helper.doCleanups)
  original=fixture.public.fixture.Catalog.__init__
  def catalog(value):
   original(value);seed=value.data['points'][0]
   value.data['points']=[dict(seed,point_id=i,x=1100+50*i)for i in range(1,count+1)]
  with patch.object(fixture.public.fixture.Catalog,'__init__',catalog):f,w,e=helper.world(1)
  p=copy.deepcopy(helper.profiles[1]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[group]if group else[];p['deco_ids']=expand_groups(p['_knack_deco_groups'])
  for index in(7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):p['fight'][index]=1
  p=enhance_profile(p);f.c.profile=p;f.skills.update_profile(p)
  w.scene=f.c.npcs.scene='b'*32;w.state['scene']=w.scene
  for node in w.state['mobs'].values():node['scene']=w.scene
  for index,actor in enumerate(helper.mobs(w)):helper.place(w,actor,f.f.terrain.pos,200,50*index)
  draft=copy.deepcopy(w.store.state)
  for index in(0,1):draft.powers[index]=(p['powers'][index],p['powers'][index]);f.effect.powers[index]=draft.powers[index]
  w.store._commit(draft)
  f.effect.powers[9]=(0,5)
  return helper,f,w,e
 def cast(self,f,w,e,*,target=None,direction=0):
  raw=fixture.public.fixture.request(ROOT,4101,f.f.target()if target is None else target,direction=direction)
  self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(2)
  return [v for k,v in f.events if k=='world_mob_hit'and v['spell']==ROOT]
 def test_actual_cast_damages_both_front_targets_and_grants_one_sword(self):
  h,f,w,e=self.ready();before={a:n['hp'][0]for a,n in w.state['mobs'].items()}
  hits=self.cast(f,w,e)
  self.assertEqual({v['actor']for v in hits},set(before));self.assertEqual(len(hits),2)
  self.assertTrue(all(w.state['mobs'][a]['hp'][0]<hp for a,hp in before.items()))
  self.assertEqual(f.effect.powers[9],(1,5))
 def test_pojun_two_npc_hits_keep_feiyan_cooldown(self):
  h,f,w,e=self.ready(16108300);w.cooldowns[FEIYAN]=f.f.clock()+30
  before=w.cooldowns[FEIYAN];hits=self.cast(f,w,e)
  self.assertEqual(len(hits),2);self.assertEqual(w.cooldowns[FEIYAN],before)
  hp=copy.deepcopy(w.state);self.assertEqual(f.route(ROOT,4101),[])
  self.assertEqual(w.state,hp);self.assertEqual(w.cooldowns[FEIYAN],before)
 def test_pojun_six_npcs_keep_feiyan_cooldown(self):
  h,f,w,e=self.ready(16108300,count=6);self.assertEqual(len(w.state['mobs']),6)
  w.cooldowns[FEIYAN]=f.f.clock()+30;before=w.cooldowns[FEIYAN]
  self.assertEqual(len(self.cast(f,w,e)),6);self.assertEqual(w.cooldowns[FEIYAN],before)
 def test_qisha_two_npc_hits_reduce_feiyan_only_once_and_whiff_keeps_it(self):
  for behind in (False,True):
   helper,f,w,e=self.ready(16108200)
   if behind:
    for actor in w.state['mobs']:helper.place(w,actor,f.f.terrain.pos,-200,0)
   deadline=f.f.clock()+30;w.cooldowns[FEIYAN]=deadline
   hits=self.cast(f,w,e,target=0)
   self.assertEqual(len(hits),0 if behind else 2)
   self.assertEqual(w.cooldowns[FEIYAN],deadline if behind else deadline-1)
   self.assertEqual(f.route(ROOT,4101),[])
   self.assertEqual(w.cooldowns[FEIYAN],deadline if behind else deadline-1)
   self.doCleanups()
 def test_pojun_missed_area_target_does_not_reduce_cooldown(self):
  h,f,w,e=self.ready(16108300);a,b=h.mobs(w)
  w.state['mobs'][b]['original_definition']=copy.deepcopy(w.state['mobs'][b]['original_definition'])
  w.state['mobs'][b]['original_definition']['attributes']['nLevel']='1000'
  w.rng.seed(1);w.cooldowns[FEIYAN]=f.f.clock()+30;before=w.cooldowns[FEIYAN]
  hp=w.state['mobs'][b]['hp'];hits=self.cast(f,w,e)
  self.assertEqual({v['actor']for v in hits if v['damage']>0},{a})
  self.assertEqual(w.state['mobs'][b]['hp'],hp);self.assertEqual(w.cooldowns[FEIYAN],before)
 def test_actual_untargeted_cast_hits_front_targets_once(self):
  h,f,w,e=self.ready();hits=self.cast(f,w,e,target=0)
  self.assertEqual({v['actor']for v in hits},set(w.state['mobs']));self.assertEqual(len(hits),2)
  self.assertEqual(f.effect.powers[9],(1,5))
 def test_direction_comes_from_accepted_cast_and_excludes_rear(self):
  h,f,w,e=self.ready();a,b=h.mobs(w)
  h.place(w,a,f.f.terrain.pos,0,300);h.place(w,b,f.f.terrain.pos,0,-300)
  hits=self.cast(f,w,e,target=0,direction=math.pi/2)
  self.assertEqual([v['actor']for v in hits],[a])
 def test_original_radius_layer_vertical_envelope_and_generation_are_preserved(self):
  h,f,w,e=self.ready();packet,ctx=h.issue(f,w,e,ROOT,ROOT);a,b=h.mobs(w)
  h.place(w,a,ctx['position'],1200,0);h.place(w,b,ctx['position'],1201,0)
  self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
  h.place(w,a,ctx['position'],300,0,300);h.place(w,b,ctx['position'],300,0,301)
  self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
  h.place(w,a,ctx['position'],300,0,0,ctx['position'][3]+1)
  h.place(w,b,ctx['position'],500,0,400)
  self.assertEqual(area.select_targets(w,e,packet,ctx).actors,())
  h.place(w,a,ctx['position'],200,0);w.state['mobs'][a]['generation']+=1
  proposal=area.select_targets(w,e,packet,ctx)
  self.assertEqual(proposal.actors,());self.assertIn((a,'not_in_accepted_generation_lock'),proposal.excluded)
 def test_qisha_hits_shifted_far_arc_and_excludes_old_side_and_excess_height(self):
  h,f,w,e=self.ready(16108200,count=6)
  actors=h.mobs(w);before=[w.state['mobs'][a]['hp'][0] for a in actors]
  for actor,point in zip(actors,((1200,0,300),(600,600,0),(900,0,0),(1201,0,0),(0,500,0),(300,0,301))):
   h.place(w,actor,f.f.terrain.pos,*point)
  deadline=f.f.clock()+30;w.cooldowns[FEIYAN]=deadline
  hits=self.cast(f,w,e,target=0)
  self.assertEqual({v['actor']for v in hits},set(actors[:3]))
  self.assertEqual([w.state['mobs'][a]['hp'][0]<hp for a,hp in zip(actors,before)],[True]*3+[False]*3)
  self.assertEqual(w.cooldowns[FEIYAN],deadline-1)
  self.assertEqual(f.effect.powers[9],(1,5))
 def test_phase_store_failure_keeps_both_hp_cooldown_rng_and_retries_once(self):
  h,f,w,e=self.ready(16108300);w.cooldowns[FEIYAN]=f.f.clock()+30
  f.route(ROOT,4101);self.assertTrue(e.last_result['accepted']);raw=None
  for _ in range(80):
   values=f.skills.poll_replies()
   if any((e.authorize(p)or{}).get('kind')=='default'for p in values):raw=values;break
   w.accepted(values);f.f.clock.now+=.05
  self.assertIsNotNone(raw)
  before=copy.deepcopy((w.state,e.state,w.rng.getstate(),w.cooldowns,f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Huifeng isolated phase Store failed')):
   self.assertEqual(w.accepted(raw),[])
  self.assertEqual((w.state,e.state,w.rng.getstate(),w.cooldowns,f.effect.powers),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();self.assertEqual(retry,raw);w.accepted(retry)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==ROOT]
  self.assertEqual(len(hits),2);self.assertEqual(w.cooldowns[FEIYAN],before[3][FEIYAN])
  after=copy.deepcopy((w.state,w.cooldowns,f.effect.powers));w.accepted(retry)
  self.assertEqual((w.state,w.cooldowns,f.effect.powers),after)


if __name__=='__main__':unittest.main()
