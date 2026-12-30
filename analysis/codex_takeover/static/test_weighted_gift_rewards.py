"""原普通掉落权重区间、固定奖励、批量、空额外奖励和原子存档。"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,json,struct,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gift_catalog import load_catalog,reward_grants
from gift_weighted_rules import (ANNIVERSARY_BAG,DRAGON_FORTUNE_BAG,QIZHEN_BAG,SHENBING_MATERIAL_BOXES,SISI_BAG,
    RELIC_MATERIAL_BOX,SPECIAL_OFFER_WRAPPERS,TAMBOURINE_GIFT,compile_weighted)
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog

ROOT=Path(__file__).resolve().parents[1];ACTOR=281475032260659
FIXED={2490962:{},2220215:{1801570:3},2220401:{1801578:1,2220213:10,450041001:15},
       2220402:{10701030:20,1801578:1,1801596:1},2220406:{150241:10,1801578:1,3000383:1},
       2220416:{2220213:5,1801578:1,3000383:1,450041001:30},
       2220446:{1001808:1,1801401:6,1801402:2},2220449:{150021:6,10701030:40},
       2491891:{151202:1,151301:36,151302:6},2220447:{},2491283:{2491278:1},2491082:{},SISI_BAG:{},QIZHEN_BAG:{},
       TAMBOURINE_GIFT:{450041001:50,2491129:2},ANNIVERSARY_BAG:{2491550:1},RELIC_MATERIAL_BOX:{},
       DRAGON_FORTUNE_BAG:{},3000525:{},2491497:{2491498:1}}
MONEY={2220215:{'bound_silver':1000000},2220401:{'bound_silver':1500000},
       2220402:{'bound_silver':2000000},2220406:{'bound_silver':2000000},
       2220416:{'bound_silver':2000000},2220449:{'bound_silver':10500000,'shenbing_soul':70},2220447:{'qingmei_tokens':60},
       TAMBOURINE_GIFT:{'bound_silver':2000000}}


def request(batch=1,tick=1):
    body=struct.pack('>BBHBIHHHi',3,2,7,0,0,batch,0,0,77)
    return struct.pack('>IIIIQI',28+len(body),0x3e80,0,tick,ACTOR,0x3e80)+body


def totals(state):
    result=Counter()
    for i in state.items:result[i.template_id]+=getattr(i,'count',1)
    return result


class WeightedGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=MallCatalog();cls.gifts=load_catalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
        cls.controls={r['id']:r for r in cls.audit['controls']};cls.drops={r['id']:r for r in cls.audit['drops']}
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.events=[]
    def attach(self,tid,count=1,name='role',*,flags=0):
        owner=NS(actor=ACTOR,save_path=self.root/(name+'.json'),bag=NS(items={(2,7):NormalItem(tid,5,count,7,flags=flags)},
            effect_handler=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
        mall=Mall(owner,'test',lambda *a,**kw:None,catalog=self.catalog)
        return mall,Gifts(mall,dict(actor_id=ACTOR,career=5,level=200),'test',
            lambda kind,**kw:self.events.append((kind,kw)),catalog=self.gifts,clock=lambda:100.)
    def test_catalog_recovers_only_complete_ordinary_pools(self):
        rules={int(k):r for k,r in self.gifts['items'].items()if r.get('mode')=='native_weighted_normal'}
        palette_boxes=(3000526,3000623,3000624,3000672,3000673,3000714,3000715,3000758,3000759)
        fixed=FIXED|dict.fromkeys(palette_boxes,())
        self.assertEqual(set(rules),(fixed.keys()|SHENBING_MATERIAL_BOXES.keys())-{2491102})
        for tid,row in rules.items():
            self.assertEqual(row['script'],self.rows[str(tid)]['other_effect'])
            if tid in SHENBING_MATERIAL_BOXES:
                draw,=row['weighted_draws']
                self.assertEqual((draw['control_id'],draw['total_weight']),(0,99))
                self.assertEqual([choice['weight']for choice in draw['choices']],[33,33,33])
                self.assertEqual({g['template_id']for g in reward_grants(row)},
                    set(range(SHENBING_MATERIAL_BOXES[tid],SHENBING_MATERIAL_BOXES[tid]+3)))
                continue
            self.assertIn('original server function is not recovered',row['policy'])
            targets=[]
            for draw in row['weighted_draws']:
                control=self.controls[draw['control_id']]
                self.assertEqual(control['type'],5 if tid in (
                    QIZHEN_BAG,SISI_BAG,TAMBOURINE_GIFT,ANNIVERSARY_BAG,RELIC_MATERIAL_BOX,DRAGON_FORTUNE_BAG) else 1)
                original=[self.drops[i]for i in control['drop_ids']]
                self.assertEqual([c['drop_id']for c in draw['choices']],control['drop_ids'])
                self.assertEqual(draw['total_weight'],sum(d['prob']for d in original))
                for choice,drop in zip(draw['choices'],original):
                    self.assertEqual((choice['weight'],choice['reward_id']),(drop['prob'],drop['reward_id']))
                    reward=self.audit['rewards'][str(drop['reward_id'])]
                    self.assertEqual([(g['template_id'],g['count'],g['bound'])for g in choice['grants']],
                        list(zip(reward['item_ids'],reward['item_counts'],map(bool,reward['item_bind']))))
                    targets.extend(reward['item_ids'])
            self.assertEqual({g['template_id']for g in reward_grants(row)},set(fixed[tid])|set(targets))
    def test_every_original_weight_interval_both_ends_deliver_exactly_then_reload_retry(self):
        for tid in FIXED:
            draw=self.gifts['items'][str(tid)]['weighted_draws'][0];control=self.controls[draw['control_id']]
            start=0
            for drop_id in control['drop_ids']:
                drop=self.drops[drop_id];reward=self.audit['rewards'][str(drop['reward_id'])]
                for ticket in sorted({start,start+drop['prob']-1}):
                    with self.subTest(item=tid,drop=drop_id,ticket=ticket):
                        name=f'{tid}-{drop_id}-{ticket}';mall,h=self.attach(tid,name=name)
                        before=dict(mall.store.state.wallets);calls=[]
                        def choose(total):calls.append(total);return ticket
                        h.randbelow=choose;result=h.handle_request(0x3e80,request())
                        self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                        self.assertEqual(calls,[draw['total_weight']])
                        expected=Counter(FIXED[tid]);expected.update(dict(zip(reward['item_ids'],reward['item_counts'])))
                        self.assertEqual(totals(mall.store.state),expected)
                        for key,amount in MONEY.get(tid,{}).items():self.assertEqual(mall.store.state.wallets[key],before.get(key,0)+amount)
                        for grant_id,flag in zip(reward['item_ids'],reward['item_bind']):
                            expected_flag=int(bool(flag)or self.audit['item_policies'][str(grant_id)]['binding']==2)
                            self.assertEqual(next(i.flags for i in mall.store.state.items if i.template_id==grant_id),expected_flag)
                        event=next(e for k,e in reversed(self.events)if k=='gift_opened')
                        self.assertEqual(event['weighted_draws'],[dict(control_id=control['id'],drop_id=drop_id,reward_id=reward['id'])])
                        loaded,h2=self.attach(tid,name=name);saved=loaded.store.path.read_bytes()
                        self.assertEqual(loaded.store.state.items,mall.store.state.items)
                        h2.randbelow=lambda n:self.fail('committed retry must not draw again')
                        self.assertEqual(struct.unpack_from('>i',h2.handle_request(0x3e80,request())[-1],13)[0],0)
                        self.assertEqual(loaded.store.path.read_bytes(),saved)
                start+=drop['prob']
    def test_batch_three_preserves_all_fixed_rewards_wallets_and_independent_draws(self):
        for tid in (2220416,2220446,2220449,TAMBOURINE_GIFT,ANNIVERSARY_BAG,RELIC_MATERIAL_BOX):
            with self.subTest(item=tid):
                mall,h=self.attach(tid,3,name=str(tid));before=dict(mall.store.state.wallets)
                draw=self.gifts['items'][str(tid)]['weighted_draws'][0]
                indices=[0,1,len(draw['choices'])-1];tickets=[];expected=Counter({k:v*3 for k,v in FIXED[tid].items()})
                for index in indices:
                    tickets.append(sum(c['weight']for c in draw['choices'][:index]))
                    reward=self.audit['rewards'][str(draw['choices'][index]['reward_id'])]
                    expected.update(dict(zip(reward['item_ids'],reward['item_counts'])))
                source=iter(tickets);h.randbelow=lambda n:next(source)
                result=h.handle_request(0x3e80,request(3));self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                self.assertEqual(totals(mall.store.state),expected)
                for key,count in MONEY.get(tid,{}).items():self.assertEqual(mall.store.state.wallets[key],before.get(key,0)+3*count)
                event=next(e for k,e in reversed(self.events)if k=='gift_opened')
                self.assertEqual(len(event['weighted_draws']),3);self.assertEqual(event['consumed'],3)
    def test_offline_drop_batch_sources_keep_fixed_common_reward_and_replay(self):
        for tid,control_id,limit in ((2491510,1144,999),(2491521,1150,99)):
            with self.subTest(item=tid):
                rule=self.gifts['items'][str(tid)]
                self.assertEqual((rule['mode'],rule['batch_max'],rule['weighted_draws'][0]['control_id']),
                                 ('offline_original_drop_pool',limit,control_id))
                mall,h=self.attach(tid,2,name=str(tid));mall.persist()
                before_state=copy.deepcopy(mall.store.state);before_bytes=mall.store.path.read_bytes()
                before=mall.store.state.wallets.get('bound_silver',0)
                calls=[];h.randbelow=lambda total:(calls.append(total) or 0)
                with patch('native_purchase_store.os.replace',side_effect=OSError('offline drop atomicity probe')):
                    failed=h.handle_request(0x3e80,request(2))
                self.assertEqual(int.from_bytes(failed[0][13:17],'big',signed=True),-120008)
                self.assertEqual(mall.store.state,before_state)
                self.assertEqual(mall.store.path.read_bytes(),before_bytes)
                calls.clear()
                result=h.handle_request(0x3e80,request(2))
                self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                event=next(e for k,e in reversed(self.events)if k=='gift_opened')
                self.assertEqual([draw['control_id']for draw in event['weighted_draws']],[control_id,control_id])
                self.assertEqual(len(calls),2)
                pool=rule['weighted_draws'][0]
                expected=Counter({grant['template_id']:grant['count']*2 for grant in rule['grants']})
                added_silver=sum(grant['count'] for grant in rule['wallet_grants'])*2
                for outcome in event['weighted_draws']:
                    choice=next(choice for choice in pool['choices'] if choice['drop_id']==outcome['drop_id'])
                    for grant in choice['grants']:
                        expected[grant['template_id']]+=grant['count']
                    added_silver+=sum(grant['count'] for grant in choice['wallet_grants'])
                self.assertEqual(totals(mall.store.state),expected)
                self.assertEqual(mall.store.state.wallets['bound_silver'],before+added_silver)
                progress=mall.store.state.gift_generic[str(control_id)]
                self.assertEqual((progress['opened'],len(progress['received'])),(2,2))
                reopened,replay=self.attach(tid,2,name=str(tid));saved=reopened.store.path.read_bytes()
                replay.randbelow=lambda total:self.fail('committed offline drop replay must not reroll')
                self.assertEqual(struct.unpack_from('>i',replay.handle_request(0x3e80,request(2))[-1],13)[0],0)
                self.assertEqual(reopened.store.path.read_bytes(),saved)
    def test_original_empty_extra_reward_keeps_guaranteed_rewards_at_batch_limit(self):
        mall,h=self.attach(2220449,99);h.randbelow=lambda n:n-1
        self.assertEqual(struct.unpack_from('>i',h.handle_request(0x3e80,request(99))[-1],13)[0],0)
        self.assertEqual(totals(mall.store.state),Counter({k:v*99 for k,v in FIXED[2220449].items()}))
        self.assertEqual(mall.store.state.wallets['bound_silver'],10500000*99)
        self.assertEqual(len(next(e for k,e in self.events if k=='gift_opened')['weighted_draws']),99)

    def test_special_offer_earned_boxes_and_fixed_wrappers_keep_original_counts_and_binding(self):
        from gift_decoded_cached_rules import PENDING_SPECIAL_OFFER_BOXES, SPECIAL_OFFER_USE_NOTICE
        from native_system_chat import build_system_chat

        for tid in PENDING_SPECIAL_OFFER_BOXES:
            mall, gifts = self.attach(tid, 2, name=f'held-{tid}')
            mall.store.wall_clock=lambda:1795120000
            mall.persist()
            saved=mall.store.path.read_bytes()
            gifts.randbelow=lambda total:self.fail('unrecovered pool must never roll')
            result=gifts.handle_request(0x3e80,request(2))
            self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],-120008)
            self.assertIn(build_system_chat(SPECIAL_OFFER_USE_NOTICE,server_time=1795120000),result)
            self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(totals(mall.store.state),{tid:2})

        targets=dict(zip((*range(1410055,1410061),20201089,20201090,20201091),
                         (1082101,1082102,1082103,1082201,1082202,1082203,1082401,1082402,1082403),strict=True))
        targets.update({source:result for source,(result,_) in SPECIAL_OFFER_WRAPPERS.items()})
        for tid,target in targets.items():
            with self.subTest(item=tid):
                mall,gifts=self.attach(tid,name=f'wrapper-{tid}')
                result=gifts.handle_request(0x3e80,request())
                self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                reward,=mall.store.state.items
                self.assertEqual((reward.template_id,reward.count,reward.flags),(target,1,1))
                reopened,_=self.attach(tid,name=f'wrapper-{tid}')
                self.assertEqual(reopened.store.state.items,[reward])

    def test_literal_home_blueprint_wrappers_inherit_binding(self):
        for tid, target in ((2490045, 575003), (2490046, 575004), (2490047, 571002)):
            for flags in (0, 1):
                with self.subTest(wrapper=tid, flags=flags):
                    name = f'wrapper-{tid}-{flags}'
                    mall, gifts = self.attach(tid, name=name, flags=flags)
                    packet = request()
                    gifts.role['level'] = 39
                    replies = gifts.handle_request(0x3e80, packet)
                    self.assertEqual(struct.unpack_from('>i', replies[-1], 13)[0], -120008)
                    self.assertEqual(totals(mall.store.state), {tid: 1})
                    gifts.role['level'] = 40
                    replies = gifts.handle_request(0x3e80, packet)
                    self.assertEqual(struct.unpack_from('>i', replies[-1], 13)[0], 0)
                    reward, = mall.store.state.items
                    self.assertEqual((reward.template_id, reward.count, reward.flags), (target, 1, flags))
                    reopened, replay = self.attach(tid, name=name, flags=flags)
                    self.assertEqual(reopened.store.state.items, [reward])
                    saved = reopened.store.path.read_bytes()
                    replies = replay.handle_request(0x3e80, packet)
                    self.assertEqual(struct.unpack_from('>i', replies[-1], 13)[0], 0)
                    self.assertEqual(reopened.store.path.read_bytes(), saved)

    def test_relic_material_box_max_batch_and_replay(self):
        mall,gifts=self.attach(RELIC_MATERIAL_BOX,100)
        mall.persist()
        before=mall.store.path.read_bytes()
        self.assertEqual(struct.unpack_from('>i',gifts.handle_request(0x3e80,request(100))[-1],13)[0],-120008)
        self.assertEqual(mall.store.path.read_bytes(),before)
        choices=iter(list(range(9))*11)
        gifts.randbelow=lambda total:next(choices)
        result=gifts.handle_request(0x3e80,request(99,tick=2))
        self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
        expected={RELIC_MATERIAL_BOX:1}
        expected.update({tid:11 for tid in (*range(1410055,1410061),20201089,20201090,20201091)})
        self.assertEqual(totals(mall.store.state),expected)
        reopened,replay=self.attach(RELIC_MATERIAL_BOX)
        replay.randbelow=lambda total:self.fail('committed retry must never reroll')
        saved=reopened.store.path.read_bytes()
        self.assertEqual(struct.unpack_from('>i',replay.handle_request(0x3e80,request(99,tick=2))[-1],13)[0],0)
        self.assertEqual(reopened.store.path.read_bytes(),saved)
    def test_full_bag_disk_failure_and_overuse_keep_box_and_wallet(self):
        mall,h=self.attach(2220402,2);h.randbelow=lambda n:0
        for pos in range(32):
            if pos!=7:mall.items.bag.items[(2,pos)]=NormalItem(2002018,100+pos,9999,pos)
        mall.persist();saved=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request())[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.store.state,state)
        mall,h=self.attach(2220449,2,name='disk');h.randbelow=lambda n:0;mall.persist();saved=mall.store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request(3))[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            io_failed = h.handle_request(0x3e80,request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(),saved);self.assertEqual(mall.items.bag.items[(2,7)].count,2)
    def test_complete_batch_currency_capacity_rejects_without_partial_rewards(self):
        mall,h=self.attach(2220449,3);h.randbelow=lambda n:n-1
        proposed=copy.deepcopy(mall.store.state);proposed.wallets['bound_silver']=500000000000-10500000*3+1
        mall.store._commit(proposed);before=mall.store.path.read_bytes();state=copy.deepcopy(mall.store.state)
        self.assertLess(struct.unpack_from('>i',h.handle_request(0x3e80,request(3))[-1],13)[0],0)
        self.assertEqual(mall.store.path.read_bytes(),before);self.assertEqual(mall.store.state,state)
        self.assertFalse(any(k=='gift_opened'for k,e in self.events))
    def test_compiler_rejects_hidden_effects_pity_nonreplacement_expiry_and_other_rewards(self):
        row=self.rows['2220449']
        for change in(dict(other_effect=row['other_effect']+';evil()'),dict(condition='return HasVIP()'),dict(cost_item=1)):
            with self.subTest(change=change),self.assertRaises(ValueError):compile_weighted(dict(row,**change),self.catalog.items,self.audit)
        for field,value in(('type',1),('guarantee_num',10),('step_right',20),('limit_type',1),('expired',1),('generic_not_put_back',1)):
            audit=copy.deepcopy(self.audit)
            first=self.controls[1066]['drop_ids'][0]
            next(d for d in audit['drops']if d['id']==first)[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):compile_weighted(row,self.catalog.items,audit)
        audit=copy.deepcopy(self.audit);audit['item_policies']['2220449']['expire_duration']=60
        with self.assertRaises(ValueError):compile_weighted(row,self.catalog.items,audit)
        audit=copy.deepcopy(self.audit);rid=self.drops[self.controls[1066]['drop_ids'][0]]['reward_id'];audit['rewards'][str(rid)]['money_types']=[19]
        with self.assertRaises(ValueError):compile_weighted(row,self.catalog.items,audit)


if __name__=='__main__':unittest.main()
