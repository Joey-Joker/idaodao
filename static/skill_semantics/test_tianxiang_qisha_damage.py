"""芳华与香意痕七杀长提示：目标类型、倍率及原选区的纯提案。"""
import copy
import unittest

from native_knack_effects import expand_groups
import native_tianxiang_mechanics as tx


class QishaDamageTests(unittest.TestCase):
 def setUp(self):
  self.profile=dict(id=7,skills=[tx.BURST,tx.MARK,tx.BLOOD],_knack_deco_groups=[],deco_ids=[])
  self.state={'kept':[1]}
  self.powers={0:(500,1000),1:(100,100),3:(20,100),4:(500,1000),9:(50,100)}
 def context(self,root,**facts):
  context=dict(scope=(101,10001,'qisha_damage',0),powers=copy.deepcopy(self.powers),now=100.,
   root=root,phase=root,flow=1,generation=1,ordinal=1,event_id='qisha_damage:1',
   target=202,target_generation=1,target_alive=True,target_is_enemy=True,
   target_is_player=False,target_hp_before=(1000,1000),target_is_elite=False,
   hit=True,damage=100,killed=False,accepted=True,native_healing_stance=False)
  context.update(facts);return context
 def test_damage_bonus_requires_explicit_nonplayer_target(self):
  for root,group,factor in((tx.BURST,12110301,3),(tx.MARK,12114101,1.3)):
   profile=dict(self.profile,_knack_deco_groups=[group],deco_ids=expand_groups([group]))
   for player in(False,True,None,0):
    with self.subTest(root=root,target_is_player=player):
     plan=tx.evaluate('before_damage',profile,self.state,self.context(root,target_is_player=player))
     self.assertEqual(plan.modifiers.get('damage_multiplier',1),factor if player is False else 1)
   context=self.context(root);del context['target_is_player']
   self.assertNotIn('damage_multiplier',tx.evaluate('before_damage',profile,self.state,context).modifiers)
 def test_unselected_other_forms_and_other_roots_keep_original_damage(self):
  for root,group,other in((tx.BURST,12110301,12110201),(tx.MARK,12114101,12114301)):
   for groups in((),(other,)):
    plan=tx.evaluate('before_damage',dict(self.profile,_knack_deco_groups=groups,deco_ids=expand_groups(groups)),self.state,self.context(root))
    self.assertNotIn('damage_multiplier',plan.modifiers)
   for other_root in({tx.BURST,tx.MARK,tx.BLOOD}-{root}):
    plan=tx.evaluate('before_damage',dict(self.profile,_knack_deco_groups=[group],deco_ids=expand_groups([group])),self.state,self.context(other_root))
    self.assertNotIn('damage_multiplier',plan.modifiers)
 def test_cast_preserves_original_range_cooldown_and_resources(self):
  for root,group in((tx.BURST,12110301),(tx.MARK,12114101)):
   context=self.context(root);plain=tx.evaluate('cast',self.profile,self.state,context)
   selected=tx.evaluate('cast',dict(self.profile,_knack_deco_groups=[group],deco_ids=expand_groups([group])),self.state,context)
   self.assertNotIn('range_add_cm',selected.modifiers)
   self.assertEqual(selected.modifiers,plain.modifiers);self.assertEqual(selected.actions,plain.actions)
   self.assertEqual(selected.power_changes(),plain.power_changes())
 def test_each_original_mark_phase_receives_one_bonus(self):
  profile=dict(self.profile,_knack_deco_groups=[12114101],deco_ids=expand_groups([12114101]))
  for ordinal,phase in enumerate((12114101,12114201,12114301),1):
   plan=tx.evaluate('before_damage',profile,self.state,self.context(tx.MARK,phase=phase,ordinal=ordinal))
   self.assertEqual(plan.modifiers['damage_multiplier'],1.3)
 def test_quotes_are_pure_and_requoting_does_not_compound_bonus(self):
  for root,group,factor in((tx.BURST,12110301,3),(tx.MARK,12114101,1.3)):
   profile=dict(self.profile,_knack_deco_groups=[group],deco_ids=expand_groups([group]));context=self.context(root)
   before=copy.deepcopy((profile,self.state,context))
   first=tx.evaluate('before_damage',profile,self.state,context);second=tx.evaluate('before_damage',profile,self.state,context)
   self.assertEqual((profile,self.state,context),before);self.assertEqual(first,second)
   self.assertEqual(first.modifiers['damage_multiplier'],factor);self.assertFalse(first.power_changes())


if __name__=='__main__':unittest.main()
