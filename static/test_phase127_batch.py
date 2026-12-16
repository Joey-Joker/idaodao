from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_simple_rules import compile_simple
from native_mall_catalog import MallCatalog
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase119_batch as branches
from static import test_phase126_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
@cache
def resources():return json.loads((OUT/'phase127_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_all21_sources_both_flags_full_state_atomic_retry_hot_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_every_cached_choice_both_flags_and_all_wallet_capacity=branches.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity
    def test_all_literal_wallet_calls_full38_metadata_default_and_single(self):
        b=self.baseline;self.baseline=dict(b,candidate_ids=[tid for tid in b['candidate_ids']if self.rules['items'][str(tid)]['wallet_grants']])
        previous.BatchRules.test_original_wallet_calls_and_all38_metadata_both_flags_default_and_single(self)
        self.baseline=b
        for flags in(0,1):
            m,g,_=self.connect(1001005,flags=flags,label=f'no-wallet-{flags}');before=dict(m.store.state.wallets);wire=m.money()
            replies=g.handle_request(0x3e80,request(slot=7,batch=flags,actor=m.actor,indices=(),amounts=()))
            self.assertEqual(result(replies),0);self.assertEqual(m.store.state.wallets,before);self.assertEqual(m.money(),wire)
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x6cd for p in replies))

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])

    def test_exact21_definitions50_original_rows4169_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4190,2278))
        self.assertEqual((len(b['expected_rules']),len(b['original_rows'])),(21,50))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for key,value in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],value,key)
        for key,value in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for key,value in b['original_rows'].items():
            self.assertEqual(len(value['row']),233);self.assertFalse(value['policy']['count_limit_id'])
            if key in b['expected_rules']:self.assertFalse(any(value['row']['nGCDGroupIDArray'])or any(value['row']['fGCDLengthArray']))

    def test_all20_simple_conditions_level_batch_bag_and_exact_cooldown(self):
        b=self.baseline;self.baseline=dict(b,cached_source_ids=[tid for tid in b['candidate_ids']if tid!=1001005])
        common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns(self)
        self.baseline=b

    def test_all68_weight_interval_ends_and_probability_hit_miss(self):
        checks=0
        for rule in self.baseline['expected_rules'].values():
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(rule['wallet_grants']):]));self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
                    n,d=group['probability']['numerator'],group['probability']['denominator']
                    for hit,ticket in ((True,0),(True,n-1),(False,n),(False,d-1)):
                        grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),hit=hit);tickets[0]=ticket;rng=Mock(side_effect=tickets)
                        self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(rule['wallet_grants']):]));self.assertEqual(rng.call_args_list,[call(v)for v in sizes])
        self.assertEqual(checks,68)

    def test_exact_known_conditions_and_complete_scripts_reject_unknown_changes(self):
        b=self.baseline;rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items'];pol={k:v['policy']for k,v in b['original_rows'].items()};bindings={int(k):v['binding']for k,v in pol.items()}
        limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits'];audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits);pools={int(k):v for k,v in b['original_pools'].items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    if tid in resources()[0]['cached_source_ids']:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools)
                    else:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
            if tid in resources()[0]['cached_source_ids']:
                for condition in ('',row['condition']+';UnknownCall()'):
                    with self.assertRaisesRegex(ValueError,'original_conditional_reward_script_changed'):compile_cached(dict(row,condition=condition),self.mall_catalog.items,audit,decoded_pools=pools)
            elif tid!=1001005:
                value=b['guards'][str(tid)]['minimum']
                with self.assertRaisesRegex(ValueError,'unrecovered_reward_condition'):compile_simple(dict(row,condition=f'return CheckActorMinLevel({value+1})'),self.mall_catalog.items,bindings,money_limits=limits)
                with self.assertRaisesRegex(ValueError,'unrecovered_reward_condition'):compile_simple(dict(row,min_level=value-1),self.mall_catalog.items,bindings,money_limits=limits)
        for key in ('2490327','20271048','1530151','1530152','1530153'):
            self.assertNotIn(key,set(b['expected_rules']))

    def test_all_six_level_branches_edges_atomic_retry_and_original_quantities(self):
        tid=1001005;root=self.rules['items'][str(tid)];levels=(1,40,41,50,51,60,61,70,71,80,81,200,255)
        for flags in(0,1):
            for level in levels:
                rule=next(v['rule']for v in root['level_variants']if v['min_level']<=level<=v['max_level'])
                tier,amount=(9,3)if level>=81 else(8,3)if level>=61 else(7,4)
                self.assertEqual([(g['template_id'],g['count'])for g in rule['grants']],[(10701000+tier,amount),(10702000+tier,amount),(10703000+tier,amount)])
                label=f'variant-{level}-{flags}';allgrants=[grant for variant in root['level_variants']for grant in variant['rule']['grants']]
                with patch('static.test_phase51_gender_gifts.reward_grants',return_value=allgrants):m,g,_=self.connect(tid,level=level,flags=flags,label=label)
                m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                expected=common.expected_gift(m,g,rule,before.items[0],raw,1,rule['grants'],[])
                if level in(1,61,81):
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase127 level gift'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:]);self.assertEqual(m.store.state,expected);saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.path.read_bytes(),saved)
                if level in(1,61,81):
                    with patch('static.test_phase51_gender_gifts.reward_grants',return_value=allgrants):cold,h,_=self.connect(tid,level=level,flags=flags,label=label)
                    expected.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,expected);self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.assertEqual(cold.store.path.read_bytes(),saved)

class BatchSessions(unittest.TestCase):
    make_fixture=sessions.BatchSessions.make_fixture
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    advance=sessions.BatchSessions.advance
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay
    source=sessions.BatchSessions.source
    gift=sessions.BatchSessions.gift
    material=sessions.BatchSessions.material
    stock=sessions.BatchSessions.stock
    shenbing=sessions.BatchSessions.shenbing
    path=sessions.BatchSessions.path
    skill_raw=sessions.BatchSessions.skill_raw
    skill_error=sessions.BatchSessions.skill_error
    from static.test_phase74_child_supplement_bundles import ChildSupplementSessions as supplement
    consume=supplement.consume

    @classmethod
    def setUpClass(cls):
        cls.baseline,cls.rules,cls.mall_catalog=resources();old=json.loads((OUT/'phase74_child_supplement_bundles_baseline_20261201.json').read_bytes());cls.baseline=dict(cls.baseline,original_training_ranks=old['original_training_ranks'])

    def test_actual_all_nine_level_materials_four_growth_tiers_both_uses_and_cold(self):
        from native_purchase_store import PurchaseStore
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set()
            try:
                cases=[(1001005,level)for level in(1,61,81)]+[(tid,150)for tid in(1002201,1002210,1801080,1801120)]
                for parent,level in cases:
                    m.store._commit(deepcopy(base));m._restore();allrules=self.rules;role=s.gifts.role
                    if parent==1001005:
                        rule=next(v['rule']for v in allrules['items'][str(parent)]['level_variants']if v['min_level']<=level<=v['max_level']);self.rules=dict(allrules,items=dict(allrules['items'],**{str(parent):rule}));s.gifts.role=dict(role,level=level)
                    history=[self.source(f,s,m,parent,flags)];self.rules=allrules;s.gifts.role=role
                    materials=[i.template_id for i in m.store.state.items if 10701000<i.template_id<10704000]
                    for tid in materials:
                        before=self.stock(m,tid)
                        for action in('jinggong','zhuomo'):
                            self.advance(f);self.material(f,s,m,next(i for i in m.store.state.items if i.template_id==tid),action)
                        self.assertEqual(self.stock(m,tid),before-2);seen.add(tid)
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.cultivation,m.store.state.cultivation)
                self.assertEqual(seen,{10701007,10702007,10703007,10701008,10702008,10703008,10701009,10702009,10703009,10701020,10701024,10701025,10701026})
                s,m=self.cold(f,s,m);self.replay(s,m,history)
            finally:s.close()

    def atomic(self,f,s,m,mid,raw):
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();code=lambda packets:struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==mid+1),12)[0]
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase127 consumer'))as failed:self.assertLess(code(s.handle_request(mid,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertEqual(code(s.handle_request(mid,raw)),0,f.case.events[-3:]);after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(code(s.handle_request(mid,raw)),0);self.unchanged(m,after,saved)
        return mid,raw

    def test_actual_fixed_children_partner_training_both_breakthroughs_key_and_shenbing(self):
        from gm_core import execute
        import child_adoption,child_care,child_protocol,child_skill_progression
        import native_partner_catalog as partners
        import partner_protocol as pw
        old=json.loads((OUT/'phase61_pet_life_bundles_baseline_20261201.json').read_bytes())
        for flags in(0,1):
            f,s,m,_=self.make_fixture()
            try:
                # Existing child, learned skills, partners and one key box are explicit consumer prerequisites.
                draft=deepcopy(m.store.state);draft.children['children']=[child_adoption.new_child(dict(name='等级礼包消费验收',nickname='师兄',trend=3,powers=[6,9]),slot=1,rid=0x100000020127,now=int(f.wall[0]),career=5)];child_care.settle(draft.children,int(f.wall[0]));draft.children['skills']['entries']=[[30101,0,0],[30220,0,0]]
                ranks=child_skill_progression.rules()[0];draft.children['skills']['collect_value']=sum(r[6]for key,r in ranks.items()if key==30101 or 30201<=key<=30220)
                draft.shenbing=deepcopy(old['original_shenbing_plans']['1082002']['progress']);draft.shenbing['rows']={int(k):v for k,v in draft.shenbing['rows'].items()};draft.wallets['shenbing_soul']=1000;_,draft.powers=s.prepare_identity_profile(draft);m.store._commit(draft);m._restore()
                ids={tid:min(pid for pid,row in partners.partners().items()if int(row['common_frag_id'])==tid)for tid in(3330210,3330211)}
                for pid in ids.values():
                    row=partners.partners()[pid];f.tick+=1;execute(m,dict(action='grant',template_id=int(row['frag_id']),count=int(row['frag_count']),bound=1),f'{1270000000+f.tick:032x}');self.assertTrue(s.partners.unlock(pid))
                f.tick+=1;execute(m,dict(action='grant',template_id=1001638,count=1,bound=1),f'{1270000000+f.tick:032x}')
                history=[self.source(f,s,m,tid,flags)for tid in(1002203,1002204,1002205,1002206,1002208,1002212,1002215,1002217)];actions=[]
                for skill in(30101,30220):
                    mid,raw=self.skill_raw(f,skill);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_children.randbelow',return_value=0),patch('native_purchase_store.os.replace',side_effect=OSError('phase127 skill'))as failed:self.assertLess(self.skill_error(s.handle_request(mid,raw),mid),0)
                    self.assertTrue(failed.called);self.unchanged(m,before,saved);actions.append(self.consume(f,s,m,skill,raw=(mid,raw)))
                before=self.stock(m,1082002);self.shenbing(f,s,m,dict(action='levelup_shenbing',value=1),failure=True);self.assertEqual(self.stock(m,1082002),before-1)
                for tid,pid in ids.items():
                    before=self.stock(m,tid);stage=deepcopy(m.store.state.partners['owned'][str(pid)]);cfg=int(partners.partners()[pid]['levelupcfg']);cost=int(partners.advancement_rows()[(cfg,stage['adv_level'],stage['adv_progress'])]['frag_cost']);raw=self.packet(f,pw.BREAK_REQ,struct.pack('>iB',pid,1));actions.append(self.atomic(f,s,m,pw.BREAK_REQ,raw));self.assertEqual(self.stock(m,tid),before-cost);self.assertEqual((m.store.state.partners['owned'][str(pid)]['adv_level'],m.store.state.partners['owned'][str(pid)]['adv_progress']),(1,1))
                before=self.stock(m,3330203);pid=ids[3330210];raw=self.packet(f,pw.TRAINING_REQ,struct.pack('>5i',pid,5,1,3330203,1));actions.append(self.atomic(f,s,m,pw.TRAINING_REQ,raw));self.assertEqual(self.stock(m,3330203),before-1);self.assertEqual(m.store.state.partners['owned'][str(pid)]['level'],6)
                item=next(i for i in m.store.state.items if i.template_id==1001638);raw=self.packet(f,0x7d97,struct.pack('>BiiiB',2,item.position,1,180960,1));before=self.stock(m,180960)
                with patch.object(s.key_boxes,'randbelow',return_value=0):self.atomic(f,s,m,0x7d97,raw)
                self.assertEqual(self.stock(m,180960),before-1);self.assertEqual(self.stock(m,432130101),3)
                s,m=self.cold(f,s,m);self.replay(s,m,history);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                for mid,raw in actions:s.handle_request(mid,raw);self.unchanged(m,before,saved)
            finally:s.close()

    def test_both_original_pools_all_actual_wrapper_children_and_cold(self):
        cases=[(1801030,index,chain)for index,chain in enumerate(((2490587,1410008),(1410009,),(2490589,)))]+[(2490771,index,chain)for index,chain in enumerate(((2490756,2490698),(2490760,1410009),(2490761,1410008),(2490757,)))]
        for flags in(0,1):
            f,s,m,_=self.make_fixture();history=[];seen=set()
            try:
                for parent,index,chain in cases:
                    history.append(self.source(f,s,m,parent,flags,selected=(0,0),index=index));seen.add(chain[0])
                    for tid in chain:history.append(self.gift(f,s,m,tid,failure=True))
                self.assertEqual(seen,{2490587,1410009,2490589,2490756,2490760,2490761,2490757})
                self.assertEqual((self.stock(m,180932),self.stock(m,180908),self.stock(m,2490335),self.stock(m,2490689)),(2,2,10,1))
                s,m=self.cold(f,s,m);self.replay(s,m,history)
            finally:s.close()
