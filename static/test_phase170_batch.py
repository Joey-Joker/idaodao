"""41种非商城礼包统一验证；角色写入仅系统Temp。"""
from collections import Counter,defaultdict
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json,re,struct,threading,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_inventory_rules import resources,compile_original
from gift_cached_random_rules import LIFETIME
from gift_simple_rules import unbound_silver_limits
from native_item_lifetime import initial_fields,activate,rules as lifetime_rules
from native_items import NormalItem,EquipmentItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,Offer
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase170_composite_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


def plan(row,*,selected=0,edge=False):
    grants=list(row['grants']);wallets=list(row.get('wallet_grants',[]));tickets=[];sizes=[]
    for draw in row.get('weighted_draws',[]):
        choice=draw['choices'][selected];tickets.append(sum(c['weight']for c in draw['choices'][:selected])+(choice['weight']-1 if edge else 0))
        sizes.append(draw['total_weight']);grants.extend(choice['grants'])
    return grants,wallets,tickets,sizes


def expected_gift(m,g,row,item,raw,grants,wallets):
    wanted=previous.expected_gift(m,g,row,item,raw,1,grants,wallets)
    if 'family_contribution'in row:
        family=g.family_item_context.social.family_for(m.actor);key=f"{family['id']:016x}"
        ledger=wanted.social['item_contributions'];ledger[key]=ledger.get(key,0)+row['family_contribution']
    return wanted


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')
        cls.samples=cls.baseline['scenarios']

    def connect(self,tid,*,career=5,**kwargs):
        m,g,role=previous.BatchRules.connect(self,tid,**kwargs);role['career']=career
        if 'family_contribution'in self.rules['items'][str(tid)]:
            g.family_item_context=SimpleNamespace(social=SimpleNamespace(mall=m,lock=threading.RLock(),family_for=lambda actor:dict(id=1)))
        return m,g,role

    def test_exact41_nonmall_delta_all5252_prior_rules_and239_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5293,1195))
        self.assertEqual(b['outside_direct_mall_ids'],b['source_ids']);self.assertEqual(len(keys),41)
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,r in b['expected_rules'].items():self.assertEqual(json.loads(json.dumps(self.rules['items'][k])),r,k)
        records=read(OUT/'original_records.json')
        self.assertEqual((len(records['records']),len(records['equipment_slices'])),(112,127))
        self.assertEqual(set(records['records'])|set(records['equipment_slices']),keys|set(b['targets']))
        self.assertTrue(all(len(v['row'])==233 for v in records['records'].values()))
        self.assertTrue(records['pool_redecode']['all_rows_equal']and records['pool_redecode']['eof'])
        self.assertEqual((len(self.samples),len(b['targets'])),(117,198));self.assertFalse(b['pending_child_rewards'])
        self.assertFalse(b['affected_prior_rewards'])

    def test_all83_career_branches_against_literal_scripts_and_missing_careers_keep_box(self):
        count=0
        for key in map(str,self.baseline['source_ids']):
            r=self.rules['items'][key]
            if r['mode']!='native_career':continue
            script=self.rows[key]['other_effect'];branches=script.removesuffix('end').split('elseif')
            expected={}
            for branch in branches:
                career=int(re.search(r'GetActorCareer\(\)\s*==\s*(\d+)',branch)[1]);body=branch.split('then',1)[1]
                goods=[]
                for call_text in body.split(';'):
                    for match in re.finditer(r'(AddEquip|AddGoods)\((\d+)(?:,(\d+)(?:,(true|false))?)?\)',call_text.replace(' ','')):
                        kind,tid,amount,flag=match.groups();tid=int(tid)
                        goods.append(dict(template_id=tid,count=1 if kind=='AddEquip'else int(amount),bound=None if flag is None else flag=='true',binding=self.policies[str(tid)]['binding']))
                expected[career]=goods;count+=1
            self.assertEqual(r['career_grants'],expected)
            for flags in(0,1):
                m,g,_=self.connect(int(key),career=99,flags=flags,label=f'career-reject-{key}-{flags}')
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        self.assertEqual(count,83)

    def test_all117_scenarios_both_levels_flags_default_single_full_rollback_retry_hot_cold(self):
        cases=0
        for si,s in enumerate(self.samples):
            row=s['rule'];tid=s['source'];career=s.get('career',5)
            for endpoint,level in enumerate((s['min_level'],s['max_level'])):
                for flags in(0,1):
                    for batch in(0,1):
                        label=f'atomic-{si}-{endpoint}-{flags}-{batch}'
                        m,g,_=self.connect(tid,career=career,level=level,flags=flags,label=label)
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                        grants,wallets,tickets,sizes=plan(row);want=expected_gift(m,g,row,before.items[0],raw,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase170 save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                        self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot redraw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                        cold,h,_=self.connect(tid,career=career,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                        self.assertEqual(cold.store.state,want)
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);cases+=1
        self.assertEqual(cases,936)

    def test_weighted_all_original_edges_and_entire_result_with_fixed_rewards(self):
        from gift_weighted_rules import draw_weighted
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');controls={r['id']:r for r in audit['controls']};drops={r['id']:r for r in audit['drops']}
        count=0
        for s in self.samples:
            row=s['rule']
            for draw in row.get('weighted_draws',[]):
                control=controls[draw['control_id']];self.assertEqual(control['type'],1)
                self.assertEqual([c['drop_id']for c in draw['choices']],control['drop_ids'])
                for ci,c in enumerate(draw['choices']):
                    drop=drops[c['drop_id']];reward=audit['rewards'][str(c['reward_id'])]
                    self.assertEqual(c['weight'],drop['prob']);self.assertEqual(drop['reward_id'],reward['id'])
                    self.assertEqual([(g['template_id'],g['count'],g['bound'])for g in c['grants']],list(zip(reward['item_ids'],reward['item_counts'],map(bool,reward['item_bind']))))
                    for edge in(False,True):
                        grants,wallets,tickets,sizes=plan(row,selected=ci,edge=edge);rng=Mock(side_effect=tickets)
                        planned,outcomes=draw_weighted(row,1,{},rng)
                        self.assertEqual(planned,[(g,1)for g in grants]);self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
                        for flags in(0,1):
                            m,g,_=self.connect(s['source'],flags=flags,label=f'weighted-{count}');g.randbelow=Mock(side_effect=tickets)
                            raw=request(slot=7,actor=m.actor,indices=(),amounts=());want=expected_gift(m,g,row,m.store.state.items[0],raw,grants,wallets)
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state,want);count+=1
        self.assertGreaterEqual(count,24)

    def test_all_wallet_exact_capacity_overflow_and38_slot_money_metadata(self):
        from money_protocol import build_money_sync
        slots={'silver':0,'bound_silver':1,'bound_points':2,'score':3,'native_money_12':12,'shenbing_soul':13,'native_money_16':16,'langwen_smelt_points':19,'native_money_11':11,'native_money_35':35,'xiuwei':None}
        count=0
        for key in map(str,self.baseline['source_ids']):
            row=self.rules['items'][key];grants,wallets,tickets,sizes=plan(row);totals=Counter()
            for w in wallets:totals[w['currency']]+=w['count']
            caps={c['currency']:c['maximum']for c in row.get('wallet_capacity_checks',[])}
            for currency,amount in totals.items():
                for over in(0,1):
                    m,g,_=self.connect(int(key),level=150,label=f'wallet-{count}')
                    cap=unbound_silver_limits()[149]if currency=='silver'else caps.get(currency,MAX_MONEY)
                    draft=deepcopy(m.store.state);draft.wallets[currency]=cap-amount+over;m.store._commit(draft);m._restore()
                    m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
                    wanted_wire=bytearray(m.money());saved=m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,indices=(),amounts=());g.randbelow=Mock(side_effect=tickets)
                    packets=g.handle_request(0x3e80,raw);code=result(packets)
                    if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    else:
                        self.assertEqual((code,m.store.state.wallets[currency]),(0,cap),self.events[-3:])
                        for name in totals:
                            if slots[name]is not None:struct.pack_into('>Q',wanted_wire,20+8*slots[name],m.store.state.wallets[name])
                        self.assertIn(bytes(wanted_wire),packets)
                    count+=1
        self.assertGreaterEqual(count,120)

    def test_all117_level_batch_full_bag_cooldown_and_exact_instance_expiry(self):
        for si,s in enumerate(self.samples):
            tid=s['source'];row=s['rule'];career=s.get('career',5);grants,wallets,tickets,sizes=plan(row)
            source_count=min(2,self.mall_catalog.policies[tid].stack_limit)
            amounts=Counter()
            for grant in grants:amounts[grant['template_id']]+=grant['count']
            needed_slots=sum((n+self.mall_catalog.policies[t].stack_limit-1)//self.mall_catalog.policies[t].stack_limit for t,n in amounts.items())
            for tag,batch,delta,full,level in(('level',1,None,False,s['min_level']-1),('batch',2,None,False,s['min_level']),('expired',1,0,False,s['min_level']),('after',1,-1,False,s['min_level']),('bag',1,None,True,s['min_level'])):
                m,g,_=self.connect(tid,career=career,count=source_count,level=level,label=f'{tag}-{si}',free=[]if full else None)
                if delta is not None:
                    draft=deepcopy(m.store.state);draft.items[0]=replace(draft.items[0],expire_time=int(self.wall[0])+delta);m.store._commit(draft);m._restore()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                bag_fits=tag=='bag'and not row.get('required_free_slots')and needed_slots<=(1 if source_count==1 else 0)
                if bag_fits:want=expected_gift(m,g,row,before.items[0],raw,grants,wallets)
                code=result(g.handle_request(0x3e80,raw))
                if bag_fits:self.assertEqual(code,0);self.assertEqual(m.store.state,want)
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,career=career,count=source_count,level=s['min_level'],label=f'cd-{si}')
            next_slot=7
            if source_count==1:
                draft=deepcopy(m.store.state);draft.items.append(replace(draft.items[0],guid=999,position=8));m.store._commit(draft);m._restore();next_slot=8
            g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            cd=row['cooldown_ms']/1000;raw=request(tick=2,slot=next_slot,actor=m.actor,indices=(),amounts=())
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('cooldown draw')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd;g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0)

    def test_bag_spell_family_and_original_source_resource_guards(self):
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=self.policies;audit['npc_drop_client']['matches']=[]
        pools={int(k):v for k,v in self.original['pools'].items()};life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for tid in self.baseline['source_ids']:
            row=self.rows[str(tid)]
            for change in(dict(condition='return Unknown()'),dict(skill=99),dict(other_effect=row['other_effect']+';Unknown()')):
                with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(row,**change),self.mall_catalog.items,audit,pools,life)
        for tid in (2400023,2400025,2400027,2400051,2400070):
            row=self.rules['items'][str(tid)];self.assertEqual(row['required_free_slots'],1)
            m,g,_=self.connect(tid,free=[],label=f'bag-precondition-{tid}');before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        for tid,spell in((2020133,20201446),(2020139,20201469)):
            m,g,_=self.connect(tid,label=f'spell-{tid}');self.assertEqual(self.rules['items'][str(tid)]['can_learn_spells'],[spell])
            draft=deepcopy(m.store.state)
            book=next(int(k)for k,r in self.rows.items()if re.fullmatch(r'\s*LearnSpell\('+str(spell)+r'\)\s*;?\s*',r['other_effect']))
            draft.skill_books['literal']=dict(items=[book],receipts={})
            m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        for missing in(True,False):
            m,g,_=self.connect(88620,label=f'family-missing-{missing}')
            if missing:g.family_item_context=None
            else:g.family_item_context.social.family_for=lambda actor:None
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        module=__import__('gift_inventory_rules');p=self.root/'changed.json';p.write_bytes(module.SOURCE.read_bytes()+b' ');module.resources.cache_clear()
        with patch.object(module,'SOURCE',p):
            with self.assertRaisesRegex(ValueError,'resources changed'):module.resources()
        module.resources.cache_clear()

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_real_career_all117_scenarios_both_flags_all198_rewards_and_cold_receipts(self):
        from static import test_career_session_integration as roles
        from native_role_store import save_roles
        from native_purchase_store import PurchaseStore
        case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        grouped=defaultdict(list)
        for s in self.samples:grouped[s.get('career',5)].append(s)
        seen=set();openings=0;tick=80000;segments=0
        for career,samples in sorted(grouped.items()):
            role=dict(case.session.roles.roles[0],career=career,level=150);save_roles(case.root/'offline_roles.json',[role])
            session=case.fresh();case.login(session);case.select(session,role);actor=role['actor_id'];store=session.active[2].store
            now=[store.mono_clock()+100];wall=self.wall;store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:wall[0]
            if any('family_contribution'in s['rule']for s in samples):
                session.social.join_alliance(actor,5);draft=deepcopy(store.state)
                store._deliver(draft,Offer('phase170.family',2002063,1,'points',0,1),1);draft.wallets['bound_silver']=150000;store._commit(draft)
                session.social.create_family(actor,dict(name='整批礼包帮贡',word='',logo=1,npc=0),request_key='c'*64);session.active[2]._restore()
            nonce=session.session_nonce;replays=[]
            def cold_replay():
                nonlocal session,store,segments
                want=deepcopy(store.state);want.items.sort(key=lambda i:i.position)
                with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**dict(kw,wall_clock=lambda:wall[0],mono_clock=lambda:now[0]))):
                    session=case.fresh();session.session_nonce=nonce;case.login(session);case.select(session,role)
                store=session.active[2].store;store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:wall[0]
                for field in('items','wallets','receipts','gift_ready_at','next_guid','social'):self.assertEqual(getattr(store.state,field),getattr(want,field))
                before,saved=deepcopy(store.state),store.path.read_bytes()
                with patch.object(session.gifts,'randbelow',side_effect=AssertionError('real cold redraw')):
                    for raw in replays:self.assertEqual(result(session.handle_request(0x3e80,raw)),0)
                self.assertEqual((store.state,store.path.read_bytes()),(before,saved));segments+=1;replays.clear()
                draft=deepcopy(store.state);draft.receipts.clear();store._commit(draft);session.active[2]._restore()
            for s in samples:
                tid=s['source'];row=s['rule'];choices=range(len(row['weighted_draws'][0]['choices']))if row.get('weighted_draws')else range(1)
                for flags in(0,1):
                    for index in choices:
                        tick+=1;now[0]+=max(5,row['cooldown_ms']/1000+1);draft=deepcopy(store.state)
                        end,duration=initial_fields(tid,wall[0]);draft.items=[NormalItem(tid,5,1,7,flags=flags,expire_time=end,expire_duration=duration)]
                        for currency in draft.wallets:draft.wallets[currency]=0
                        store._commit(draft);session.active[2]._restore();raw=request(tick=tick,slot=7,actor=actor,indices=(),amounts=())
                        grants,wallets,tickets,sizes=plan(row,selected=index);want=expected_gift(session.active[2],session.gifts,row,draft.items[0],raw,grants,wallets);session.gifts.randbelow=Mock(side_effect=tickets)
                        self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:]);self.assertEqual(store.state,want)
                        self.assertEqual(session.gifts.randbelow.call_args_list,[call(n)for n in sizes]);seen.update(i.template_id for i in store.state.items);openings+=1;replays.append(raw)
                        if len(replays)==50:cold_replay()
            if replays:cold_replay()
            session.close()
        wanted_openings=2*sum(len(s['rule']['weighted_draws'][0]['choices'])if s['rule'].get('weighted_draws')else 1 for s in self.samples)
        self.assertEqual(openings,wanted_openings);self.assertEqual(seen,set(map(int,self.baseline['targets'])))
        print('PHASE170_REAL_SESSION',openings,'COLD_SEGMENTS',segments)

    def test_all73_original_lifetimes_actual_delivery_activation_exact_expiry_and_cold_load(self):
        from native_purchase_store import PurchaseStore
        for key,p in self.baseline["new_lifetimes"].items():
            tid=int(key);now=self.wall[0];kind=p["expire_type"];duration=p["expire_duration"]
            self.assertEqual(p,{f:self.policies[key][f]for f in LIFETIME[:-1]})
            self.assertEqual(initial_fields(tid,now),(0,0)if kind==1 else(int(now)+duration,0)if kind==2 else(0,duration))
            m,_,_=self.connect(1000623,label=f"deliver-{tid}")
            m.store.policies=self.mall_catalog.policies
            draft=deepcopy(m.store.state);draft.items=[]
            m.store._deliver(draft,Offer(f"phase168.{tid}",tid,1,"points",0,1),1);m.store._commit(draft);m._restore()
            item=m.store.state.items[0];self.assertEqual((item.expire_time,item.expire_duration),initial_fields(tid,now))
            cold=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])
            self.assertEqual(cold.state.items,[item])
            if kind==1:
                self.assertEqual(activate(item,now),item)
                explicit=replace(item,expire_time=int(now)+2);self.assertEqual(activate(explicit,now+1),explicit)
                with self.assertRaisesRegex(ValueError,"item_expired"):activate(explicit,now+2)
            else:
                started=activate(item,now+1);end=int(now)+duration+(1 if kind==3 else 0)
                self.assertEqual((started.expire_time,started.expire_duration),(end,0))
                self.assertEqual(activate(started,end-1),started)
                with self.assertRaisesRegex(ValueError,"item_expired"):activate(started,end)
                if kind==2:
                    with self.assertRaisesRegex(ValueError,"birth_time_missing"):activate(replace(item,expire_time=0),now)
            for field in("expire_type2","expire_duration2","expire_cron_bytes","expire_cron2_bytes"):
                bad=deepcopy(lifetime_rules());bad[key][field]=1
                with patch("native_item_lifetime.rules",return_value=bad):
                    with self.assertRaisesRegex(ValueError,"not_recovered"):initial_fields(tid,now)
