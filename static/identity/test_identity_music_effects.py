"""Actual22-row Buff capture, canonical profile sources and unresolved routes."""
from pathlib import Path
import sys,copy,tempfile,json,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_music_effects as effects
from static.identity import test_identity_performance_adapter as old
ACTOR=281475032260659
def lease(bid=340016,instance=1,expires=60000):
 return dict(buff_id=bid,source_actor=ACTOR,instance_id=instance,expires_at_ms=expires,actor=ACTOR,scene='music-scene')
class Tests(unittest.TestCase):
 def test_all_actual_flat_levels_not_descriptions_or_highest_selection(self):
  hp={340016:700,340029:900,340030:1100,340146:1300,340147:1500,341006:1750,341007:2000}
  for bid,amount in hp.items():
   source=effects.source_for_buff(bid)
   self.assertEqual(source['fight'],[amount]+[0]*168);self.assertEqual(source['primary'],[0]*6)
  water={340022:60,340043:70,340044:80,340045:90,340046:100,340163:110,340164:120,340165:130}
  battle={340023:35,340047:55,340048:75,340049:100,340050:130}
  for bid,amount in{**water,**battle}.items():
   source=effects.source_for_buff(bid)
   self.assertEqual(source['primary'],[amount]*5+[0]);self.assertEqual(source['fight'],[0]*169)
   self.assertFalse(source['primary_derivation_applied'])
  self.assertEqual(effects.source_for_buff(340016)['fight'][0],700)
 def test_primary_derivation_once_and_hp_exact_for_all14_careers(self):
  from career_profiles import load_profiles
  from native_growth_profile import apply_sources
  hp=effects.source_for_buff(340016);water=effects.source_for_buff(340022)
  for career,base in load_profiles(130).items():
   result=apply_sources(base,[hp])
   self.assertEqual(result['fight'],[base['fight'][0]+700,*base['fight'][1:]])
   result=apply_sources(base,[water])
   self.assertEqual(result['primary'],[v+60 for v in base['primary'][:5]]+[base['primary'][5]])
 def test_replay_expiry_scope_and_group_mutual_exclusion(self):
  rows=[lease(),lease()];before=copy.deepcopy(rows)
  out=effects.sources(rows,actor=ACTOR,scene='music-scene',now_ms=1000)
  self.assertEqual(len(out['sources']),1);self.assertEqual(rows,before)
  out=effects.sources(rows,actor=ACTOR,scene='music-scene',now_ms=60000)
  self.assertEqual(out['sources'],[]);self.assertEqual(len(out['expired']),1)
  for rows in([lease(),lease(340029,2)],[lease(340022),lease(340023,2)],[lease(),lease(340029,1)]):
   with self.assertRaises(ValueError):effects.sources(rows,actor=ACTOR,scene='music-scene',now_ms=1000)
  for key,value in(('actor',ACTOR+1),('source_actor',ACTOR+1),('scene','another'),('expires_at_ms',True)):
   row=lease();row[key]=value
   with self.assertRaises(ValueError):effects.sources([row],actor=ACTOR,scene='music-scene',now_ms=1000)
 def test_postures_and_unrelated_ids_cannot_be_numeric_gain_sources(self):
  for bid in(340001,340088,340089,100015,340016.0):
   with self.assertRaises(ValueError):effects.source_for_buff(bid)
  out=effects.sources([lease(340088)],actor=ACTOR,scene='music-scene',now_ms=1000)
  self.assertEqual(out['sources'],[]);self.assertEqual(out['active_buff_ids'],[340088])
  self.assertEqual(effects.posture_contract(2149101,'SEX_FEMALE')['lifetime_ms'],10000)
  self.assertFalse(effects.posture_contract(2149101,'SEX_LOLI')['automatic_song_start_authorized'])
  self.assertFalse(effects.posture_contract(2149101,'SEX_MALE')['applicable'])
 def test_exact_aftersound_owned_group_actual_id_terminal_unresolved(self):
  context,_=old.FreePerformanceAdapterTests().context();core=context['core']
  expected={340016:3000011,340029:3000073,341007:3001031,340022:3000018,340044:3000083,340165:3000086,340023:3000018,340049:3000085}
  for bid,child in expected.items():
   q=effects.aftersound_route(core,[lease(bid)],actor=ACTOR,scene='music-scene',now_ms=1000)
   self.assertEqual(q['routes'][0]['skill_chain'][-1],child);self.assertFalse(q['committable'])
   self.assertEqual(q['grants'],[]);self.assertEqual(q['power_delta'],{});self.assertEqual(q['costs'],{})
  core=copy.deepcopy(core);core['identities'][0]['talents']=[]
  with self.assertRaises(ValueError):effects.aftersound_route(core,[lease()],actor=ACTOR,scene='music-scene',now_ms=1000)
 def test_normalized_expression_cannot_be_changed_without_original_source(self):
  data=effects.catalog();data['buffs']['340016']['functions']['PersistFunc'][0]['operations'][0]['arguments'][2]='700000'
  with tempfile.TemporaryDirectory()as folder:
   path=Path(folder)/'effects.json';path.write_text(json.dumps(data),encoding='utf8')
   try:
    with patch.object(effects,'PATH',path):
     effects._load.cache_clear()
     with self.assertRaisesRegex(ValueError,'normalization changed'):effects.source_for_buff(340016)
   finally:effects._load.cache_clear()
if __name__=='__main__':unittest.main()
