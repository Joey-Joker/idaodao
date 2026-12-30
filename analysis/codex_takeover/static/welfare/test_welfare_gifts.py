from pathlib import Path
from types import SimpleNamespace as NS
from dataclasses import replace
import copy,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from gift_catalog import load_catalog
from gift_cached_random_rules import draw_cached
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
ACTOR=281475032260659
def request(seq=1,slot=7,batch=1):
    body=struct.pack('>BBHBIHHHi',3,2,slot,0,0,batch,0,0,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,seq,ACTOR,0x3e80)+body
class GiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.mall_catalog=MallCatalog();cls.catalog=load_catalog()
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def attach(self,tid=1002371,rows=None,level=150):
        rows=[NormalItem(tid,5,1,7,flags=1)]if rows is None else rows
        owner=NS(actor=ACTOR,save_path=self.root/'role.json',bag=NS(items={(2,x.position):x for x in rows},effect_handler=NS(powers={0:(280,280),1:(500,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
        mall=Mall(owner,'test',lambda*a,**k:None,catalog=self.mall_catalog)
        h=Gifts(mall,dict(actor_id=ACTOR,career=5,level=level),'welfare-test',lambda*a,**k:None,catalog=self.catalog,clock=lambda:100.,randbelow=lambda n:0)
        return mall,h
    def test_all_weight_intervals_and_optional_group_boundaries(self):
        rule=self.catalog['items']['1002371'];groups=rule['cached_pools'][0]['groups']
        self.assertEqual([g['total_weight']for g in groups],[125,1,1007])
        for group in groups:
            start=0
            for choice in group['choices']:
                one=copy.deepcopy(rule);one['cached_pools'][0]['groups']=[dict(group,probability=dict(numerator=1,denominator=1))]
                for ticket in {start,start+choice['weight']-1}:
                    grants,_=draw_cached(one,lambda n:ticket);self.assertEqual(grants,[(g,1)for g in choice['grants']])
                start+=choice['weight']
            if group['probability']['numerator']<group['probability']['denominator']:
                one=copy.deepcopy(rule);one['cached_pools'][0]['groups']=[group]
                grants,_=draw_cached(one,lambda n:group['probability']['numerator']);self.assertEqual(grants,[])
    def test_box_commits_all_grants_binds_reloads_and_replays_without_redraw(self):
        mall,h=self.attach();reply=h.handle_request(0x3e80,request());self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
        self.assertEqual({x.template_id for x in mall.store.state.items},{18021000,2490057,1801195})
        self.assertTrue(all(x.flags==1 and x.count==1 for x in mall.store.state.items))
        saved=mall.store.path.read_bytes();loaded,h2=self.attach();h2.randbelow=lambda n:self.fail('retry must not draw')
        h2.handle_request(0x3e80,request());self.assertEqual(saved,loaded.store.path.read_bytes())
    def test_original_three_free_slot_condition_and_save_failure(self):
        rows=[NormalItem(2002018,100+i,9999,i)for i in range(30)if i!=7]+[NormalItem(1002371,5,1,7,flags=1)]
        mall,h=self.attach(rows=rows);mall.persist();saved=mall.store.path.read_bytes()
        reply=h.handle_request(0x3e80,request());self.assertLess(struct.unpack_from('>i',reply[-1],13)[0],0);self.assertEqual(saved,mall.store.path.read_bytes())
        mall.store.path.unlink();mall,h=self.attach();mall.persist();saved=mall.store.path.read_bytes()
        with patch.object(mall.store,'_commit',side_effect=OSError('disk failed')):
            with self.assertRaises(OSError):h.handle_request(0x3e80,request())
        self.assertEqual(saved,mall.store.path.read_bytes());self.assertEqual(mall.store.state.items[0].template_id,1002371)
    def test_level_point_items_and_xiuwei_item_capacity_sync(self):
        for tid,amount in((1002372,20000),(1002373,30000),(1002374,50000),(1002375,50000),(1002376,50000),(18021000,1000000)):
            self.root.joinpath('role.json.mall.json').unlink(missing_ok=True)
            mall,h=self.attach(tid);key='xiuwei'if tid==18021000 else'bound_points';before=mall.store.state.wallets.get(key,0)
            reply=h.handle_request(0x3e80,request());self.assertEqual(mall.store.state.wallets[key],before+amount)
            if tid==18021000:self.assertIn(0xd39,[int.from_bytes(p[4:8],'big')for p in reply])
            saved=mall.store.path.read_bytes();h.handle_request(0x3e80,request());self.assertEqual(saved,mall.store.path.read_bytes())
            mall.store.path.unlink()
        mall,h=self.attach(18021000);mall.store.state.wallets['xiuwei']=30000000000;mall.persist();saved=mall.store.path.read_bytes()
        reply=h.handle_request(0x3e80,request());self.assertLess(struct.unpack_from('>i',reply[-1],13)[0],0);self.assertEqual(saved,mall.store.path.read_bytes())
    def test_signin_six_level_boundaries_and_random_silver_transaction(self):
        for level,pool in((1,9310),(40,9310),(41,9311),(50,9311),(51,9312),(60,9312),(61,9313),(70,9313),(71,9314),(79,9314),(80,9315),(150,9315),(200,9315)):
            with self.subTest(level=level):
                mall,h=self.attach(1002392,level=level);before=mall.store.state.wallets.get('bound_silver',0)
                rule=next(v['rule']for v in self.catalog['items']['1002392']['level_variants']if v['min_level']<=level<=v['max_level'])
                self.assertEqual(rule['cached_pools'][0]['pool_id'],pool)
                reply=h.handle_request(0x3e80,request());self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
                self.assertEqual(mall.store.state.wallets['bound_silver'],before+1000000)
                self.assertEqual(len(mall.store.state.items),3);self.assertNotIn(1002392,{x.template_id for x in mall.store.state.items})
                self.assertTrue(all(x.flags==1 for x in mall.store.state.items))
                saved=mall.store.path.read_bytes();h.randbelow=lambda n:self.fail('签到礼重送不可重新抽奖');h.handle_request(0x3e80,request());self.assertEqual(saved,mall.store.path.read_bytes())
                mall.store.path.unlink()
    def test_signin_all_currency_intervals_and_original_capacity_preconditions(self):
        rule=copy.deepcopy(self.catalog['items']['1002392']);rule['cached_pools'][0]['groups']=[rule['cached_pools'][0]['groups'][-1]]
        for start,end,amount in((0,64,1000000),(65,84,1500000),(85,94,2000000),(95,99,3000000)):
            for ticket in(start,end):
                planned,trace,wallets=draw_cached(rule,lambda n:ticket,include_wallets=True)
                self.assertEqual(planned,[]);self.assertEqual(wallets,[dict(currency='bound_silver',count=amount)])
        rows=[NormalItem(2002018,100+i,9999,i)for i in range(27)if i!=7]+[NormalItem(1002392,5,1,7,flags=1)]
        mall,h=self.attach(rows=rows);mall.persist();saved=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0);self.assertEqual(saved,mall.store.path.read_bytes())
        mall.store.path.unlink();mall,h=self.attach(1002392);mall.store.state.wallets['bound_silver']=500000000000-2999999;mall.persist();saved=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0);self.assertEqual(saved,mall.store.path.read_bytes())
    def test_actual_failed_signin_request_in_original_extended_bag(self):
        mall,h=self.attach(1002392);proposed=copy.deepcopy(mall.store.state)
        from native_bag_expansion import catalog as bag_catalog
        bag=next(r['id']for r in bag_catalog().values()if r['supported']and r['capacity']==40)
        proposed.installed_bags=[NormalItem(bag,900,1,0,container=3,flags=1)]
        proposed.bag_slots=72;proposed.items=[replace(proposed.items[0],position=67)]
        mall.store._commit(proposed);mall._restore();before=mall.store.state.wallets.get('bound_silver',0)
        actual=bytes.fromhex('0000002f00003e800000000000000a6c00010000034fa03300003e8003020043000000000000010000000000000000')
        self.assertEqual(mall.items.bag.items[(2,67)].template_id,1002392)
        reply=h.handle_request(0x3e80,actual);self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
        self.assertEqual(mall.store.state.wallets['bound_silver'],before+1000000)
        self.assertNotIn(1002392,{x.template_id for x in mall.store.state.items})
if __name__=='__main__':unittest.main()
