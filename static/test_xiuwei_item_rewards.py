"""原修为丹：完整条件、批量、余额上限和真实养成消费，均用临时档。"""
from pathlib import Path
from unittest.mock import patch
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_simple_gift_rewards as fixtures
from gift_simple_rules import compile_xiuwei,XIUWEI_LIMIT_SOURCE
from native_items import NormalItem

ROOT=Path(__file__).resolve().parents[1]
AMOUNTS={40102152:500,150020:100000,150021:500000,2500055:500000,18020010:10000,18021000:1000000}


def result(packets):return struct.unpack_from('>i',packets[-1],13)[0]
def balance(packets):return struct.unpack_from('>Q',next(p for p in packets if int.from_bytes(p[4:8],'big')==0xd39),12)[0]


class XiuweiItemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.SimpleRewardsTests.setUpClass();cls.catalog=fixtures.SimpleRewardsTests.catalog
        cls.gifts=fixtures.SimpleRewardsTests.gifts
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        cls.limits=json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())['tables']['xiuwei_limits']
    def setUp(self):
        self.case=fixtures.SimpleRewardsTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
    def test_every_pure_rule_exact_single_batch_maximum_reload_retry_and_d39(self):
        bindings={int(k):r['binding']for k,r in self.audit['item_policies'].items()}
        for tid,amount in AMOUNTS.items():
            row=self.gifts['items'][str(tid)]
            compiled=compile_xiuwei(self.rows[str(tid)],self.catalog.items,bindings,self.limits)
            self.assertEqual(row,compiled);self.assertEqual(row['grants'],[])
            self.assertEqual(row['condition'],self.rows[str(tid)]['condition'])
            for flags in(0,1):
                for batch in(1,3,row['batch_max']):
                    with self.subTest(item=tid,flags=flags,batch=batch):
                        name=f'{tid}-{flags}-{batch}';mall,h=self.case.attach(tid,batch,name=name,flags=flags)
                        packets=h.handle_request(0x3e80,fixtures.request(batch=batch))
                        self.assertEqual(result(packets),0);self.assertEqual(balance(packets),amount*batch)
                        self.assertEqual(mall.store.state.wallets['xiuwei'],amount*batch);self.assertEqual(mall.store.state.items,[])
                        loaded,h2=self.case.attach(tid,batch,name=name,flags=flags)
                        self.assertEqual(loaded.store.state,mall.store.state);saved=loaded.store.path.read_bytes()
                        self.assertEqual(balance(h2.handle_request(0x3e80,fixtures.request(batch=batch))),amount*batch)
                        self.assertEqual(loaded.store.path.read_bytes(),saved)
    def test_exact_complete_batch_capacity_and_original_level_gate(self):
        for tid,amount in AMOUNTS.items():
            row=self.gifts['items'][str(tid)]
            self.assertEqual(row['wallet_capacity_checks'][0]['maximum'],30000000000)
            for over in(0,1):
                with self.subTest(item=tid,over=over):
                    mall,h=self.case.attach(tid,3,name=f'cap-{tid}-{over}')
                    state=copy.deepcopy(mall.store.state);state.wallets['xiuwei']=30000000000-amount*3+over
                    mall.store._commit(state);saved=mall.store.path.read_bytes()
                    reply=h.handle_request(0x3e80,fixtures.request(batch=3))
                    if over:self.assertLess(result(reply),0);self.assertEqual(mall.store.path.read_bytes(),saved)
                    else:self.assertEqual(result(reply),0);self.assertEqual(balance(reply),30000000000)
            mall,h=self.case.attach(tid,1,name=f'level-{tid}');h.role['level']=row['min_level']-1
            mall.persist();saved=mall.store.path.read_bytes();self.assertLess(result(h.handle_request(0x3e80,fixtures.request())),0)
            self.assertEqual(mall.store.path.read_bytes(),saved);h.role['level']=row['min_level']
            self.assertEqual(result(h.handle_request(0x3e80,fixtures.request())),0)
    def test_mixed_effect_mismatched_condition_and_missing_limits_never_compile_partially(self):
        row=self.rows['150021'];bindings={int(k):r['binding']for k,r in self.audit['item_policies'].items()}
        for change in(dict(other_effect=row['other_effect']+';AddGoods(150021,1,true)'),
                       dict(other_effect='ActorAddXiuweiCount(67,500000)'),dict(condition='return HasVIP()'),
                       dict(condition=row['condition'].replace('500000','100000')),
                       dict(condition=row['condition'].replace('*GetItemBatchUseCount()','')),
                       dict(extra_type=1),dict(use_num=0),dict(cost_item=1)):
            with self.subTest(change=change),self.assertRaises(ValueError):
                compile_xiuwei(dict(row,**change),self.catalog.items,bindings,self.limits)
        with self.assertRaises(ValueError):compile_xiuwei(row,self.catalog.items,bindings,self.limits[:-1])
    def test_inverted_original_capacity_check_rejects_mismatch_or_extra_logic(self):
        row=self.rows['40102152'];bindings={int(k):r['binding']for k,r in self.audit['item_policies'].items()}
        for condition in (row['condition'].replace('500','501'),row['condition'].replace('*GetItemBatchUseCount()',''),
                          row['condition'].replace('~=true','==true'),row['condition']+' evil()'):
            with self.subTest(condition=condition),self.assertRaisesRegex(ValueError,'mismatched_xiuwei_condition'):
                compile_xiuwei(dict(row,condition=condition),self.catalog.items,bindings,self.limits)
    def test_currency_only_pill_can_use_full_bag_but_disk_failure_keeps_all_state(self):
        mall,h=self.case.attach(150021,3)
        state=copy.deepcopy(mall.store.state);state.items.extend(NormalItem(2002018,100+i,9999,i)for i in range(32)if i!=7)
        mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            io_failed = h.handle_request(0x3e80,fixtures.request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
        self.assertEqual(result(h.handle_request(0x3e80,fixtures.request())),0)
        self.assertEqual(len(mall.store.state.items),32);self.assertEqual(mall.store.state.wallets['xiuwei'],500000)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id==150021),2)
    def test_pill_balance_can_fund_actual_native_jingmai_upgrade_once(self):
        import cultivation_adapters as adapters
        from native_cultivation import Cultivation
        mall,h=self.case.attach(150021,1)
        self.assertEqual(result(h.handle_request(0x3e80,fixtures.request())),0)
        role=dict(actor_id=fixtures.ACTOR,career=5,level=130)
        engine=Cultivation(mall,role,'xiuwei-consumer',lambda *a,**kw:None,adapters={'jingmai':adapters.adapters()['jingmai']})
        body=struct.pack('>BBBBH',0,3,0,0,0)
        packet=struct.pack('>IIIIQI',28+len(body),0x458c,0,1,fixtures.ACTOR,0x458c)+body
        reply=engine.handle_request(0x458c,packet)
        upgrade=next(p for p in reply if int.from_bytes(p[4:8],'big')==0x458d)
        self.assertEqual(struct.unpack_from('>i',upgrade,12)[0],0)
        self.assertEqual(mall.store.state.wallets['xiuwei'],499999);self.assertEqual(balance(reply),499999)
        self.assertEqual(mall.store.state.cultivation['jingmai']['nodes'],[dict(channel=3,position=0,level=1)])
        saved=mall.store.path.read_bytes();engine.handle_request(0x458c,packet)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        loaded,_=self.case.attach(150021,1);self.assertEqual(loaded.store.state.cultivation,mall.store.state.cultivation)
        self.assertEqual(loaded.store.state.wallets['xiuwei'],499999)
    def test_complete_reported_role_copy_preserves_104_slots_bags_and_other_progress(self):
        (self.case.root/'full.mall.json').write_bytes((ROOT/'static/items/reported_discard_input_20261111.json').read_bytes())
        mall,h=self.case.attach(150021,1,name='full');state=copy.deepcopy(mall.store.state)
        used={(i.container,i.position)for i in state.items};slot=next(i for i in range(state.bag_slots)if(2,i)not in used)
        state.items.append(NormalItem(150021,state.next_guid,3,slot,flags=1));state.next_guid+=1
        mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state)
        reply=h.handle_request(0x3e80,fixtures.request(batch=3,slot=slot));self.assertEqual(result(reply),0)
        after=copy.deepcopy(mall.store.state)
        self.assertEqual(after.bag_slots,104);self.assertEqual(after.installed_bags,before.installed_bags)
        self.assertEqual(after.wallets['xiuwei'],before.wallets.get('xiuwei',0)+1500000)
        self.assertEqual(len(after.receipts),len(before.receipts)+1)
        self.assertEqual(after.gift_ready_at,{150021:100.2})
        after.gift_ready_at=before.gift_ready_at
        after.items=before.items;after.wallets=before.wallets;after.receipts=before.receipts
        self.assertEqual(after,before)
    def test_coordinator_routes_pill_use_and_native_jingmai_spending(self):
        import test_career_session_integration as career
        from gm_core import execute
        case=career.CareerSessionTests();case.setUp()
        try:
            role=dict(case.session.roles.roles[0],level=130)
            career.save_roles(case.root/'offline_roles.json',[role])
            case.session=case.fresh();case.login(case.session);case.select(case.session,role)
            self.assertEqual(case.session.gifts.role['level'],130)
            mall=case.session.active[2];actor=role['actor_id']
            execute(mall,dict(action='grant',template_id=150021,count=1,bound=1),'c'*32)
            pill=next(i for i in mall.store.state.items if i.template_id==150021)
            packet=bytearray(fixtures.request(slot=pill.position));packet[16:24]=actor.to_bytes(8,'big')
            before=mall.store.state.wallets.get('xiuwei',0)
            reply=case.session.handle_request(0x3e80,bytes(packet))
            self.assertEqual(result(reply),0);self.assertEqual(balance(reply),before+500000)
            request=bytearray(career.request(0x458c,struct.pack('>BBBBH',0,3,0,0,0)))
            request[16:24]=actor.to_bytes(8,'big');request=bytes(request)
            reply=case.session.handle_request(0x458c,request)
            upgrade=next(p for p in reply if career.op(p)==0x458d)
            self.assertEqual(struct.unpack_from('>i',upgrade,12)[0],0)
            self.assertEqual(balance(reply),before+499999)
            self.assertEqual(mall.store.state.cultivation['jingmai']['nodes'],[dict(channel=3,position=0,level=1)])
            saved=mall.store.path.read_bytes();case.session.handle_request(0x458c,request)
            self.assertEqual(mall.store.path.read_bytes(),saved)
        finally:case.tearDown()


if __name__=='__main__':unittest.main()
