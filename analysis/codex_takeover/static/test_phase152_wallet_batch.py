from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import gift_money_capacity
from native_purchase_store import VERSION
from native_purchase_store import PurchaseStore
from native_item_lifetime import initial_fields
from test_native_gifts import error, request
from test_weighted_gift_rewards import WeightedGiftTests

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
SOURCES={1000059:100,1001823:50,2490517:10,2220449:70}
CAP=10000000

class Phase152WalletBatchTests(unittest.TestCase):
    coverage=[]

    @classmethod
    def setUpClass(cls):
        WeightedGiftTests.setUpClass()
        cls.gifts=WeightedGiftTests.gifts
        cls.original=json.loads((OUT/'phase152_wallet_baseline_v2_20261204.json').read_bytes())
        cls.coverage=[]

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture=WeightedGiftTests()
        self.fixture.root=Path(self.tmp.name)
        self.fixture.events=[]
        clock_patch=patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,wall_clock=lambda:1796328000.,**kw))
        clock_patch.start();self.addCleanup(clock_patch.stop)

    def attach(self,tid,flags,label,balance,*,batch=1,old=False):
        mall,handler=self.fixture.attach(tid,max(batch,2),name=label,flags=flags)
        draft=deepcopy(mall.store.state)
        cutoff,duration=initial_fields(tid,mall.store.wall_clock())
        draft.items=[replace(item,expire_time=cutoff,expire_duration=duration)for item in draft.items]
        draft.wallets['shenbing_soul']=balance
        mall.store._commit(draft)
        mall._restore()
        handler.randbelow=lambda n:0
        if old:
            row=deepcopy(self.gifts['items'][str(tid)])
            row['wallet_capacity_checks']=[v for v in row['wallet_capacity_checks']if v['currency']!='shenbing_soul']
            if not row['wallet_capacity_checks']:row.pop('wallet_capacity_checks')
            actual=sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            self.assertEqual(actual,self.original['existing_rule_sha256'][str(tid)])
            handler.catalog=dict(self.gifts,items={str(tid):row})
        return mall,handler

    def replay(self,tid,flags,label,mall,handler,packet):
        saved=mall.store.path.read_bytes()
        state=deepcopy(mall.store.state)
        handler.randbelow=lambda n:self.fail('已经提交的同字节请求不得重新抽取')
        self.assertEqual(error(handler.handle_request(0x3e80,packet)),0)
        self.assertEqual(mall.store.state,state)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        cold,cold_handler=self.fixture.attach(tid,2,name=label,flags=flags)
        self.assertEqual(cold.store._serialize(cold.store.state),mall.store._serialize(state))
        cold_handler.randbelow=handler.randbelow
        self.assertEqual(error(cold_handler.handle_request(0x3e80,packet)),0)
        self.assertEqual(cold.store._serialize(cold.store.state),mall.store._serialize(state))
        self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_full_catalog_only_adds_missing_original_capacity(self):
        original=self.original
        self.assertEqual((len(self.gifts['items']),len(self.gifts['unsupported']),VERSION),(4662,1825,277))
        self.assertEqual(set(self.gifts['unsupported']),set(original['prior_unsupported_ids']))
        self.assertEqual(set(self.gifts['items']),set(original['existing_rule_sha256']))
        expected=gift_money_capacity(WeightedGiftTests.audit['money_limits'],13)
        self.assertEqual(expected,dict(currency='shenbing_soul',required=0,maximum=CAP,min_level=1,max_level=200))
        changed=[]
        for key,row in self.gifts['items'].items():
            digest=sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            if digest==original['existing_rule_sha256'][key]:continue
            changed.append(int(key))
            before=deepcopy(row)
            self.assertEqual(before['wallet_capacity_checks'].pop(),expected)
            if not before['wallet_capacity_checks']:before.pop('wallet_capacity_checks')
            self.assertEqual(sha256(json.dumps(before,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),original['existing_rule_sha256'][key])
        self.assertEqual(set(changed),set(SOURCES))
        for row in self.gifts['items'].values():
            if row.get('mode')not in('native_cached_random','native_weighted_normal'):continue
            if any(g['currency']=='shenbing_soul'for g in row.get('wallet_grants',[])):
                checks=[v for v in row.get('wallet_capacity_checks',[])if v['currency']=='shenbing_soul']
                self.assertEqual(checks,[expected],row['id'])

    def test_reference_rules_reproduce_overflow_for_whole_affected_group(self):
        for tid,amount in SOURCES.items():
            for flags in (0,1):
                label=f'reference-{tid}-{flags}'
                mall,handler=self.attach(tid,flags,label,CAP-amount+1,old=True)
                self.assertEqual(error(handler.handle_request(0x3e80,request(batch=1))),0)
                self.assertEqual(mall.store.state.wallets['shenbing_soul'],CAP+1)
                self.coverage.append(dict(kind='reference_overflow',source=tid,flags=flags))

    def test_capacity_boundaries_default_single_and_weighted_batch_keep_transactions_atomic(self):
        for tid,amount in SOURCES.items():
            for flags in (0,1):
                for wire_batch in ((0,3)if tid==2220449 else(0,1)):
                    batch=max(1,wire_batch)
                    for excess in (-1,0,1):
                        with self.subTest(source=tid,flags=flags,batch=wire_batch,excess=excess):
                            label=f'boundary-{tid}-{flags}-{wire_batch}-{excess}'
                            mall,handler=self.attach(tid,flags,label,CAP-amount*batch+excess,batch=batch)
                            packet=request(batch=wire_batch)
                            state=deepcopy(mall.store.state)
                            saved=mall.store.path.read_bytes()
                            bag=deepcopy(mall.items.bag.items)
                            result=handler.handle_request(0x3e80,packet)
                            if excess==1:
                                self.assertLess(error(result),0)
                                self.assertEqual(mall.store.state,state)
                                self.assertEqual(mall.store.path.read_bytes(),saved)
                                self.assertEqual(mall.items.bag.items,bag)
                                self.assertEqual(self.fixture.events[-1][1]['reason'],'reward_currency_capacity_exceeded')
                                draft=deepcopy(state);draft.wallets['shenbing_soul']-=1
                                mall.store._commit(draft);mall._restore()
                                self.assertEqual(error(handler.handle_request(0x3e80,packet)),0)
                                target=CAP
                            else:
                                self.assertEqual(error(result),0)
                                target=CAP+excess
                            self.assertEqual(mall.store.state.wallets['shenbing_soul'],target)
                            self.replay(tid,flags,label,mall,handler,packet)
                            self.coverage.append(dict(kind='capacity_boundary',source=tid,flags=flags,wire_batch=wire_batch,excess=excess))

    def test_failed_save_then_same_request_commits_at_exact_cap_and_replays(self):
        for tid,amount in SOURCES.items():
            for flags in (0,1):
                batch=3 if tid==2220449 else 1
                label=f'io-{tid}-{flags}'
                mall,handler=self.attach(tid,flags,label,CAP-amount*batch,batch=batch)
                packet=request(batch=batch)
                state=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();bag=deepcopy(mall.items.bag.items)
                with patch.object(mall.store,'_commit',side_effect=OSError('phase152 forced save failure')):
                    self.assertLess(error(handler.handle_request(0x3e80,packet)),0)
                self.assertEqual(mall.store.state,state)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                self.assertEqual(mall.items.bag.items,bag)
                self.assertEqual(error(handler.handle_request(0x3e80,packet)),0)
                self.assertEqual(mall.store.state.wallets['shenbing_soul'],CAP)
                self.replay(tid,flags,label,mall,handler,packet)
                self.coverage.append(dict(kind='save_failure',source=tid,flags=flags,batch=batch))
