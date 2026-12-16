"""Actual sealed SisterOwner + existing original arithmetic,not role spoof."""
from dataclasses import replace
import copy,random,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import test_career_sister_owner as fxt
from native_dungeon_damage import quote_npc_attack,quote_attack,POLICY,DamageRejected
from native_career_friendly_damage import bind_incoming,bind_coattack,validate_quote

class FriendlyDamageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fxt.SisterOwnerTests.setUpClass();cls.profiles=fxt.SisterOwnerTests.profiles
 start=fxt.SisterOwnerTests.start;proof=fxt.SisterOwnerTests.proof;prepare=fxt.SisterOwnerTests.prepare;commit=fxt.SisterOwnerTests.commit;present=fxt.SisterOwnerTests.present
 def incoming(self):
  f,e,s,tx,rx,c=self.present();caster=f.r._npc();target=s.defender();data=f.r._npc_data()
  sid=next(v for v in f.r.boss['row']['skills']if str(v)in data['nodes'])
  cap=bind_incoming(s,sid,caster,target,dict(scope=s.scope,attacker_generation=id(f.r.boss)))
  return f,e,s,caster,target,sid,cap,data
 def test_real_typed2_sister_incoming_uses_existing_formula_and_keeps_owner_hp(self):
  f,e,s,caster,target,sid,cap,data=self.incoming();before=f.store.state.powers[0]
  self.assertEqual(caster.kind,target.kind);self.assertEqual(target.kind,'npc');self.assertFalse(target.enemy)
  q=quote_npc_attack(sid,caster,target,policy=POLICY,rng=random.Random(1),catalog_data=data,incoming=True,friendly_actor=cap)
  self.assertEqual(q['target'],s.ledger()['entity']['actor']);self.assertTrue(q['incoming_complete']);self.assertEqual(f.store.state.powers[0],before)
  with self.assertRaises(DamageRejected):quote_npc_attack(sid,caster,target,policy=POLICY,catalog_data=data,incoming=True)
 def test_forged_or_modified_token_never_opens_arbitrary_npc_npc_gate(self):
  f,e,s,caster,target,sid,cap,data=self.incoming()
  for bad in(None,{},replace(cap,skill=sid+1),replace(cap,target=caster),replace(cap,expires=cap.expires+50)):
   with self.assertRaises((DamageRejected,ValueError)):quote_npc_attack(sid,caster,target,policy=POLICY,catalog_data=data,incoming=True,friendly_actor=bad)
  with self.assertRaises(ValueError):validate_quote(cap,sid,caster,target,incoming=False)
 def test_scene_expiry_profile_hp_and_hostile_lifetime_are_CAS_checked(self):
  for mode in('scene','expiry','profile','sister_hp','hostile_hp','generation'):
   f,e,s,caster,target,sid,cap,data=self.incoming()
   if mode=='scene':f.c.npcs.scene='b'*32
   elif mode=='expiry':f.clock.advance(1.01)
   elif mode=='profile':e.profile['level']+=1
   elif mode=='sister_hp':e.state['career_sister_owner']['entity']['hp']=(target.hp-1,target.max_hp)
   elif mode=='hostile_hp':f.r.boss['hp']=(caster.hp-1,caster.max_hp)
   else:e.generation+=1
   with self.assertRaises(ValueError):validate_quote(cap,sid,caster,target,incoming=True)
 def test_only_actual_sister_owner_and_current_hostile_can_bind(self):
  f,e,s,caster,target,sid,cap,data=self.incoming()
  with self.assertRaises(ValueError):bind_incoming(object(),sid,caster,target,dict(scope=s.scope))
  with self.assertRaises(ValueError):bind_incoming(s,sid,target,caster,dict(scope=s.scope,attacker_generation=id(f.r.boss)))
  with self.assertRaises(ValueError):bind_incoming(s,sid,caster,target,dict(scope=s.scope,attacker_generation=id(f.r.boss)+1))
 def test_real_paid_original_default_phase_is_required_for_outgoing_sister_attack(self):
  f,e,s,tx,rx,c=self.present()
  import native_career_cast_bridge as cast
  real=cast.augment
  def facts(owner,ctrl,context,**kw):return s.augment(real(owner,ctrl,context,**kw))
  with patch.object(cast,'augment',side_effect=facts):f.route(11141018,88)
  found=[]
  for _ in range(12):
   packets=f.skills.poll_replies();found=[p for p in packets if(e.authorize(p)or{}).get('kind')=='default']
   if found:break
   f.clock.advance(.1)
  self.assertTrue(found,e.last_result);raw=found[0];phase=e.authorize(raw)
  context=dict(scope=s.scope,root=phase['root'],flow=phase['flow'],generation=phase['generation'])
  cap=bind_coattack(s,phase['skill'],s.defender(),f.r._npc(),context,parent_phase=phase,raw=raw)
  self.assertEqual(validate_quote(cap,phase['skill'],s.defender(),f.r._npc()),'outgoing')
  with self.assertRaises(ValueError):bind_coattack(s,phase['skill'],s.defender(),f.r._npc(),dict(context,flow=99),parent_phase=phase,raw=raw)
  phase['done']=True
  with self.assertRaises(ValueError):validate_quote(cap,phase['skill'],s.defender(),f.r._npc())

if __name__=='__main__':unittest.main(verbosity=2)
