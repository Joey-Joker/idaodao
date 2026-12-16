"""Identity schema migration and co-transaction boundaries on temporary saves."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_purchase_store import PurchaseStore,ItemPolicy,VERSION
from native_items import NormalItem,EquipmentItem,response
from identity_state import default_progress,validate_progress

class IdentityStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
        self.policies={2220250:ItemPolicy('normal',9999),200:ItemPolicy('equipment',1,1000)}
    def store(self,**kw):
        return PurchaseStore(self.path,281475032260659,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100,**kw)
    def test_v14_open_readonly_preserves_cooking_region_and_other_systems(self):
        s=self.store(initial_items=[NormalItem(2220250,1,5,32)],initial_equipped=[EquipmentItem(200,2,0,1000,container=8)])
        s._commit(s.state);old=json.loads(self.path.read_text());old['version']=14
        fields14=('schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns',
                  'wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets',
                  'fashion_active','gm_history','shenbing','shenbing_history','cultivation',
                  'cultivation_history','travel')
        old={key:old[key] for key in fields14}
        old['cultivation']={key:old['cultivation'][key] for key in
                            ('xinfa','jingmai','lingshi','jingwei','longzhu','knack','equipment')}
        self.path.write_text(json.dumps(old));raw=self.path.read_bytes();loaded=self.store()
        self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(loaded.state.identity,default_progress())
        self.assertEqual(loaded.state.items,s.state.items);self.assertEqual(loaded.state.equipped,s.state.equipped)
        loaded._commit(loaded.state);doc=json.loads(self.path.read_text())
        self.assertEqual(doc['version'],VERSION);self.assertEqual(doc['bag_slots'],32)
    def test_identity_and_bag_save_fail_or_commit_together(self):
        s=self.store(initial_items=[NormalItem(2220250,1,5,32)],initial_wallets={'silver':100});s._commit(s.state)
        previous=copy.deepcopy(s.state);raw=self.path.read_bytes();p=copy.deepcopy(s.state)
        p.identity['vitality']={'current':10,'maximum':100,'next_restore':2**32-1,'last_update':1000,'restore_sec':0,'restore_count':0}
        p.identity['history']['id_'+'a'*64]={'operation':'test','command':{},'response':[response(0xc28,bytes(4)).hex()]}
        p.items=[NormalItem(2220250,1,4,32)];p.wallets['silver']=90
        with patch('native_purchase_store.os.replace',side_effect=OSError('unavailable')):
            with self.assertRaises(OSError):s._commit(p)
        self.assertEqual(s.state,previous);self.assertEqual(self.path.read_bytes(),raw)
        s._commit(p);self.assertEqual(self.store().state,p)
        s.commit_inventory(p.items,p.powers,p.ready_at)
        self.assertEqual(self.store().state.identity,p.identity)
    def test_unknown_schema_duplicate_or_bad_receipts_rejected(self):
        for mutate in (
            lambda p:p.update(other={}),
            lambda p:p['history'].update({'x':{}}),
            lambda p:p['history'].update({'id_'+'a'*64:{'operation':'test','command':{},'response':['0000001000000c2800000c2900000000']}}),
        ):
            p=default_progress();mutate(p)
            with self.assertRaises(ValueError):validate_progress(p)

if __name__=='__main__':unittest.main()
