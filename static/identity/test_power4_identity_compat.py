"""Nonzero XP4 through actual identity adapters; temporary saves only.

Reuse source-bound paid fixtures. This tests persistence/composition, not live
XP production, native UI acceptance or a new interpretation of identity rules.
"""
import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_purchase_store import PurchaseStore
from static.identity import test_native_identity_music_gain as music
from static.identity import test_native_identity_pet_propagation as propagation
from static.identity import test_native_identity_pet_management as management
from static.identity import test_native_identity_supplies as supplies
from static.identity import test_native_identity_escort_supply as escort
from static.identity import test_identity_transaction as transaction

class Power4IdentityCompatibility(unittest.TestCase):
 def fixture(self,kind):
  kind.setUpClass();case=kind();case.setUp();self.addCleanup(case.doCleanups);return case
 def seed(self,store,current=437):
  p=copy.deepcopy(store.state);p.powers[4]=(current,1000);store._commit(p)
 def saved(self,store,current,clock):
  self.assertEqual(store.state.powers[4],(current,1000))
  reload=PurchaseStore(store.path,store.actor,store.policies,wall_clock=clock)
  self.assertEqual(reload.state.powers[4],(current,1000))
 def test_music_max_hp_completion_relogin_and_expiry_preserve_latest_xp_without_heal(self):
  f=self.fixture(music.GainTests);f.install(1,2);self.seed(f.store)
  hp=f.store.state.powers[0][0];f.play();f.finish();self.saved(f.store,437,f.clock)
  self.assertEqual(f.store.state.powers[0][0],hp)
  f.adapter.close();f.clock.now+=300
  f.store.state=PurchaseStore(f.path,music.ACTOR,f.policies,wall_clock=f.clock).state
  f.adapter.initial();self.saved(f.store,437,f.clock)
  # A genuine later spend to zero must survive music expiry too. This is a
  # separate committed resource update, not missing-key migration.
  self.seed(f.store,0);f.clock.now+=301;f.adapter.poll_replies()
  self.assertEqual(f.state()['leases'],{});self.saved(f.store,0,f.clock)
  self.assertEqual(f.store.state.powers[0][0],hp)
 def test_music_commit_failure_and_retry_do_not_erase_or_refill_xp(self):
  f=self.fixture(music.GainTests);self.seed(f.store,237);f.play();f.clock.now+=10
  old=copy.deepcopy(f.store.state);raw=f.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('temporary music write failure')):
   self.assertEqual(f.adapter.poll_replies(),[])
  self.assertEqual(f.store.state,old);self.assertEqual(f.path.read_bytes(),raw)
  f.clock.now+=1;self.assertTrue(f.adapter.poll_replies());self.saved(f.store,237,f.clock)
 def test_paid_pet_breeding_pending_seed_io_retry_reload_keeps_xp_and_cage_extension(self):
  f=self.fixture(propagation.Production);self.seed(f.f.store,412)
  f.test_settlement_io_failure_pending_seed_survives_new_flow_and_restart()
  self.saved(f.f.store,412,f.f.clock)
  self.assertTrue(f.cages());self.assertTrue(all(i.pet_pro is not None for i in f.cages()))
 def test_pet_rename_replay_and_following_release_preserve_xp(self):
  f=self.fixture(management.Production);self.seed(f.f.store,619)
  f.test_04_old_rename_after_second_name_never_restores_old_info()
  f.test_06_following_release_cancels_before_delete_and_drops_cost_anchor()
  self.saved(f.f.store,619,f.f.clock)
 def test_arrow_and_flag_paid_transactions_replays_keep_xp(self):
  f=self.fixture(supplies.SuppliesTests);self.seed(f.f.store,811)
  f.test_real_vendor_original_binding_atomic_arrows50_and_replay_reload()
  self.saved(f.f.store,811,f.f.clock)
  e=self.fixture(escort.Backend);self.seed(e.f.store,507)
  e.test_real_bound_vendor_fee_grant_quota_receipt_one_temp_store_commit()
  self.saved(e.f.store,507,e.f.clock)
 def test_cooking_atomic_discovery_and_replay_keep_xp(self):
  f=self.fixture(transaction.IdentityTransactionTests);self.seed(f.store,23)
  f.test_discovery_native_ack_all_debits_grants_progress_and_reload_once()
  self.saved(f.store,23,lambda:1000)

if __name__=='__main__':unittest.main()
