"""Opening existing cultivation/travel saves must never lose other systems."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cultivation_state as c
from native_purchase_store import PurchaseStore,PurchaseError

class MigrationTests(unittest.TestCase):
    def test_legacy_four_systems_migrate_without_mutating_source(self):
        old={k:{'sentinel':i} for i,k in enumerate(c.LEGACY_SYSTEMS)};before=copy.deepcopy(old)
        for version in (8,9):
            new=c.migrate_progress(old,version)
            self.assertEqual(new,dict(old,longzhu={},knack={},equipment={},fusion={}))
        self.assertEqual(old,before)
        with self.assertRaises(ValueError):c.migrate_progress(old,10)
        with self.assertRaises(ValueError):c.migrate_progress(dict(old,foreign={}),9)
    def test_old_store_opens_readonly_and_next_transaction_preserves_travel(self):
        with tempfile.TemporaryDirectory()as tmp:
            path=Path(tmp)/'role.mall.json';store=PurchaseStore(path,123,{})
            store._commit(store.state)
            doc=json.loads(path.read_text(encoding='utf-8'));doc['version']=9;doc.pop('identity');doc.pop('installed_bags');doc.pop('bag_expansion_history')
            for key in ('skill_books','shenbing_runtime','xinfa_fragments'):doc.pop(key)
            del doc['cultivation']['longzhu']
            del doc['cultivation']['knack']
            del doc['cultivation']['equipment']
            del doc['cultivation']['fusion']
            doc['cultivation']['xinfa']={'sentinel':7}
            path.write_text(json.dumps(doc),encoding='utf-8');before=path.read_bytes()
            loaded=PurchaseStore(path,123,{})
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(loaded.state.cultivation['longzhu'],{})
            self.assertEqual(loaded.state.cultivation['xinfa'],{'sentinel':7})
            travel=copy.deepcopy(loaded.state.travel)
            loaded._commit(loaded.state)
            reopened=PurchaseStore(path,123,{})
            self.assertEqual(reopened.state.travel,travel)
            self.assertEqual(reopened.state.cultivation['xinfa'],{'sentinel':7})

if __name__=='__main__':unittest.main()
