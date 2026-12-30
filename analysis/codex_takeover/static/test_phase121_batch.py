from copy import copy,deepcopy
from dataclasses import asdict,replace
from functools import cache
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace as NS
import json,struct,unittest
from pathlib import Path
from unittest.mock import Mock,call,patch

from cooldown_protocol import CooldownRow,decode_cooldown
from gift_catalog import load_catalog
from gift_cached_random_rules import compile_cached
from gm_core import execute
from native_item_cooldowns import ITEM_CD,build_item_cooldown,shared_item_ids
from native_item_effects import ItemEffects,RESTORES,build_power_sync
from native_items import NormalItem,EffectRejected,build_used,decode_use
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
import native_recovery_medicine as medicine
from static import test_phase114_batch as common
from static import test_phase117_batch as previous
from static import test_phase119_batch as last
from static import test_mall_recovery_medicine_20261125 as delayed
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
@cache
def resources():return json.loads((OUT/'phase121_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_fourteen_sources_both_flags_atomic_retry_full_state_hot_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_fourteen_levels_batch_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_all_probability_boundaries_and_weight_interval_ends=previous.BatchRules.test_all_random_weight_ends_and_probability_boundaries
    test_all_branches_both_flags_and_each_wallet_capacity=last.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_exact14_rules72_original_records_and4016_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4030,2438))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for key,rule in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],rule,key)
        for key,value in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual((len(b['original_rows']),len(b['original_pools'])),(72,14))
        for key,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233)
            self.assertFalse(any(v['policy'][k] for k in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')),key)
        for tid in b['candidate_ids']:
            row=b['original_rows'][str(tid)]['row'];self.assertFalse(any(row['nGCDGroupIDArray']) or any(row['fGCDLengthArray']),tid)

    def test_strict_original_compilers_and_unresolved_medicines_remain_blocked(self):
        b=self.baseline;rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        pol={k:v['policy']for k,v in b['original_rows'].items()}
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits'])
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools={int(k):v for k,v in b['original_pools'].items()})
        self.assertEqual(set(medicine.MEDICINES),{9554005,9554006})
        self.assertEqual(set(medicine.IMMEDIATE),{2002017,9002038,9002039,9002040,9002041,9002042})
        for key in ('1000519','1000584','1000666','1001001','20271048','20271051'):self.assertIn(key,self.rules['unsupported'])

class InstantMedicines(unittest.TestCase):
    open=delayed.MallRecoveryMedicineTests.open

    @classmethod
    def setUpClass(cls):cls.baseline,_,cls.catalog=resources()

    def setUp(self):
        delayed.MallRecoveryMedicineTests.setUp(self)
        self.base=deepcopy(self.mall.store.state)
        self.tick=10000

    def reset(self,ids,*,count=3,flags=1,level=160,powers=None):
        state=deepcopy(self.base);state.powers=powers or {0:(100,100000),1:(100,100000)}
        for tid in ids:self.mall.store._deliver(state,Offer(f'fixture.{tid}',tid,count,'points',0,flags),1)
        self.mall.store._commit(state);self.mall._restore();self.mall.role['level']=level
        self.coordinator.scene_ready=True;self.coordinator.player_combat=None;self.coordinator.active[0].entry_skills=None

    def raw(self,tid,**kw):
        item=next(i for i in self.mall.store.state.items if i.template_id==tid);self.tick+=1
        return request(tick=self.tick,slot=item.position,actor=self.mall.actor,indices=(),amounts=(),**kw)

    def unchanged(self,before,saved):self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))

    def test_six_exact_original_skill_amount_level_and_native_group_wire(self):
        self.assertEqual(len(self.baseline['medicine_definitions']),6)
        for key,row in self.baseline['medicine_definitions'].items():
            tid=int(key);original=row['original_item']['row'];power,amount,level=medicine.IMMEDIATE[tid]
            self.assertEqual((power,amount,level),(row['power_index'],row['amount'],original['nLimitLVMin']))
            self.assertEqual(ITEM_CD[tid],dict(skill_id=row['skill_id'],individual_ms=180000,groups=((row['group'],180000,1.0),)))
            for remaining in (180000,179999,1,0):
                actor,rows=decode_cooldown(build_item_cooldown(tid,remaining)[0])
                self.assertIsNone(actor);self.assertEqual(rows,[CooldownRow(2,tid,remaining,180000),CooldownRow(0,row['group'],remaining,180000)])
        for key,row in self.baseline['prior_cooldown_config'].items():
            self.assertEqual(json.loads(json.dumps(ITEM_CD[int(key)])),row)

    def test_six_both_flags_full_state_atomic_retry_amount_clamp_heal_cold_and_replay(self):
        for tid,(power,amount,_) in medicine.IMMEDIATE.items():
            for flags in (0,1):
                for mode in ('normal','clamp','heal_modifier'):
                    self.reset([tid],flags=flags,powers={0:(100,100000),1:(100,100000)} if mode!='clamp' else {0:(99999,100000),1:(99999,100000)})
                    heal=Mock(side_effect=lambda value:value//2 if mode=='heal_modifier' else value)
                    self.mall.items.bag.effect_handler.received_heal=heal
                    raw=self.raw(tid);before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes();expected=deepcopy(before)
                    item,=before.items;expected.items=[replace(item,count=item.count-1)]
                    current,maximum=before.powers[power];restored=amount//2 if power==0 and mode=='heal_modifier' else amount
                    expected.powers[power]=(min(maximum,current+restored),maximum);expected.ready_at[tid]=self.mono[0]+180
                    token='recovery.'+self.mall.nonce+'.'+sha256(raw).hexdigest()
                    expected.receipts[token]={'lines':[dict(asdict(Offer(f'recovery.{tid}',tid,1,'points',0,flags)),quantity=1)]}
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase121 dose')) as failed:self.assertLess(result(medicine.handle(self.coordinator,raw)),0)
                    self.assertTrue(failed.called);self.unchanged(before,saved);heal.reset_mock()
                    replies=medicine.handle(self.coordinator,raw);self.assertEqual(result(replies),0)
                    self.assertEqual(self.mall.store.state,expected);self.assertIn(build_used(tid,1,flags),replies)
                    self.assertIn(build_power_sync(self.mall.actor,{power:expected.powers[power]}),replies)
                    self.assertIn(build_item_cooldown(tid)[0],replies);self.assertFalse(expected.medicine_recoveries)
                    if power==0:heal.assert_called_once_with(amount)
                    else:heal.assert_not_called()
                    after,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
                    self.assertEqual(result(medicine.handle(self.coordinator,raw)),0);self.unchanged(after,saved)
                    nonce=self.mall.nonce;self.open('cold-'+str(self.tick));self.mall.nonce=nonce
                    self.assertEqual(self.mall.store.state,after)
                    self.assertEqual(result(medicine.handle(self.coordinator,raw)),0);self.unchanged(after,saved)
                    self.assertEqual(medicine.scene_buffs(self.mall),[]);self.assertEqual(medicine.poll(self.coordinator),[])

    def test_six_original_levels_scene_duel_buffs_and_single_self_envelopes(self):
        for tid,(_,_,level) in medicine.IMMEDIATE.items():
            for gate in ('level','scene','dead','travel','duel',30001,30002,'batch','reward','slots','action7','action8','target'):
                self.reset([tid],level=max(1,level-1) if gate=='level' else 160)
                if gate=='level' and level==1:continue
                if gate=='scene':self.coordinator.scene_ready=False
                if gate=='dead':
                    draft=deepcopy(self.mall.store.state);draft.powers[0]=(0,100000);self.mall.store._commit(draft);self.mall._restore()
                if gate=='travel':self.mall.store.state.travel['pending']={'fixture':'uncommitted scene transition'}
                if gate=='duel':self.coordinator.player_combat=NS(lease=NS(token='duel'),manager=NS(relations=NS(members={'duel':1})))
                if gate in (30001,30002):self.coordinator.active[0].entry_skills=NS(state={},clock=lambda:self.mono[0],_buff=lambda state,actor,buff,now:buff==gate)
                kw={'batch':2}if gate=='batch' else {'reward':1}if gate=='reward' else {'action':7}if gate=='action7' else {'action':8}if gate=='action8' else {}
                raw=self.raw(tid,**kw)
                if gate=='slots':raw=request(tick=self.tick,slot=next(iter(self.mall.items.bag.items))[1],actor=self.mall.actor)
                if gate=='target':raw=raw[:33]+bytes((0,0,0,1))+raw[37:]
                before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
                self.assertLess(result(medicine.handle(self.coordinator,raw)),0,(tid,gate));self.unchanged(before,saved)
            self.reset([tid],level=level)
            self.coordinator.active[0].entry_skills=NS(state={},clock=lambda:self.mono[0],_buff=lambda state,actor,buff,now:buff==3401)
            self.assertEqual(result(medicine.handle(self.coordinator,self.raw(tid,batch=0))),0,(tid,'original condition does not forbid3401'))
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes();raw=self.raw(tid)
            wrong=raw[:16]+(self.mall.actor+1).to_bytes(8,'big')+raw[24:]
            self.assertIsNone(medicine.handle(self.coordinator,wrong));self.unchanged(before,saved)

    def test_all_registered_shared_pairs_both_directions_exact180_seconds_and_independent_groups(self):
        all_ids=tuple(medicine.IMMEDIATE)+tuple(RESTORES)
        for tid in all_ids:
            group=ITEM_CD[tid]['groups'][0][0]
            self.assertEqual(set(shared_item_ids(tid)),{peer for peer in all_ids if ITEM_CD[peer]['groups'][0][0]==group})
            for peer in shared_item_ids(tid):
                if tid in medicine.IMMEDIATE:
                    self.reset([tid]);draft=deepcopy(self.mall.store.state);draft.ready_at[peer]=self.mono[0]+180;self.mall.store._commit(draft);self.mall._restore()
                    raw=self.raw(tid);before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
                    self.mono[0]+=179.999;self.assertLess(result(medicine.handle(self.coordinator,raw)),0);self.unchanged(before,saved)
                    self.mono[0]+=.001;self.assertEqual(result(medicine.handle(self.coordinator,raw)),0,(tid,peer))
                else:
                    effect=ItemEffects(self.mall.actor,powers={0:(100,100000),1:(100,100000)},clock=lambda:1000.)
                    effect.ready_at[peer]=1000.001;item=NormalItem(tid,999,1,0)
                    with self.assertRaises(EffectRejected):effect(item,1,dict(target_type=0,reward=0))
                    effect.ready_at[peer]=1000.;effect(item,1,dict(target_type=0,reward=0))
        self.reset([9002038,9002041]);self.assertEqual(result(medicine.handle(self.coordinator,self.raw(9002038))),0)
        self.assertEqual(result(medicine.handle(self.coordinator,self.raw(9002041))),0)
        self.assertEqual(set(self.mall.store.state.ready_at),{9002038,9002041})

    def test_concurrent_retry_and_two_shared_medicines_commit_only_once(self):
        for same in (True,False):
            self.reset([2002017,9002038]);raw=self.raw(2002017)
            packets=[raw,raw if same else self.raw(9002038)];gate=Barrier(2)
            def use(packet):
                gate.wait(timeout=5);return result(medicine.handle(self.coordinator,packet))
            with ThreadPoolExecutor(max_workers=2) as workers:results=list(workers.map(use,packets))
            self.assertEqual(sorted(results),[0,0] if same else [medicine.REJECTED,0])
            self.assertEqual(sum(i.count for i in self.mall.store.state.items),5)
            self.assertEqual(len(self.mall.store.state.receipts),1)
            self.assertFalse(self.mall.store.state.medicine_recoveries)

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
    gem=common.BatchSessions.gem
    cv=common.BatchSessions.cv

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def source(self,f,s,m,tid,flags):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1210000000+f.tick:032x}')
        return self.gift(f,s,m,tid,failure=True)

    def dose(self,f,s,m,tid,*,failure=False):
        self.advance(f,180);draft=deepcopy(m.store.state);draft.powers.update({0:(1,draft.powers[0][1]),1:(1,draft.powers[1][1])});m.store._commit(draft);m._restore()
        item=next(i for i in m.store.state.items if i.template_id==tid);f.tick+=1
        raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();power,amount,_=medicine.IMMEDIATE[tid]
        restored=m.items.bag.effect_handler.received_heal(amount)if power==0 else amount
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase121 chain medicine'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:])
        self.assertEqual(m.store.state.powers[power],(min(before.powers[power][1],1+restored),before.powers[power][1]))
        self.assertEqual(self.stock(m,tid),sum(i.count for i in before.items if i.template_id==tid)-1)
        self.assertEqual(m.store.state.medicine_recoveries,before.medicine_recoveries)
        after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,after,saved)
        return m.nonce,raw

    def test_three_real_four_stage_chains_both_flags_delivered_children_medicine_wallets_and_gems(self):
        for flags in (0,1):
            for first in (1000522,1000530,1000538):
                f,s,m,_=self.make_fixture();history=[self.source(f,s,m,first,flags)];doses=[]
                for stage in range(4):
                    tid=first+stage
                    if stage:
                        self.assertEqual(self.stock(m,tid),1,'next stage must come from preceding original pool')
                        history.append(self.gift(f,s,m,tid,failure=True))
                    grants=common.plan(self.rules['items'][str(tid)])[0]
                    drug=next(g['template_id']for g in grants if g['template_id']in medicine.IMMEDIATE)
                    doses.append(self.dose(f,s,m,drug,failure=stage==0))
                    for g in grants:
                        child=g['template_id']
                        if child in medicine.IMMEDIATE or first<=child<first+4:continue
                        if 110101<=child<=140103:
                            self.gem(f,s,m,next(i for i in m.store.state.items if i.template_id==child),failure=stage==0)
                        else:
                            item=next(i for i in m.store.state.items if i.template_id==child);rule=self.rules['items'][str(child)]
                            self.assertFalse(rule['grants']);self.assertTrue(rule['wallet_grants']);before=dict(m.store.state.wallets)
                            history.append(self.gift(f,s,m,child,count=item.count,failure=stage==0))
                            for reward in rule['wallet_grants']:self.assertEqual(m.store.state.wallets[reward['currency']],before.get(reward['currency'],0)+reward['count']*item.count)
                    if stage<3:self.assertEqual(self.stock(m,tid+1),1)
                s,m=self.cold(f,s,m);self.replay(s,m,history)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();current=m.nonce
                for nonce,raw in doses:
                    m.nonce=nonce;self.assertEqual(result(medicine.handle(s,raw)),0);self.unchanged(m,before,saved)
                m.nonce=current;s.close()

    def test_two_low_level_gifts_deliver_level71_medicine_without_bypassing_its_gate(self):
        for flags in (0,1):
            for tid in (1000508,1000512):
                f,s,m,_=self.make_fixture();original_level=m.role['level']
                history=[self.source(f,s,m,tid,flags)];self.assertEqual(self.stock(m,9002040),10)
                item=next(i for i in m.store.state.items if i.template_id==9002040);f.tick+=1
                raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());m.role['level']=self.rules['items'][str(tid)]['min_level']
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
                m.role['level']=original_level;dose=self.dose(f,s,m,9002040,failure=True)
                s,m=self.cold(f,s,m);self.replay(s,m,history);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();m.nonce=dose[0]
                self.assertEqual(result(medicine.handle(s,dose[1])),0);self.unchanged(m,before,saved);s.close()

    def test_actual_old_and_new_consumers_share_both_groups_both_directions_and_cold(self):
        f,s,m,base=self.make_fixture()
        for new in medicine.IMMEDIATE:
            old=2220250 if medicine.IMMEDIATE[new][0]==0 else 2002018
            for first,second in ((new,old),(old,new)):
                m.store._commit(deepcopy(base));m._restore()
                for tid in (new,old):
                    f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=2,bound=1),f'{1211000000+f.tick:032x}')
                self.advance(f,180)
                def use(tid):
                    f.tick+=1;item=next(i for i in m.store.state.items if i.template_id==tid)
                    return request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
                expected_counts={tid:self.stock(m,tid)-1 for tid in (new,old)}
                self.assertEqual(result(s.handle_request(0x3e80,use(first))),0)
                raw=use(second);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
                s,m=self.cold(f,s,m);self.advance(f,179.999);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
                self.advance(f,.001);self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(new,first,second))
                self.assertEqual((self.stock(m,first),self.stock(m,second)),tuple(expected_counts[tid]for tid in (first,second)))
        s.close()
