"""原5种性别礼包的完整分支、真实临时事务、绑定及失败回滚。"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,json,struct,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog,reward_grants
from gift_gender_rules import compile_gender,branch_scripts
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog

ROOT=Path(__file__).resolve().parents[1];ACTOR=281475032260659
EXPECTED={
    2490113:([6007104],[6007105],[6007105]),
    2490156:([6000278,6000279,6000280,6000281,20162013,6007145],
             [6000278,6000279,6000280,6000281,20162013,6007146],
             [6000278,6000279,6000280,6000281,20162013,6007146]),
    2490157:([6000278,6000279,6000280,6000281,20162013,6007145],
             [6000278,6000279,6000280,6000281,20162013,6007146],
             [6000278,6000279,6000280,6000281,20162013,6007146]),
    2490623:([6100454,6100455,6100456,6100457,6100716],
             [6100454,6100455,6100456,6100457,6100717],
             [6100454,6100455,6100456,6100457,6100717]),
    2490804:([7101083],[7101081],[7101081]),
}

def request(tick=1,batch=1):
    body=struct.pack('>BBHBIHHHi',3,2,7,0,0,batch,0,0,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,ACTOR,0x3e80)+body
def error(packets):return struct.unpack_from('>i',packets[-1],13)[0]

class GenderGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=MallCatalog();cls.gifts=load_catalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['item_policies']
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
    def attach(self,tid,gender,flags=0,name='role'):
        owner=NS(actor=ACTOR,save_path=self.folder/(name+'.json'),
            bag=NS(items={(2,7):NormalItem(tid,5,1,7,flags=flags)},effect_handler=NS(
                powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),
            transfers=NS(stack_limits={}))
        mall=Mall(owner,'test',lambda *a,**kw:None,catalog=self.catalog)
        role=dict(actor_id=ACTOR,career=5,level=200,model=struct.pack('>I',gender).hex())
        return mall,Gifts(mall,role,'test',lambda *a,**kw:None,catalog=self.gifts,clock=lambda:100.)
    def test_five_original_scripts_cover_all_three_exact_branches_and_targets(self):
        rules={int(k):r for k,r in self.gifts['items'].items()if r.get('mode')=='native_gender'}
        self.assertTrue(set(EXPECTED) <= rules.keys())
        for tid,matrix in EXPECTED.items():
            row=rules[tid]
            self.assertEqual(row['script'],self.rows[str(tid)]['other_effect'])
            self.assertEqual(set(row['gender_grants']),{0,1,2})
            for gender,ids in enumerate(matrix):
                self.assertEqual([g['template_id']for g in row['gender_grants'][gender]],ids)
                self.assertTrue(all(g['count']==1 for g in row['gender_grants'][gender]))
            self.assertEqual({g['template_id']for g in reward_grants(row)},{i for ids in matrix for i in ids})
    def test_all_branches_both_source_binding_flags_commit_reload_and_replay(self):
        for tid,matrix in EXPECTED.items():
            for gender,ids in enumerate(matrix):
                for flags in(0,1):
                    with self.subTest(item=tid,gender=gender,flags=flags):
                        name=f'{tid}-{gender}-{flags}';mall,h=self.attach(tid,gender,flags,name)
                        self.assertEqual(error(h.handle_request(0x3e80,request())),0)
                        self.assertEqual(Counter(i.template_id for i in mall.store.state.items),Counter(ids))
                        rule=self.gifts['items'][str(tid)]
                        for grant in rule['gender_grants'][gender]:
                            bound=grant['bound']
                            if bound is None:bound=flags==1 or rule['binding']in(1,2)
                            expected=int(bool(bound)or self.policies[str(grant['template_id'])]['binding']==2)
                            self.assertEqual(next(i.flags for i in mall.store.state.items if i.template_id==grant['template_id']),expected)
                        loaded,h2=self.attach(tid,gender,flags,name)
                        self.assertEqual(loaded.store.state.items,mall.store.state.items)
                        saved=loaded.store.path.read_bytes()
                        self.assertEqual(error(h2.handle_request(0x3e80,request())),0)
                        self.assertEqual(loaded.store.path.read_bytes(),saved)
    def test_hidden_unknown_effect_missing_branch_and_trailing_code_are_rejected(self):
        row=self.rows['2490804']
        scripts=('if ActorGenderIsMatching(0) then AddGoods(7101083,1) else evil() end',
                 row['other_effect']+';LuaAddActorMoney(1,1)',
                 'if ActorGenderIsMatching(0) then AddGoods(7101083,1)',
                 'if ActorGenderIsMatching(0) then AddGoods(7101083,1) end',
                 'if ActorGenderIsMatching(3) then AddGoods(7101083,1) else AddGoods(7101081,1) end',
                 row['other_effect']+' end')
        for script in scripts:
            with self.subTest(script=script),self.assertRaises(ValueError):
                compile_gender(dict(row,other_effect=script),self.catalog.items,self.policies)
    def test_expiry_conditions_and_material_costs_are_not_ignored(self):
        row=self.rows['2490804'];policy=copy.deepcopy(self.policies)
        policy['7101083']['expire_duration']=86400
        with self.assertRaisesRegex(ValueError,'lifetime_or_limit'):compile_gender(row,self.catalog.items,policy)
        for change in(dict(condition='return HasVIP()'),dict(cost_item=1),dict(other_batch_effect='extra()')):
            with self.assertRaises(ValueError):compile_gender(dict(row,**change),self.catalog.items,self.policies)
    def test_full_bag_invalid_gender_and_batch_retain_source(self):
        mall,h=self.attach(2490156,0);mall.persist();saved=mall.store.path.read_bytes()
        self.assertLess(error(h.handle_request(0x3e80,request(batch=2))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        h.role=dict(h.role,model='00000003')
        self.assertLess(error(h.handle_request(0x3e80,request())),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        h.role=dict(h.role,model='00000000')
        for pos in range(32):
            if pos!=7:mall.items.bag.items[(2,pos)]=NormalItem(2002018,100+pos,9999,pos)
        mall.persist();saved=mall.store.path.read_bytes()
        self.assertLess(error(h.handle_request(0x3e80,request())),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_disk_failure_does_not_consume_box_or_deliver_partial_outfit(self):
        mall,h=self.attach(2490157,2);mall.persist();saved=mall.store.path.read_bytes()
        before=copy.deepcopy(mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            io_failed = h.handle_request(0x3e80,request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(mall.store.state,before)
        self.assertEqual(mall.items.bag.items[(2,7)].template_id,2490157)

if __name__=='__main__':unittest.main()
