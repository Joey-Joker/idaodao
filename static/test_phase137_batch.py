from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace as NS
import json,struct,unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_guarded_reward_rules import compile_guarded,apply_rules,FAMILY,SEASONAL
from gift_simple_rules import XIUWEI_LIMIT_SOURCE
from gm_core import execute
from jingmai_protocol import build_xiuwei_sync
from money_protocol import build_money_sync
from native_item_lifetime import initial_fields,rules as lifetimes
from native_mall_catalog import MallCatalog
from native_system_chat import build_system_chat
from static import test_phase114_batch as common
from static import test_phase133_batch as levels
from static import test_phase58_growth_bundles as growth
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
@cache
def resources():return read(OUT/'phase137_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    test_all10_sources_flags_failed_save_retry_hot_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_all10_original_level_batch_and_exact_cooldown=levels.BatchRules.test_all26_original_level_batch_and_exact_cooldown_gates
    test_parent_three_day_acquisition_expiry_and_capacity=levels.BatchRules.test_all12_acquisition_clocks_exact_expiry_and_bag_capacity

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])

    def connect(self,tid,*args,**kwargs):
        m,g,r=common.BatchRules.connect(self,tid,*args,**kwargs)
        if str(tid)in self.baseline['new_lifetimes']:
            m.store.state.items=[replace(i,expire_time=initial_fields(tid,self.wall[0])[0])if i.template_id==tid and not(i.expire_time or i.expire_duration)else i for i in m.store.state.items];m._restore()
        g.family_item_context=NS(player_combat=None,role=r,active=[NS(entry_skills=None)],social=NS(family_for=lambda actor:dict(id=1)))
        return m,g,r

    def test_10_exact_additions11_original_records_and_all4466_rules_preserved(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4476,2009))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual(len(b['original_rows']),11);raws={p:(ROOT/p).read_bytes()for p in{v['source']for v in b['original_rows'].values()}}
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raws[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        self.assertEqual(lifetimes(),b['existing_lifetimes']|b['new_lifetimes']);self.assertEqual(set(b['new_lifetimes']),{'2500074'})
        for key in('1000672','1001692','1001631'):self.assertIn(key,self.rules['unsupported'])

    def test_all48_level_interval_ends_flags_atomic_retry_and_cold(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            root=self.rules['items'][str(tid)]
            for vi,v in enumerate(levels.variants(root)):
                lo=max(v['min_level'],root['min_level']);hi=v['max_level']if 'level_variants'in root else 200
                for level in sorted({lo,hi}):
                    if lo>hi:continue
                    for flags in(0,1):
                        with self.subTest(tid=tid,level=level,flags=flags):
                            label=f'boundary-{tid}-{vi}-{level}-{flags}';m,g,_=self.connect(tid,level=level,flags=flags,label=label);m.persist();r=levels.effective(root,level);raw=request(slot=7,actor=m.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=common.expected_gift(m,g,r,before.items[0],raw,1,r['grants'],r.get('wallet_grants',[]))
                            if level==lo:
                                with patch('native_purchase_store.os.replace',side_effect=OSError('phase137 interval'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                            cold,h,_=self.connect(tid,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want);self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));cases+=1
        self.assertEqual(cases,48)

    def test_all_wallet_exact_caps_one_over_and_family_passive_full_bag(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            r=levels.effective(self.rules['items'][str(tid)],150)
            for grant in r.get('wallet_grants',[]):
                currency=grant['currency'];check=next(c for c in r['wallet_capacity_checks']if c['currency']==currency)
                for rate in((0,25)if tid in FAMILY else(0,)):
                    credit=grant['count']*(100+rate)//100
                    for over in(0,1):
                        m,g,_=self.connect(tid,label=f'cap-{tid}-{currency}-{rate}-{over}',**(dict(free=[])if tid in FAMILY else{}));draft=deepcopy(m.store.state);draft.wallets[currency]=check['maximum']-credit+over;m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                        with patch('pet_passive.max_effect',return_value=rate):packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
                        if over:
                            self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                            if 'notice'in check:self.assertIn(build_system_chat(check['notice'],server_time=int(self.wall[0])),packets)
                        else:self.assertEqual((result(packets),m.store.state.wallets[currency]),(0,check['maximum']))
                        cases+=1
        self.assertEqual(cases,36)

    def test_all10_single_both_flags_exact_38_slot_metadata_and_xiuwei_sync(self):
        for tid in self.baseline['candidate_ids']:
            for flags in(0,1):
                m,g,_=self.connect(tid,flags=flags,label=f'wire-{tid}-{flags}');r=levels.effective(self.rules['items'][str(tid)],150);m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,i+7,i+8,i+9)for i in range(38)]);wire=bytearray(m.money());before=deepcopy(m.store.state);packets=g.handle_request(0x3e80,request(batch=1,slot=7,actor=m.actor,indices=(),amounts=()));self.assertEqual(result(packets),0)
                if tid in SEASONAL:
                    for grant in r['wallet_grants']:
                        key=grant['currency'];struct.pack_into('>Q',wire,20+{'bound_silver':1,'tiankui':9}[key]*8,before.wallets.get(key,0)+grant['count'])
                    self.assertIn(bytes(wire),packets)
                if tid in FAMILY:self.assertIn(build_xiuwei_sync(before.wallets.get('xiuwei',0)+FAMILY[tid]),packets)

    def test_exact_scripts_conditions_costs_lifetimes_and_missing_context_rejected(self):
        b=self.baseline;rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];polpath=ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json';pol=read(polpath);bindings={int(k):v['binding']for k,v in pol.items()};money=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'];growth=read(XIUWEI_LIMIT_SOURCE)['tables']['xiuwei_limits']
        for tid in b['candidate_ids']:
            row=rows[str(tid)];self.assertEqual(compile_guarded(row,self.mall_catalog.items,bindings,money,growth),self.rules['items'][str(tid)])
            for change in(dict(condition='return UnrecoveredCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()'),dict(skill=999)):
                with self.assertRaises(ValueError):compile_guarded(dict(row,**change),self.mall_catalog.items,bindings,money,growth)
        reader=Path.read_bytes
        for tid in b['candidate_ids']:
            changed=deepcopy(pol);changed[str(tid)]['count_limit_id']=999;raw=json.dumps(changed).encode()
            with patch.object(Path,'read_bytes',lambda p:raw if p==polpath else reader(p)):
                with self.assertRaisesRegex(ValueError,'Original guarded reward lifetime or use limit changed'):apply_rules(deepcopy(self.rules))
        changed=deepcopy(pol);changed['2500074']['expire_duration']+=1;raw=json.dumps(changed).encode()
        with patch.object(Path,'read_bytes',lambda p:raw if p==polpath else reader(p)):
            with self.assertRaises(ValueError):apply_rules(deepcopy(self.rules))
        for tid in FAMILY:
            m,g,_=self.connect(tid,label=f'context-{tid}');m.persist();g.family_item_context=None;before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

class BatchSessions(unittest.TestCase):
    enter=levels.BatchSessions.enter
    packet=levels.BatchSessions.packet
    cold=levels.BatchSessions.cold
    advance=levels.BatchSessions.advance
    unchanged=levels.BatchSessions.unchanged
    replay=levels.BatchSessions.replay
    gift=levels.BatchSessions.gift
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def make_fixture(self,*,family=True):return growth.GrowthBundleSessionTests.make_fixture(self,family=family)

    def test_actual_six_seasonal_rewards_three_parent_branches_pills_jingmai_spend_and_cold(self):
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set();base.wallets['tiankui']=0
            try:
                for tid,level in[(t,150)for t in SEASONAL]+[(2500074,l)for l in(51,61,81)]:
                    s.close();f.role['level']=level;m.store._commit(deepcopy(base));s,m=self.enter(f);f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1370000000+f.tick:032x}');source=next(i for i in m.store.state.items if i.template_id==tid)
                    if tid==2500074:self.assertEqual((source.expire_time,source.expire_duration),(int(f.wall[0])+259200,0))
                    history=[self.gift(f,s,m,tid,failure=True)];child=150020 if tid in SEASONAL else {51:2500071,61:2500072,81:2500073}[level];item=next(i for i in m.store.state.items if i.template_id==child);count=item.count;balance=m.store.state.wallets['xiuwei'];self.assertEqual((item.flags,item.expire_time,item.expire_duration),(1,0,0));history.append(self.gift(f,s,m,child,count=count,failure=True));self.assertEqual(m.store.state.wallets['xiuwei'],balance+count*(100000 if child==150020 else FAMILY[child]));self.assertFalse(any(i.template_id==child for i in m.store.state.items));seen.add(tid if tid in SEASONAL else child)
                    if tid in SEASONAL:self.assertEqual(m.store.state.wallets['tiankui'],SEASONAL[tid][1])
                    raw=self.packet(f,0x458c,struct.pack('>BBBBH',0,3,0,0,0));before=deepcopy(m.store.state);packets=s.handle_request(0x458c,raw);ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x458d);self.assertEqual(struct.unpack_from('>i',ack,12)[0],0);self.assertEqual(m.store.state.wallets['xiuwei'],before.wallets['xiuwei']-1);self.assertEqual(m.store.state.cultivation['jingmai']['nodes'],[dict(channel=3,position=0,level=1)]);want,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(0x458c,raw);self.unchanged(m,want,saved);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.wallets,want.wallets);self.assertEqual(m.store.state.cultivation['jingmai'],want.cultivation['jingmai'])
                self.assertEqual(seen,set(SEASONAL)|set(FAMILY))
            finally:s.close()

    def test_all_three_actual_family_membership_buffs_duel_and_original_notices(self):
        for family in(False,True):
            f,s,m,base=self.make_fixture(family=family)
            try:
                for tid in FAMILY:
                    m.store._commit(deepcopy(base));m._restore();f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=1),f'{1375000000+f.tick:032x}');item=next(i for i in m.store.state.items if i.template_id==tid);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    def raw():
                        f.tick+=1;return request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
                    if not family:
                        self.assertLess(result(s.handle_request(0x3e80,raw())),0);self.unchanged(m,before,saved);continue
                    entry=s.active[0].entry_skills
                    for buff in(30001,30002,3401):
                        with patch.object(entry,'state',{'buffs':{str(f.actor):{str(buff):{'until':entry.clock()+10}}}}):packets=s.handle_request(0x3e80,raw())
                        self.assertLess(result(packets),0);notice='不能在论剑或切磋时使用'if buff==3401 else'不能在论剑和极限挑战中使用';self.assertIn(build_system_chat(notice,server_time=int(f.wall[0])),packets);self.unchanged(m,before,saved)
                    owner=NS(lease=NS(token='phase137-duel'),manager=NS(relations=NS(members={'phase137-duel'})))
                    with patch.object(s,'player_combat',owner):packets=s.gifts.handle_request(0x3e80,raw())
                    self.assertLess(result(packets),0);self.assertIn(build_system_chat('不能在决斗中使用',server_time=int(f.wall[0])),packets);self.unchanged(m,before,saved)
            finally:s.close()

if __name__=='__main__':unittest.main()
