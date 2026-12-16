from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_simple_rules import compile_simple,unbound_silver_limits
from gift_decoded_cached_rules import compile_pool
from gm_core import execute
from native_equipment_catalog import EquipmentCatalog
from native_items import EquipmentItem
from native_mall_catalog import MallCatalog
from native_item_lifetime import initial_fields
from money_protocol import build_money_sync
from static import test_phase114_batch as common
from static import test_phase116_batch as equipment
from static import test_phase117_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
import serialized_appearance_catalog as serialized

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'

@cache
def resources():return json.loads((OUT/'phase118_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_all52_sources_both_flags_full_state_atomic_retry_hot_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_all52_levels_batch_bag_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_all_weight_interval_ends_rounds_and_probability_boundaries=previous.BatchRules.test_all_random_weight_ends_and_probability_boundaries

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources()
        cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])

    def test_exact52_definitions234_original_records3935_prior_rules_and_backlog(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3987,2470))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual((len(b['expected_rules']),len(b['original_rows']),len(b['original_pools'])),(52,234,38))
        for key,rule in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],rule,key)
        for key,digest in b['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        for key,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233)
            self.assertFalse(any(v['policy'][k]for k in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')),key)
        for tid in b['candidate_ids']:
            row=b['original_rows'][str(tid)]['row']
            self.assertFalse(any(row['nGCDGroupIDArray'])or any(row['fGCDLengthArray']),tid)

    def test_all_original_branches_both_flags_and_each_wallet_capacity(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for flags in (0,1):
                            m,g,_=self.connect(tid,flags=flags,label=f'branch-{tid}-{pi}-{gi}-{ci}-{flags}')
                            raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                            grants,wallets,tickets,sizes,_=common.plan(rule,selected=(pi,gi),index=ci)
                            expected=common.expected_gift(m,g,rule,m.store.state.items[0],raw,1,grants,wallets)
                            g.randbelow=Mock(side_effect=tickets)
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:])
                            self.assertEqual(m.store.state,expected)
                            self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
            grants,wallets,tickets,_,_=common.plan(rule)
            capacities={c['currency']:c['maximum']for c in rule.get('wallet_capacity_checks',[])}
            if any(g['currency']=='silver'for g in wallets):capacities['silver']=unbound_silver_limits()[149]
            for currency,cap in capacities.items():
                credit=sum(g['count']for g in wallets if g['currency']==currency)
                self.assertGreater(credit,0)
                for over in (0,1):
                    m,g,_=self.connect(tid,label=f'cap-{tid}-{currency}-{over}')
                    draft=deepcopy(m.store.state);draft.wallets[currency]=cap-credit+over
                    m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                    g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:
                        self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((code,m.store.state.wallets[currency]),(0,cap))

    def test_six_currency_only_pools_exact_raw_money_weights_wire_and_no_phantom_items(self):
        expected={88250:([5000,8000,11000,15000],[1,1,1,1]),88306:([880000,280000,80000],[5,15,80]),1000513:([3000000],[1]),1000515:([8000000],[1]),2002044:([1000000,500000,250000,200000,150000,100000],[1,2,5,10,42,40]),2420028:([20000000],[1])}
        self.assertEqual(set(self.baseline['wallet_only_ids']),set(expected))
        for tid,(counts,weights)in expected.items():
            rule=self.rules['items'][str(tid)];pool,=rule['cached_pools'];group,=pool['groups']
            original=self.baseline['original_pools'][str(pool['pool_id'])]
            parcel,=original['m_vecNpcDropParcels'];rawgroup,=parcel['m_vecNpcDropItemGroups'];nodes=rawgroup['m_vecNpcDropItems']
            self.assertEqual([(n['m_enType'],n['m_nItemId'],n['m_enMoneyType'])for n in nodes],[(2,0,1)]*len(counts))
            self.assertEqual([n['m_nCount']for n in nodes],counts);self.assertEqual([n['m_nWeight']for n in nodes],weights)
            self.assertEqual((rule['grants'],rule['wallet_grants'],reward_grants(rule)),([],[],[]))
            self.assertEqual(group['total_weight'],sum(weights))
            self.assertEqual([c['wallet_grants']for c in group['choices']],[[dict(currency='bound_silver',count=count)]for count in counts])
            for ci,credit in enumerate(counts):
                for flags in (0,1):
                    m,g,_=self.connect(tid,flags=flags,label=f'wallet-wire-{tid}-{ci}-{flags}',free=[])
                    m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
                    wire=bytearray(m.money());struct.pack_into('>Q',wire,28,m.store.state.wallets.get('bound_silver',0)+credit)
                    before=deepcopy(m.store.state);_,_,tickets,_,_=common.plan(rule,index=ci,selected=(0,0),edge=True);g.randbelow=Mock(side_effect=tickets)
                    replies=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
                    self.assertEqual(result(replies),0);self.assertIn(bytes(wire),replies)
                    self.assertEqual({i.guid for i in m.store.state.items},{i.guid for i in before.items if i.template_id!=tid})
                    self.assertFalse(any(i.template_id==tid for i in m.store.state.items))

    def test_strict_source_scripts_conditions_pool_controls_and_lifetimes(self):
        b=self.baseline;pol={k:v['policy']for k,v in b['original_rows'].items()}
        rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits)
        decoded={int(k):v for k,v in b['original_pools'].items()};bindings={int(k):v['binding']for k,v in pol.items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return IsVIP()'),dict(other_effect=row['other_effect']+'UnknownCall()')):
                with self.assertRaises(ValueError):
                    if tid in b['fixed_source_ids']:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
                    else:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=decoded)
        for pool in decoded.values():
            changed=deepcopy(pool);changed['is_limitplay']=4
            with self.assertRaises(ValueError):compile_pool(changed,self.mall_catalog.items,pol)
        for tid in b['wallet_only_ids']:
            changed=deepcopy(audit);changed['item_policies'][str(tid)]['count_limit_id']=999
            with self.assertRaisesRegex(ValueError,'lifetime_or_limit'):compile_cached(rows[str(tid)],self.mall_catalog.items,changed,decoded_pools=decoded)
        for key in ('182447','2100208','2400150','2490114','2490548','20271048'):self.assertIn(key,self.rules['unsupported'])

    def test_exact23_equipment_additions_original_models_all_gates_and_hash_guard(self):
        b=self.baseline;current=EquipmentCatalog();rows=current._items|current._legacy_items
        self.assertEqual(set(rows)-set(b['existing_equipment_sha256']),set(map(str,b['original_equipment_ids'])))
        for key,digest in b['existing_equipment_sha256'].items():
            self.assertEqual(sha256(json.dumps(rows[key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        for tid in b['original_equipment_ids']:
            row=current.row(tid);original=b['original_rows'][str(tid)]['row']
            self.assertEqual((row['positions'],row['sex_demand'],row['binding'],row['level_min'],row['level_max']),(original['szPositionArray'],original['enumSexDemandArray'],original['enumBinding'],original['nLimitLVMin'],original['nLimitLVMax']))
            self.assertEqual(row['avatars'],{'avatar_'+v:original['szAvatar3D_'+v]for v in ('b','c','d','z')})
            self.assertEqual(initial_fields(tid,1000),(0,0))
            for slot in row['positions']:
                for sex in (1,2,3):
                    for container in (1,8):current.require_eligible(tid,slot,level=160,career=5,sex=sex,container=container)
            with self.assertRaises(ValueError):current.require_eligible(tid,0,level=160,career=5,sex=1,container=1)
        read=Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==serialized.BATCH_GIFT_SOURCE else read(p)):
            with self.assertRaisesRegex(ValueError,'Serialized appearance resource changed'):EquipmentCatalog()


class BatchSessions(unittest.TestCase):
    make_fixture=previous.BatchSessions.make_fixture
    enter=previous.BatchSessions.enter
    packet=previous.BatchSessions.packet
    cold=previous.BatchSessions.cold
    advance=previous.BatchSessions.advance
    unchanged=previous.BatchSessions.unchanged
    replay=previous.BatchSessions.replay
    stock=previous.BatchSessions.stock
    gift=previous.BatchSessions.gift
    material=previous.BatchSessions.material
    gem=common.BatchSessions.gem
    cv=common.BatchSessions.cv
    move=equipment.BatchSessions.move
    move_raw=equipment.BatchSessions.move_raw
    use_request=previous.BatchSessions.use_request
    use_token=previous.BatchSessions.use_token

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def source(self,f,s,m,tid,flags,**kw):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1180000000+f.tick:032x}')
        return self.gift(f,s,m,tid,**kw)

    def test_all23_actual_appearance_rewards_both_flags_every_original_slot_pve_pvp_cold(self):
        seen=set();eq=EquipmentCatalog()
        for flags in (0,1):
            for tid in (1000803,1001013,1002031,1000855,2002026,2500021):
                f,s,m,_=self.make_fixture();history=[];rule=self.rules['items'][str(tid)]
                count=len(rule['cached_pools'][0]['groups'][0]['choices'])
                for index in range(count):
                    before={i.guid for i in m.store.state.items}
                    history.append(self.source(f,s,m,tid,flags,selected=(0,0),index=index))
                    for item in [i for i in m.store.state.items if isinstance(i,EquipmentItem)and i.guid not in before]:
                        seen.add(item.template_id)
                        for slot in eq.positions(item.template_id):
                            for container in (1,8):
                                item,_=self.move(f,s,m,item,(container,slot))
                                self.assertEqual((item.expire_time,item.expire_duration),(0,0))
                                free=next(n for n in range(m.store.state.bag_slots)if n not in {i.position for i in m.store.state.items})
                                item,_=self.move(f,s,m,item,(2,free))
                s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()
        self.assertEqual(seen,set(self.baseline['original_equipment_ids']))

    def test_closed_four_stage_chain_actual_currency_gems_and_pooled_material_consumers(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[self.source(f,s,m,1000744,flags)]
            for tid in (1000745,1000746,1000747):history.append(self.gift(f,s,m,tid,failure=tid==1000745))
            self.assertFalse(any(i.template_id in range(1000744,1000748)for i in m.store.state.items))
            self.assertEqual(self.stock(m,18010010),45)
            history.append(self.gift(f,s,m,18010010,count=45,failure=True))
            for tid in (10701007,10702007,10703007,10701008,10702008,10703008):
                for action in ('jinggong','zhuomo'):self.material(f,s,m,next(i for i in m.store.state.items if i.template_id==tid),action)
            for tid in (110103,110602):self.gem(f,s,m,next(i for i in m.store.state.items if i.template_id==tid),failure=True)
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()

    def test_both_festival_parent_child_chains_all_eight_outcomes_and_nested_pages(self):
        for flags in (0,1):
            for parent,child in ((2490769,2490770),(2490812,2490813)):
                f,s,m,_=self.make_fixture();history=[];seen=set()
                for index in range(4):
                    history.append(self.source(f,s,m,parent,flags))
                    history.append(self.gift(f,s,m,child,selected=(0,0),index=index,failure=index==0))
                    reward=self.rules['items'][str(child)]['cached_pools'][0]['groups'][0]['choices'][index]['grants'][0]['template_id'];seen.add(reward)
                    history.append(self.gift(f,s,m,reward))
                    nested=self.rules['items'][str(reward)]['grants'][0]['template_id']
                    if nested in (1090153,1090169):history.append(self.gift(f,s,m,nested))
                self.assertEqual(len(seen),4)
                self.assertFalse(any(i.template_id in {parent,child,*seen}for i in m.store.state.items))
                s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()

    def test_pooled_fixed_currency_xiuwei_and_family_consumers(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture(family=True);history=[]
            for tid in (1002164,20271047,1001221):history.append(self.source(f,s,m,tid,flags))
            for tid,count in ((18020010,9999),(18023000,10),(150020,10)):
                self.assertGreaterEqual(self.stock(m,tid),count)
                history.append(self.gift(f,s,m,tid,count=count,failure=tid==18020010))
            self.advance(f);item=next(i for i in m.store.state.items if i.template_id==3000008)
            self.use_token(f,s,m,item,item.count,failure=True)
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()
