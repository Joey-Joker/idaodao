from pathlib import Path
import sys,copy,math,unittest
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import test_world_mob_combat as f
from world_mob_targeting import *
from world_mob_combat import quote_target_batch,apply_batch_quote,WorldCombatRejected
from native_dungeon_damage import catalog_from_profile

def caster():return replace(f.player(),learned_skills=(LINGSE,FEIQUE))
def req(skill=LINGSE,direction=0):return dict(f.request(spell_id=skill,selected_target_id=0,target_type=3,target_raw=''),caster_direction=direction)
def geometries():
 g=copy.deepcopy(original_geometries())
 # Synthetic complete round record exercises geometry mechanics, independently
 # of the real source capture required by the production loader.
 g[FEIQUE_DAMAGE]=dict(g[LINGSE],method=5,modelType=2,direction=1,range=600,width=0,distanceMax=0)
 return g
def resolve(mobs,request=None,**kw):return resolve_targets(f.CTX,caster(),req() if request is None else request,mobs,accepted_spell=kw.pop('accepted_spell',LINGSE),**kw)
class TargetingTests(unittest.TestCase):
 def test_retained_lingshe_rectangle_and_camera_mode(self):
  g=original_geometries()[LINGSE]
  self.assertEqual((g['method'],g['modelType'],g['range'],g['width'],g['direction']),(2,4,1400,400,2))
  self.assertEqual((g['distanceOffset'],g['directionOffset'],g['directionParam'],g['height']),(0,0,0,0))
 def test_forward_rectangle_is_not_a_1400_radius_circle(self):
  positions=[(100,0,0,0),(100,199.99,0,0),(100,200.01,0,0),(-1,0,0,0),(1400,0,0,0),(1400.01,0,0,0),(100,0,0,1)]
  mobs={f.M+i:f.mob(f.M+i,physical_position=p) for i,p in enumerate(positions)}
  r=resolve(mobs);self.assertEqual([x['actor'] for x in r['targets']],[f.M,f.M+1,f.M+4])
 def test_rotated_camera_request_does_not_use_previous_owner_heading(self):
  mobs={f.M:f.mob(physical_position=(0,500,0,0)),f.N:f.mob(f.N,physical_position=(500,0,0,0))}
  self.assertEqual([r['actor'] for r in resolve(mobs,req(direction=math.pi/2))['targets']],[f.M])
  with self.assertRaisesRegex(TargetingRejected,'camera'):resolve(mobs,dict(req(),caster_direction=float('nan')))
 def test_service_scene_life_and_generation_are_filtered(self):
  mobs={f.M:f.mob(),f.N:f.mob(f.N,service=True),f.N+1:f.mob(f.N+1,scene='old'),f.N+2:f.mob(f.N+2,hp=(0,100))}
  self.assertEqual(len(resolve(mobs)['targets']),1)
  self.assertEqual(resolve(mobs,service_actor_ids={f.M})['targets'],[])
  self.assertEqual(resolve(mobs,generation_map={f.M:2})['targets'],[])
 def test_changed_geometry_cannot_silently_become_new_policy(self):
  for key,value in [('width',800),('directionOffset',90),('height',100),('identity',4),('modelType',2)]:
   g=geometries();g[LINGSE][key]=value
   with self.assertRaises(TargetingRejected):resolve({f.M:f.mob()},geometries=g)
 def test_visual_has_no_damage_and_landing_requires_original_marker(self):
  r=resolve({f.M:f.mob()},req(FEIQUE),accepted_spell=FEIQUE_VISUAL)
  self.assertEqual((r['damage_skill'],r['targets'],r['reason']),(None,[],'awaiting_original_feique_landing'))
  with self.assertRaisesRegex(TargetingRejected,'marker'):resolve({f.M:f.mob()},req(FEIQUE),accepted_spell=FEIQUE_DAMAGE,phase='landing',geometries=geometries())
 def test_feique_landing_circle_600_ignores_facing_and_tracking_3800(self):
  positions=[(600,0,0,0),(-599,0,0,0),(0,-599,0,0),(601,0,0,0),(2000,0,0,0),(0,0,601,0)]
  mobs={f.M+i:f.mob(f.M+i,physical_position=p) for i,p in enumerate(positions)}
  r=resolve(mobs,req(FEIQUE),accepted_spell=FEIQUE_DAMAGE,phase='landing',self_buffs={171041},geometries=geometries())
  self.assertEqual([x['actor'] for x in r['targets']],[f.M,f.M+1,f.M+2]);self.assertEqual(r['quote_skill'],FEIQUE_DAMAGE)
 def test_actual_feique_raw_geometry_and_original_damage_batch(self):
  from career_profiles import load_profiles
  from native_wudu_advanced import enhance_profile
  g=original_geometries()[FEIQUE_DAMAGE]
  self.assertEqual((g['method'],g['modelType'],g['range'],g['direction'],g['height']),(5,2,600,1,0))
  self.assertEqual((g['distanceOffset'],g['directionOffset'],g['directionParam'],g['angle']),(0,0,0,0))
  mobs={f.M:f.mob(physical_position=(-500,0,0,0)),f.N:f.mob(f.N,physical_position=(0,500,0,0))}
  selection=resolve(mobs,req(FEIQUE),accepted_spell=FEIQUE_DAMAGE,phase='landing',self_buffs={171041})
  data=catalog_from_profile(enhance_profile(load_profiles(130)[5]))
  q=quote_target_batch(f.CTX,caster(),req(FEIQUE),mobs,selection=selection,cast_serial=12,rng=lambda:.5,catalog_data=data)
  self.assertEqual(len(q['quotes']),2)
  for target in q['quotes']:
   hit=target['damage_plan']['hits'][0]
   self.assertEqual((hit['skill_id'],hit['original_fields']['m_nLifeDamageValue']),(FEIQUE_DAMAGE,12))
   self.assertAlmostEqual(hit['original_fields']['m_fLifeDamageFactor'],.648,places=6)
  out,deaths=apply_batch_quote(f.state(mobs=mobs),q)
  self.assertEqual(len(out['receipts']),1);self.assertTrue(all(out['mobs'][rid]['hp'][0]<100 for rid in mobs))
 def test_original_lingshe_multiple_targets_one_receipt(self):
  mobs={f.M:f.mob(),f.N:f.mob(f.N,physical_position=(500,100,0,0))};s=f.state(mobs=mobs)
  selection=resolve(mobs);q=quote_target_batch(f.CTX,caster(),req(),mobs,selection=selection,cast_serial=7,rng=lambda:.5)
  out,deaths=apply_batch_quote(s,q)
  self.assertEqual(len(q['quotes']),2);self.assertEqual(len(out['receipts']),1);self.assertEqual(deaths,[])
  self.assertTrue(all(out['mobs'][rid]['hp'][0]<100 for rid in mobs));self.assertEqual(s['mobs'][f.M]['hp'],(100,100))
  with self.assertRaisesRegex(WorldCombatRejected,'duplicate'):apply_batch_quote(out,q)
 def test_stale_second_target_rolls_back_entire_batch(self):
  mobs={f.M:f.mob(),f.N:f.mob(f.N)};s=f.state(mobs=mobs);q=quote_target_batch(f.CTX,caster(),req(),mobs,selection=resolve(mobs),cast_serial=8,rng=lambda:.5)
  s['mobs'][f.N]['hp']=(99,100);before=copy.deepcopy(s)
  with self.assertRaisesRegex(WorldCombatRejected,'stale_target'):apply_batch_quote(s,q)
  self.assertEqual(s,before)
 def test_multiple_deaths_have_distinct_generation_tokens_one_cast(self):
  mobs={f.M:f.mob(hp=(1,100)),f.N:f.mob(f.N,hp=(1,100))};s=f.state(mobs=mobs)
  q=quote_target_batch(f.CTX,caster(),req(),mobs,selection=resolve(mobs),cast_serial=9,rng=lambda:.5)
  out,deaths=apply_batch_quote(s,q);self.assertEqual(len(deaths),2);self.assertEqual(len(set(deaths)),2);self.assertEqual(len(out['receipts']),1)
 def test_empty_area_is_not_nearest_and_visual_does_not_consume_receipt(self):
  mobs={f.M:f.mob(physical_position=(-100,0,0,0))};s=f.state(mobs=mobs)
  q=quote_target_batch(f.CTX,caster(),req(),mobs,selection=resolve(mobs),cast_serial=10)
  out,deaths=apply_batch_quote(s,q);self.assertEqual(out['mobs'],s['mobs']);self.assertEqual(deaths,[])
  pending=resolve(mobs,req(FEIQUE),accepted_spell=FEIQUE_VISUAL)
  with self.assertRaisesRegex(WorldCombatRejected,'phase_not_accepted'):quote_target_batch(f.CTX,caster(),req(FEIQUE),mobs,selection=pending,cast_serial=11)
if __name__=='__main__':unittest.main()
