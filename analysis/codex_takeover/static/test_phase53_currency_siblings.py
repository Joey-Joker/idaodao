"""四种货币礼包：GET领取计时、精确到账、事务与原消费者。"""
from copy import copy,deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import compile_simple
from gm_core import execute
from money_protocol import build_money_sync
from native_gifts import Gifts
from native_item_lifetime import activate,initial_fields,rules as lifetime_rules,MAX_TIME
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,PurchaseStore,PurchaseError
from static.test_phase49_original_fixed_bindings import ACTOR,request,result

ROOT=Path(__file__).resolve().parents[1]
WALL=1796011200.
CALLS={88605:('bound_points',2,200),2410269:('native_money_11',11,10000),
       2490062:('dangjian',5,100),2490343:('native_money_11',11,10000)}


class CurrencySiblingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline=json.loads((ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase53_currency_siblings_baseline_20261130.json').read_bytes())
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp=TemporaryDirectory(prefix='phase53_currency_siblings_');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.wall=[WALL];self.mono=[100.]

    def connect(self,box=88605,*,label='role',count=2,flags=1,level=150,full=False,legacy=False):
        catalog=copy(self.mall_catalog);catalog.policies={tid:self.mall_catalog.policies[tid] for tid in (*CALLS,2002018)}
        expiry,duration=(0,0) if legacy else initial_fields(box,self.wall[0])
        items=[NormalItem(box,5,count,7,flags=flags,expire_time=expiry,expire_duration=duration)] if count else []
        if full:items += [NormalItem(2002018,100+slot,9999,slot) for slot in range(32) if slot!=7]
        bag=NS(items={(i.container,i.position):i for i in items},effect_handler=NS(
            powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.mono[0]))
        owner=NS(actor=ACTOR,save_path=self.root/(label+'.json'),bag=bag,transfers=NS(stack_limits={}))
        role=dict(actor_id=ACTOR,career=5,level=level,model=bytes(4).hex())
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,wall_clock=lambda:self.wall[0],**kw)):
            mall=Mall(owner,'phase53',lambda *a,**kw:None,catalog=catalog,
                wallets=dict(points=1000000,bound_points=123456,score=234567,bound_silver=345678,silver=123,
                             native_money_11=4567,dangjian=89),role=role)
        mall.money_template=build_money_sync(ACTOR,range(1000,1038),negative=range(38),
            weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],
            accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
        return mall,Gifts(mall,role,'phase53-session',lambda *a,**kw:None,catalog=self.rules)

    def test_original_four_rules_and_all_prior_rules_lifetimes_and_unknown_guards(self):
        for box,(currency,_,amount) in CALLS.items():
            row=self.rows[str(box)];rule=self.rules['items'][str(box)]
            self.assertEqual(rule['script'],row['other_effect']);self.assertEqual(rule['grants'],[])
            self.assertEqual(rule['wallet_grants'],[dict(currency=currency,count=amount)])
            self.assertEqual((rule['min_level'],rule['max_level'],rule['cooldown_ms'],rule['batch_max'],rule['binding']),
                             (row['min_level'],row['max_level'],row['cooldown'],1,2))
            self.assertNotIn('island_profit',rule)
            if currency=='native_money_11':
                self.assertEqual(rule['wallet_capacity_checks'],[dict(currency=currency,required=0,maximum=100000000,min_level=1,max_level=200)])
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual({k:v for k,v in lifetime_rules().items() if k!='88605'},self.baseline['existing_lifetimes'])
        self.assertEqual(lifetime_rules()['88605'],self.baseline['lifetime_resource']['items']['88605'])
        for key in ('182447','2100208','2100209','2410268','20251077','20251078'):self.assertIn(key,self.rules['unsupported'])
        bindings={box:2 for box in CALLS}
        for change in (dict(other_effect='LuaAddActorMoney(5,101);'),dict(other_effect='LuaAddActorMoney(5,100,true);'),
                       dict(other_effect='LuaAddActorMoney(5,100*GetItemBatchUseCount());'),dict(condition='return IsVIP()')):
            with self.assertRaises(ValueError):compile_simple(dict(self.rows['2490062'],**change),self.mall_catalog.items,bindings,money_limits=self.limits)

    def test_sixteen_wire_flag_and_default_batch_cases_preserve_metadata_and_cold_replay(self):
        cases=0
        for box,(currency,slot,amount) in CALLS.items():
            for flags in (0,1):
                for batch in (0,1):
                    with self.subTest(box=box,flags=flags,batch=batch):
                        label=f'{box}-{flags}-{batch}';mall,gifts=self.connect(box,label=label,flags=flags)
                        before=deepcopy(mall.store.state);wire=bytearray(mall.money());raw=request(batch=batch)
                        self.assertEqual(result(packets:=gifts.handle_request(0x3E80,raw)),0)
                        expected=before.wallets[currency]+amount
                        self.assertEqual(mall.store.state.wallets,{**before.wallets,currency:expected})
                        self.assertEqual(mall.store.state.items,[replace(before.items[0],count=1)])
                        struct.pack_into('>Q',wire,20+slot*8,expected)
                        self.assertEqual(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x6CD),bytes(wire))
                        for name,value in vars(before).items():
                            if name not in {'items','wallets','receipts','gift_ready_at'}:self.assertEqual(getattr(mall.store.state,name),value,name)
                        saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                        self.assertEqual(mall.store.path.read_bytes(),saved)
                        cold,handler=self.connect(box,label=label,flags=flags)
                        self.assertEqual(cold.store.state,mall.store.state)
                        self.assertEqual(result(handler.handle_request(0x3E80,raw)),0);self.assertEqual(cold.store.path.read_bytes(),saved);cases+=1
        self.assertEqual(cases,16)

    def test_timed_source_exception_requires_all_six_original_clock_fields_and_no_count_limit(self):
        from gift_simple_rules import apply_simple_rules
        path=ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        policies=json.loads(path.read_bytes());read=Path.read_bytes
        for field in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id'):
            with self.subTest(field=field):
                changed=deepcopy(policies);changed['88605'][field]+=1
                raw=json.dumps(changed).encode();doc=deepcopy(self.rules);del doc['items']['88605']
                with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):
                    apply_simple_rules(doc)
                self.assertNotIn('88605',doc['items'])

    def test_eight_wallet_boundaries_preserve_source_and_receipt_on_overflow(self):
        for box,(currency,_,amount) in CALLS.items():
            maximum=100000000 if currency=='native_money_11' else MAX_MONEY
            for extra in (0,1):
                with self.subTest(box=box,extra=extra):
                    mall,gifts=self.connect(box,label=f'{box}-{extra}',count=1)
                    proposed=deepcopy(mall.store.state);proposed.wallets[currency]=maximum-amount+extra
                    mall.store._commit(proposed);mall._restore();before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
                    err=result(gifts.handle_request(0x3E80,request()))
                    if extra:
                        self.assertLess(err,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                    else:
                        self.assertEqual(err,0);self.assertEqual(mall.store.state.wallets[currency],maximum);self.assertFalse(mall.store.state.items)

    def test_each_source_level_batch_count_and_full_bag_cooldown(self):
        for box in CALLS:
            row=self.rows[str(box)]
            for name,level,count in [('level',row['min_level']-1,1),('batch',150,2),('count',150,1)]:
                mall,gifts=self.connect(box,label=f'{box}-{name}',level=level,count=count);mall.persist()
                before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(batch=1 if name=='level' else 2))),0)
                self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.mono[0]=100.;mall,gifts=self.connect(box,label=f'{box}-full',full=True)
            self.assertEqual(result(gifts.handle_request(0x3E80,request())),0);self.assertEqual(len(mall.store.state.items),32)
            if row['cooldown']:
                self.mono[0]=100.199;saved=mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(tick=2))),0);self.assertEqual(mall.store.path.read_bytes(),saved)
                self.mono[0]=100.2
            self.assertEqual(result(gifts.handle_request(0x3E80,request(tick=2))),0);self.assertEqual(len(mall.store.state.items),31)

    def test_all_four_use_save_failures_retry_and_cold_replay_once(self):
        for box,(currency,_,amount) in CALLS.items():
            mall,gifts=self.connect(box,label=str(box));mall.persist()
            before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();raw=request()
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase53 isolated disk failure')):
                packets=gifts.handle_request(0x3E80,raw);self.assertLess(result(packets),0)
                self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x3E81])
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual(mall.store.state.wallets[currency],before.wallets[currency]+amount)
            saved=mall.store.path.read_bytes();cold,handler=self.connect(box,label=str(box))
            self.assertEqual(result(handler.handle_request(0x3E80,raw)),0);self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_gm_get_birth_use_cold_login_exact_expiry_and_committed_replay(self):
        mall,gifts=self.connect(count=0)
        command=dict(action='grant',template_id=88605,count=2,bound=1)
        execute(mall,command,'53'*16);item,=mall.store.state.items
        deadline=int(WALL)+86400;self.assertEqual((item.expire_time,item.expire_duration),(deadline,0))
        raw=request(slot=item.position);self.wall[0]+=42
        before=mall.store.state.wallets['bound_points'];self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual(mall.store.state.items,[replace(item,count=1)])
        self.wall[0]=WALL+10000;cold,handler=self.connect(count=0)
        self.assertEqual(cold.store.state.items,[replace(item,count=1)])
        self.assertEqual(cold.store.state.wallets['bound_points'],before+200)
        self.wall[0]=deadline-1;self.assertEqual(activate(cold.store.state.items[0],self.wall[0]).expire_time,deadline)
        self.wall[0]=deadline;cold,handler=self.connect(count=0);saved=cold.store.path.read_bytes();state=deepcopy(cold.store.state)
        self.assertLess(result(handler.handle_request(0x3E80,request(tick=2,slot=item.position))),0)
        self.assertEqual(cold.store.state,state);self.assertEqual(cold.store.path.read_bytes(),saved)
        self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
        self.assertEqual(cold.store.state,state);self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_gm_new_births_do_not_merge_and_retry_does_not_reset_clock(self):
        mall,_=self.connect(count=0);command=dict(action='grant',template_id=88605,count=1,bound=1)
        execute(mall,command,'53'*16);first,=mall.store.state.items;saved=mall.store.path.read_bytes()
        self.wall[0]+=60;execute(mall,command,'53'*16)
        self.assertEqual(mall.store.state.items,[first]);self.assertEqual(mall.store.path.read_bytes(),saved)
        execute(mall,command,'54'*16)
        self.assertEqual([(i.count,i.expire_time) for i in mall.store.state.items],[(1,int(WALL)+86400),(1,int(WALL)+86460)])
        cold,_=self.connect(count=0);self.assertEqual(cold.store.state,mall.store.state)
        saved=cold.store.path.read_bytes();execute(cold,command,'53'*16);self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_legacy_get_missing_birth_and_expired_instances_reject_without_mutation(self):
        for expiry in (0,int(WALL)-1,int(WALL)):
            with self.subTest(expiry=expiry):
                mall,gifts=self.connect(label=str(expiry),legacy=True)
                proposed=deepcopy(mall.store.state);proposed.items=[replace(proposed.items[0],expire_time=expiry)]
                mall.store._commit(proposed);mall._restore();saved=mall.store.path.read_bytes()
                with self.assertRaisesRegex(ValueError,'legacy_get_birth_time_missing' if expiry==0 else 'item_expired'):
                    activate(proposed.items[0],self.wall[0])
                self.assertLess(result(gifts.handle_request(0x3E80,request())),0)
                self.assertEqual(mall.store.state,proposed);self.assertEqual(mall.store.path.read_bytes(),saved)
                cold,_=self.connect(label=str(expiry),legacy=True);self.assertEqual(cold.store.state,proposed)

    def test_get_u32_deadline_boundary_and_gm_failed_save_rollback_then_retry(self):
        self.assertEqual(initial_fields(88605,MAX_TIME-86400),(MAX_TIME,0))
        with self.assertRaisesRegex(ValueError,'native U32'):initial_fields(88605,MAX_TIME-86399)
        mall,_=self.connect(count=0);mall.persist();before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
        command=dict(action='grant',template_id=88605,count=1,bound=1)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase53 isolated grant failure')):
            with self.assertRaises(OSError):execute(mall,command,'53'*16)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        execute(mall,command,'53'*16);self.assertEqual(mall.store.state.items[0].expire_time,int(WALL)+86400)
        self.assertEqual(len(mall.store.state.gm_history),1)
        self.wall[0]=MAX_TIME-86399;saved=mall.store.path.read_bytes();before=deepcopy(mall.store.state)
        with self.assertRaisesRegex(PurchaseError,'native U32'):execute(mall,command,'54'*16)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)


class CurrencySiblingConsumerTests(unittest.TestCase):
    def setUp(self):
        from static.test_career_session_integration import CareerSessionTests
        self.fixture=CareerSessionTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.role=dict(self.fixture.session.roles.roles[0],career=5,level=90);self.actor=self.role['actor_id']
        self.wall=[WALL];self.mono=[100.]

    def login(self):
        from native_role_store import save_roles
        save_roles(self.fixture.root/'offline_roles.json',[self.role])
        session=self.fixture.fresh();self.fixture.login(session)
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,wall_clock=lambda:self.wall[0],**kw)):
            self.fixture.select(session,self.role)
        session.gifts.clock=lambda:self.mono[0]
        return session,session.active[2]

    def test_both_song_gifts_pay_bookshelf_without_profit_then_new_login_rejects_old_wire(self):
        from housing_legacy_bookshelf import SONG_SHOP,SONG_WALLET,SONG_MONEY_SLOT
        from static.test_native_market import error,group
        from static.test_npc_shops import req
        from static.test_native_select_gifts import request as use
        session,mall=self.login();state=deepcopy(mall.store.state)
        state.wallets[SONG_WALLET]=0;profit=dict(total=900000,weekly=900000,updated=int(WALL))
        state.island_profit=profit;mall.store._commit(state);mall._restore()
        for index,box in enumerate((2410269,2490343)):
            session.handle_request(0x37DE,group([SONG_SHOP],actor=self.actor))
            cart=req(2,0,SONG_SHOP,5400,1,sequence=800+index)
            cart=cart[:16]+struct.pack('>Q',self.actor)+cart[24:]
            saved=mall.store.path.read_bytes();self.assertLess(error(session.handle_request(0x37DE,cart)),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)
            execute(mall,dict(action='grant',template_id=box,count=5,bound=1),f'{index+100:032x}')
            for tick in range(5):
                item=next(i for i in mall.store.state.items if i.template_id==box)
                raw=use(tick=200+index*10+tick,slot=item.position,actor=self.actor,indices=(),amounts=())
                self.assertEqual(result(session.handle_request(0x3E80,raw)),0);self.mono[0]+=1
                self.assertEqual(mall.store.state.island_profit,profit)
            self.assertEqual(mall.store.state.wallets[SONG_WALLET],50000)
            packets=session.handle_request(0x37DE,cart);self.assertEqual(error(packets),0)
            money=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x6CD)
            self.assertEqual(struct.unpack_from('>Q',money,20+8*SONG_MONEY_SLOT)[0],0)
            self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==231001),index+1)
            self.assertEqual(mall.store.state.island_profit,profit)
            saved=mall.store.path.read_bytes()
            self.assertEqual(error(session.handle_request(0x37DE,cart)),0)
            self.assertEqual(result(session.handle_request(0x3E80,raw)),0);self.assertEqual(mall.store.path.read_bytes(),saved)
            saved=mall.store.path.read_bytes();session.close();session,mall=self.login()
            self.assertEqual(mall.store.path.read_bytes(),saved)
            session.handle_request(0x37DE,group([SONG_SHOP],actor=self.actor))
            self.assertLess(error(session.handle_request(0x37DE,cart)),0)
            self.assertIsNone(session.handle_request(0x3E80,raw));self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(mall.store.state.wallets[SONG_WALLET],0);self.assertEqual(mall.store.state.island_profit,profit)

    def test_dangjian_gift_buys_original_residual_page_then_new_login_rejects_old_wire(self):
        from static.test_native_market import error,group
        from static.test_native_select_gifts import request as use
        from static.test_mall_voucher_exchange import request as wire_request
        session,mall=self.login();state=deepcopy(mall.store.state);state.wallets['dangjian']=0
        mall.store._commit(state);mall._restore()
        session.handle_request(0x37DE,group([4038],actor=self.actor))
        cart=wire_request(self.actor,0x37DE,901,struct.pack('>BQIiI',2,0,4038,3961,1))
        self.assertLess(error(session.handle_request(0x37DE,cart)),0)
        execute(mall,dict(action='grant',template_id=2490062,count=2,bound=1),'55'*16)
        for tick in (902,903):
            item=next(i for i in mall.store.state.items if i.template_id==2490062)
            raw=use(tick=tick,slot=item.position,actor=self.actor,indices=(),amounts=())
            self.assertEqual(result(session.handle_request(0x3E80,raw)),0);self.mono[0]+=1
        self.assertEqual(mall.store.state.wallets['dangjian'],200)
        self.assertEqual(error(session.handle_request(0x37DE,cart)),0)
        self.assertEqual([(i.count,i.flags) for i in mall.store.state.items if i.template_id==106025],[(1,1)])
        self.assertEqual(mall.store.state.wallets['dangjian'],50)
        saved=mall.store.path.read_bytes()
        self.assertEqual(error(session.handle_request(0x37DE,cart)),0)
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0);self.assertEqual(mall.store.path.read_bytes(),saved)
        saved=mall.store.path.read_bytes();session.close();session,cold=self.login()
        session.handle_request(0x37DE,group([4038],actor=self.actor))
        self.assertLess(error(session.handle_request(0x37DE,cart)),0)
        self.assertIsNone(session.handle_request(0x3E80,raw))
        self.assertEqual(cold.store.path.read_bytes(),saved);self.assertEqual(cold.store.state.wallets['dangjian'],50)

    def test_get_source_deadline_survives_full_offline_session_login_and_expiry(self):
        from static.test_native_select_gifts import request as use
        session,mall=self.login()
        execute(mall,dict(action='grant',template_id=88605,count=2,bound=1),'56'*16)
        item=next(i for i in mall.store.state.items if i.template_id==88605)
        deadline=int(WALL)+86400;self.assertEqual(item.expire_time,deadline)
        self.wall[0]+=20;raw=use(tick=910,slot=item.position,actor=self.actor,indices=(),amounts=())
        before=mall.store.state.wallets['bound_points'];self.assertEqual(result(session.handle_request(0x3E80,raw)),0)
        saved=mall.store.path.read_bytes();self.assertEqual(result(session.handle_request(0x3E80,raw)),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.wall[0]+=1000;session.close();session,mall=self.login()
        item,=[i for i in mall.store.state.items if i.template_id==88605]
        self.assertEqual((item.count,item.expire_time),(1,deadline))
        self.assertEqual(mall.store.state.wallets['bound_points'],before+200)
        self.wall[0]=deadline;session.close();session,mall=self.login()
        self.assertFalse(any(i.template_id==88605 for i in mall.store.state.items))
        saved=mall.store.path.read_bytes();state=deepcopy(mall.store.state)
        denied=use(tick=911,slot=item.position,actor=self.actor,indices=(),amounts=())
        self.assertLess(result(session.handle_request(0x3E80,denied)),0)
        self.assertLess(result(session.handle_request(0x3E80,raw)),0)
        self.assertEqual(mall.store.state,state);self.assertEqual(mall.store.path.read_bytes(),saved)


if __name__=='__main__':unittest.main()
