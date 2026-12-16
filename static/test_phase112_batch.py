from collections import Counter
from copy import copy,deepcopy
from dataclasses import asdict,replace
from hashlib import sha256
import json
import unittest
from unittest.mock import Mock,patch

from achievement_events import record_changes
from gm_core import execute
from native_items import NormalItem,build_used
from native_purchase_store import Offer,PurchaseStore
from native_gifts import Gifts
from static import test_phase112_lotus_bundle as lotus
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
import gift_cooldowns


class BatchRules(unittest.TestCase):
    setUpClass=classmethod(lotus.LotusRules.setUpClass.__func__)
    setUp=lotus.LotusRules.setUp
    connect=lotus.LotusRules.connect

    def test_original_batch_and_level_boundaries_all_twelve_sources(self):
        for key,rule in self.baseline['expected_rules'].items():
            for label,level,batch in [('level',rule['min_level']-1,1),('batch',150,rule['batch_max']+1)]:
                with self.subTest(source=key,boundary=label):
                    count=min(batch,self.mall_catalog.policies[int(key)].stack_limit)
                    mall,gifts,_=self.connect(int(key),label=key+label,level=level,count=count)
                    mall.persist();before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                    self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=()))),0)
                    self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))

    def test_both_flags_two_four_stage_weekly_chains_shared_seven_day_boundary_and_cold(self):
        self.assertEqual(self.baseline['shared_group_policy_records_checked'],len(self.policies))
        self.assertEqual({tuple(v) for v in self.baseline['original_shared_groups'].values()},{group for tid,group in gift_cooldowns.SHARED_SOURCES.items() if 3000345 <= tid <= 3000352})
        for flags in (0,1):
            self.mono[0]=100.;self.wall[0]=1796011200.
            label=f'weekly{flags}';mall,gifts,_=self.connect(3000345,flags=flags,label=label)
            # Both root sources are test inputs. All later stages must be actual rewards.
            mall.store.policies=self.mall_catalog.policies
            state=deepcopy(mall.store.state)
            state.items.append(NormalItem(3000349,mall.store.allocate_guid(state,{i.guid for i in state.items}),1,8,flags=flags))
            mall.store._commit(state);mall._restore();initial=dict(state.wallets)
            tick=0;receipts=[];pending={}
            for stage in range(4):
                for first,amount in ((3000345,8888),(3000349,2888)):
                    tid=first+stage;item=next(i for i in mall.store.state.items if i.template_id==tid)
                    tick+=1;raw=pending.get(first) or request(tick=tick,slot=item.position,actor=mall.actor,indices=(),amounts=())
                    before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase112 weekly')) as failed:
                        self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
                    self.assertEqual(result(packets:=gifts.handle_request(0x3E80,raw)),0,self.events[-2:])
                    receipts.append(raw);self.assertIn(build_used(tid,1,1),packets)
                    self.assertEqual(mall.store.state.wallets['bound_points']-before.wallets['bound_points'],amount)
                    self.assertFalse(any(i.template_id==tid for i in mall.store.state.items))
                    self.assertEqual({k:v for k,v in mall.store.state.gift_ready_at.items() if k in range(first,first+4)},dict.fromkeys(range(first,first+4),self.mono[0]+604800))
                    if stage<3:
                        next_item=next(i for i in mall.store.state.items if i.template_id==tid+1)
                        self.assertEqual((next_item.count,next_item.flags,next_item.expire_time,next_item.expire_duration),(1,1,0,0))
                        tick+=1;blocked=request(tick=tick,slot=next_item.position,actor=mall.actor,indices=(),amounts=());pending[first]=blocked
                        after,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                        self.assertLess(result(gifts.handle_request(0x3E80,blocked)),0)
                        self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(after,saved))
                expected=deepcopy(mall.store.state);expected.items.sort(key=lambda i:i.position)
                role=gifts.role
                mall.store=PurchaseStore(mall.store.path,mall.actor,self.mall_catalog.policies,
                    wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])
                mall._restore();gifts=Gifts(mall,role,'phase51-session',lambda event,**kw:self.events.append((event,kw)),catalog=self.rules)
                self.assertEqual(mall.store.state,expected)
                saved=mall.store.path.read_bytes()
                for raw in receipts:self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                if stage<3:
                    self.mono[0]+=604799.999;self.wall[0]+=604799.999
                    for raw in pending.values():self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
                    self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(expected,saved))
                    self.mono[0]=round(self.mono[0]+.001,3);self.wall[0]=round(self.wall[0]+.001,3)
            self.assertEqual(mall.store.state.items,[])
            self.assertEqual(mall.store.state.wallets,dict(initial,bound_points=initial['bound_points']+4*(8888+2888)))

    def test_cooldown_persistence_rejects_out_of_range_and_unknown_keys(self):
        ready=dict.fromkeys(range(3000345,3000349),100.+604800)
        saved=gift_cooldowns.encode(ready,1000.,100.)
        self.assertEqual(gift_cooldowns.decode(saved,1000.,1000.,100.),ready)
        self.assertEqual(gift_cooldowns.decode(saved,1000.,1000.+604800,100.),{})
        changed=dict(ready);changed[3000345]+=.002
        with self.assertRaisesRegex(ValueError,'exceeds original duration'):gift_cooldowns.encode(changed,1000.,100.)
        with self.assertRaisesRegex(ValueError,'Unknown original'):gift_cooldowns.encode({999999999:101.},1000.,100.)
        with self.assertRaisesRegex(ValueError,'exceeds original duration'):gift_cooldowns.decode({'3000345':605800.002},1000.,1000.,100.)


class BatchSessions(unittest.TestCase):
    setUpClass=classmethod(lotus.LotusSessions.setUpClass.__func__)
    enter=lotus.LotusSessions.enter
    cold=lotus.LotusSessions.cold
    unchanged=lotus.LotusSessions.unchanged
    use_request=lotus.LotusSessions.use_request
    learn=lotus.LotusSessions.learn
    action=lotus.LotusSessions.action
    recover=lotus.LotusSessions.recover

    def use_gift(self,f,s,m,tid,quantity,*,weighted=False):
        item=next(i for i in m.store.state.items if i.template_id==tid)
        f.mono[0]+=1;raw=self.use_request(f,item,quantity)
        rule=s.gifts.catalog['items'][str(tid)]
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        expected.items.remove(item)
        if item.count>quantity:expected.items.append(replace(item,count=item.count-quantity))
        planned=[(g,quantity) for g in rule['grants']]
        if weighted:
            pool,=rule['weighted_draws'];self.assertEqual(pool['total_weight'],1000)
            self.assertEqual([c['weight'] for c in pool['choices']],[120,35,3,1,841])
            planned.extend((g,1) for _ in range(quantity) for g in pool['choices'][0]['grants'])
        entries=[]
        for index,(grant,count) in enumerate(planned):
            offer=Offer(f'use.{tid}.1.{index}',grant['template_id'],grant['count'],'points',0,1)
            m.store._deliver(expected,offer,count);entries.append(dict(asdict(offer),quantity=count))
        for grant in rule['wallet_grants']:expected.wallets[grant['currency']]+=grant['count']*quantity
        marker=dict(asdict(Offer(f'use.{tid}.1.0',tid,1,'points',0,1)),quantity=quantity)
        expected.receipts['gift.'+s.gifts.nonce+'.'+sha256(raw).hexdigest()]=dict(lines=entries or [marker])
        expected.gift_ready_at={tid:end for tid,end in expected.gift_ready_at.items() if end>f.mono[0]}
        expected.gift_ready_at[tid]=f.mono[0]+rule['cooldown_ms']/1000
        record_changes(before,expected,m.store)
        rng=Mock(return_value=0)
        with patch.object(s.gifts,'randbelow',rng):
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase112 batch consume')) as failed:
                self.assertLess(result(s.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved);rng.reset_mock()
            replies=s.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(m.store.state,expected)
        self.assertEqual([c.args for c in rng.call_args_list],[(1000,)]*quantity if weighted else [])
        self.assertIn(build_used(tid,quantity,1),replies)
        saved=m.store.path.read_bytes();s.handle_request(0x3E80,raw);self.unchanged(m,expected,saved)
        return s.gifts.nonce,raw

    def test_both_flags_qinian_parent_batch3_original_weighted_child_and_currency_cold_replay(self):
        f,s,m,base=lotus.family_items_make(self,family=False)
        for flags in (0,1):
            m.store._commit(deepcopy(base));m._restore();f.tick+=1
            execute(m,dict(action='grant',template_id=20251076,count=3,bound=flags),f'{f.tick:032x}')
            history=[self.use_gift(f,s,m,20251076,3)]
            self.assertEqual(lotus.fixed.totals(m.store.state.items)-lotus.fixed.totals(base.items),Counter({20251086:3,2491497:6}))
            s,m=self.cold(f,s,m)
            history.append(self.use_gift(f,s,m,20251086,3))
            self.assertEqual(m.store.state.wallets['bound_silver']-base.wallets['bound_silver'],15840000)
            history.append(self.use_gift(f,s,m,2491497,6,weighted=True))
            self.assertEqual(lotus.fixed.totals(m.store.state.items)[2491498],12)
            history.append(self.use_gift(f,s,m,2491498,12))
            self.assertEqual(m.store.state.wallets['bound_points']-base.wallets['bound_points'],7056)
            s,m=self.cold(f,s,m);self.recover(s,m,history,[])
        s.close()

    def test_both_flags_daily_kindness_original_bound_book_learn_entry_and_cold_replay(self):
        f,s,m,base=lotus.family_items_make(self,family=False)
        for flags in (0,1):
            m.store._commit(deepcopy(base));m._restore();f.tick+=1
            execute(m,dict(action='grant',template_id=2491414,count=1,bound=flags),f'{f.tick:032x}')
            opening=self.use_gift(f,s,m,2491414,1)
            book,=[i for i in m.store.state.items if i.template_id==2020294]
            self.assertEqual((book.flags,book.expire_time,book.expire_duration),(1,0,0))
            s,m=self.cold(f,s,m);learn=self.learn(f,s,m,2020294)
            s,m=self.cold(f,s,m);self.recover(s,m,[opening],[])
            old=copy(s.skill_books);old.nonce=learn[0]
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertEqual(result(old.handle_request(0x3E80,learn[1])),0);self.unchanged(m,before,saved)
            self.action(s,skill=20201591)
        s.close()
