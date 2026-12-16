"""Schema8 compatibility and strict progress bounds on temporary stores."""
from pathlib import Path
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_gm_tool as fixtures
import cultivation_state as schema
from native_purchase_store import PurchaseError,VERSION

class CultivationStateTests(unittest.TestCase):
    def setUp(self):self.case=fixtures.GMTests();self.case.setUp();self.mall=self.case.mall
    def tearDown(self):self.case.tearDown()
    def test_schema7_load_is_readonly_and_existing_state_survives_upgrade(self):
        store=self.mall.store;store._commit(copy.deepcopy(store.state));doc=json.loads(store.path.read_text())
        fields7=('schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns',
                 'wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets',
                 'fashion_active','gm_history','shenbing','shenbing_history')
        doc={key:doc[key] for key in fields7}
        doc['version']=7;store.path.write_text(json.dumps(doc))
        raw=store.path.read_bytes();mall=self.case.make_mall()
        self.assertEqual(store.path.read_bytes(),raw);self.assertEqual(mall.store.state.cultivation,schema.default_progress())
        self.assertEqual(mall.store.state.items,store.state.items)
        before=copy.deepcopy(mall.store.state);proposed=copy.deepcopy(before)
        proposed.cultivation['xinfa']={'bag':{'0':{'id':1,'level':1}},'pages':{'0':{'0':0}}}
        mall.store._commit(proposed);loaded=self.case.make_mall().store.state
        self.assertEqual(loaded.cultivation,proposed.cultivation)
        for key in ('items','equipped','wallets','receipts','gm_history','shenbing','shenbing_history','fashion_owned'):
            self.assertEqual(getattr(loaded,key),getattr(before,key))
        self.assertEqual(json.loads(store.path.read_text())['version'],VERSION)
    def test_invalid_state_never_replaces_live_or_disk(self):
        store=self.mall.store;store._commit(copy.deepcopy(store.state));raw=store.path.read_bytes();old=store.state
        for bad in ({'xinfa':{}},{**schema.default_progress(),'unknown':{}},{**schema.default_progress(),'xinfa':{1:0}},
                    {**schema.default_progress(),'xinfa':{'x':float('nan')}}):
            proposed=copy.deepcopy(old);proposed.cultivation=bad
            with self.assertRaises(PurchaseError):store._commit(proposed)
            self.assertIs(store.state,old);self.assertEqual(store.path.read_bytes(),raw)
    def test_receipts_roundtrip_and_malformed_packet_rejected(self):
        from skill_protocol import response
        store=self.mall.store;proposed=copy.deepcopy(store.state)
        receipt={'system':'xinfa','command':{'action':'equip','slot':0},'response':[response(0x45b0,bytes(4)).hex()]}
        proposed.cultivation_history['cv_'+'a'*64]=receipt;store._commit(proposed)
        self.assertEqual(self.case.make_mall().store.state.cultivation_history,proposed.cultivation_history)
        for bad in ('', 'a', '000000000000000000000000', 'AA'*16):
            data=copy.deepcopy(proposed.cultivation_history);data['cv_'+'a'*64]['response']=[bad]
            with self.assertRaises(ValueError):schema.validate_history(data)

if __name__=='__main__':unittest.main()
