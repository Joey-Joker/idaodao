"""Pure progress validation and temporary-only shared-store transactions."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_purchase_store import PurchaseStore,PurchaseError,ItemPolicy,Offer,VERSION
from native_items import NormalItem,EquipmentItem
from fashion_protocol import build_set_wire
from shenbing_state import (default_progress,validate_progress,decode_progress,encode_progress,
                            validate_history,result_from_packet,history_packet,MAX_HISTORY)
from shenbing_protocol import (build_activate_response,build_shenbing_levelup_response,
    build_zhiliao_levelup_response,build_qls_toggle_response,build_zhuhun_response)

ACTOR=0x10000034fa031
POLICIES={100:ItemPolicy('normal',99,allowed_flags=(0,1)),200:ItemPolicy('equipment',1,500)}
WALLETS=dict(points=100,bound_points=200,score=300,silver=400,bound_silver=500,tiankui=600)


def progress():
    return dict(rows={101:dict(level=0,zhiliao={102:dict(level=1,timestamp=123)},zhuhun=1)},
                qls_enabled=1,last_toggle=456)


def receipt(action='activate_shenbing',value=101,packet=None):
    command=dict(action=action,value=value)
    packet=packet or build_activate_response(value,error=0)
    return dict(command=command,result=result_from_packet(command,packet))


class ProgressTests(unittest.TestCase):
    def test_progress_json_roundtrip_copies_nested_maps(self):
        source=progress();encoded=encode_progress(source)
        self.assertIn('101',encoded['rows']);self.assertIn('102',encoded['rows']['101']['zhiliao'])
        decoded=decode_progress(json.loads(json.dumps(encoded)))
        self.assertEqual(decoded,source)
        decoded['rows'][101]['zhiliao'][102]['level']=2
        self.assertEqual(source['rows'][101]['zhiliao'][102]['level'],1)
        self.assertEqual(encoded['rows']['101']['zhiliao']['102']['level'],1)

    def test_strict_fields_and_exact_integer_bounds(self):
        cases=[]
        for key,value in [('qls_enabled',True),('qls_enabled',2),('last_toggle',-1),('last_toggle',2**31)]:
            bad=progress();bad[key]=value;cases.append(bad)
        for key,value in [('level',True),('level',-1),('level',2**31),('zhuhun',2),('zhuhun',False)]:
            bad=progress();bad['rows'][101][key]=value;cases.append(bad)
        for key,value in [('level',0),('level',True),('timestamp',-1),('timestamp',2**31)]:
            bad=progress();bad['rows'][101]['zhiliao'][102][key]=value;cases.append(bad)
        cases.extend([{},dict(progress(),unknown=0),dict(progress(),rows={'101':progress()['rows'][101]}),
                      dict(progress(),rows={True:progress()['rows'][101]})])
        bad=progress();bad['rows'][101]['zhanli_add']=1;cases.append(bad)
        for bad in cases:
            with self.subTest(bad=bad),self.assertRaises(ValueError):validate_progress(bad)
        validate_progress(dict(rows={2**31-1:dict(level=2**31-1,zhiliao={2**31-1:
            dict(level=2**31-1,timestamp=2**31-1)},zhuhun=1)},qls_enabled=1,last_toggle=2**31-1))

    def test_native_count_bounds_and_canonical_keys(self):
        row=dict(level=0,zhiliao={},zhuhun=0)
        validate_progress(dict(default_progress(),rows={i:copy.deepcopy(row) for i in range(1,101)}))
        for count in (101,):
            with self.assertRaises(ValueError):validate_progress(dict(default_progress(),rows={i:row for i in range(1,count+1)}))
        bad=progress();bad['rows'][101]['zhiliao']={i:dict(level=1,timestamp=0) for i in range(1,12)}
        with self.assertRaises(ValueError):validate_progress(bad)
        for key in ('01','0','-1','１','2147483648','1.0'):
            bad=encode_progress(progress());bad['rows']={key:bad['rows']['101']}
            with self.assertRaises(ValueError):decode_progress(bad)

    def test_all_native_response_receipts_reconstruct_exact_packets(self):
        cases=[('activate_shenbing',101,build_activate_response(101,error=0)),
          ('activate_zhiliao',102,build_activate_response(102,error=-1,zhiliao=True)),
          ('levelup_shenbing',101,build_shenbing_levelup_response(101,2,error=0)),
          ('levelup_zhiliao',102,build_zhiliao_levelup_response(102,3,123,error=0)),
          ('toggle_qls',1,build_qls_toggle_response(1,456,error=0)),
          ('enable_zhuhun',101,build_zhuhun_response(1,error=0))]
        for action,value,packet in cases:
            entry=receipt(action,value,packet);validate_history({'session:request':entry})
            self.assertEqual(history_packet(entry),packet)

    def test_receipts_reject_unknown_fields_opcode_id_and_bad_wire(self):
        cases=[];good=receipt()
        for key,value in [('command',{'action':'activate_shenbing','value':True}),
                          ('command',{'action':'bogus','value':101}),('result',dict(mid=0x76c4,body=good['result']['body']))]:
            cases.append(dict(good,**{key:value}))
        bad=copy.deepcopy(good);bad['command']['extra']=1;cases.append(bad)
        bad=copy.deepcopy(good);bad['result']['extra']=1;cases.append(bad)
        bad=copy.deepcopy(good);bad['result']['body']='0000000000000066';cases.append(bad)
        for body in ('00','XX'*8,'00000000000000AF'):
            cases.append(dict(good,result=dict(mid=0x76c2,body=body)))
        for bad in cases:
            with self.assertRaises(ValueError):validate_history({'token':bad})
        for token in ('','x'*129,'space token',False):
            with self.assertRaises(ValueError):validate_history({token:good})
        validate_history({str(i):good for i in range(MAX_HISTORY)})
        with self.assertRaises(ValueError):validate_history({str(i):good for i in range(MAX_HISTORY+1)})
        with self.assertRaises(ValueError):result_from_packet(good['command'],history_packet(good)[:-1])


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'test.mall.json'
    def tearDown(self):self.temp.cleanup()
    def store(self,**kwargs):
        return PurchaseStore(self.path,ACTOR,POLICIES,initial_wallets=WALLETS,
             wall_clock=lambda:1000.,mono_clock=lambda:100.,**kwargs)
    def seeded(self):
        s=self.store(initial_items=[NormalItem(100,11,2,0),NormalItem(100,12,3,1,flags=1)],
                     initial_equipped=[EquipmentItem(200,99,0,500,container=1)])
        proposed=copy.deepcopy(s.state)
        proposed.fashion_owned={201:0};proposed.fashion_sets={1:build_set_wire().hex()};proposed.fashion_active=1
        proposed.gm_history={'gm':dict(command={'action':'grant_batch','items':[{'count':3}]},
                            result={'nested':{'values':['large',True,123]},'requires_relogin':False})}
        s._commit(proposed)
        s.purchase(Offer('shop',100,1,'silver',5),1,'shop-receipt')
        return s

    def test_one_commit_consumes_bound_first_and_restores_progress_with_all_features(self):
        s=self.seeded();before=copy.deepcopy(s.state);proposed=copy.deepcopy(s.state)
        s._consume_exchange_items(proposed,100,4)
        proposed.wallets['silver']-=7;proposed.shenbing=progress()
        proposed.shenbing_history['session:sb']=receipt()
        with patch.object(s,'_commit',wraps=s._commit) as commit:s._commit(proposed);self.assertEqual(commit.call_count,1)
        restored=self.store();state=restored.state
        self.assertEqual(state.shenbing,progress());self.assertEqual(state.shenbing_history,{'session:sb':receipt()})
        self.assertEqual(state.items,[NormalItem(100,11,2,0)])
        self.assertEqual(state.wallets,dict(before.wallets,silver=before.wallets['silver']-7))
        for field in ('equipped','fashion_owned','fashion_sets','fashion_active','gm_history','receipts','powers','ready_at'):
            self.assertEqual(getattr(state,field),getattr(before,field))
        self.assertEqual(json.loads(self.path.read_text())['shenbing']['rows']['101']['level'],0)

    def test_ordinary_bag_save_and_purchase_preserve_then_explicit_clear(self):
        s=self.seeded();p=progress();h={'receipt':receipt()}
        s.commit_inventory(s.state.items,s.state.powers,{},shenbing=p,shenbing_history=h)
        p['rows'].clear();h.clear()
        s.commit_inventory(s.state.items,s.state.powers,{})
        s.purchase(Offer('later',100,1,'points',1),1,'later')
        loaded=self.store();self.assertEqual(loaded.state.shenbing,progress())
        self.assertEqual(loaded.state.shenbing_history,{'receipt':receipt()})
        loaded.commit_inventory(loaded.state.items,loaded.state.powers,{},shenbing=default_progress(),shenbing_history={})
        self.assertEqual(self.store().state.shenbing,default_progress());self.assertEqual(self.store().state.shenbing_history,{})

    def test_versions_2_through_6_migrate_without_writes_and_preserve_available_fields(self):
        s=self.seeded();doc=json.loads(self.path.read_text())
        for version in range(2,7):
            with self.subTest(version=version):
                old=copy.deepcopy(doc);old['version']=version;old.pop('shenbing');old.pop('shenbing_history');old.pop('identity')
                old.pop('cultivation',None);old.pop('cultivation_history',None);old.pop('travel',None)
                # These fields were introduced after all versions in this
                # fixture (bags17 and skill books20); omit them from old docs.
                for field in ('installed_bags','bag_expansion_history','skill_books','shenbing_runtime'):old.pop(field,None)
                if version<6:old.pop('gm_history')
                if version<5:old.pop('fashion_sets');old.pop('fashion_active')
                if version<4:old.pop('fashion_owned')
                if version<3:old.pop('equipped')
                self.path.write_text(json.dumps(old));raw=self.path.read_bytes()
                loaded=self.store(initial_equipped=s.state.equipped)
                self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(loaded.state.shenbing,default_progress());self.assertEqual(loaded.state.shenbing_history,{})
                self.assertEqual(loaded.state.skill_books,{})
                self.assertEqual(loaded.state.wallets,s.state.wallets);self.assertEqual(loaded.state.receipts,s.state.receipts)
                self.assertEqual(loaded.state.equipped,s.state.equipped)
                if version>=6:self.assertEqual(loaded.state.gm_history,s.state.gm_history)
                loaded.commit_inventory(loaded.state.items,loaded.state.powers,{})
                self.assertEqual(json.loads(self.path.read_text())['version'],VERSION)

    def test_failed_replace_keeps_file_live_bag_wallet_progress_and_history(self):
        s=self.seeded();before=s.state;raw=self.path.read_bytes();proposed=copy.deepcopy(before)
        s._consume_exchange_items(proposed,100,1);proposed.wallets['points']-=10
        proposed.shenbing=progress();proposed.shenbing_history['new']=receipt()
        with patch('native_purchase_store.os.replace',side_effect=OSError('failed')):
            with self.assertRaises(OSError):s._commit(proposed)
        self.assertIs(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(list(self.path.parent.glob('*.tmp')),[])

    def test_malformed_progress_history_or_duplicate_keys_never_reset_valid_file(self):
        s=self.seeded();s.commit_inventory(s.state.items,s.state.powers,{},shenbing=progress(),shenbing_history={'a':receipt()})
        raw=self.path.read_bytes();before=s.state
        with self.assertRaises(PurchaseError):s.commit_inventory(s.state.items,s.state.powers,{},shenbing={})
        self.assertIs(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
        d=json.loads(raw);d['shenbing']['rows']['0101']=d['shenbing']['rows'].pop('101')
        self.path.write_text(json.dumps(d))
        with self.assertRaises(PurchaseError):self.store()
        self.path.write_bytes(raw.replace(b'"last_toggle": 456',b'"last_toggle": 456, "last_toggle": 0'))
        with self.assertRaises(PurchaseError):self.store()


if __name__=='__main__':unittest.main()
