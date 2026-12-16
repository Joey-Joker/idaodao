"""Original geometries and actual issued public/private targets, no live state."""
from pathlib import Path
import copy, math, struct, sys, unittest
from dataclasses import replace
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_dungeon_packets import npc_damage_feedback
from native_dungeon_units import position as npc_position
from native_entry_skills import EntrySkills
from native_entry_world import snapshot
from native_entry_runtime import _snapshot
from static.combat import test_entry_world as public
from static.combat import audit_normal_skill_routes as private
import native_career_sequence as sequence
import native_career_area_owner as area

class GeometryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profiles=load_profiles(130)
 def row(self,career,root,sid):
  p=enhance_profile(dict(copy.deepcopy(self.profiles[career]),_description_semantics_enabled=True))
  e=EntrySkills(99,p,lambda:100.);return sequence._source_stage(e,root,sid)
 def mutate(self,row,**values):
  row=copy.deepcopy(row)
  offsets=dict(cooperatorType=0xb0,refPoint=0xb4,method=0xb8,connectivity=0xbc,modelType=0xc0,direction=0xc8,
   directionParam=0xcc,range=0xd0,distanceOffset=0xd4,directionOffset=0xd8,width=0xdc,angle=0xe0,
   defendRange=0xe4,height=0xe8,identity=0xec,distanceMin=0x108,distanceMax=0x10c)
  floats={'directionParam','range','distanceOffset','directionOffset','width','angle','defendRange'}
  raw=bytearray.fromhex(row['raw_hex'])
  for k,v in values.items():
   struct.pack_into('<f'if k in floats else'<i',raw,offsets[k],v)
   if k in row['selection']:row['selection'][k]=v
  row['raw_hex']=raw.hex();return row
 def test_original_round_offset_and_unused_angle_remain_round(self):
  r=self.row(5,17120001,17120801);before=copy.deepcopy(r);g=area.geometry(r)
  self.assertEqual((g['shape'],g['range'],g['distanceOffset'],g['angle'],g['height']),('round',800,300.,180.,300))
  self.assertFalse(g['official_collision_formula']);self.assertEqual(r,before)
 def test_original_rectangle_width_and_length_are_independent(self):
  g=area.geometry(self.row(1,16105001,16105101))
  self.assertEqual((g['shape'],g['range'],g['width']),('rectangle',600,400.))
 def test_actual_prefix_lingse_uses_existing_saved_full_geometry_with_source(self):
  g=area.geometry(self.row(5,17106001,17106001))
  self.assertEqual((g['shape'],g['range'],g['width']),('rectangle',1400,400.))
  self.assertEqual(g['source_kind'],'retained_original_world_targeting_row');self.assertEqual(len(g['retained_file_sha256']),64)
 def test_front_edges_in_school_specific_selectors_use_the_packed_heading(self):
  from native_conglong_description_source import front_contains
  from native_player_combat_changsheng_right import contains as changsheng,WIDTH_CM as changsheng_width
  from native_player_combat_xueyi_area import contains as xueyi,WIDTH_CM as xueyi_width
  from native_shenwei_description_source import in_front,ARROW_LENGTH
  from native_taibai_current_source import area_contains
  from native_player_combat_changsheng_high import contains as zhiqiyun
  from native_career_missing_selection import pulao_contains
  origin=(10000,20000,3000,0)
  north=struct.unpack('>f',struct.pack('>f',math.pi/2))[0]
  baxia=dict(direction_radians=north,width=400,height=300,length=1000)
  cases=(('霸下斩',lambda p:front_contains(baxia,origin,p),200),
         ('贯甲箭',lambda p:in_front(origin,p,north,ARROW_LENGTH,450),225),
         ('掠瑶台',lambda p:changsheng(origin,p,north,700),changsheng_width/2),
         ('血衣',lambda p:xueyi(origin,p,north,900),xueyi_width/2),
         ('织绮云',lambda p:zhiqiyun(origin,p,north,500),500),
         ('裂蒲牢',lambda p:pulao_contains(dict(center=origin,direction_radians=north,radius=600,scalar_max=1000),origin,p),600))
  for name,contains,side in cases:
   with self.subTest(name=name):
    self.assertTrue(contains((origin[0]+side,origin[1],origin[2],0)))
    self.assertFalse(contains((origin[0]+side-1,origin[1]-1,origin[2],0)))
    self.assertFalse(contains((origin[0]+side+1,origin[1],origin[2],0)))

  rain=dict(shape='rectangle',direction_radians=north,width=600,height=300,range=900,
            distanceOffset=-100,scalar_max=910)
  self.assertTrue(area_contains(rain,origin,(origin[0]+300,origin[1]-100,origin[2],0)))
  self.assertFalse(area_contains(rain,origin,(origin[0]+301,origin[1]-100,origin[2],0)))
  self.assertFalse(area_contains(rain,origin,(origin[0]+300,origin[1]-101,origin[2],0)))

 def test_original_sector_preserves_total_angle_and_source_hash(self):
  g=area.geometry(self.row(1,16400000,16400001))
  self.assertEqual((g['shape'],g['angle']),('sector',180.));self.assertEqual(len(g['source_raw_sha256']),64)
 def test_packed_facing_preserves_original_rectangle_and_sector_boundaries(self):
  heading=struct.unpack('>f',struct.pack('>f',math.pi))[0]
  rect=area.geometry(self.row(5,17106001,17106001))
  sector=area.geometry(self.row(1,16400000,16400001))
  for g,point,inside in ((rect,(0,200,0,0),True),(rect,(1,199,0,0),False),
                         (rect,(-100,201,0,0),False),(sector,(0,100,0,0),True),
                         (sector,(1,100,0,0),False)):
   with self.subTest(shape=g['shape'],point=point):
    self.assertEqual(area.inside_shape(g,(0,0,0,0),heading,point),inside)
 def test_prefix_shape_does_not_gain_missing_width_angle_or_aoe(self):
  g=area.geometry(self.row(1,16108001,16108001))
  self.assertEqual(g['shape'],'prefix_selected_only');self.assertFalse(g['complete_raw'])
  self.assertNotIn('width',g);self.assertTrue(any('uncaptured'in x for x in g['policy_notes']))
 def test_zero_original_radius_is_not_expanded_to_500cm_aoe(self):
  g=area.geometry(self.mutate(self.row(5,17120001,17120201),range=0,distanceMax=0))
  self.assertEqual(g['shape'],'zero_original_area');self.assertEqual(g['scalar_max'],500)
 def test_effective_selection_scalar_overlays_once_without_changing_raw(self):
  r=self.row(5,17120001,17120201);r['selection']['range']=1600
  g=area.geometry(r);self.assertEqual(g['range'],1600);self.assertEqual(g['original']['range'],800)
 def test_cooperator_refpoint_unknown_model_frame_chain_and_identity_defer(self):
  r=self.row(5,17120001,17120201)
  for values in(dict(cooperatorType=1),dict(refPoint=1),dict(modelType=6),dict(method=3),dict(method=4),dict(identity=1),dict(connectivity=9)):
   with self.subTest(values=values),self.assertRaises(area.DeferredGeometry):area.geometry(self.mutate(r,**values))
 def test_nonzero_angular_offsets_and_invalid_dimensions_fail_closed(self):
  r=self.row(5,17120001,17120201)
  for values in(dict(directionOffset=10),dict(directionParam=10),dict(direction=9),dict(height=-1),dict(range=-1),dict(range=float('nan'))):
   with self.subTest(values=values),self.assertRaises(area.DeferredGeometry):area.geometry(self.mutate(r,**values))
 def test_zero_sector_angle_and_rectangle_width_are_not_guessed(self):
  for r,k in((self.row(1,16400000,16400001),'angle'),(self.row(1,16105001,16105101),'width')):
   with self.assertRaises(area.DeferredGeometry):area.geometry(self.mutate(r,**{k:0}))
 def test_full_raw_structural_prefix_mismatch_is_not_a_scalar_overlay(self):
  r=self.row(5,17120001,17120201);r['selection']['modelType']=4
  with self.assertRaisesRegex(area.DeferredGeometry,'structural'):area.geometry(r)
 def test_short_prefix_no_original_scalar_uses_explicit_selected500_only(self):
  r=self.row(1,16108001,16108001);r['selection'].update(range=0,distanceMax=0)
  g=area.geometry(r);self.assertEqual(g['scalar_max'],500);self.assertEqual(g['shape'],'prefix_selected_only')

class ActualOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  public.WorldEntryTests.setUpClass();private.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(130)
 def world(self,career=5):
  f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
  p=enhance_profile(dict(copy.deepcopy(self.profiles[career]),_description_semantics_enabled=True))
  f.c.profile=p;e=f.skills.entry_skills;e.update_profile(p)
  # The real owner fixture starts Wudu; switching its isolated role must use
  # the tested career's actual original named-pool maxima, not Wudu100.
  f.c.active[1].bag.effect_handler.powers.update({i:(p['powers'][i],p['powers'][i])for i in(9,10)})
  return f,f.w,e
 def dungeon(self,career=1):
  p=enhance_profile(dict(copy.deepcopy(self.profiles[career]),_description_semantics_enabled=True))
  f=private.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def issue(self,f,w,e,root,skill=None,*,flow=1,direction=0,target=None):
  target=(w.boss['actor']if getattr(w,'context',None)else f.f.target())if target is None else target
  raw=public.fixture.request(root,flow,target,direction=direction)
  self.assertIsNone(w.preflight(0x172,raw))
  initial=e.handle_entry(root,flow,direction,target);self.assertTrue(e.last_result['accepted'],e.last_result)
  for step in range(801):
   for packet in (initial if step==0 else e.poll()):
    phase=e.authorize(packet)
    if phase and phase.get('kind')=='default'and(skill is None or phase['skill']==skill):
     c=(_snapshot if getattr(w,'context',None)else snapshot)(w,dict(spell=root,flow=flow,target=0,observe_only=True))
     return packet,c
   if step:
    clock=f.clock if hasattr(f,'clock')else f.f.clock
    clock.now+=.05
  self.fail('Actual Entry did not issue expected phase '+str((root,skill,e.last_result)))
 def mobs(self,w):return sorted(w.state['mobs'])
 def place(self,w,actor,origin,x,y,z=0,layer=None):
  node=w.state['mobs'][actor];q=(origin[0]+x,origin[1]+y,origin[2]+z,origin[3]if layer is None else layer)
  node['physical_position']=q;node['wire_position']=(q[0],q[1],q[2]/2,q[3])
 def quote(self,career=5,root=17120001,skill=17120201,**kw):
  f,w,e=self.world(career);packet,c=self.issue(f,w,e,root,skill,**kw);return f,w,e,packet,c

 def test_actual_round_hits_two_issued_targets_and_never_adds_selected_again(self):
  f,w,e,packet,c=self.quote();actors=self.mobs(w)
  p=area.select_targets(w,e,packet,c)
  self.assertEqual(p.actors,tuple(actors));self.assertTrue(p.replace_selected_primary)
  self.assertEqual(len(set(p.actors)),len(p.actors));self.assertTrue(area.validate(p))
 def test_empty_unselected_round_is_actual_whiff_not_old_selected_fallback(self):
  f,w,e,packet,c=self.quote(target=0)
  for a in self.mobs(w):self.place(w,a,c['position'],-1500,0)
  p=area.select_targets(w,e,packet,c);self.assertEqual(p.actors,());self.assertTrue(p.replace_selected_primary)
 def test_round_final_forward_offset_does_not_turn180_unused_angle_into_sector(self):
  f,w,e,packet,c=self.quote(skill=17120801)
  a,b=self.mobs(w);self.place(w,a,c['position'],-400,0);self.place(w,b,c['position'],790,0)
  p=area.select_targets(w,e,packet,c);self.assertEqual(p.actors,(a,b));self.assertEqual(p.source_geometry['shape'],'round')
 def test_round_same_layer_height_and_3d_scalar_envelope_are_intersected(self):
  f,w,e,packet,c=self.quote();a,b=self.mobs(w)
  self.place(w,a,c['position'],700,0,400);self.place(w,b,c['position'],200,0,0,1)
  self.assertEqual(area.select_targets(w,e,packet,c).actors,())
  self.place(w,a,c['position'],700,0,299);self.assertEqual(area.select_targets(w,e,packet,c).actors,(a,))
 def test_actual_rectangle_excludes_behind_and_side_even_inside_scalar_radius(self):
  f,w,e,packet,c=self.quote(1,16105001,16105101);a,b=self.mobs(w)
  self.place(w,a,c['position'],300,199);self.place(w,b,c['position'],300,201)
  self.assertEqual(area.select_targets(w,e,packet,c).actors,(a,))
  self.place(w,a,c['position'],-100,0);self.assertEqual(area.select_targets(w,e,packet,c).actors,())
 def test_actual_rectangle_uses_locked_request_camera_facing(self):
  f,w,e,packet,c=self.quote(1,16105001,16105101,direction=math.pi/2);a,b=self.mobs(w)
  self.place(w,a,c['position'],0,300);self.place(w,b,c['position'],300,0)
  self.assertEqual(area.select_targets(w,e,packet,c).actors,(a,))
 def test_actual_sector_excludes_rear_but_keeps_front(self):
  f,w,e,packet,c=self.quote(1,16400000,16400001);a,b=self.mobs(w)
  self.place(w,a,c['position'],300,0);self.place(w,b,c['position'],-300,0)
  p=area.select_targets(w,e,packet,c);self.assertEqual(p.actors,(a,));self.assertEqual(p.source_geometry['shape'],'sector')
 def original_geometry(self,career,root,sid):
  p=enhance_profile(dict(copy.deepcopy(self.profiles[career]),_description_semantics_enabled=True))
  return area.geometry(sequence._source_stage(EntrySkills(99,p),root,sid))
 def test_original_sd_self_direction_helper_explicitly_records_local_request_policy(self):
  f,w,e,packet,c=self.quote();p=area.select_targets(w,e,packet,c)
  g=self.original_geometry(3,13115001,13115201);self.assertEqual(g['direction'],1)
  direction,notes=area._direction(g,p.cast,p.origin,area.bind(w,e,c),c['target'])
  self.assertEqual(direction,p.cast['request']['caster_direction']);self.assertTrue(any('SD_SELF'in n for n in notes))
 def test_original_target_direction_helper_uses_actual_registered_hostile_vector(self):
  f,w,e,packet,c=self.quote(direction=math.pi/2);p=area.select_targets(w,e,packet,c)
  g=self.original_geometry(6,11006001,11006201);self.assertEqual(g['direction'],0)
  direction,_=area._direction(g,p.cast,p.origin,area.bind(w,e,c),f.f.target())
  self.assertAlmostEqual(direction,0.)
  with self.assertRaises(area.DeferredGeometry):area._direction(g,p.cast,p.origin,area.bind(w,e,c),None)
 def test_current_huifeng_uses_its_original_radius_for_described_multiple_targets(self):
  f,w,e,packet,c=self.quote(1,16108001,16108001)
  p=area.select_targets(w,e,packet,c);self.assertEqual(p.actors,tuple(self.mobs(w)))
  self.assertEqual(tuple(p.source_geometry[key] for key in ('shape','distanceOffset','range','height')),('round',600,600,300))
  self.assertEqual(p.source_geometry['original_dimensions_source'],16108001)
 def test_selector_does_not_decide_damage_or_grant_coefficient_for_enter_phase(self):
  f,w,e,packet,c=self.quote(skill=17120101);p=area.select_targets(w,e,packet,c)
  self.assertEqual(p.actors,tuple(self.mobs(w)));self.assertFalse(p.source_geometry['damage_authority_granted'])
 def test_actual_logic_root_lingse_can_select_area_without_fabricated_damage(self):
  f,w,e,packet,c=self.quote(5,17106001,17106001)
  p=area.select_targets(w,e,packet,c);self.assertEqual(p.actors,tuple(self.mobs(w)))
  self.assertEqual(p.source_geometry['shape'],'rectangle');self.assertFalse(p.source_geometry['damage_authority_granted'])
 def test_actual_private_registry_yields_only_current_instance_boss(self):
  f,w,e=self.dungeon();packet,c=self.issue(f,w,e,16105001,16105101,direction=math.pi)
  p=area.select_targets(w,e,packet,c);self.assertEqual(p.actors,(w.boss['actor'],));self.assertTrue(area.validate(p))
 def test_private_replaced_boss_identity_is_not_previous_lifetime(self):
  f,w,e=self.dungeon();packet,c=self.issue(f,w,e,16105001,16105101,direction=math.pi)
  p=area.select_targets(w,e,packet,c);w.boss=copy.deepcopy(w.boss)
  with self.assertRaisesRegex(ValueError,'lifetime'):area.validate(p)
 def test_private_walk_keeps_current_phase_hit_and_rejects_changed_path(self):
  for root,leaf in ((16105001,16105101),(16108001,16108001)):
   with self.subTest(root=root):
    f,w,e=self.dungeon();packet,c=self.issue(f,w,e,root,leaf,direction=math.pi)
    node=w.boss;physical,wire=node['physical'],node['wire'];at=f.clock()
    node['step']=dict(start=physical,end=(physical[0]-65,*physical[1:]),wire_start=wire,
                     wire_end=(wire[0]-65,*wire[1:]),begin=at-.05,end_at=at+.7)
    selection=area.select_targets(w,e,packet,c)
    f.clock.advance(.02)
    self.assertNotEqual(npc_position(node,f.clock())[0],selection.targets[0].physical)
    self.assertTrue(area.validate(selection))
    original_end=node['step']['end_at'];node['step']['end_at']+=.1
    with self.assertRaisesRegex(ValueError,'lifetime'):area.validate(selection)
    node['step']['end_at']=original_end
    later=area.select_targets(w,e,packet,c)
    self.assertNotEqual(later.targets[0].physical,selection.targets[0].physical)
    before=node['hp'][0];clock=f.clock()
    def tick():
     nonlocal clock
     clock+=.0003
     return clock
    with patch.object(w,'clock',side_effect=tick):out=w.accepted([packet])
    hits=[hit for reply in out for hit in npc_damage_feedback(reply,e.actor)]
    self.assertEqual(len(hits),1);self.assertGreater(before,node['hp'][0])
    self.assertEqual((hits[0]['target'],hits[0]['amount'],hits[0]['current_hp']),
                     (str(node['actor']),before-node['hp'][0],node['hp'][0]))
 def test_quote_and_validation_never_draw_rng_write_store_or_mutate_transients(self):
  f,w,e,packet,c=self.quote();before=copy.deepcopy((w.state,e.state,e.pending,e.issued,w.store.state,w.rng.getstate(),w.cooldowns));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=AssertionError('Area must never Store')):
   p=area.select_targets(w,e,packet,c);area.validate(p);area.validate(p)
  self.assertEqual((w.state,e.state,e.pending,e.issued,w.store.state,w.rng.getstate(),w.cooldowns),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
 def test_service_dead_foreign_and_invisible_nodes_never_become_area_targets(self):
  f,w,e,packet,c=self.quote();a,b=self.mobs(w)
  for changes in(dict(service=True),dict(alive=False),dict(enemy=False),dict(scene='other'),dict(visible=False)):
   old=copy.deepcopy(w.state['mobs'][a]);w.state['mobs'][a].update(changes)
   self.assertNotIn(a,area.select_targets(w,e,packet,c).actors);w.state['mobs'][a].clear();w.state['mobs'][a].update(old)
 def test_respawn_after_accepted_generation_lock_is_excluded(self):
  f,w,e,packet,c=self.quote();a,b=self.mobs(w);w.state['mobs'][b]['generation']+=1
  p=area.select_targets(w,e,packet,c);self.assertEqual(p.actors,(a,));self.assertIn((b,'not_in_accepted_generation_lock'),p.excluded)
 def test_old_flow_no_cast_no_charge_or_missing_generation_locks_fail(self):
  f,w,e,packet,c=self.quote();phase=e.authorize(packet);cast=w.casts[(phase['root'],phase['flow'])]
  for key,value in(('charged',False),('entry_generation',999),('entry_controller',0),('generation_map',None)):
   old=cast[key];cast[key]=value
   with self.assertRaises(ValueError):area.select_targets(w,e,packet,c)
   cast[key]=old
 def test_HP_pose_generation_and_new_target_membership_CAS_before_single_store(self):
  f,w,e,packet,c=self.quote();a,b=self.mobs(w);p=area.select_targets(w,e,packet,c)
  for key,value in(('hp',(1,w.state['mobs'][a]['hp'][1])),('generation',999),('physical_position',(0,0,0,0))):
   old=copy.deepcopy(w.state['mobs'][a][key]);w.state['mobs'][a][key]=value
   with self.assertRaises(ValueError):area.validate(p)
   w.state['mobs'][a][key]=old
  self.place(w,b,c['position'],1500,0);p=area.select_targets(w,e,packet,c)
  self.place(w,b,c['position'],100,0)
  with self.assertRaisesRegex(ValueError,'membership'):area.validate(p)
 def test_fresh_player_sample_scope_and_request_direction_CAS(self):
  f,w,e,packet,c=self.quote();p=area.select_targets(w,e,packet,c)
  f.f.terrain.have_sample=False
  with self.assertRaisesRegex(ValueError,'fresh owner'):area.validate(p)
  f.f.terrain.have_sample=True;p.cast['request']['caster_direction']=1.
  with self.assertRaisesRegex(ValueError,'cast/profile'):area.validate(p)
 def test_changed_source_or_selected_page_and_uncommitted_source_reject(self):
  f,w,e,packet,c=self.quote();p=area.select_targets(w,e,packet,c)
  e.profile['deco_ids']=[999]
  with self.assertRaises(ValueError):area.validate(p)
  e.profile['deco_ids']=[];e._career_sequence_receipts.clear()
  with self.assertRaises(ValueError):area.select_targets(w,e,packet,c)
 def test_expired_invalid_done_or_already_receipted_phase_never_repeats(self):
  f,w,e,packet,c=self.quote();phase=e.authorize(packet);p=area.select_targets(w,e,packet,c)
  for key,value in(('done',True),('valid',False),('expires',e.clock()-1)):
   old=phase.get(key);phase[key]=value
   with self.assertRaises(ValueError):area.select_targets(w,e,packet,c)
   if old is None:phase.pop(key)
   else:phase[key]=old
  w.state['receipts'].append(p.receipt)
  with self.assertRaisesRegex(ValueError,'receipted'):area.select_targets(w,e,packet,c)
 def test_forged_or_nested_mutated_targetset_payload_rejects(self):
  f,w,e,packet,c=self.quote();p=area.select_targets(w,e,packet,c)
  with self.assertRaises(ValueError):area.validate(replace(p,seal=object()))
  p.source_geometry['range']=9999
  with self.assertRaises(ValueError):area.validate(p)
 def test_feature_gate_false_leaves_old_route_untouched(self):
  f,w,e,packet,c=self.quote();e.profile['_description_semantics_enabled']=False
  self.assertIsNone(area.select_targets(w,e,b'not a packet',{}))

if __name__=='__main__':unittest.main()
