from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_literal_random_rules import compile_alliance_chapters,ALLIANCE_BOXES,LIFETIME
from gift_weighted_rules import draw_weighted
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore,MAX_MONEY
from native_shenbing_catalog import default_catalog
from static import test_phase114_batch as common
from static import test_phase131_batch as weighted
from static import test_phase140_batch as prior
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
canonical=lambda v:json.dumps(v,sort_keys=True,ensure_ascii=False)
@cache
def resources():return read(OUT/'phase143_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

def chapter_state(state,weapon,chapter,level,*,unrelated=False):
    state.shenbing['rows']={}
    if level is None:return
    child={}if level==0 else{chapter:dict(level=level,timestamp=0)}
    if unrelated:child={chapter:dict(level=15,timestamp=0),chapter//100*100+(chapter%100%3+1):dict(level=16,timestamp=0)}
    state.shenbing['rows'][weapon]=dict(level=16,zhuhun=1,zhiliao=child)

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_two_sources14_original_records4505_old_rules_and_all1198_tickets(self):
        b=self.baseline;self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4507,1978))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual(len(b['original_rows']),14)
        for k,v in b['expected_rules'].items():self.assertEqual(canonical(self.rules['items'][k]),canonical(v),k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raw[p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        for key,spec in b['table_specs'].items():
            r=self.rules['items'][key];draw,=r['weighted_draws'];self.assertEqual([c['weight']for c in draw['choices']],[50]*11+[49])
            for ticket in range(599):
                original=next(e for e in spec['entries']if e[2]<=ticket+1<=e[3]);rng=Mock(return_value=ticket);planned,outcomes=draw_weighted(r,1,{},rng)
                self.assertEqual([(g['template_id'],g['count'],n)for g,n in planned],[(original[1],1,1)])
                self.assertEqual(outcomes,[dict(control_id=0,drop_id=0,reward_id=original[1])]);self.assertEqual(rng.call_args_list,[call(599)])
        for key in ('1001232','2410303','1001692','1001631','17007','2410175','2491132'):self.assertIn(key,self.rules['unsupported'])

    def test_exact_scripts_all_source_reward_policies_and_consumer_contracts(self):
        b=self.baseline;rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol={k:v['policy']for k,v in b['original_rows'].items()}
        audit=dict(item_policies=pol,money_limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits']);sb=default_catalog()
        self.assertEqual(set(ALLIANCE_BOXES),set(b['candidate_ids']))
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            def compile_rule(row=row,audit=audit,sb=sb):return compile_alliance_chapters(row,self.mall_catalog.items,audit,sb)
            self.assertEqual(compile_rule(),self.rules['items'][str(tid)])
            for change in(dict(other_effect=row['other_effect']+'UnknownCall()'),dict(other_effect=row['other_effect'].replace('==16','>=16')),dict(condition='return UnknownCondition()'),dict(skill=999),dict(quest=999),dict(preprocess=3),dict(cost_item=1),dict(use_num=2),dict(other_batch_effect='UnknownCall()'),dict(client_effect='UnknownCall()'),dict(sex=[1]),dict(careers=[0]),dict(batch_max=2),dict(cooldown=0),dict(min_level=0),dict(max_level=199),dict(active_open=1),dict(extra_type=1),dict(extra_param=1)):
                with self.assertRaises(ValueError):compile_rule(dict(row,**change))
            required={str(tid),*b['material_consumers']}
            for key in required:
                for field in LIFETIME:
                    changed=deepcopy(audit);changed['item_policies'][key][field]=1
                    with self.assertRaises(ValueError):compile_rule(audit=changed)
                changed=deepcopy(audit);changed['item_policies'][key]['binding']=1
                with self.assertRaises(ValueError):compile_rule(audit=changed)
            changed=deepcopy(sb);changed.parents[601]=7
            with self.assertRaises(ValueError):compile_rule(sb=changed)
            changed=deepcopy(sb);changed.child_levels.pop((601,16))
            with self.assertRaises(ValueError):compile_rule(sb=changed)
            changed=deepcopy(sb);changed.child_levels[601,1]['m_nCostItemNumArray'][0]=0
            with self.assertRaises(ValueError):compile_rule(sb=changed)

    def test_all24_branches_both_flags_six_progress_states_exact_state_money_wire(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                m,g,_=self.connect(tid,flags=flags,label=f'branches-{tid}-{flags}',count=2,level=1);base=deepcopy(m.store.state)
                for index,choice in enumerate(r['weighted_draws'][0]['choices']):
                    weapon,chapter,_=r['league_victory_chapters'][choice['reward_id']]
                    for label,level in(('weapon_missing',None),('chapter_missing',0),('fifteen',15),('sixteen',16),('seventeen',17),('other_sixteen',15)):
                        draft=deepcopy(base);chapter_state(draft,weapon,chapter,level,unrelated=label=='other_sixteen');draft.wallets['shenbing_soul']=11;m.store._commit(draft);m._restore();self.mono[0]+=1
                        raw=request(tick=cases+1,slot=7,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=weighted.planned(r,index=index,edge=bool(cases%2));converted=label=='sixteen'
                        if converted:grants=[];wallets=[dict(currency='shenbing_soul',count=25)]
                        want=weighted.expected(m,g,r,m.store.state.items[0],raw,1,grants,wallets);wire=bytearray(m.money())
                        if converted:struct.pack_into('>Q',wire,20+13*8,36)
                        g.randbelow=Mock(side_effect=tickets);packets=g.handle_request(0x3e80,raw)
                        self.assertEqual(result(packets),0,self.events[-3:]);self.assertEqual(m.store.state,want);self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
                        self.assertEqual([p for p in packets if int.from_bytes(p[4:8],'big')==0x6cd],[bytes(wire)]if converted else[])
                        if not converted:self.assertEqual(next(i.flags for i in m.store.state.items if i.template_id==choice['reward_id']),1)
                        cases+=1
        self.assertEqual(cases,288)

    def test_all_sources_both_flags_default_single_both_outcomes_atomic_hot_cold(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,1):
                    for converted in(False,True):
                        label=f'atomic-{tid}-{flags}-{batch}-{converted}';m,g,_=self.connect(tid,flags=flags,label=label,count=2);choice=r['weighted_draws'][0]['choices'][-1];weapon,chapter,_=r['league_victory_chapters'][choice['reward_id']]
                        chapter_state(m.store.state,weapon,chapter,16 if converted else 15);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                        grants,wallets,tickets,_,_=weighted.planned(r,index=11)
                        if converted:grants=[];wallets=[dict(currency='shenbing_soul',count=25)]
                        want=weighted.expected(m,g,r,before.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase143 batch save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));g.randbelow=Mock(side_effect=tickets)
                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes()
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot replay drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,flags=flags,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold replay drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));cases+=1
        self.assertEqual(cases,16)

    def test_original_batch_cooldown_full_bag_and_conditional_soul_capacity(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];m,g,_=self.connect(tid,count=3,label=f'gates-{tid}',level=1);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(g,'randbelow',side_effect=AssertionError('invalid batch drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,batch=2,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.mono[0]=100.;g.randbelow=Mock(return_value=0);self.assertEqual(result(g.handle_request(0x3e80,request(tick=2,slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=3,slot=7,actor=m.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.mono[0]=100.199
            with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.mono[0]=100.2;g.randbelow=Mock(return_value=598);self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            for count,converted,success in((2,False,False),(1,False,True),(2,True,True)):
                m,g,_=self.connect(tid,count=count,free=[],label=f'bag-{tid}-{count}-{converted}');chapter_state(m.store.state,6,601,16 if converted else 15);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(return_value=0)
                code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if success:self.assertEqual(code,0)
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            for balance,converted,success in((9999975,True,True),(9999976,True,False),(MAX_MONEY,True,False),(10000000,False,True)):
                m,g,_=self.connect(tid,label=f'cap-{tid}-{balance}-{converted}');chapter_state(m.store.state,6,601,16 if converted else 15);m.store.state.wallets['shenbing_soul']=balance;m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(return_value=0)
                code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if success:self.assertEqual(code,0);self.assertEqual(m.store.state.wallets['shenbing_soul'],balance+(25 if converted else 0))
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

class BatchSessions(unittest.TestCase):
    enter=prior.BatchSessions.enter
    packet=prior.BatchSessions.packet
    cold=prior.BatchSessions.cold
    advance=prior.BatchSessions.advance
    unchanged=prior.BatchSessions.unchanged
    replay=prior.BatchSessions.replay
    make_fixture=prior.BatchSessions.make_fixture
    grant=prior.BatchSessions.grant
    gift=prior.prior.BatchSessions.gift
    shenbing=prior.BatchSessions.shenbing
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_all24_source_materials_both_flags_actual_chapter_consumption_and_cold(self):
        sb=default_catalog();self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                for tid in self.baseline['candidate_ids']:
                    for index,choice in enumerate(self.rules['items'][str(tid)]['weighted_draws'][0]['choices']):
                        m.store._commit(deepcopy(base));m._restore();material=choice['reward_id'];spec=self.baseline['material_consumers'][str(material)];actions=[]
                        actions.append(self.shenbing(f,s,m,sb,dict(action='activate_shenbing',value=spec['weapon'])))
                        history=[self.gift(f,s,m,tid,index,flags)];item=next(i for i in m.store.state.items if i.template_id==material);gift_guid=item.guid;self.assertEqual((item.count,item.flags),(1,1))
                        actions.append(self.shenbing(f,s,m,sb,dict(action='activate_zhiliao',value=spec['chapter']),failure=index==0))
                        self.assertNotIn(gift_guid,{i.guid for i in m.store.state.items});self.assertEqual(totals(m.store.state)[material],0);want=deepcopy(m.store.state)
                        loaded=PurchaseStore(m.store.path,m.actor,m.catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.shenbing,want.shenbing);self.assertEqual(loaded.state.wallets,want.wallets)
                        if index==11:s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.shenbing,want.shenbing)
                        self.consumer_cases.append(dict(source=tid,reward=material,source_flags=flags,reward_flags=1,actual_native_chapter_consumer=True,chapter=spec['chapter'],actions=actions,cold_store=True,cold_session=index==11))
            finally:s.close()
        self.assertEqual(len(self.consumer_cases),48)
