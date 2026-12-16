"""Selection appearance reads must not migrate/write stores or mix characters."""
import copy,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_purchase_store import PurchaseStore,PurchaseError
from fashion_protocol import build_set_wire
from role_appearance_store import load_state,store_path,ORIGINAL_ACTOR

class AppearanceStoreTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def save(self,actor,fashion):
        store=PurchaseStore(store_path(self.root,actor),actor,{})
        ids=[0]*35;ids[2]=fashion
        store.state.fashion_owned={fashion:0};store.state.fashion_sets={1:build_set_wire(ids,name='衣服').hex()}
        store.state.fashion_active=1;store._commit(store.state)
        return store
    def test_absent_role_does_not_load_catalog_or_create_any_file(self):
        with patch('role_appearance_store.item_policies',side_effect=AssertionError('must not load defaults')):
            self.assertIsNone(load_state(self.root,{'actor_id':ORIGINAL_ACTOR}))
        self.assertEqual(list(self.root.iterdir()),[])
    def test_reads_original_and_other_role_from_distinct_current_stores(self):
        first=self.save(ORIGINAL_ACTOR,1059);second=self.save(ORIGINAL_ACTOR+2,8048)
        raw={p:p.read_bytes() for p in self.root.iterdir()}
        self.assertEqual(load_state(self.root,{'actor_id':ORIGINAL_ACTOR},policies={}).fashion_owned,{1059:0})
        self.assertEqual(load_state(self.root,{'actor_id':ORIGINAL_ACTOR+2},policies={}).fashion_owned,{8048:0})
        self.assertEqual({p:p.read_bytes() for p in self.root.iterdir()},raw)
        changed=copy.deepcopy(second.state);changed.fashion_active=0;second._commit(changed)
        self.assertEqual(load_state(self.root,{'actor_id':ORIGINAL_ACTOR+2},policies={}).fashion_active,0)
        self.assertEqual(first.state.fashion_active,1)
    def test_foreign_save_rejected_instead_of_reusing_some_other_appearance(self):
        original=self.save(ORIGINAL_ACTOR,1059)
        wrong=store_path(self.root,ORIGINAL_ACTOR+2);wrong.write_bytes(original.path.read_bytes())
        with self.assertRaises(PurchaseError):load_state(self.root,{'actor_id':ORIGINAL_ACTOR+2},policies={})

if __name__=='__main__':unittest.main()
