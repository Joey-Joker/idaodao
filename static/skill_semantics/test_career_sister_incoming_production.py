"""Actual _attack slot and lethal incoming cleanup,no replaced gameplay hook."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_sister_production as fixture

class SisterIncomingProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.ProductionTests.setUpClass();cls.profiles=fixture.ProductionTests.profiles
 ready=fixture.ProductionTests.ready;route=fixture.ProductionTests.route;summon=fixture.ProductionTests.summon
 def source(self,*,sister_closer=True):
  f,e,r,tx,rx=self.summon();f.r.rng.seed(1)
  x,y,z,layer=f.r.boss['physical'];f.f.terrain.point=(x+(300 if sister_closer else 10),y,z,layer)
  return f,e,r
 def test_actual_original_private_slot_selects_nearer_confirmed_sister_with_one_store(self):
  f,e,r=self.source();hp=r.service.ledger()['entity']['hp'][0];player=f.store.state.powers[0];oldflow=f.r.flow
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertTrue(out);self.assertLess(r.service.ledger()['entity']['hp'][0],hp);self.assertEqual(f.store.state.powers[0],player)
  self.assertEqual(f.r.flow,(oldflow+1)&65535);self.assertTrue(any(k=='dungeon_npc_hit_sister'for k,v in f.events))
  self.assertGreater(f.r.boss['next_attack'],f.clock());self.assertTrue(f.r.boss['skill_ready'])
 def test_actual_sister_incoming_io_fail_no_hp_rng_ai_or_namespace_commit_then_retry(self):
  f,e,r=self.source();before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.r.flow,f.effect.powers));rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('actual sister incoming IO')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((f.store.state,e.state,f.r.boss,f.r.flow,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertTrue(out);self.assertLess(r.service.ledger()['entity']['hp'][0],before[1]['career_sister_owner']['entity']['hp'][0])
 def test_actual_owner_lethal_attack_removes_sister_in_same_store_without_dead_tick(self):
  f,e,r=self.source(sister_closer=False);draft=copy.deepcopy(f.store.state);draft.powers[0]=(1,draft.powers[0][1]);f.store._commit(draft);f.effect.powers[0]=draft.powers[0]
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r._attack(f.f.terrain.point);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.store.state.powers[0][0],0);self.assertIsNone(r.service.ledger()['entity']);self.assertNotIn('231004',e.state['buffs'][str(e.actor)])
  self.assertTrue(any(int.from_bytes(v[4:8],'big')==0x597 for v in out));self.assertEqual(r.service.ledger()['last_exit_reason'],'owner_dead')

if __name__=='__main__':unittest.main(verbosity=2)
