from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock, call, patch

from achievement_events import record, record_changes
from gift_catalog import load_catalog, reward_grants
from gift_cached_random_rules import compile_cached, draw_cached
from gift_decoded_cached_rules import compile_pool
from gm_core import execute
from native_items import build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
import native_equipment_growth as growth
import native_recovery_medicine as medicine
from static import test_phase114_batch as previous
from static import test_phase113_batch as vouchers
from static import test_phase110_downloader_bundle as recovery
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE=OUT/'phase115_batch_baseline_20261203.json'

@cache
def resources():
    return json.loads(BASELINE.read_bytes()),load_catalog(),MallCatalog()


class BatchRules(unittest.TestCase):
    setUp=previous.BatchRules.setUp
    connect=previous.BatchRules.connect
    test_all_sources_both_flags_full_state_rollback_retry_hot_cold=previous.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_all_source_level_batch_capacity_and_exact_cooldowns=previous.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_exact17_original_definitions_all3885_prior_rules_and_original_records(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3902,2555))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for key,rule in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],rule)
        for key,value in b['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(len(b['candidate_ids']),17)
        self.assertTrue(all(len(v['row'])==233 for v in b['original_rows'].values()))
        for key in map(str,b['candidate_ids']):
            row=b['original_rows'][key]['row']
            self.assertFalse(any(row['nGCDGroupIDArray']) or any(row['fGCDLengthArray']))
        self.assertEqual(b['pool_provenance']['complete_original_table_redecode']['rows'],1685)

    def test_all_original_weight_intervals_two_ends_rounds_and_no_extra_rng(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for pi,pool in enumerate(rule['cached_pools']):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=previous.plan(rule,selected=(pi,gi),index=ci,edge=edge)
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1) for g in grants],outcomes,wallets))
                            self.assertEqual(rng.call_args_list,[call(n) for n in sizes])
        self.assertEqual(self.rules['items']['2490063']['cached_pools'][0]['groups'][0]['rounds'],50)
        for tid in (1000655,1000656):self.assertEqual(self.rules['items'][str(tid)]['cached_pools'][0]['groups'][0]['rounds'],2)

    def test_unknown_script_condition_pool_controls_and_time_limits_stay_rejected(self):
        b=self.baseline;pol={key:v['policy'] for key,v in b['original_rows'].items()}
        rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]))
        decoded={int(key):value for key,value in b['original_pools'].items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return IsVIP()'),dict(other_effect=row['other_effect']+';UnknownCall()')):
                with self.assertRaises(ValueError):compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=decoded)
        for pool in decoded.values():
            mutated=deepcopy(pool);mutated['is_limitplay']=4
            with self.assertRaises(ValueError):compile_pool(mutated,self.mall_catalog.items,pol)
        for key in ('182447','2100208','2400150','2490114','2490548'):self.assertIn(key,self.rules['unsupported'])

    def test_two_original_money_sources_preserve38_slot_wire_metadata(self):
        from money_protocol import build_money_sync
        for tid in (1000835,1000904):
            for flags in (0,1):
                mall,gifts,_=self.connect(tid,flags=flags,label=f'wire-{tid}-{flags}')
                mall.money_template=build_money_sync(mall.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
                before=deepcopy(mall.store.state);wire=bytearray(mall.money())
                struct.pack_into('>Q',wire,28,before.wallets.get('bound_silver',0)+50000)
                rule=self.rules['items'][str(tid)];_,_,tickets,_,_=previous.plan(rule);gifts.randbelow=Mock(side_effect=tickets)
                packets=gifts.handle_request(0x3e80,request(slot=7,actor=mall.actor,indices=(),amounts=()))
                self.assertEqual(result(packets),0);self.assertIn(bytes(wire),packets)


class BatchSessions(unittest.TestCase):
    make_fixture=previous.BatchSessions.make_fixture
    packet=previous.BatchSessions.packet
    cold=recovery.DownloaderSessions.cold
    advance=previous.BatchSessions.advance
    gift=previous.BatchSessions.gift
    cv=previous.BatchSessions.cv
    gem=previous.BatchSessions.gem
    replay=previous.BatchSessions.replay
    unchanged=recovery.DownloaderSessions.unchanged
    sell=vouchers.BatchSessions.sell
    use_raw=recovery.DownloaderSessions.use_raw

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def enter(self,fixture):
        session,mall=recovery.DownloaderSessions.enter(self,fixture)
        session.cultivation.clock=lambda:fixture.wall[0]
        return session,mall

    def source(self,f,s,m,tid,flags,**kwargs):
        f.tick+=1
        execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1150000000+f.tick:032x}')
        return self.gift(f,s,m,tid,**kwargs)

    def material(self,f,s,m,item,action):
        self.advance(f);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        material=next(row for row in growth.resources()['EquipMaterialTable'] if row['nItemID']==item.template_id)
        slot=material['nPosArray'][0]
        command=dict(action=action,slot=slot,material_container=2,material_position=item.position,count=1)
        plan=growth.quote(dict(f.role,inventory=[asdict(i) for i in before.items]),before.cultivation['longzhu'],command,f.wall[0])
        self.assertEqual(plan['growth_result']['used'],1)
        mid=0x4330 if action=='jinggong' else 0x4336
        raw=self.packet(f,mid,struct.pack('>HBHH',slot,2,item.position,1))
        expected=deepcopy(before);expected.cultivation['longzhu']=plan['progress'];expected.items.remove(item)
        if item.count>1:expected.items.append(replace(item,count=item.count-1))
        cost=plan['costs']['silver_total'];bound=min(cost,before.wallets['bound_silver'])
        expected.wallets['bound_silver']-=bound;expected.wallets['silver']-=cost-bound
        if action=='jinggong':record(expected,155)
        record_changes(before,expected,m.store);profile,expected.powers=s.prepare_identity_profile(expected)
        token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0longzhu\0'+raw).hexdigest()
        expected.cultivation_history[token]=dict(system='longzhu',command=command,response=[plan['response'].hex()])
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase115 pooled growth')) as failed:
            replies=s.handle_request(mid,raw)
        self.assertTrue(failed.called);self.assertNotIn(plan['response'],replies);self.unchanged(m,before,saved)
        self.assertIn(plan['response'],s.handle_request(mid,raw));self.assertEqual(m.store.state,expected);self.assertEqual(s.profile,profile)
        saved=m.store.path.read_bytes();s.handle_request(mid,raw);self.unchanged(m,expected,saved)
        return s.cultivation.nonce,mid,raw

    def test_all17_sources_both_flags_pooled_unique_consumers_and_complete_cold_receipts(self):
        from static import test_npc_shops as shops
        shops.ShopTests.setUpClass()
        expected_materials={10701007,10702007,10703007,10701008,10702008,10703008,10701009,10702009,10703009}
        expected_gems={130102,120502,130202,110602,131003,131103,130803,130903}
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[];cultivation=[]
            for tid in self.baseline['candidate_ids']:
                history.append(self.source(f,s,m,tid,flags))
            for tid,indices in ((2490063,(1,2)),(1001053,(1,2,3))):
                for index in indices:history.append(self.source(f,s,m,tid,flags,selected=(0,0),index=index))
            for tid in (1001054,1001055):history.append(self.gift(f,s,m,tid))
            s,m=self.cold(f,s,m);self.replay(s,m,history)
            for tid in (20261091,18010010):
                item=next(i for i in m.store.state.items if i.template_id==tid)
                history.append(self.gift(f,s,m,tid,count=item.count))
            actual_materials={i.template_id for i in m.store.state.items if i.template_id in expected_materials}
            self.assertEqual(actual_materials,expected_materials)
            for tid in sorted(actual_materials):
                for action in ('jinggong','zhuomo'):
                    item=next(i for i in m.store.state.items if i.template_id==tid)
                    cultivation.append(self.material(f,s,m,item,action))
            actual_gems={i.template_id for i in m.store.state.items if i.template_id in expected_gems}
            self.assertEqual(actual_gems,expected_gems)
            for tid in sorted(actual_gems):
                item=next(i for i in m.store.state.items if i.template_id==tid)
                cultivation.extend(self.gem(f,s,m,item,failure=True))
            sales=[]
            while any(i.template_id==9554001 for i in m.store.state.items):sales.append(self.sell(f,s,m,9554001,315))
            self.assertEqual(len(sales),2)
            s,m=self.cold(f,s,m);self.replay(s,m,history)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for nonce,mid,raw in cultivation:
                old=previous.copy(s.cultivation);old.nonce=nonce;old.handle_request(mid,raw)
            for handler,raw in sales:
                handler.mall=m;self.assertEqual(vouchers.sale_error(handler.handle_request(0x37de,raw)),0)
            self.unchanged(m,before,saved);s.close()

    def dose(self,f,s,m,tid):
        power=medicine.MEDICINES[tid][0]
        draft=deepcopy(m.store.state);draft.powers[power]=(1,draft.powers[power][1]);m.store._commit(draft);m._restore()
        item=next(i for i in m.store.state.items if i.template_id==tid);raw=self.use_raw(f,item)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        expected.items.remove(item)
        if item.count>1:expected.items.append(replace(item,count=item.count-1))
        current,maximum=before.powers[power]
        if power==0:self.assertEqual(m.items.bag.effect_handler.received_heal(maximum//2),maximum//2)
        expected.powers[power]=(min(maximum,current+maximum//2),maximum)
        expected.ready_at[tid]=f.mono[0]+300;expected.medicine_recoveries[tid]=round(f.wall[0]*1000)+15000
        token='recovery.'+m.nonce+'.'+sha256(raw).hexdigest();offer=Offer(f'recovery.{tid}',tid,1,'points',0,item.flags)
        expected.receipts[token]=dict(lines=[dict(asdict(offer),quantity=1)])
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase115 medicine')) as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);self.assertIn(build_used(tid,1,item.flags),packets);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(0x3e80,raw);self.unchanged(m,expected,saved)
        nonce=m.nonce
        remaining=next(i for i in m.store.state.items if i.template_id==tid)
        self.assertLess(result(s.handle_request(0x3e80,self.use_raw(f,remaining))),0);self.unchanged(m,expected,saved)
        return nonce,raw

    def test_actual_hp_and_neixi_rewards_two_flags_delayed_recovery_boundaries_and_cold(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[self.source(f,s,m,1000835,flags),self.source(f,s,m,1000603,flags)];medicines=[]
            for tid in (9554005,9554006):
                medicines.append(self.dose(f,s,m,tid));s,m=self.cold(f,s,m)
                self.advance(f,14.999);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertEqual(medicine.poll(s),[]);self.unchanged(m,before,saved)
                self.advance(f,.001);expected=deepcopy(before);del expected.medicine_recoveries[tid]
                power=medicine.MEDICINES[tid][0];current,maximum=before.powers[power]
                expected.powers[power]=(min(maximum,current+maximum//2),maximum)
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase115 delayed medicine')) as failed:self.assertEqual(medicine.poll(s),[])
                self.assertTrue(failed.called);self.unchanged(m,before,saved)
                self.assertTrue(medicine.poll(s));self.assertEqual(m.store.state,expected)
                saved=m.store.path.read_bytes();self.assertEqual(medicine.poll(s),[]);self.unchanged(m,expected,saved)
            s,m=self.cold(f,s,m);self.replay(s,m,history)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();current=m.nonce
            for nonce,raw in medicines:
                m.nonce=nonce;self.assertEqual(result(medicine.handle(s,raw)),0);self.unchanged(m,before,saved)
            m.nonce=current;s.close()
