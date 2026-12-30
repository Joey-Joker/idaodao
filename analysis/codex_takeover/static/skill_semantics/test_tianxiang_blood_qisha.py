"""绝命伞七杀完整提示的目标分流与纯伤害提案。"""
import copy
import unittest

import native_tianxiang_mechanics as tx


class BloodQishaTests(unittest.TestCase):
 def setUp(self):
  self.profile=dict(id=7,skills=[tx.BLOOD,tx.MARK,tx.BURST],
   _knack_deco_groups=[12104301],deco_ids=[12104301])
  self.state={'kept':[1]}
  self.powers={0:(500,1000),1:(100,100),3:(20,100),4:(500,1000),9:(50,100)}
 def context(self,**facts):
  context=dict(scope=(101,10001,'blood_qisha',0),powers=copy.deepcopy(self.powers),now=100.,
   root=tx.BLOOD,phase=tx.BLOOD,flow=1,generation=1,ordinal=1,event_id='blood_qisha:1',
   target=202,target_generation=1,target_alive=True,target_is_enemy=True,
   target_is_player=False,target_hp_before=(1000,1000),target_is_elite=False,
   hit=True,damage=100,killed=False,accepted=True,native_healing_stance=False)
  context.update(facts);return context
 def test_qisha_damage_requires_explicit_nonplayer_target(self):
  for target_is_player in(False,True,None,0):
   with self.subTest(target_is_player=target_is_player):
    plan=tx.evaluate('before_damage',self.profile,self.state,self.context(target_is_player=target_is_player))
    self.assertEqual(plan.modifiers.get('damage_multiplier',1),1.5 if target_is_player is False else 1)
  context=self.context();del context['target_is_player']
  plan=tx.evaluate('before_damage',self.profile,self.state,context)
  self.assertNotIn('damage_multiplier',plan.modifiers)
 def test_qisha_does_not_change_unselected_damage_or_other_roots(self):
  plain=dict(self.profile,_knack_deco_groups=[],deco_ids=[])
  plan=tx.evaluate('before_damage',plain,self.state,self.context())
  self.assertNotIn('damage_multiplier',plan.modifiers)
  for root in(tx.MARK,tx.BURST):
   plan=tx.evaluate('before_damage',self.profile,self.state,self.context(root=root,phase=root))
   self.assertNotIn('damage_multiplier',plan.modifiers)
 def test_qisha_cast_does_not_reduce_blood_cooldown(self):
  plan=tx.evaluate('cast',self.profile,self.state,self.context())
  self.assertFalse([action for action in plan.actions if action['kind']=='cooldown'])
  self.assertFalse(plan.power_changes())
 def test_qisha_keeps_execute_double_damage_and_critical_for_both_target_kinds(self):
  for player in(False,True):
   for owned in(False,True):
    with self.subTest(player=player,existing_drinking_owner=owned):
     plan=tx.evaluate('before_damage',self.profile,self.state,
      self.context(target_is_player=player,target_hp_before=(200,1000),
       existing_effects=['tianxiang_blood_execute']if owned else[]))
     self.assertEqual(plan.modifiers.get('damage_multiplier',1),(1 if player else 1.5)*(1 if owned else 2))
     self.assertEqual(plan.modifiers.get('force_crit',0),0 if owned else 1)
 def test_qisha_quote_is_pure_and_requote_does_not_compound_bonus(self):
  context=self.context();before=copy.deepcopy((self.profile,self.state,context))
  first=tx.evaluate('before_damage',self.profile,self.state,context)
  second=tx.evaluate('before_damage',self.profile,self.state,context)
  self.assertEqual((self.profile,self.state,context),before)
  self.assertEqual(first,second);self.assertEqual(first.modifiers['damage_multiplier'],1.5)
  self.assertFalse(first.power_changes());self.assertFalse(first.actions)


if __name__=='__main__':unittest.main()
