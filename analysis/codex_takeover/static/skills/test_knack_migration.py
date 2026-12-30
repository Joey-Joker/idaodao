"""KNACK introduction must not touch or rewrite existing role progression."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import cultivation_state as c
from native_purchase_store import PurchaseStore,VERSION

class KnackMigrationTests(unittest.TestCase):
    def test_v10_progress_preserves_every_existing_system_without_mutation(self):
        old={name:{'sentinel':i} for i,name in enumerate(c.V10_SYSTEMS)}
        before=copy.deepcopy(old)
        self.assertEqual(c.migrate_progress(old,10),dict(before,knack={},equipment={}))
        self.assertEqual(old,before)
        with self.assertRaises(ValueError):c.migrate_progress(old,11)
        with self.assertRaises(ValueError):c.migrate_progress(dict(old,foreign={}),10)

    def test_open_v10_readonly_then_commit_preserves_other_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'role.mall.json';store=PurchaseStore(path,123,{})
            store._commit(store.state)
            doc=json.loads(path.read_text(encoding='utf8'))
            doc['version']=10;doc.pop('identity');del doc['cultivation']['knack']
            del doc['cultivation']['equipment']
            doc['cultivation']['longzhu']={'sentinel':4}
            path.write_text(json.dumps(doc),encoding='utf8');before=path.read_bytes()
            loaded=PurchaseStore(path,123,{})
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(loaded.state.cultivation['knack'],{})
            original=copy.deepcopy(loaded.state)
            loaded.state.cultivation['knack']={'active':0,'pages':[]}
            loaded._commit(loaded.state)
            fresh=PurchaseStore(path,123,{})
            self.assertEqual(json.loads(path.read_text())['version'],VERSION)
            self.assertEqual(fresh.state.cultivation['knack'],{'active':0,'pages':[]})
            fresh.state.cultivation['knack']={}
            self.assertEqual(fresh.state,original)

if __name__=='__main__':unittest.main()
