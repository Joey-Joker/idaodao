"""青梅令礼包实际事务、原始上限、38类快照与原角色临时副本。"""
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
import copy,hashlib,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_inventory_store
import test_simple_gift_rewards as base
from native_items import NormalItem
from gift_simple_rules import qingmei_capacity
from money_protocol import build_money_sync
from native_market import Market
from native_purchase_store import PurchaseError

ROOT=Path(__file__).resolve().parents[1]


def error(reply):return struct.unpack_from('>i',reply[-1],13)[0]


def market_request(action,shelf=7111,sequence=100):
    body=struct.pack('>BQI',1,0,6001)if action==1 else struct.pack('>BQIiI',2,0,6001,shelf,1)
    return struct.pack('>IIQQI',28+len(body),0x37de,sequence,base.ACTOR,0x37de)+body


def market_error(reply):
    packet=next(p for p in reversed(reply)if int.from_bytes(p[4:8],'big')==0x37dd and p[12]==2)
    return int.from_bytes(packet[-4:],'big',signed=True)


class QingmeiGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):base.SimpleRewardsTests.setUpClass()
    def setUp(self):
        self.case=base.SimpleRewardsTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
    def test_original_currency15_source_and_all_200_caps_and_exact_new_rule_scope(self):
        audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        cap=qingmei_capacity(audit['money_limits'])
        self.assertEqual((cap['currency'],cap['maximum'],cap['min_level'],cap['max_level']),('qingmei_tokens',1000000,1,200))
        self.assertTrue(all(struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0xc8)[0]==1000000 for r in audit['money_limits']))
        before=set(json.loads((ROOT/'static/mall/gift_catalog_before_money15_20261112.json').read_bytes())['items'])
        self.assertTrue({'1090168','2490736','2220447','1084301','1084302','1084304','1084305','2490019'}
            <=set(self.case.gifts['items'])-before)
        added_qingmei={key for key,row in self.case.gifts['items'].items()if key not in before
            and any(grant['currency']=='qingmei_tokens'for grant in row.get('wallet_grants',[]))}
        self.assertEqual(added_qingmei,{'1090168','2490736','2220447','1801511','1801545'})
        row=self.case.gifts['items']['1090168']
        self.assertEqual(row['script'],'LuaAddActorMoney(15,500)')
        self.assertEqual(row['wallet_capacity_checks'],[cap])
        broken=copy.deepcopy(audit['money_limits']);broken.pop()
        with self.assertRaises(ValueError):qingmei_capacity(broken)
    def test_currency_consumption_wire15_preserves_all_other_balances_metadata_and_cold_retry(self):
        mall,h=self.case.attach(1090168,3);state=copy.deepcopy(mall.store.state)
        state.wallets.update(qingmei_tokens=123,shenbing_soul=555,langwen_smelt_points=777)
        mall.store._commit(state);mall._restore()
        mall.money_template=build_money_sync(base.ACTOR,range(100,138),negative=range(38),
            weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],
            accumulated=[(i,i+10,i+20,i+30,i+40)for i in range(38)])
        before=mall.money();saved=mall.store.path.read_bytes()
        self.assertLess(error(h.handle_request(0x3e80,base.request(3))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        reply=h.handle_request(0x3e80,base.request());self.assertEqual(error(reply),0)
        wire=next(p for p in reply if int.from_bytes(p[4:8],'big')==0x6cd)
        expected=bytearray(before);struct.pack_into('>Q',expected,20+15*8,623)
        self.assertEqual(wire,expected);self.assertEqual(mall.store.state.wallets['qingmei_tokens'],623)
        cold,h2=self.case.attach(1090168,3);saved=cold.store.path.read_bytes()
        self.assertEqual(cold.store.state,mall.store.state)
        self.assertEqual(error(h2.handle_request(0x3e80,base.request())),0)
        self.assertEqual(cold.store.path.read_bytes(),saved)
    def test_all_99_weighted_opens_charge_boxes_once_and_deliver_5940_qingmei_plus_99_rewards(self):
        mall,h=self.case.attach(2220447,99);h.randbelow=lambda n:0
        rule=self.case.gifts['items']['2220447'];first=rule['weighted_draws'][0]['choices'][0]
        reply=h.handle_request(0x3e80,base.request(99));self.assertEqual(error(reply),0)
        self.assertEqual(mall.store.state.wallets['qingmei_tokens'],5940)
        expected={g['template_id']:99*g['count']for g in first['grants']}
        actual={}
        for item in mall.store.state.items:actual[item.template_id]=actual.get(item.template_id,0)+item.count
        self.assertEqual(actual,expected)
        saved=mall.store.path.read_bytes();h.randbelow=lambda n:self.fail('committed retry must not redraw')
        self.assertEqual(error(h.handle_request(0x3e80,base.request(99))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
    def test_exact_original_cap_succeeds_over_cap_and_failed_disk_keep_all_rewards_uncommitted(self):
        for extra in(0,1):
            mall,h=self.case.attach(2220447,3,name=f'cap-{extra}');h.randbelow=lambda n:0
            state=copy.deepcopy(mall.store.state);state.wallets['qingmei_tokens']=1000000-180+extra
            mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes()
            reply=h.handle_request(0x3e80,base.request(3))
            if extra:self.assertLess(error(reply),0);self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
            else:self.assertEqual(error(reply),0);self.assertEqual(mall.store.state.wallets['qingmei_tokens'],1000000)
        mall,h=self.case.attach(2220447,2,name='disk');mall.persist();h.randbelow=lambda n:0
        saved=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('test disk failure')):
            io_failed = h.handle_request(0x3e80,base.request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
        self.assertEqual(error(h.handle_request(0x3e80,base.request())),0)
        self.assertEqual(mall.store.state.wallets['qingmei_tokens'],60)
    def test_current_104_slot_role_copy_preserves_other_progress_and_original_file(self):
        writes=self.enterContext(patch('native_purchase_store.legacy.atomic_replace',wraps=native_inventory_store.atomic_replace))
        original=ROOT/'role_inventory_281475032260659.mall.json';raw=original.read_bytes()
        (self.case.root/'full.mall.json').write_bytes(raw)
        mall,h=self.case.attach(2220447,1,name='full');state=copy.deepcopy(mall.store.state)
        used={i.position for i in state.items};slot=next(s for s in range(104)if s not in used)
        state.items.append(NormalItem(2220447,state.next_guid,1,slot,flags=1));state.next_guid+=1
        mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state);h.randbelow=lambda n:0
        self.assertEqual(error(h.handle_request(0x3e80,base.request(slot=slot))),0)
        cold,_=self.case.attach(2220447,1,name='full');after=cold.store.state
        self.assertEqual((after.bag_slots,len(after.installed_bags)),(104,4))
        self.assertEqual(after.wallets['qingmei_tokens'],before.wallets.get('qingmei_tokens',0)+60)
        self.assertEqual(after.gift_ready_at,{**before.gift_ready_at,2220447:self.case.now+self.case.gifts['items']['2220447']['cooldown_ms']/1000})
        for key,value in asdict(before).items():
            if key not in('items','wallets','receipts','next_guid','gift_ready_at'):self.assertEqual(asdict(after)[key],value,key)
        self.assertEqual({k:v for k,v in after.wallets.items()if k!='qingmei_tokens'},
                         {k:v for k,v in before.wallets.items()if k!='qingmei_tokens'})
        old={i.guid:asdict(i)for i in before.items if i.template_id!=2220447}
        self.assertEqual({i.guid:asdict(i)for i in after.items if i.guid in old},old)
        # 游戏可同时正常保存角色；只约束本测试的所有库存写入都在临时目录。
        self.assertTrue(writes.call_args_list)
        self.assertTrue(all(Path(c.args[1]).resolve().is_relative_to(self.case.root.resolve())for c in writes.call_args_list))
    def test_coordinator_original_use_packet_adds_same_wallet_and_keeps_unrelated_money(self):
        import test_career_session_integration as integration
        from gm_core import execute
        from native_role_store import save_roles
        case=integration.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        role=case.session.roles.roles[0];role['level']=130
        save_roles(case.session.roles.store,case.session.roles.roles);case.select(case.session,role)
        mall=case.session.active[2];execute(mall,dict(action='grant',template_id=2220447,count=3,bound=1),'a'*32)
        source=next(i for i in mall.store.state.items if i.template_id==2220447)
        before=copy.deepcopy(mall.store.state.wallets)
        body=struct.pack('>BBHBIHHHi',3,2,source.position,0,0,3,0,0,77)
        packet=struct.pack('>IIIIQI',28+len(body),0x3e80,0,1,role['actor_id'],0x3e80)+body
        reply=case.session.handle_request(0x3e80,packet);self.assertEqual(error(reply),0)
        self.assertEqual(mall.store.state.wallets['qingmei_tokens'],before.get('qingmei_tokens',0)+180)
        self.assertEqual({k:v for k,v in mall.store.state.wallets.items()if k!='qingmei_tokens'},before)
        # The same original37DE shop/buy route spends the newly granted money.
        toys=sum(i.count for i in mall.store.state.items if i.template_id==1090113)
        for action in(1,2):
            body=struct.pack('>BQI',1,0,6001)if action==1 else struct.pack('>BQIiI',2,0,6001,7111,1)
            packet=struct.pack('>IIQQI',28+len(body),0x37de,100+action,role['actor_id'],0x37de)+body
            reply=case.session.handle_request(0x37de,packet)
        self.assertEqual(market_error(reply),0)
        self.assertEqual(mall.store.state.wallets['qingmei_tokens'],before.get('qingmei_tokens',0)+130)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==1090113),toys+1)
    def test_qingmei_shop_original_level31_fixed_price_and_committed_retry_after_level_change(self):
        mall,h=self.case.attach(2220447,1);h.randbelow=lambda n:0
        self.assertEqual(error(h.handle_request(0x3e80,base.request())),0)
        role=dict(level=30);market=Market(mall,'shop',lambda *a,**kw:None,role=role)
        self.assertTrue(set(market.catalog['shops']['6001']['shelf_ids'])<=set(market.offers))
        offer=market.offers[7111];self.assertEqual((offer.template_id,offer.unit_price,offer.currency),(1090113,50,'qingmei_tokens'))
        market.handle_request(0x37de,market_request(1));before=mall.store.path.read_bytes()
        self.assertLess(market_error(market.handle_request(0x37de,market_request(2))),0)
        self.assertEqual(mall.store.path.read_bytes(),before)
        role['level']=31;reply=market.handle_request(0x37de,market_request(2));self.assertEqual(market_error(reply),0)
        self.assertEqual(mall.store.state.wallets['qingmei_tokens'],10)
        saved=mall.store.path.read_bytes();role['level']=30
        self.assertEqual(market_error(market.handle_request(0x37de,market_request(2))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertLess(market_error(market.handle_request(0x37de,market_request(2,sequence=101))),0)
    def test_qingmei_shop_missing_role_money_full_bag_and_disk_failure_do_not_charge(self):
        for kind in('missing_role','money','full','disk'):
            mall,_=self.case.attach(2220447,1,name=kind);state=copy.deepcopy(mall.store.state)
            state.wallets['qingmei_tokens']=49 if kind=='money'else 60
            if kind=='full':
                for slot in range(32):
                    if slot==7:continue
                    state.items.append(NormalItem(2002018,state.next_guid,9999,slot));state.next_guid+=1
            mall.store._commit(state);mall._restore()
            market=Market(mall,'shop',lambda *a,**kw:None,role=None if kind=='missing_role'else dict(level=31))
            market.handle_request(0x37de,market_request(1));before=mall.store.path.read_bytes()
            if kind=='disk':
                with patch('native_purchase_store.os.replace',side_effect=OSError('test disk failure')):
                    with self.assertRaises(OSError):market.handle_request(0x37de,market_request(2))
            else:self.assertLess(market_error(market.handle_request(0x37de,market_request(2))),0)
            self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)
    def test_qingmei_condition_parser_never_discards_other_original_requirements(self):
        mall,_=self.case.attach(2220447,1);market=Market(mall,'shop',lambda *a,**kw:None,role=dict(level=200))
        original=market.catalog['shelves']['7111']
        for field,value in(('buy_condition',original['source']['buy_condition']+';return HasVIP()'),('shop_ids',[6002])):
            row=copy.deepcopy(original);row['source'][field]=value
            with self.assertRaises(PurchaseError):market.quote(row)
        row=copy.deepcopy(original);row['condition_blockers'].append('show_condition')
        with self.assertRaises(PurchaseError):market.quote(row)


if __name__=='__main__':unittest.main()
