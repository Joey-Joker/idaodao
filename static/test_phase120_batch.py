from collections import Counter
from copy import copy,deepcopy
from functools import cache
from hashlib import sha256
import json,struct,unittest
from pathlib import Path
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog
from gift_cached_random_rules import compile_cached,draw_cached
from gift_simple_rules import compile_simple,compile_xiuwei,XIUWEI_LIMIT_SOURCE
from gm_core import execute
from native_mall_catalog import MallCatalog
from money_protocol import build_money_sync
from static import test_phase114_batch as common
from static import test_phase117_batch as previous
from static import test_phase119_batch as last
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
@cache
def resources():return json.loads((OUT/'phase120_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_three_parent_levels_batch_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_all_branches_both_flags_and_separate_wallet_capacity=last.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_all12_sources_atomic_retry_full_state_hot_and_cold_receipts(self):
        b=self.baseline;self.baseline=dict(b,cached_source_ids=b['candidate_ids'])
        common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold(self)

    def test_exact12_original_rules_records_and4004_existing_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4016,2452))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual(len(b['candidate_ids']),12);self.assertEqual(len(b['currency_source_ids']),9)
        for key,rule in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],rule,key)
        for key,value in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for key,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233)
            self.assertFalse(any(v['policy'][k] for k in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')),key)
        for tid in b['candidate_ids']:
            row=b['original_rows'][str(tid)]['row'];self.assertFalse(any(row['nGCDGroupIDArray']) or any(row['fGCDLengthArray']),tid)

    def test_original_probability_edges_and_all_weight_intervals(self):
        count=0
        for tid in self.baseline['cached_source_ids']:
            rule=self.rules['items'][str(tid)]
            for pi,pool in enumerate(rule['cached_pools']):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge)
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1) for g in grants],outcomes,wallets))
                            self.assertEqual(rng.call_args_list,[call(n) for n in sizes]);count+=1
                    n,d=group['probability']['numerator'],group['probability']['denominator']
                    if n<d:
                        for hit,ticket in ((True,0),(True,n-1),(False,n),(False,d-1)):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),hit=hit)
                            preceding=[g for pidx,p in enumerate(rule['cached_pools']) for gidx,g in enumerate(p['groups']) if (pidx,gidx)<(pi,gi) and g['probability']['numerator']]
                            position=sum(g['rounds']+int(g['probability']['numerator']<g['probability']['denominator']) for g in preceding)
                            tickets[position]=ticket;rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1) for g in grants],outcomes,wallets))
                            self.assertEqual(rng.call_args_list,[call(v) for v in sizes]);count+=1
        self.assertGreater(count,70)

    def test_nine_children_default_single_max_batch_wire_level_and_exact_cooldown(self):
        for tid in self.baseline['currency_source_ids']:
            rule=self.rules['items'][str(tid)];grant,=rule['wallet_grants'];currency,amount=grant['currency'],grant['count']
            for flags in (0,1):
                for batch in sorted({0,1,rule['batch_max']}):
                    n=batch or 1;m,g,_=self.connect(tid,flags=flags,count=n,label=f'currency-{tid}-{flags}-{batch}')
                    m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
                    before=deepcopy(m.store.state);raw=request(batch=batch,slot=7,actor=m.actor,indices=(),amounts=())
                    expected=common.expected_gift(m,g,rule,before.items[0],raw,n,[],rule['wallet_grants'])
                    wire=bytearray(m.money());offset={'bound_points':36,'shenbing_soul':124}.get(currency)
                    if offset is not None:struct.pack_into('>Q',wire,offset,before.wallets.get(currency,0)+amount*n)
                    replies=g.handle_request(0x3e80,raw);self.assertEqual(result(replies),0,self.events[-3:]);self.assertEqual(m.store.state,expected)
                    if offset is not None:self.assertIn(bytes(wire),replies)
                    else:self.assertEqual([struct.unpack_from('>Q',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big')==0xd39],[before.wallets.get(currency,0)+n*amount])
                for level,batch in ((rule['min_level']-1,1),(160,rule['batch_max']+1)):
                    m,g,_=self.connect(tid,level=level,count=rule['batch_max']+1,label=f'guard-{tid}-{flags}-{level}',flags=flags)
                    m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=()))),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,count=2,label=f'cd-{tid}')
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=());cd=rule['cooldown_ms']/1000
            self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd;self.assertEqual(result(g.handle_request(0x3e80,raw)),0)

    def test_strict_original_compiler_guards_and_unchanged_blocked_dependencies(self):
        rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items'];b=self.baseline
        pol={k:v['policy'] for k,v in b['original_rows'].items()};bindings={int(k):v['binding'] for k,v in pol.items()}
        limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits'];audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits)
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    if tid in b['cached_source_ids']:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools={int(k):v for k,v in b['original_pools'].items()})
                    elif 'LuaAddActorXiuwei' in row['other_effect']:compile_xiuwei(dict(row,**change),self.mall_catalog.items,bindings,json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())['tables']['xiuwei_limits'])
                    else:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
        for key in ('1000519','1000523','1000584','1000666','1001001','20271048','20271051'):self.assertIn(key,self.rules['unsupported'])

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
    craft_request=previous.BatchSessions.craft_request
    gem=common.BatchSessions.gem
    cv=common.BatchSessions.cv

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def source(self,f,s,m,tid,flags,**kw):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1200000000+f.tick:032x}')
        return self.gift(f,s,m,tid,**kw)

    def test_actual_red_packet_both_children_and_both_source_flags_cold_replay(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture();before=dict(m.store.state.wallets)
            history=[self.source(f,s,m,2490010,flags,failure=True)]
            self.assertEqual((self.stock(m,2490011),self.stock(m,2490012)),(1,1))
            history.extend(self.gift(f,s,m,tid,failure=True) for tid in (2490011,2490012))
            self.assertEqual(m.store.state.wallets['bound_silver'],before.get('bound_silver',0)+100000)
            self.assertEqual(m.store.state.wallets['bound_points'],before.get('bound_points',0)+11000)
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()

    def test_actual_manuscripts_and_both_original_paper_recipes(self):
        from identity_craft_catalog import catalog
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[self.source(f,s,m,1000637,flags)];wallet=m.store.state.wallets.get('xiuwei',0)
            self.assertEqual((self.stock(m,40103052),self.stock(m,40103053),self.stock(m,40102197)),(50,25,20))
            history.append(self.gift(f,s,m,40102197,count=20,failure=True));self.assertEqual(m.store.state.wallets['xiuwei'],wallet+45000)
            for rid,material,count in ((1001,40103052,1),(1251,40103053,10)):
                c=catalog();consumer=self.baseline['original_craft_consumers'][str(rid)];self.assertEqual(c.material_requirements(rid),[dict(template_id=material,amount=count)])
                draft=deepcopy(m.store.state);skill=str(c.recipe_skill_type(rid));recipes=draft.identity['craft']['skills'][skill]['recipes']
                if rid not in recipes:recipes.append(rid)
                m.store._commit(draft);m._restore();raw=self.craft_request(f,m,rid,consumer['materials']);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(s.identity.rng,'randrange',return_value=0):
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase120 craft')):
                        with self.assertRaises(OSError):s.handle_request(0x45cf,raw)
                self.unchanged(m,before,saved)
                with patch.object(s.identity.rng,'randrange',return_value=0) as rng:replies=s.handle_request(0x45cf,raw)
                ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x45d0);self.assertEqual(struct.unpack_from('>i',ack,16)[0],0)
                rng.assert_called_once_with(100);expected=Counter()
                for item in before.items:expected[item.template_id]+=item.count
                expected[material]-=count;expected[consumer['products'][0]['template_id']]+=1
                actual=Counter()
                for item in m.store.state.items:actual[item.template_id]+=item.count
                self.assertEqual(actual,+expected);self.assertEqual(m.store.state.wallets,before.wallets)
                self.assertEqual(m.store.state.identity['craft']['completed'][str(rid)],1)
                after,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(s.identity.rng,'randrange',side_effect=AssertionError('craft replay drew')):s.handle_request(0x45cf,raw)
                self.unchanged(m,after,saved)
            self.assertEqual((self.stock(m,40103052),self.stock(m,40103053)),(49,15))
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()

    def test_actual_teacher_box_all_gem_and_child_box_consumers(self):
        seen=set();children=set()
        for flags in (0,1):
            f,s,m,base=self.make_fixture();history=[];cv_receipts=[]
            for ci in range(23):
                m.store._commit(deepcopy(base));m._restore()
                history=[self.source(f,s,m,40103304,flags,selected=(0,1),index=ci)]
                self.assertEqual(self.stock(m,40103003),1);before=m.store.state.wallets.get('xiuwei',0)
                history.append(self.gift(f,s,m,40103003,failure=ci==0));self.assertEqual(m.store.state.wallets['xiuwei'],before+100000)
                delivered=[i.template_id for i in m.store.state.items if 1410031<=i.template_id<=1410042]
                for tid in delivered:
                    children.add(tid);history.append(self.gift(f,s,m,tid,failure=ci==11))
                for item in [i for i in m.store.state.items if 110101<=i.template_id<=140103]:
                    seen.add(item.template_id);cv_receipts.extend(self.gem(f,s,m,item,failure=ci==0))
                if ci in (0,11,22):
                    s,m=self.cold(f,s,m);self.replay(s,m,history);after,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    for nonce,mid,raw in cv_receipts:
                        old=copy(s.cultivation);old.nonce=nonce;old.handle_request(mid,raw)
                    self.unchanged(m,after,saved);cv_receipts=[]
            s.close()
        self.assertEqual(children,set(self.baseline['existing_child_boxes']));self.assertEqual(seen,{131203,120803,111103,130803,130603,131103,130703,130903,121003,120703,120903,140102})
