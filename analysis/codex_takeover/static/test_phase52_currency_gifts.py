"""13种纯货币原礼包：精确到账、上限、原子保存、消费与冷重放。"""
from copy import copy,deepcopy
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog,reward_grants
from gift_simple_rules import compile_simple
from money_protocol import build_money_sync
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,PurchaseStore
from static.test_phase49_original_fixed_bindings import ACTOR,request,result
from static.test_native_mall import request as buy_request

ROOT=Path(__file__).resolve().parents[1]
WALL=datetime(2026,11,30,12,tzinfo=timezone(timedelta(hours=8))).timestamp()


class CurrencyGiftCompletionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline=json.loads((ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase52_currency_gifts_baseline_20261130.json').read_bytes())
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.money_limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp=TemporaryDirectory(prefix='phase52_currency_gifts_');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.mono=[100.];self.wall=[WALL]

    def connect(self,box,flags=0,*,label='role',count=1,level=150,full=False):
        catalog=copy(self.mall_catalog)
        required={box,2002018,2491892,*(g['template_id'] for g in reward_grants(self.rules['items']['2491892']))}
        catalog.policies={tid:self.mall_catalog.policies[tid] for tid in required}
        items=[NormalItem(box,5,count,7,flags=flags)]
        if full:items += [NormalItem(2002018,100+slot,9999,slot) for slot in range(32) if slot!=7]
        bag=NS(items={(i.container,i.position):i for i in items},effect_handler=NS(
            powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.mono[0]))
        owner=NS(actor=ACTOR,save_path=self.root/(label+'.json'),bag=bag,transfers=NS(stack_limits={}))
        role=dict(actor_id=ACTOR,career=5,level=level,model=bytes(4).hex())
        wallets=dict(points=1000000,bound_points=123456,score=234567,bound_silver=345678,silver=123,tiankui=33)
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,wall_clock=lambda:self.wall[0],**kw)):
            mall=Mall(owner,'phase52',lambda *a,**kw:None,catalog=catalog,wallets=wallets,role=role)
        mall.money_template=build_money_sync(ACTOR,range(1000,1038),negative=range(38),
            weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],
            accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
        return mall,Gifts(mall,role,'phase52-session',lambda *a,**kw:None,catalog=self.rules)

    def test_all_thirteen_original_rules_exact_amount_binding_batch_level_and_cap(self):
        for box in self.baseline['candidate_ids']:
            key=str(box);rule=self.rules['items'][key];row=self.rows[key];call=self.baseline['currency_calls'][key]
            self.assertEqual(rule['script'],row['other_effect'])
            self.assertEqual(rule['wallet_grants'],[dict(currency=call['currency'],count=call['amount'])])
            self.assertEqual(rule['batch_max'],call['batch_max'])
            self.assertEqual(rule['grants'],[]);self.assertEqual(rule['binding'],2)
            self.assertEqual((rule['min_level'],rule['max_level'],rule['cooldown_ms']),(row['min_level'],row['max_level'],row['cooldown']))
            if call['currency']=='bound_silver':
                self.assertEqual(rule['wallet_capacity_checks'],[dict(currency='bound_silver',required=0,maximum=500000000000,min_level=1,max_level=200)])
            self.assertNotIn(key,self.rules['unsupported'])

    def test_all_64_wire_batch_and_source_flag_cases_exact_credit_money_wire_and_cold_replay(self):
        cases=0
        for box in self.baseline['candidate_ids']:
            call=self.baseline['currency_calls'][str(box)]
            for flags in (0,1):
                for batch in sorted({0,1,call['batch_max']}):
                    with self.subTest(box=box,flags=flags,batch=batch):
                        quantity=batch or 1;label=f'{box}-{flags}-{batch}'
                        count=quantity if batch>1 else quantity+1
                        mall,gifts=self.connect(box,flags,label=label,count=count)
                        before=deepcopy(mall.store.state);wire=bytearray(mall.money());raw=request(batch=batch)
                        packets=gifts.handle_request(0x3E80,raw);self.assertEqual(result(packets),0)
                        currency=call['currency'];expected=before.wallets[currency]+call['amount']*quantity
                        self.assertEqual(mall.store.state.wallets,{**before.wallets,currency:expected})
                        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==box),count-quantity)
                        self.assertEqual(len(mall.store.state.items),int(count>quantity))
                        struct.pack_into('>Q',wire,20+(1 if currency=='bound_silver' else 2)*8,expected)
                        self.assertEqual(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x6CD),bytes(wire))
                        for name,value in vars(before).items():
                            if name not in {'items','wallets','receipts','gift_ready_at'}:self.assertEqual(getattr(mall.store.state,name),value,name)
                        saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                        self.assertEqual(mall.store.path.read_bytes(),saved)
                        cold,cold_gifts=self.connect(box,flags,label=label,count=count)
                        self.assertEqual(cold.store.state,mall.store.state)
                        self.assertEqual(result(cold_gifts.handle_request(0x3E80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);cases+=1
        self.assertEqual(cases,64)

    def test_exact_original_silver_and_existing_wallet_range_boundaries_before_consumption(self):
        for box in self.baseline['candidate_ids']:
            call=self.baseline['currency_calls'][str(box)];batch=call['batch_max'];credit=call['amount']*batch
            maximum=500000000000 if call['currency']=='bound_silver' else MAX_MONEY
            for extra in (0,1):
                with self.subTest(box=box,extra=extra):
                    mall,gifts=self.connect(box,label=f'{box}-{extra}',count=batch)
                    proposed=deepcopy(mall.store.state);proposed.wallets[call['currency']]=maximum-credit+extra
                    mall.store._commit(proposed);mall._restore();before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
                    error=result(gifts.handle_request(0x3E80,request(batch=batch)))
                    if extra:
                        self.assertLess(error,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                    else:
                        self.assertEqual(error,0);self.assertEqual(mall.store.state.wallets[call['currency']],maximum);self.assertFalse(mall.store.state.items)

    def test_every_source_failed_save_rolls_back_credit_consume_cooldown_receipt_then_retries_once(self):
        for box in self.baseline['candidate_ids']:
            call=self.baseline['currency_calls'][str(box)];batch=call['batch_max']
            mall,gifts=self.connect(box,1,label=str(box),count=batch);mall.persist()
            before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();raw=request(batch=batch)
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase52 isolated disk failure')):
                packets=gifts.handle_request(0x3E80,raw)
                self.assertLess(result(packets),0);self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x3E81])
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
            expected=before.wallets[call['currency']]+call['amount']*batch
            self.assertEqual(mall.store.state.wallets[call['currency']],expected)
            saved=mall.store.path.read_bytes();cold,handler=self.connect(box,1,label=str(box),count=batch)
            self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
            self.assertEqual(cold.store.path.read_bytes(),saved);self.assertEqual(cold.store.state.wallets[call['currency']],expected)

    def test_original_level_batch_count_full_bag_and_zero_or_200ms_cooldown(self):
        for box in self.baseline['candidate_ids']:
            call=self.baseline['currency_calls'][str(box)];row=self.rows[str(box)];maximum=call['batch_max']
            for name,level,count,batch in [('level',row['min_level']-1,1,1),('batch',150,maximum+1,maximum+1),('count',150,1,2)]:
                mall,gifts=self.connect(box,label=f'{box}-{name}',level=level,count=count);mall.persist()
                before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch))),0)
                self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.mono[0]=100.;mall,gifts=self.connect(box,label=f'{box}-cooldown',count=2,full=True)
            self.assertEqual(result(gifts.handle_request(0x3E80,request())),0)
            self.assertEqual(len(mall.store.state.items),32)
            if row['cooldown']:
                self.mono[0]=100.+row['cooldown']/1000-.001
                saved=mall.store.path.read_bytes();self.assertLess(result(gifts.handle_request(0x3E80,request(tick=2))),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                self.mono[0]=100.+row['cooldown']/1000
            self.assertEqual(result(gifts.handle_request(0x3E80,request(tick=2))),0)
            self.assertEqual(len(mall.store.state.items),31)

    def test_bound_points_credit_pays_original_mall_then_box_opens_and_cold_replays(self):
        mall,gifts=self.connect(2490198)
        proposed=deepcopy(mall.store.state);proposed.wallets['bound_points']=0;mall.store._commit(proposed);mall._restore()
        cart=buy_request([(11609,1,36800,1)],actor=ACTOR)
        def checkout_error(packets):
            ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x3A6C)
            return struct.unpack_from('>i',ack,12)[0]
        self.assertLess(checkout_error(mall.handle_request(0x3A6B,cart)),0)
        self.assertEqual(result(gifts.handle_request(0x3E80,request())),0)
        self.assertEqual(mall.store.state.wallets['bound_points'],100000)
        self.assertEqual(checkout_error(mall.handle_request(0x3A6B,cart)),0)
        self.assertEqual(mall.store.state.wallets['bound_points'],63200)
        box,=mall.store.state.items;self.assertEqual(box.template_id,2491892)
        opening=request(tick=2,slot=box.position);self.assertEqual(result(gifts.handle_request(0x3E80,opening)),0)
        self.assertEqual({i.template_id:(i.count,i.flags) for i in mall.store.state.items},
                         {151102:(1,1),151301:(24,1),151302:(4,1)})
        saved=mall.store.path.read_bytes();cold,handler=self.connect(2490198)
        self.assertEqual(checkout_error(cold.handle_request(0x3A6B,cart)),0)
        self.assertEqual(result(handler.handle_request(0x3E80,opening)),0)
        self.assertEqual(cold.store.path.read_bytes(),saved);self.assertEqual(cold.store.state.wallets['bound_points'],63200)

    def test_strict_compiler_and_pending_lifetime_condition_currency_guards_remain(self):
        row=self.rows['1000805'];bindings={int(k):p['binding'] for k,p in self.policies.items()}
        for change in [dict(condition='return IsVIP()'),dict(other_effect=row['other_effect']+'evil()'),
                       dict(cost_item=1),dict(quest=123),dict(other_effect='LuaAddActorMoney(24,1000)')]:
            with self.assertRaises(ValueError):compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=self.money_limits)
        self.assertIn('88605',self.rules['items'])  # 已核实的GET24小时来源在第53阶段接通。
        for key in ('182447','20251077','20251078'):self.assertIn(key,self.rules['unsupported'])
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)


if __name__=='__main__':unittest.main()
