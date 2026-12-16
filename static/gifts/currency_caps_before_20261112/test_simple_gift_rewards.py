"""商城固定物品与货币：真实目录、批量、重送和原子失败。"""
import copy,json,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog
from gift_simple_rules import compile_simple
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,PurchaseStore

ACTOR=281475032260659

def request(batch=1,tick=1,slot=7):
    body=struct.pack('>BBHBIHHHi',3,2,slot,0,0,batch,0,0,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,ACTOR,0x3e80)+body

class SimpleRewardsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog();cls.gifts=load_catalog()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.now=100.
    def attach(self,tid,count=4,name='role',flags=1):
        effect=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.now)
        owner=NS(actor=ACTOR,save_path=self.root/(name+'.json'),
                 bag=NS(items={(2,7):NormalItem(tid,5,count,7,flags=flags)},effect_handler=effect),
                 transfers=NS(stack_limits={}))
        factory=lambda *a,**kw:PurchaseStore(*a,**kw,wall_clock=lambda:1700000000.+self.now)
        with patch('native_mall.PurchaseStore',side_effect=factory):
            mall=Mall(owner,'test',lambda *a,**kw:None,catalog=self.catalog)
        return mall,Gifts(mall,dict(actor_id=ACTOR,career=5,level=200),'test',lambda *a,**kw:None,
                          catalog=self.gifts,clock=lambda:self.now)
    def test_every_new_rule_commits_exact_rewards_reload_and_retry(self):
        rules=[r for r in self.gifts['items'].values()if r.get('mode')=='native_simple_rewards']
        self.assertGreaterEqual(len(rules),129)
        self.assertTrue({1001653,1001806,1001808,2460222}<={r['id']for r in rules})
        self.assertIn(2490013,{r['id']for r in rules})
        for row in rules:
            with self.subTest(item=row['id']):
                count=min(4,self.catalog.policies[row['id']].stack_limit)
                batch=min(3,row['batch_max'],count);mall,h=self.attach(row['id'],count,name=str(row['id']))
                initial_wallets=dict(mall.store.state.wallets)
                packet=request(batch);replies=h.handle_request(0x3e80,packet)
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0)
                expected={row['id']:count-batch}
                for g in row['grants']:expected[g['template_id']]=expected.get(g['template_id'],0)+g['count']*batch
                expected={k:v for k,v in expected.items()if v}
                loaded,_=self.attach(row['id'],count,name=str(row['id']))
                actual={}
                for item in loaded.store.state.items:actual[item.template_id]=actual.get(item.template_id,0)+getattr(item,'count',1)
                self.assertEqual(actual,expected)
                for grant in row['wallet_grants']:
                    expected_money=initial_wallets.get(grant['currency'],0)+sum(g['count']*batch for g in row['wallet_grants']if g['currency']==grant['currency'])
                    self.assertEqual(loaded.store.state.wallets[grant['currency']],expected_money)
                    if grant['currency']=='xiuwei':
                        wire=next(p for p in replies if int.from_bytes(p[4:8],'big')==0xd39)
                        self.assertEqual(struct.unpack_from('>Q',wire,12)[0],expected_money)
                    else:
                        wire=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x6cd)
                        index={'silver':0,'bound_silver':1,'bound_points':2,'shenbing_soul':13,'qingmei_tokens':15,'langwen_smelt_points':19}[grant['currency']]
                        self.assertEqual(struct.unpack_from('>Q',wire,20+index*8)[0],expected_money)
                before=mall.store.path.read_bytes()
                retry=h.handle_request(0x3e80,packet)
                self.assertEqual(mall.store.path.read_bytes(),before)
                if any(g['currency']=='xiuwei'for g in row['wallet_grants']):
                    wire=next(p for p in retry if int.from_bytes(p[4:8],'big')==0xd39)
                    self.assertEqual(struct.unpack_from('>Q',wire,12)[0],mall.store.state.wallets['xiuwei'])
    def test_nine_recovered_boxes_keep_original_unbound_reward_semantics(self):
        ids=(1801439,1801646,2490862,2490273,3000127,2490255,2490670,2490241,2490669)
        for tid in ids:
            with self.subTest(item=tid):
                rule=self.gifts['items'][str(tid)]
                self.assertEqual(rule['binding'],0)
                mall,h=self.attach(tid,1,name=str(tid),flags=0)
                replies=h.handle_request(0x3e80,request())
                self.assertEqual(struct.unpack_from('>i',replies[-1],13)[0],0)
                expected={g['template_id']:int(g['binding']==2)for g in rule['grants']}
                self.assertEqual({i.template_id:i.flags for i in mall.store.state.items},expected)
                loaded,_=self.attach(tid,1,name=str(tid),flags=0)
                self.assertEqual({i.template_id:i.flags for i in loaded.store.state.items},expected)
    def test_original_money19_grants_sync_exact_slot_and_preserve_other_money_metadata(self):
        from money_protocol import build_money_sync
        for tid,amount in((1001653,300),(1001806,1000),(1001808,100),(2460222,500)):
            for flags in(0,1):
                with self.subTest(item=tid,source_flags=flags):
                    name=f'money19-{tid}-{flags}';mall,h=self.attach(tid,1,name=name,flags=flags)
                    proposed=copy.deepcopy(mall.store.state);proposed.wallets['langwen_smelt_points']=17
                    mall.store._commit(proposed)
                    mall.money_template=build_money_sync(ACTOR,list(range(38)),negative=list(range(100,138)),
                        weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],
                        accumulated=[(i,i+6,i+7,i+8,i+9)for i in range(38)])
                    expected=bytearray(mall.money());struct.pack_into('>Q',expected,20+19*8,17+amount)
                    bound=sum(g['count']for g in self.gifts['items'][str(tid)]['wallet_grants']if g['currency']=='bound_silver')
                    if bound:struct.pack_into('>Q',expected,20+8,bound)
                    result=h.handle_request(0x3e80,request())
                    self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                    self.assertEqual(next(p for p in result if int.from_bytes(p[4:8],'big')==0x6cd),bytes(expected))
                    loaded,h2=self.attach(tid,1,name=name,flags=flags)
                    self.assertEqual(loaded.store.state.wallets['langwen_smelt_points'],17+amount)
                    before=loaded.store.path.read_bytes();self.assertEqual(struct.unpack_from('>i',h2.handle_request(0x3e80,request())[-1],13)[0],0)
                    self.assertEqual(loaded.store.path.read_bytes(),before)
    def test_money19_overflow_full_bag_and_failed_save_do_not_partially_grant_bundle(self):
        for kind in('points_overflow','silver_capacity','full_bag','disk'):
            with self.subTest(failure=kind):
                mall,h=self.attach(1001653,1,name=kind);proposed=copy.deepcopy(mall.store.state)
                if kind=='points_overflow':proposed.wallets['langwen_smelt_points']=MAX_MONEY-299
                if kind=='silver_capacity':proposed.wallets['bound_silver']=500000000000-35000000+1
                if kind=='full_bag':
                    proposed.items.extend(NormalItem(2002018,100+slot,9999,slot)for slot in range(32)if slot!=7)
                mall.store._commit(proposed);mall._restore();before=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
                if kind=='disk':
                    with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
                        with self.assertRaises(OSError):h.handle_request(0x3e80,request())
                else:self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
                self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)
    def test_unconditional_batch_money_checks_complete_original_bound_silver_capacity(self):
        rule=self.gifts['items']['1001913'];self.assertNotIn('condition',rule)
        self.assertEqual(rule['wallet_capacity_checks'][0]['maximum'],500000000000)
        total=sum(g['count']for g in rule['wallet_grants']if g['currency']=='bound_silver')*3
        for over in(0,1):
            mall,h=self.attach(1001913,4,name=f'batch-cap-{over}')
            proposed=copy.deepcopy(mall.store.state);proposed.wallets['bound_silver']=500000000000-total+over
            mall.store._commit(proposed);before=mall.store.path.read_bytes()
            ret=struct.unpack_from('>i',h.handle_request(0x3e80,request(batch=3))[-1],13)[0]
            if over:self.assertLess(ret,0);self.assertEqual(mall.store.path.read_bytes(),before)
            else:self.assertEqual(ret,0);self.assertEqual(mall.store.state.wallets['bound_silver'],500000000000)
    def test_original_money19_ten_million_capacity_checks_complete_batch_before_consumption(self):
        for tid,amount,batch in((1001653,300,1),(1001806,1000,1),(1001808,100,3),(2460222,500,3)):
            row=self.gifts['items'][str(tid)]
            limit=next(c for c in row['wallet_capacity_checks']if c['currency']=='langwen_smelt_points')
            self.assertEqual(limit['maximum'],10000000)
            for over in(0,1):
                with self.subTest(item=tid,over=over):
                    mall,h=self.attach(tid,batch,name=f'money19-cap-{tid}-{over}')
                    proposed=copy.deepcopy(mall.store.state);proposed.wallets['langwen_smelt_points']=10000000-amount*batch+over
                    mall.store._commit(proposed);before=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
                    ret=struct.unpack_from('>i',h.handle_request(0x3e80,request(batch=batch))[-1],13)[0]
                    if over:
                        self.assertLess(ret,0);self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)
                    else:self.assertEqual(ret,0);self.assertEqual(mall.store.state.wallets['langwen_smelt_points'],10000000)
    def test_money19_bundle_on_complete_reported_role_copy_preserves_104_slots_and_other_progress(self):
        fixture=Path(__file__).parent/'items/reported_discard_input_20261111.json'
        (self.root/'complete.mall.json').write_bytes(fixture.read_bytes())
        mall,h=self.attach(1001653,1,name='complete');proposed=copy.deepcopy(mall.store.state)
        occupied={(i.container,i.position)for i in proposed.items}
        slot=next(pos for pos in range(proposed.bag_slots)if(2,pos)not in occupied)
        proposed.items.append(NormalItem(1001653,proposed.next_guid,1,slot,flags=1));proposed.next_guid+=1
        mall.store._commit(proposed);mall._restore();before=copy.deepcopy(mall.store.state)
        self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request(slot=slot))[-1],13)[0],0)
        after=copy.deepcopy(mall.store.state)
        self.assertEqual(after.bag_slots,104);self.assertEqual(after.installed_bags,before.installed_bags)
        self.assertEqual(after.wallets['langwen_smelt_points'],before.wallets.get('langwen_smelt_points',0)+300)
        self.assertEqual(after.wallets['bound_silver'],before.wallets.get('bound_silver',0)+35000000)
        self.assertEqual(len(after.receipts),len(before.receipts)+1)
        after.items=before.items;after.wallets=before.wallets;after.receipts=before.receipts;after.next_guid=before.next_guid
        self.assertEqual(after.gift_ready_at,{**before.gift_ready_at,1001653:self.now+self.gifts['items']['1001653']['cooldown_ms']/1000})
        after.gift_ready_at=before.gift_ready_at
        self.assertEqual(after,before)
    def test_money19_bundle_coordinator_route_uses_same_wallet_and_store(self):
        sys.path.insert(0,str(Path(__file__).parent))
        from test_career_session_integration import CareerSessionTests
        from gm_core import execute
        case=CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];role['level']=130;case.select(case.session,role)
            mall=case.session.active[2]
            execute(mall,dict(action='grant',template_id=1001653,count=1,bound=1),'8'*32)
            source=next(i for i in mall.store.state.items if i.template_id==1001653)
            body=struct.pack('>BBHBIHHHi',3,2,source.position,0,0,1,0,0,77)
            packet=struct.pack('>IIIIQI',28+len(body),0x3e80,0,1,role['actor_id'],0x3e80)+body
            before=mall.store.state.wallets.get('langwen_smelt_points',0)
            reply=case.session.handle_request(0x3e80,packet)
            self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
            self.assertEqual(mall.store.state.wallets['langwen_smelt_points'],before+300)
            self.assertFalse(any(i.template_id==1001653 for i in mall.store.state.items))
        finally:case.tearDown()
    def test_original_bind_get_typo_repair_keeps_all_rewards_bound(self):
        rows=[r for r in self.gifts['items'].values()if r.get('binding_token_repair')]
        self.assertEqual(len(rows),54)
        for row in rows:
            with self.subTest(item=row['id']):
                self.assertEqual(row['binding'],2)
                mall,h=self.attach(row['id'],1,name=str(row['id']),flags=0)
                self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
                self.assertTrue(mall.store.state.items)
                self.assertTrue(all(i.flags==1 for i in mall.store.state.items))
    def test_four_numeric_bind_get_boxes_bind_every_reward_from_unbound_sources(self):
        expected={1801680:{8101648:1},1801681:{8101752:1,8101753:1,8101754:1,8101755:1,20182874:1},
                  1801682:{8103097:1},1801683:{6100730:1}}
        rules={r['id']:r for r in self.gifts['items'].values()if r.get('binding_token_normalization')}
        self.assertEqual(set(rules),set(expected))
        for tid,items in expected.items():
            for flags in(0,1):
                with self.subTest(item=tid,flags=flags):
                    self.assertEqual(rules[tid]['binding'],0)
                    name=f'enum-{tid}-{flags}';mall,h=self.attach(tid,1,name=name,flags=flags)
                    reply=h.handle_request(0x3e80,request())
                    self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
                    self.assertEqual({i.template_id:getattr(i,'count',1)for i in mall.store.state.items},items)
                    self.assertTrue(all(i.flags==1 for i in mall.store.state.items))
                    loaded,_=self.attach(tid,1,name=name,flags=flags)
                    self.assertEqual(loaded.store.state.items,mall.store.state.items)
    def test_currency_disk_failure_overflow_and_overuse_keep_source(self):
        mall,h=self.attach(1001913);mall.persist();before=mall.store.path.read_bytes()
        for batch in (5,1000):
            self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request(batch))[-1],13)[0],0)
            self.assertEqual(mall.store.path.read_bytes(),before)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):h.handle_request(0x3e80,request())
        self.assertEqual(mall.store.path.read_bytes(),before)
        self.assertEqual(mall.items.bag.items[(2,7)].count,4)
        proposed=copy.deepcopy(mall.store.state);proposed.wallets['bound_silver']=MAX_MONEY;mall.store._commit(proposed)
        before=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before)
    def test_compiler_does_not_drop_unknown_effect_or_condition(self):
        row=json.loads((Path(__file__).parent/'gifts/item_gift_rows.json').read_bytes())['items']['1001913']
        for change in (dict(other_effect=row['other_effect']+'ItemGiftDropReward(1)'),
                       dict(other_effect='LuaAddActorMoney(37,100)'),dict(condition='return HasVIP()'),
                       dict(other_effect='AddGoods(1001913,1,ture)'),
                       dict(other_effect='LuaAddActorMoney(1,100,2)'),
                       dict(other_effect='AddGoods(1001913,1,0)'),
                       dict(other_effect='AddGoods(1001913,1);LuaAddActorMoney(1,100*GetItemBatchUseCount())')):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):compile_simple(dict(row,**change),self.catalog.items,{1001913:0})
    def test_mixed_currency_and_item_reward_full_bag_is_atomic(self):
        mall,h=self.attach(3000391)
        for slot in range(32):
            if slot!=7:mall.items.bag.items[(2,slot)]=NormalItem(2002018,100+slot,9999,slot)
        mall.persist();before=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before)
        self.assertEqual(mall.items.bag.items[(2,7)].count,4)

    def test_original_currency_condition_checks_complete_reward_before_consumption(self):
        ids={1400040,2490274,2490569,2490626,2490627,2490735}
        rows=[r for r in self.gifts['items'].values()if r.get('condition')and r.get('wallet_capacity_checks')and any(g['currency']=='bound_silver'for g in r['wallet_grants'])]
        self.assertEqual({r['id']for r in rows},ids)
        for row in rows:
            total=sum(g['count']for g in row['wallet_grants']if g['currency']=='bound_silver')
            check=row['wallet_capacity_checks'][0]
            self.assertEqual(check['maximum'],500000000000)
            for delta in (0,1):
                with self.subTest(item=row['id'],over_capacity=delta):
                    mall,h=self.attach(row['id'],1,name=f'capacity-{row["id"]}-{delta}')
                    proposed=copy.deepcopy(mall.store.state)
                    proposed.wallets['bound_silver']=check['maximum']-max(total,check['required'])+delta
                    mall.store._commit(proposed);before=mall.store.path.read_bytes()
                    result=h.handle_request(0x3e80,request())
                    if delta:
                        self.assertLess(struct.unpack_from('>i',result[-1],13)[0],0)
                        self.assertEqual(mall.store.path.read_bytes(),before)
                        self.assertEqual(mall.items.bag.items[(2,7)].count,1)
                    else:
                        self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                        self.assertEqual(mall.store.state.wallets['bound_silver'],check['maximum'])
        self.assertEqual(next(r for r in rows if r['id']==2490627)['wallet_capacity_checks'][0]['required'],10000000)

if __name__=='__main__':unittest.main()
