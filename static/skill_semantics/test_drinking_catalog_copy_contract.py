"""饮血目录复制优化：对照保留源码检查原定义、RNG、报文及完整深隔离。"""
from pathlib import Path
from dataclasses import replace
import copy,importlib.util,random,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.shenbing.test_passive_damage import pair,progress
from native_shenbing_passives import resources
from native_dungeon_damage import catalog_from_profile,DamageRejected
from native_dungeon_packets import append_damage_feedback
from skill_protocol import build_cast_visual_probe
import native_shenbing_passive_damage as current

SOURCE=Path(__file__).with_name('drinking_copy_optimization_20261116')/'native_shenbing_passive_damage_before.py'
spec=importlib.util.spec_from_file_location('_drinking_catalog_before',SOURCE)
before=importlib.util.module_from_spec(spec);sys.modules[spec.name]=before;spec.loader.exec_module(before)
before.__file__=current.__file__ # 保留源码副本仍从原资源根读取同一份捕获资料。


class DrinkingCatalogCopyContractTests(unittest.TestCase):
 def test_all_original_definitions_gate_quotes_rng_and_feedback_match_before(self):
  edges=resources()['drinking_native']['edges'];seen=set();supplemented=set();quoted=0
  conditions=((0,1,()),(0,20000,()),(0,20001,()),(28,24000,()),(28,24001,()),(32,30000,()),(32,30001,()),(32,20000,(151110,)))
  for entry in resources()['drinking_roots']:
   root=entry['skill_id'];descendants={root}
   for _ in range(8):descendants|={edge['child']for edge in edges if edge['parent']in descendants}
   for skill in sorted(descendants):
    for level,hp,groups in conditions:
     with self.subTest(root=root,skill=skill,level=level,hp=hp,groups=groups):
      caster,target=pair(root,hp);original=copy.deepcopy(caster.skill_catalog)
      args=dict(root_skill=root,resolved_skill=skill,target_buff_groups=groups,policy=current.POLICY)
      old=before.project(progress(level),caster,target,**args);new=current.project(progress(level),caster,target,**args)
      self.assertEqual(vars(new),vars(old));self.assertEqual(caster.skill_catalog,original)
      old_rng=random.Random(561);new_rng=random.Random(561)
      try:expected=before.quote(old,rng=old_rng,now=100.)
      except DamageRejected as exc:
       with self.assertRaises(DamageRejected)as actual:current.quote(new,rng=new_rng,now=100.)
       self.assertEqual(actual.exception.code,exc.code)
      else:
       actual=current.quote(new,rng=new_rng,now=100.);self.assertEqual(actual,expected)
       visual=build_cast_visual_probe(skill,caster.actor_id,71,routine=0x101)
       actual_event=[(target.actor_id,actual['damage'],actual['new_hp'][0],int(any(h['critical']for h in actual['hits'])))]
       expected_event=[(target.actor_id,expected['damage'],expected['new_hp'][0],int(any(h['critical']for h in expected['hits'])))]
       actual_packet=append_damage_feedback(visual,actual_event)if actual['damage']else visual
       expected_packet=append_damage_feedback(visual,expected_event)if expected['damage']else visual
       self.assertEqual(actual_packet,expected_packet)
       quoted+=1
       if len(actual['hits'])>1:supplemented.add(root)
      self.assertEqual(new_rng.getstate(),old_rng.getstate());self.assertEqual(caster.skill_catalog,original);seen.add(skill)
  self.assertEqual(len(seen),28);self.assertGreater(quoted,0);self.assertTrue({14114001,20002001}<=supplemented)

 def test_projection_keeps_all_nodes_and_bidirectional_nested_isolation(self):
  caster,target=pair(18105001);data=catalog_from_profile();data['nodes'].update(caster.skill_catalog['nodes']);caster=replace(caster,skill_catalog=data)
  original=copy.deepcopy(data);projected=current.project(progress(32),caster,target,root_skill=18105001,policy=current.POLICY)
  clone=projected.caster.skill_catalog;self.assertEqual(set(clone['nodes']),set(data['nodes']))
  def independent(a,b):
   if type(a)is dict:
    self.assertIsNot(a,b)
    for key,value in a.items():independent(value,b[key])
   elif type(a)is list:
    self.assertIsNot(a,b)
    for left,right in zip(a,b):independent(left,right)
  independent(clone,data)
  other=next(key for key in data['nodes']if key!='18105001')
  clone['nodes'][other]['fields']['m_nLifeDamageValue']=999999
  self.assertEqual(data,original)
  data['nodes'][other]['fields']['m_nLifeDamageValue']=-111
  data['nodes'][other]['declared_subskills'].append(987654321)
  self.assertEqual(clone['nodes'][other]['fields']['m_nLifeDamageValue'],999999)
  self.assertNotIn(987654321,clone['nodes'][other]['declared_subskills'])

 def test_supplement_quote_keeps_projection_and_each_calculator_catalog_independent(self):
  for root in (14114001,20002001):
   with self.subTest(root=root):
    caster,target=pair(root);caster=replace(caster,skill_catalog=catalog_from_profile())
    projected=current.project(progress(0),caster,target,root_skill=root,policy=current.POLICY)
    snapshot=copy.deepcopy(projected);inputs=[];quote=current.quote_player_attack
    def record(skill,source,*args,**kwargs):
     inputs.append(source.skill_catalog);return quote(skill,source,*args,**kwargs)
    with patch.object(current,'quote_player_attack',side_effect=record):result=current.quote(projected,rng=random.Random(561),now=100.)
    self.assertEqual(projected,snapshot);self.assertEqual(len(result['hits']),2);self.assertEqual(len(inputs),2)
    other=next(key for key in inputs[0]['nodes']if key!=str(root))
    self.assertIsNot(inputs[0]['nodes'][other],inputs[1]['nodes'][other])
    inputs[1]['nodes'][other]['declared_subskills'].append(987654321)
    self.assertNotIn(987654321,inputs[0]['nodes'][other]['declared_subskills'])
    self.assertEqual(projected,snapshot)


if __name__=='__main__':unittest.main()
