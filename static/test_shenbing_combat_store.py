"""V20 read-only migration and atomic HP/rebirth ICD preservation."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_purchase_store import PurchaseStore,PurchaseError
from native_shenbing_advanced_qls import QlsController,PROPOSED_LOCAL_POLICY
from shenbing_state import default_progress

ACTOR=0x1000000001234
class CombatStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'role.mall.json';self.store=self.load()
    def load(self):return PurchaseStore(self.path,ACTOR,{},initial_powers={0:(10,100),1:(100,100)},initial_wallets=dict(points=0,bound_points=0,score=0))
    def plan(self):
        progress=default_progress();progress['rows'][15]=dict(level=8,zhiliao={},zhuhun=0);progress['qls_enabled']=1
        c=QlsController(ACTOR,lambda:progress,policy=PROPOSED_LOCAL_POLICY,clock=lambda:100.)
        return c,c.quote_damage((ACTOR,10940,'scene',1),'npc:1',50,self.store.state.powers)
    def test_v20_read_does_not_write_and_next_commit_adds_empty_runtime(self):
        self.store._commit(self.store.state);doc=json.loads(self.path.read_bytes())
        fields=('schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns',
                'wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active',
                'gm_history','shenbing','shenbing_history','cultivation','cultivation_history','travel',
                'identity','installed_bags','bag_expansion_history','skill_books')
        doc={key:doc[key] for key in fields}
        doc['version']=20
        del doc['cultivation']['zhenpai'],doc['cultivation']['affix']
        raw=json.dumps(doc).encode();self.path.write_bytes(raw)
        migrated=self.load();self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(migrated.state.shenbing_runtime,{})
        before=copy.deepcopy(migrated.state);migrated._commit(migrated.state)
        self.assertEqual(migrated.state,before);self.assertEqual(json.loads(self.path.read_bytes())['shenbing_runtime'],{})
    def test_failed_hp_write_cannot_consume_icd_and_success_reloads_both(self):
        self.store._commit(self.store.state);raw=self.path.read_bytes();c,plan=self.plan()
        proposed=copy.deepcopy(self.store.state);proposed.powers.update(plan.power_changes());proposed.shenbing_runtime=plan.after_state
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.store._commit(proposed)
        self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(c.dump_runtime()['ready_at'],0)
        self.store._commit(proposed);c.commit(plan,{0:(10,100),1:(100,100)})
        fresh=self.load();self.assertEqual(fresh.state.powers[0],(25,100));self.assertEqual(fresh.state.shenbing_runtime['ready_at'],400.)
        before=copy.deepcopy(fresh.state.shenbing_runtime)
        fresh.commit_inventory(fresh.state.items,fresh.state.powers,fresh.state.ready_at)
        self.assertEqual(self.load().state.shenbing_runtime,before)
    def test_invalid_foreign_runtime_fails_closed(self):
        c,plan=self.plan();base=copy.deepcopy(self.store.state)
        for bad in (dict(plan.after_state,actor=ACTOR+1),dict(plan.after_state,ready_at=float('nan')),
                    dict(plan.after_state,events=['same','same']),{'unexpected':1}):
            with self.subTest(bad=bad):
                proposed=copy.deepcopy(base);proposed.shenbing_runtime=bad
                with self.assertRaises(PurchaseError):self.store._commit(proposed)
                self.assertEqual(self.store.state,base)

if __name__=='__main__':unittest.main()
