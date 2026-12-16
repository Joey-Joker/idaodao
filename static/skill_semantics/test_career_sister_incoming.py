"""Actual NPC source,original formula,one temporary Store;no extra AI."""
import copy,random,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics import test_career_sister_owner as fxt
import native_career_sister_incoming as incoming

class SisterIncomingTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fxt.SisterOwnerTests.setUpClass();cls.profiles=fxt.SisterOwnerTests.profiles
 start=fxt.SisterOwnerTests.start;proof=fxt.SisterOwnerTests.proof;prepare=fxt.SisterOwnerTests.prepare;commit=fxt.SisterOwnerTests.commit;present=fxt.SisterOwnerTests.present
 def attack(self):
  f,e,s,tx,rx,c=self.present();f.c.sister_owner=s
  x,y,z,layer=f.f.terrain.point;f.f.terrain.point=(x+200,y,z,layer)
  p=None
  for sid in f.r.boss['row']['skills']+[62105]:
   p=incoming.prepare_attack(f.r,e,sid,(f.r.flow+1)&65535,f.f.terrain.point,is_area_damage=False)
   if p and p.quote['incoming_damage']>0:break
  self.assertIsNotNone(p)
  return f,e,s,p
 def test_original_scheduled_private_attack_hits_actual_sister_and_not_owner(self):
  f,e,s,p=self.attack();before=copy.deepcopy((f.store.state,e.state,f.r.boss));rng=f.r.rng.getstate();incoming.validate(p)
  self.assertEqual((f.store.state,e.state,f.r.boss),before);self.assertEqual(f.r.rng.getstate(),rng)
  self.assertEqual(p.quote['caster'],f.r.boss['actor']);self.assertEqual(p.quote['target'],s.ledger()['entity']['actor'])
  old=s.ledger()['entity']['hp'][0];f.store._commit(p.proposal.after_store_state);out=incoming.installed(p,committed_store=f.store.state)
  self.assertEqual(s.ledger()['entity']['hp'][0],old-p.proposal.applied[0]['damage']);self.assertEqual(f.store.state.powers[0],before[0].powers[0])
  self.assertEqual(f.r.rng.getstate(),p.rng_after);self.assertTrue(out['packets'])
  with self.assertRaises(ValueError):incoming.installed(p,committed_store=f.store.state)
 def test_io_failure_retries_without_consuming_sister_hp_rng_or_original_ai(self):
  f,e,s,p=self.attack();before=copy.deepcopy((f.store.state,e.state,f.r.boss));rng=f.r.rng.getstate()
  with patch('native_purchase_store.os.replace',side_effect=OSError('sister recipient IO')):
   with self.assertRaises(OSError):f.store._commit(p.proposal.after_store_state)
  self.assertEqual((f.store.state,e.state,f.r.boss),before);self.assertEqual(f.r.rng.getstate(),rng)
  incoming.validate(p);f.store._commit(p.proposal.after_store_state);incoming.installed(p,committed_store=f.store.state)
 def test_no_extra_attack_when_owner_closer_and_unknown_area_or_forged_flow_reject(self):
  f,e,s,p=self.attack();f.f.terrain.point=(f.r.boss['physical'][0]+10,*f.f.terrain.point[1:])
  self.assertIsNone(incoming.prepare_attack(f.r,e,p.skill,p.flow,f.f.terrain.point,is_area_damage=False))
  with self.assertRaises(ValueError):incoming.prepare_attack(f.r,e,p.skill,p.flow,f.f.terrain.point,is_area_damage=None)
  with self.assertRaises(ValueError):incoming.prepare_attack(f.r,e,p.skill,p.flow+1,f.f.terrain.point,is_area_damage=False)
 def test_owner_death_cleanup_joins_actual_lethal_original_quote_and_common_action_store(self):
  import native_career_action_owner as actions
  from native_dungeon_damage import quote_npc_attack,POLICY
  from native_entry_runtime import _snapshot
  f,e,s,p=self.attack();draft=copy.deepcopy(f.store.state);maximum=draft.powers[0][1];draft.powers[0]=(1,maximum);f.store._commit(draft);f.effect.powers[0]=(1,maximum)
  q=quote_npc_attack(p.skill,f.r._npc(),f.r._player(f.f.terrain.point),policy=POLICY,rng=random.Random(1),catalog_data=f.r._npc_data(),incoming=True)
  self.assertTrue(q['killed']);final=copy.deepcopy(f.store.state);final.powers[0]=tuple(q['new_hp'])
  cleanup=incoming.prepare_owner_death(f.r,e,final,event_id='actual-lethal-flow')
  self.assertIsNotNone(cleanup);self.assertEqual(cleanup.state['career_sister_owner']['last_exit_reason'],'owner_dead')
  ctx=_snapshot(f.r,dict(spell=0,flow=0,target=0,observe_only=True));ctx.update(root=0,event_id='actual-lethal-flow',now=f.clock(),store_draft=cleanup.after_store_state)
  action=actions.prepare_actions(f.r,e,[],cleanup.state,ctx,cooldowns=f.r.cooldowns)
  cleanup=s.bind_store(cleanup,action.after_store_state);s.validate(cleanup)
  before=copy.deepcopy((f.store.state,e.state))
  with patch('native_purchase_store.os.replace',side_effect=OSError('lethal cleanup IO')):
   with self.assertRaises(OSError):f.store._commit(action.after_store_state)
  self.assertEqual((f.store.state,e.state),before);self.assertTrue(s.ledger()['entity'])
  f.store._commit(action.after_store_state);actions.install_after_store(action,cooldowns=f.r.cooldowns,committed_store=f.store.state)
  s.install_after_store(cleanup,committed_store=f.store.state,action=action)
  self.assertEqual(f.store.state.powers[0][0],0);self.assertIsNone(s.ledger()['entity']);self.assertNotIn('231004',e.state['buffs'][str(e.actor)])

if __name__=='__main__':unittest.main(verbosity=2)
