"""商城→周享券兑换→货币道具使用→真实消费，所有库存仅临时档。"""
from collections import Counter
import copy,hashlib,json,struct
from pathlib import Path
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_reward_roots import consumer_rewards,reward_item_roots
from mall_promotions import reward_item_roots as mall_roots
from key_box_catalog import load_catalog as key_catalog
from native_items import NormalItem
from native_market import Market
from native_cultivation import Cultivation
from cultivation_adapters import adapters
import test_simple_gift_rewards as simple
from test_native_mall import request as buy_request

ROOT=Path(__file__).resolve().parents[1]
REWARDS={18010500:('bound_silver',5000000,16164,999),18023000:('xiuwei',3000000,16165,500)}


def code(packets):return int.from_bytes(packets[-1][13:17],'big',signed=True)


def packet(mid,body,flow=1):
    return struct.pack('>IIQQI',28+len(body),mid,flow,simple.ACTOR,mid)+body


def market_code(packets):
    return int.from_bytes(next(p for p in reversed(packets)if int.from_bytes(p[4:8],'big')==0x37dd and p[12]==2)[-4:],'big',signed=True)


def totals(state):
    result=Counter()
    for item in state.items:result[item.template_id,item.flags]+=getattr(item,'count',1)
    return result


class ConsumerRewardRootTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        simple.SimpleRewardsTests.setUpClass()
        cls.catalog=simple.SimpleRewardsTests.catalog;cls.gifts=simple.SimpleRewardsTests.gifts

    setUp=simple.SimpleRewardsTests.setUp
    attach=simple.SimpleRewardsTests.attach

    def use(self,mall,handler,tid,batch=1,tick=1):
        item=next(i for i in mall.store.state.items if i.template_id==tid)
        raw=simple.request(batch,tick,item.position)
        return handler.handle_request(0x3e80,raw),raw

    def sync_balance(self,packets,currency):
        op=0xd39 if currency=='xiuwei'else 0x6cd
        raw=next(p for p in packets if int.from_bytes(p[4:8],'big')==op)
        return struct.unpack_from('>Q',raw,12 if currency=='xiuwei'else 28)[0]

    def test_complete_verified_consumer_roots_and_original_rules(self):
        doc=consumer_rewards();expected=set(mall_roots(ROOT/'static/mall'));roots=set()
        for name in ('market_material_verification','craft_material_verification'):
            proof=json.loads((ROOT/f'static/mall/{name}_20261112.json').read_bytes())
            targets={p['template_id']for case in proof['cases']for p in case['products']}
            self.assertEqual(set(doc['by_producer'][name]),targets);roots.update(map(str,targets))
        keys=key_catalog();targets={g['template_id']for row in keys['items'].values()for key in row['keys']for g in key['choices']}
        self.assertEqual(set(doc['by_producer']['key_boxes']),targets);roots.update(map(str,targets))
        self.assertEqual(len(expected),2031);self.assertEqual(len(roots),43)
        campaign=json.loads((ROOT/'static/mall/campaign_coin_exchange_verification_20261119.json').read_bytes())
        campaign_roots={campaign['silver_box']['template']}
        vouchers=json.loads((ROOT/'static/mall/ordinary_voucher_redemption_verification_20261120.json').read_bytes())
        voucher_roots={*vouchers['source_gender_box_templates'],vouchers['tianji_bound_silver']['template']}
        self.assertEqual(set(doc['by_producer']['campaign_coin_exchange']),campaign_roots)
        self.assertEqual(set(doc['by_producer']['ordinary_voucher_redemption_20261120']),voucher_roots)
        later_rules=set(map(str,campaign_roots|voucher_roots))
        self.assertEqual(set(map(str,doc['roots'])),roots|later_rules)
        from charm_catalog import reward_uses
        self.assertEqual(reward_item_roots(ROOT/'static/mall'),expected|roots|later_rules|set(reward_uses()['roots']))
        full=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        for key,policy in doc['extra_item_policies'].items():
            self.assertEqual(policy,{f:full[key][f]for f in policy})
        empty=dict(doc,roots=[],extra_item_policies=reward_uses()['policies'])
        with patch('gift_reward_roots.consumer_rewards',return_value=empty),patch('gift_simple_rules.consumer_rewards',return_value=empty):
            before=load_catalog()
        independent_gender=set(map(str,vouchers['source_gender_box_templates']))
        self.assertEqual(len(independent_gender),5)
        for key in independent_gender:
            self.assertEqual(before['items'][key],self.gifts['items'][key])
            self.assertEqual(before['items'][key]['mode'],'native_gender')
        self.assertEqual(set(self.gifts['items'])-set(before['items']),(set(map(str,REWARDS))|later_rules)-independent_gender)
        self.assertFalse(set(before['items'])-set(self.gifts['items']))
        for key,rule in before['items'].items():self.assertEqual(self.gifts['items'][key],rule)
        self.assertEqual(set(self.gifts['unsupported']),set(before['unsupported'])-later_rules)

    def test_real_mall_gift_exchange_both_rewards_use_spend_reload_and_replay(self):
        mall,h=self.attach(2220250,1,name='full-chain');before=dict(mall.store.state.wallets)
        raw=buy_request([(10653,1,20800,1)])
        result=mall.handle_request(0x3a6b,raw);reply=next(p for p in result if int.from_bytes(p[4:8],'big')==0x3a6c)
        self.assertEqual(int.from_bytes(reply[12:16],'big',signed=True),0)
        self.assertEqual(mall.store.state.wallets,{**before,'bound_points':before['bound_points']-20800})
        self.assertEqual(code(self.use(mall,h,2491281)[0]),0)
        self.assertEqual(totals(mall.store.state)[3000383,1],50)
        market=Market(mall,'consumer-reward-chain',lambda *a,**kw:None,role=dict(level=200),clock=lambda:self.now)
        self.assertIsNotNone(market.handle_request(0x37de,packet(0x37de,struct.pack('>BQI',1,0,4278))))
        exchanged=[]
        for index,(tid,(currency,amount,shelf,_))in enumerate(REWARDS.items(),2):
            request=packet(0x37de,struct.pack('>BQIiI',2,0,4278,shelf,3),index)
            self.assertEqual(market_code(market.handle_request(0x37de,request)),0)
            self.assertEqual(totals(mall.store.state)[tid,1],3)
            exchanged.append(request)
        self.assertEqual(totals(mall.store.state)[3000383,1],38)
        paid=dict(mall.store.state.wallets);uses=[]
        for index,(tid,(currency,amount,_,_))in enumerate(REWARDS.items(),10):
            replies,request=self.use(mall,h,tid,3,index)
            self.assertEqual(code(replies),0);self.assertEqual(totals(mall.store.state)[tid,1],0)
            self.assertEqual(self.sync_balance(replies,currency),paid.get(currency,0)+3*amount)
            uses.append(request)
        gained={**paid,'bound_silver':paid.get('bound_silver',0)+15000000,'xiuwei':paid.get('xiuwei',0)+9000000}
        self.assertEqual(mall.store.state.wallets,gained)
        # Use the granted balances through existing real consumers, not a
        # synthetic transaction plan or direct wallet decrement.
        market.handle_request(0x37de,packet(0x37de,struct.pack('>BQI',1,0,4190),20))
        offer=market.offers[10253];self.assertEqual((offer.currency,offer.unit_price),('bound_silver',10000))
        self.assertEqual(market_code(market.handle_request(0x37de,packet(0x37de,struct.pack('>BQIiI',2,0,4190,10253,1),21))),0)
        self.assertTrue(any(i.template_id==4021001 for i in mall.store.state.items))
        engine=Cultivation(mall,dict(actor_id=simple.ACTOR,level=200,career=5),'consumer-reward-jingmai',
            lambda *a,**kw:None,adapters={'jingmai':adapters()['jingmai']},clock=lambda:1700000100.)
        raw=packet(0x458c,struct.pack('>BBBBH',0,3,0,0,0),22)
        replies=engine.handle_request(0x458c,raw)
        reply=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x458d)
        self.assertEqual(int.from_bytes(reply[12:16],'big',signed=True),0)
        self.assertIn(dict(channel=3,position=0,level=1),mall.store.state.cultivation['jingmai']['nodes'])
        self.assertEqual(mall.store.state.wallets,{**gained,'bound_silver':gained['bound_silver']-10000,'xiuwei':gained['xiuwei']-1})
        loaded,h2=self.attach(2220250,1,name='full-chain');expected=copy.deepcopy(mall.store.state)
        expected.items.sort(key=lambda i:(i.container,i.position))
        self.assertEqual(loaded.store.state,expected)
        saved=loaded.store.path.read_bytes()
        for tid,request in zip(REWARDS,uses):
            replies=h2.handle_request(0x3e80,request);self.assertEqual(code(replies),0)
            self.assertEqual(self.sync_balance(replies,REWARDS[tid][0]),loaded.store.state.wallets[REWARDS[tid][0]])
        self.assertEqual(loaded.store.path.read_bytes(),saved)

    def test_original_single_small_max_batches_both_source_flags_and_wire_balances(self):
        for tid,(currency,amount,_,maximum)in REWARDS.items():
            self.assertGreaterEqual(self.catalog.policies[tid].stack_limit,maximum+1)
            for batch in(1,3,maximum):
                for flags in(0,1):
                    name=f'{tid}-{batch}-{flags}';mall,h=self.attach(tid,batch+1,name=name,flags=flags)
                    wallets=dict(mall.store.state.wallets);reply,_=self.use(mall,h,tid,batch)
                    self.assertEqual(code(reply),0)
                    self.assertEqual(totals(mall.store.state),Counter({(tid,flags):1}))
                    expected={**wallets,currency:wallets.get(currency,0)+batch*amount}
                    self.assertEqual(mall.store.state.wallets,expected)
                    self.assertEqual(self.sync_balance(reply,currency),expected[currency])
                    loaded,_=self.attach(tid,1,name=name,flags=flags)
                    self.assertEqual(loaded.store.state,mall.store.state)

    def test_exact_capacity_and_one_unit_overflow_have_no_partial_mutation(self):
        for tid,(currency,amount,_,_)in REWARDS.items():
            maximum=self.gifts['items'][str(tid)]['wallet_capacity_checks'][0]['maximum']
            for extra in(0,1):
                mall,h=self.attach(tid,4,name=f'cap-{tid}-{extra}');state=copy.deepcopy(mall.store.state)
                state.wallets[currency]=maximum-3*amount+extra;mall.store._commit(state);mall._restore()
                before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes();reply,_=self.use(mall,h,tid,3)
                if extra:
                    self.assertLess(code(reply),0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                else:
                    self.assertEqual(code(reply),0);self.assertEqual(mall.store.state.wallets,{**before.wallets,currency:maximum})

    def test_batch_limit_cooldown_and_disk_failure_preserve_source_wallet_and_all_progress(self):
        for tid,(currency,amount,_,maximum)in REWARDS.items():
            mall,h=self.attach(tid,maximum+1,name=str(tid));mall.persist()
            before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
            self.assertLess(code(self.use(mall,h,tid,maximum+1)[0]),0)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk failed')):
                io_failed, _ = self.use(mall,h,tid)
                self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(code(self.use(mall,h,tid)[0]),0)
            before=copy.deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
            self.assertLess(code(self.use(mall,h,tid,tick=2)[0]),0)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.now+=.201;self.assertEqual(code(self.use(mall,h,tid,tick=2)[0]),0)
            self.assertEqual(mall.store.state.wallets[currency],2*amount)

    def test_wallet_only_rewards_work_in_full_bag_and_complete_104_slot_role_copy(self):
        for tid,(currency,amount,_,_)in REWARDS.items():
            mall,h=self.attach(tid,1,name=f'full-bag-{tid}')
            mall.items.bag.items.update({(2,p):NormalItem(2002018,100+p,9999,p)for p in range(32)if p!=7})
            mall.persist();wallets=dict(mall.store.state.wallets)
            self.assertEqual(code(self.use(mall,h,tid)[0]),0)
            self.assertEqual(totals(mall.store.state),Counter({(2002018,0):31*9999}))
            self.assertEqual(mall.store.state.wallets,{**wallets,currency:wallets.get(currency,0)+amount})
            name=f'104-{tid}';(self.root/(name+'.mall.json')).write_bytes((ROOT/'static/items/reported_discard_input_20261111.json').read_bytes())
            mall,h=self.attach(tid,1,name=name);state=copy.deepcopy(mall.store.state)
            occupied={(i.container,i.position)for i in state.items};slot=next(p for p in range(state.bag_slots)if(2,p)not in occupied)
            state.items.append(NormalItem(tid,state.next_guid,3,slot,flags=1));state.next_guid+=1
            mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state)
            self.assertEqual(code(self.use(mall,h,tid,3)[0]),0);after=copy.deepcopy(mall.store.state)
            self.assertEqual(after.bag_slots,104);self.assertEqual(after.installed_bags,before.installed_bags)
            expected=totals(before);expected[tid,1]-=3;self.assertEqual(totals(after),+expected)
            self.assertEqual(after.wallets,{**before.wallets,currency:before.wallets.get(currency,0)+3*amount})
            self.assertTrue(all(after.receipts[k]==v for k,v in before.receipts.items()))
            self.assertEqual(len(after.receipts),len(before.receipts)+1)
            self.assertEqual(after.gift_ready_at,{**before.gift_ready_at,tid:self.now+.2})
            after.items=before.items;after.wallets=before.wallets;after.receipts=before.receipts;after.gift_ready_at=before.gift_ready_at
            self.assertEqual(after,before)


if __name__=='__main__':unittest.main()
