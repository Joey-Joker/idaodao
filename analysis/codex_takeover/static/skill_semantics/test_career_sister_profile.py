"""Real existing scene/profile update without new Store/ACK or stale owner."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_sister_production as fixture
import native_career_sister_profile as profile_owner
from native_career_lifecycle import revoke

class SisterProfileTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ProductionTests.setUpClass();cls.profiles=fixture.ProductionTests.profiles
 ready=fixture.ProductionTests.ready;route=fixture.ProductionTests.route;summon=fixture.ProductionTests.summon
 def next_profile(self,e):
  p=copy.deepcopy(e.profile);p['_knack_deco_groups']=[11241023];return p
 def change(self,f,e,r,p):
  f.c.profile=p;q=profile_owner.prepare(e,p);packets=revoke(e,'profile_changed',new_profile=p)
  packets+=profile_owner.installed(q,p);e.profile=p;e._refresh_resources();return q,packets
 def test_original_scene_profile_refresh_releases_owned_sister_then_rebinds_absent_with30rest(self):
  f,e,r,tx,rx=self.summon();old=r.service;state=f.store.state;disk=f.store.path.read_bytes();scene=r.scene
  q,packets=self.change(f,e,r,self.next_profile(e))
  self.assertIs(f.store.state,state);self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(r.scene,scene)
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x597 for p in packets));self.assertNotIn('231004',e.state['buffs'][str(e.actor)])
  self.assertIsNone(r.service);new=r.ensure();self.assertIsNot(new,old);self.assertFalse(new.augment(dict(scope=e.scope))['sister']['exists']);self.assertFalse(new.pending_outbox())
  self.assertEqual(new.ledger()['ready_at'],f.clock()+30)
  with self.assertRaises(ValueError):old.augment(dict(scope=e.scope))
  self.assertFalse(r.receipts);self.assertFalse(e._career_sister_requests)
 def test_same_scene_real_entry_update_hook_rebinds_current_profile(self):
  f,e,r,tx,rx=self.summon();p=self.next_profile(e);old=r.service;f.c.profile=p;state=f.store.state
  with patch.object(f.store,'_commit',side_effect=AssertionError('profile lifecycle must not write Store')):f.skills.update_profile(p)
  self.assertIs(f.store.state,state);self.assertIsNone(r.service);self.assertIsNot(r.ensure(),old)
  self.assertFalse(r.service.augment(dict(scope=e.scope))['sister']['exists'])
 def test_actual180s_sacrifice_icd_survives_profile_rebind_without_extra_heal(self):
  from native_career_tick_owner import prepare,commit
  f,e,r,tx,rx=self.summon();draft=copy.deepcopy(f.store.state);hp=draft.powers[0];draft.powers[0]=(hp[1]//20,hp[1]);f.store._commit(draft);f.effect.powers[0]=draft.powers[0]
  f.clock.advance(1);commit(prepare(e));ready=e.state['career_semantics']['11']['counters']['rebirth_ready_at'];self.assertEqual(ready,f.clock()+180)
  after=f.store.state.powers[0];self.change(f,e,r,self.next_profile(e));r.ensure()
  self.assertEqual(e.state['career_semantics']['11']['counters']['rebirth_ready_at'],ready);self.assertEqual(f.store.state.powers[0],after)
 def test_foreign_replaced_scene_connection_or_namespace_cannot_reuse_old_profile_proof(self):
  for mode in('scene','connection','namespace'):
   f,e,r,tx,rx=self.summon();p=self.next_profile(e);q=profile_owner.prepare(e,p)
   if mode=='scene':f.c.npcs.scene='f'*32
   elif mode=='connection':r.connection=object()
   else:e.state['career_sister_owner']['revision']+=1
   with self.assertRaises(ValueError):profile_owner.installed(q,p)
 def test_true_absent_runtime_bootstrap_profile_refresh_creates_no_entry_scope_or_rest(self):
  f,e,r,tx,rx=self.ready();old=r.ensure();self.assertIsNone(e.state);self.assertIsNone(e.scope);p=self.next_profile(e)
  f.c.profile=p
  with patch.object(f.store,'_commit',side_effect=AssertionError('absent refresh must not write Store')):f.skills.update_profile(p)
  self.assertIsNone(e.state);self.assertIsNone(e.scope);self.assertIsNone(r.service);fresh=r.ensure()
  self.assertIsNot(fresh,old);self.assertFalse(fresh.ledger()['entity']);self.assertEqual(fresh.ledger()['ready_at'],f.clock());self.assertFalse(fresh.pending_outbox())

if __name__=='__main__':unittest.main(verbosity=2)
