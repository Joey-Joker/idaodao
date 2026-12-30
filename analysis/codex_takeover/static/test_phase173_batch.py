"""35种非商城礼包同批验收；角色文件只写系统Temp。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import itertools,json,re,struct,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_inventory_rules import resources,compile_original
from gift_cached_random_rules import draw_cached,LIFETIME
from gift_nonrepeat_rules import draw_nonrepeat,remaining_choices
import gift_pity_rules as pity
from native_item_lifetime import rules as lifetime_rules
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer,PurchaseStore
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static import test_phase171_batch as regions
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase173_mechanism_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


def plan(row,*,selected=0,group=None,edge=False,store=None):
    if row.get('cached_pools'):
        grants,wallets,tickets,sizes,_=common.plan(row,selected=group,index=selected,edge=edge)
        return grants,wallets,tickets,sizes,{}
    if row.get('weighted_draws'):
        draw,=row['weighted_draws'];choices=draw['choices']
        if row['mode']=='native_nonrepeat_reward'and store is not None:choices=remaining_choices(row,store)
        choice=choices[selected];ticket=sum(c['weight']for c in choices[:selected])+(choice['weight']-1 if edge else 0)
        progress={}
        if row['mode']==pity.MODE:
            progress={str(d):[0,1]if d==choice['drop_id']else[1,0]for d in row['pity_rules']}
        return choice['grants'],choice.get('wallets',[]),[ticket],[sum(c['weight']for c in choices)],progress
    return row['grants'],row.get('wallet_grants',[]),[],[],{}


def wanted(m,g,row,item,raw,grants,wallets,progress):
    value=previous.expected_gift(m,g,row,item,raw,1,grants,wallets)
    value.gift_pity.update(progress)
    return value


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    region=regions.BatchRules.region

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')
        cls.samples=cls.baseline['scenarios']

    def connect(self,tid,*,career=1,**kwargs):
        m,g,role=previous.BatchRules.connect(self,tid,**kwargs);role['career']=career
        root=self.rules['items'][str(tid)]
        if 'required_region'in root:g.region_context,_=self.region(root['required_region'],m.actor)
        return m,g,role

    def test_exact35_nonmall_5378_prior_rules_and257_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5413,1075))
        self.assertEqual(len(keys),35);self.assertEqual(b['source_ids'],b['outside_direct_mall_ids'])
        self.assertEqual(b['source_modes'],dict(pity=6,finite=6,threshold=10,career_cached=4,presentation=9))
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,v in b['expected_rules'].items():self.assertEqual(canonical(self.rules['items'][k]),canonical(v),k)
        self.assertEqual((len(self.original['sources']),len(b['targets']),len(self.samples)),(470,222,59))
        records=read(OUT/'original_records.json')
        self.assertEqual((len(records['records']),len(records['equipment_slices'])),(141,116))
        self.assertEqual(set(records['records'])|set(records['equipment_slices']),keys|set(b['targets']))
        self.assertTrue(all(len(v['row'])==233 for v in records['records'].values()))
        self.assertTrue(records['pool_redecode']['all_rows_equal']and records['pool_redecode']['eof'])
        self.assertEqual(records['pool_redecode']['rows'],1685)
        self.assertFalse(b['new_lifetimes']);self.assertFalse(b['pending_child_rewards'])
        for k in keys|set(b['targets']):self.assertTrue(all(not self.policies[k][f]for f in LIFETIME),k)

    def test_all59_branches_flags_levels_default_single_atomic_retry_and_hot_cold(self):
        count=0
        for s in self.samples:
            tid,row,career=s['source'],s['rule'],s['career']
            row=self.rules['items'][str(tid)]if row.get('mode')==pity.MODE else row
            for endpoint,level in enumerate((s['min_level'],s['max_level'])):
                for flags in(0,1):
                    for batch in(0,1):
                        label=f'atomic-{tid}-{career}-{endpoint}-{flags}-{batch}'
                        m,g,_=self.connect(tid,career=career,level=level,flags=flags,label=label)
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                        grants,wallets,tickets,sizes,progress=plan(row)
                        want=wanted(m,g,row,before.items[0],raw,grants,wallets,progress)
                        g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase173 atomic'))as failed:
                            packets=g.handle_request(0x3e80,raw);self.assertLess(result(packets),0)
                        self.assertTrue(failed.called);self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xbe3 for p in packets))
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                        self.assertEqual(m.store.state,want);self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
                        saved=m.store.path.read_bytes();g.region_context=None;g.role['career']=99
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot redraw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                        cold,h,_=self.connect(tid,career=99,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                        self.assertEqual(cold.store.state,want);h.region_context=None
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);count+=1
        self.assertEqual(count,472);print('PHASE173_ATOMIC',count)

    def test_all_original_random_weight_edges_full_state_and_binding(self):
        cases=0
        for s in self.samples:
            tid,career=s['source'],s['career'];row=s['rule']
            if row.get('mode')==pity.MODE:row=self.rules['items'][str(tid)]
            groups=[((pi,gi),len(group['choices']))for pi,pool in enumerate(row.get('cached_pools',[]))for gi,group in enumerate(pool['groups'])]
            if row.get('weighted_draws'):groups=[(None,len(row['weighted_draws'][0]['choices']))]
            for group,size in groups:
                for index in range(size):
                    for edge in(False,True):
                        grants,wallets,tickets,sizes,progress=plan(row,group=group,selected=index,edge=edge)
                        for flags in(0,1):
                            m,g,_=self.connect(tid,career=career,flags=flags,label=f'edge-{cases}');raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                            want=wanted(m,g,row,m.store.state.items[0],raw,grants,wallets,progress);g.randbelow=Mock(side_effect=tickets)
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                            self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);cases+=1
        self.assertGreater(cases,1800);print('PHASE173_RANDOM_EDGES',cases)

    def test_ten_original_thresholds_zero_based_independent_blocks_and_empty_tails(self):
        seen=0;empty=0;blocks=0
        assignment=re.compile(r'(?:local\s+)?a\s*=\s*LuaRandomInt\((\d+)\)')
        for tid in self.baseline['source_ids']:
            if self.original['sources'][str(tid)]['compiler']!='threshold':continue
            seen+=1;row=self.rows[str(tid)];rule=self.rules['items'][str(tid)];matches=list(assignment.finditer(row['other_effect']))
            groups=rule['cached_pools'][0]['groups'];self.assertEqual(len(groups),len(matches))
            for index,match in enumerate(matches):
                body=row['other_effect'][match.end():matches[index+1].start()if index+1<len(matches)else len(row['other_effect'])]
                thresholds=list(map(int,re.findall(r'(?:if|elseif)\s+a\s*<=\s*(\d+)\s+then',body)))
                size=int(match[1]);counts=[0]*(len(thresholds)+1)
                for ticket in range(size):
                    selected=next((i for i,t in enumerate(thresholds)if ticket<=t),len(thresholds));counts[selected]+=1
                expected=[n for n in counts if n]
                self.assertEqual([c['weight']for c in groups[index]['choices']],expected,(tid,index));blocks+=1
                self.assertEqual(groups[index]['total_weight'],size);self.assertEqual(groups[index]['rounds'],1)
                if thresholds[-1]<size-1 and not re.search(r'\belse\s',body):
                    self.assertEqual(groups[index]['choices'][-1]['grants'],[]);self.assertEqual(groups[index]['choices'][-1]['wallet_grants'],[]);empty+=1
        self.assertEqual(seen,10);self.assertGreater(blocks,20);self.assertGreater(empty,5)
        print('PHASE173_THRESHOLDS',blocks,'EMPTY_TAILS',empty)

    def test_six_pity_guarantees_cycles_once_priorities_shared_drop_and_cold_wire(self):
        forced_count=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            if row.get('mode')!=pity.MODE:continue
            draw,=row['weighted_draws']
            for did,(limit,cycle)in row['pity_rules'].items():
                m,g,_=self.connect(tid,label=f'pity-{tid}-{did}');draft=deepcopy(m.store.state);draft.gift_pity={str(did):[limit-1,0]};m.store._commit(draft);m._restore()
                choice=next(c for c in draw['choices']if c['drop_id']==did);raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('forced draw')):
                    with patch('native_purchase_store.os.replace',side_effect=OSError('forced save')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0)
                self.assertEqual(m.store.state.gift_pity[str(did)],[0,1]);self.assertIn(choice['grants'][0]['template_id'],[i.template_id for i in m.store.state.items])
                wire=next(p for p in packets if int.from_bytes(p[4:8],'big')==pity.SNAPSHOT)
                count=struct.unpack_from('>i',wire,16)[0];self.assertEqual(len(wire),20+count*6)
                self.assertIn((did,0,1),list(struct.iter_unpack('>HHH',wire[20:])))
                cold,h,_=self.connect(tid,label=f'pity-{tid}-{did}');saved=cold.store.path.read_bytes()
                with patch.object(h,'randbelow',side_effect=AssertionError('forced cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                self.assertEqual(cold.store.path.read_bytes(),saved);pity.validate(cold.store.state.gift_pity)
                normal=next(c for c in draw['choices']if c['drop_id']not in row['pity_rules'])
                ticket=sum(c['weight']for c in draw['choices'][:draw['choices'].index(normal)])
                progress={str(did):[0,1]};_,_,_=pity.draw(row,1,progress,Mock(return_value=ticket))
                self.assertEqual(progress[str(did)],[int(bool(cycle)),1]);forced_count+=1
        self.assertEqual(forced_count,11)
        a=self.rules['items']['2490983'];b=self.rules['items']['2490984'];self.assertEqual(a['pity_rules'],b['pity_rules'])
        m,g,_=self.connect(2490983,label='shared-pity');m.store.policies=self.mall_catalog.policies
        draft=deepcopy(m.store.state);draft.gift_pity={'10300':[58,0]};m.store._commit(draft);m._restore()
        first=a['weighted_draws'][0]['choices'][0]['weight']
        g.randbelow=lambda n:first;raw=request(slot=7,actor=m.actor,indices=(),amounts=());self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
        self.assertEqual(m.store.state.gift_pity['10300'],[59,0]);draft=deepcopy(m.store.state);draft.items=[]
        m.store._deliver(draft,Offer('phase173.shared',2490984,1,'points',0,1),1);draft.items=[replace(i,position=7)for i in draft.items];m.store._commit(draft);m._restore()
        self.mono[0]+=10;raw=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=())
        with patch.object(g,'randbelow',side_effect=AssertionError('shared guaranteed redraw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
        self.assertEqual(m.store.state.gift_pity['10300'],[0,1])
        multi=self.rules['items']['1801150'];progress={str(d):[limit-1,0]for d,(limit,_)in multi['pity_rules'].items()}
        with patch('secrets.randbelow',side_effect=AssertionError('multi forced')):
            _,outcomes,_=pity.draw(multi,1,progress,Mock(side_effect=AssertionError('multi forced')))
        self.assertEqual(outcomes[0]['drop_id'],10001);self.assertTrue(outcomes[0]['guaranteed'])

    def test_six_finite_all_remaining_subsets_weights_owned_books_patterns_and_history(self):
        from native_fashion_tie_dye import auto_patterns
        count=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            if row.get('mode')!='native_nonrepeat_reward':continue
            m,_,_=self.connect(tid,label=f'subsets-{tid}');choices=row['weighted_draws'][0]['choices'];size=len(choices)
            for mask in range(1<<size):
                state=deepcopy(m.store.state);state.items=[]
                for i,c in enumerate(choices):
                    if mask&(1<<i):
                        g=c['grants'][0];state.receipts[f'old-{i}']=dict(lines=[dict(product_id=f'use.{tid}.1.0',template_id=g['template_id'],pack_count=g['count'],quantity=1,flags=1,currency='points',unit_price=0,purchase_limit=0)])
                store=Mock(state=state,_receipt_lines=m.store._receipt_lines);available=[c for i,c in enumerate(choices)if not mask&(1<<i)]
                if row['ownership']=='tie_dye_pattern':available=[c for c in available if c['pattern_id']not in auto_patterns()]
                self.assertEqual(remaining_choices(row,store),available)
                for index,c in enumerate(available):
                    for edge in(False,True):
                        ticket=sum(v['weight']for v in available[:index])+(c['weight']-1 if edge else 0);rng=Mock(return_value=ticket)
                        grants,rolls=draw_nonrepeat(row,store,rng);self.assertEqual(grants,[(g,1)for g in c['grants']]);self.assertEqual(rolls[0]['drop_id'],c['drop_id'])
                        rng.assert_called_once_with(sum(v['weight']for v in available));count+=1
                if not available:
                    with self.assertRaisesRegex(Exception,'nonrepeat_fashions_exhausted'):draw_nonrepeat(row,store,Mock(side_effect=AssertionError('exhausted draw')))
            for c in choices:
                state=deepcopy(m.store.state);state.items=[];store=Mock(state=state,_receipt_lines=m.store._receipt_lines);tid_reward=c['grants'][0]['template_id']
                if row['ownership']=='fashion':state.fashion_owned[c['fashion_id']]=0
                elif row['ownership']=='book':state.skill_books['literal']={'items':[tid_reward],'spells':[]}
                else:state.fashion_tie_patterns=[c['pattern_id']]
                self.assertNotIn(c,remaining_choices(row,store))
        self.assertGreater(count,500);print('PHASE173_FINITE_SUBSET_EDGES',count)

    def test_finite_actual_exhaustion_batch_bounds_rollback_discard_and_cold(self):
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            if row.get('mode')!='native_nonrepeat_reward':continue
            choices=row['weighted_draws'][0]['choices'];m,g,_=self.connect(tid,label=f'exhaust-{tid}');seen=set()
            for index in range(len(choices)):
                if index:
                    draft=deepcopy(m.store.state);draft.items=[NormalItem(tid,5,1,7)];m.store._commit(draft);m._restore()
                self.mono[0]+=10;raw=request(tick=index+1,slot=7,actor=m.actor,indices=(),amounts=());g.randbelow=lambda n:0
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);seen.update(i.template_id for i in m.store.state.items)
            self.assertEqual(seen,{c['grants'][0]['template_id']for c in choices})
            cold,h,_=self.connect(tid,label=f'exhaust-{tid}');draft=deepcopy(cold.store.state);draft.items=[NormalItem(tid,5,1,7)];cold.store._commit(draft);cold._restore();self.mono[0]+=10
            before,saved=deepcopy(cold.store.state),cold.store.path.read_bytes()
            with patch.object(h,'randbelow',side_effect=AssertionError('exhausted redraw')):self.assertLess(result(h.handle_request(0x3e80,request(tick=99,slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(before,saved))
            if row['batch_max']>1:
                count=len(choices);m,g,_=self.connect(tid,count=count,label=f'finite-batch-{tid}');g.randbelow=lambda n:0;raw=request(slot=7,batch=count,actor=m.actor,indices=(),amounts=())
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('finite batch save')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual({i.template_id for i in m.store.state.items},{c['grants'][0]['template_id']for c in choices})

    def test_nine_presentations_order_failed_save_hot_cold_and_original_bag_condition(self):
        from native_system_chat import build_system_chat
        from skill_protocol import response
        seen=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            if 'presentation'not in row:continue
            seen+=1;label=f'presentation-{tid}';m,g,_=self.connect(tid,label=label)
            expected=[response(0xbe3,struct.pack('>I',v['id']))if v['kind']=='read_text'else build_system_chat(v['text'],server_time=int(self.wall[0]))for v in row['presentation']]
            raw=request(slot=7,actor=m.actor,indices=(),amounts=())
            with patch('native_purchase_store.os.replace',side_effect=OSError('presentation save')):packets=g.handle_request(0x3e80,raw)
            self.assertLess(result(packets),0);self.assertTrue(all(p not in packets for p in expected))
            packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0)
            self.assertEqual([p for p in packets if p in expected],expected)
            for packet in expected:self.assertEqual(packets.count(packet),1)
            saved=m.store.path.read_bytes();g.region_context=None
            self.assertEqual([p for p in g.handle_request(0x3e80,raw)if p in expected],expected)
            cold,h,_=self.connect(tid,label=label);h.region_context=None
            self.assertEqual([p for p in h.handle_request(0x3e80,raw)if p in expected],expected);self.assertEqual(cold.store.path.read_bytes(),saved)
        self.assertEqual(seen,9)
        m,g,_=self.connect(10514001,free=[],label='letter-full');before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()));self.assertLess(result(packets),0)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xbe3 for p in packets));self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_four_career_sources_all28_exact_pools_and_missing_careers_reject(self):
        from gift_career_rules import BRANCH
        seen=0
        for tid in self.baseline['source_ids']:
            root=self.rules['items'][str(tid)]
            if 'career_variants'not in root:continue
            original=self.rows[str(tid)];branches=list(BRANCH.finditer(original['other_effect']))
            self.assertEqual(len(branches),7);self.assertEqual([v['career']for v in root['career_variants']],[int(v[1])for v in branches])
            for variant,branch in zip(root['career_variants'],branches):
                pid=int(re.fullmatch(r'\s*LuaActorUseRandomBox\((\d+)\)\s*',branch[2])[1]);self.assertEqual(variant['rule']['cached_pools'][0]['pool_id'],pid);seen+=1
            for career in(6,8,9,10,11,12,99):
                m,g,_=self.connect(tid,career=career,label=f'missing-{tid}-{career}');before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('missing career draw')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        self.assertEqual(seen,28)

    def test_eight_regions_reject_all12_invalid_contexts_without_text_or_consumption(self):
        count=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            if 'required_region'not in row:continue
            for tag in('missing','scene','map','outside','expired','future','wrong_scene','wrong_actor','wrong_map','plane','transition','terrain'):
                self.mono[0]=100.;m,g,_=self.connect(tid,label=f'region-{tid}-{tag}');ctx=g.region_context;travel=ctx.travel;bridge=travel.terrain
                if tag=='missing':g.region_context=None
                elif tag=='scene':ctx.scene_ready=False
                elif tag=='map':travel.location['map_id']+=1
                elif tag=='outside':bridge.latest_player=(100.,dict(position=(-1000000,-1000000,0,0)))
                elif tag=='expired':self.mono[0]=101.001
                elif tag=='future':self.mono[0]=99.999
                elif tag=='wrong_scene':ctx.npcs.scene='other'
                elif tag=='wrong_actor':bridge.context=bridge._context(ctx.npcs.scene,m.actor+1,travel.location['map_id'])
                elif tag=='wrong_map':bridge.context=bridge._context(ctx.npcs.scene,m.actor,travel.location['map_id']+1)
                elif tag=='plane':ctx.instance_id=1
                elif tag=='transition':travel.deadline=105.
                else:travel.terrain=None
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
                self.assertLess(result(packets),0);self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xbe3 for p in packets))
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));count+=1
        self.assertEqual(count,96)

    def test_all_sources_original_levels_batch_expiry_cooldown_capacity_and_bags(self):
        from native_purchase_store import MAX_MONEY
        wallets_seen=0
        for s in self.samples:
            tid,career=s['source'],s['career'];row=self.rules['items'][str(tid)]if s['rule'].get('mode')==pity.MODE else s['rule']
            grants,wallets,tickets,sizes,progress=plan(row);count=min(2,self.mall_catalog.policies[tid].stack_limit)
            for tag in('level','batch','expiry'):
                m,g,_=self.connect(tid,career=career,level=s['min_level']-1 if tag=='level'else s['min_level'],count=count,label=f'guard-{tid}-{career}-{tag}')
                if tag=='expiry':
                    draft=deepcopy(m.store.state);draft.items[0]=replace(draft.items[0],expire_time=int(self.wall[0]));m.store._commit(draft);m._restore()
                raw=request(slot=7,batch=row['batch_max']+1 if tag=='batch'else 1,actor=m.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('guard drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,career=career,label=f'cooldown-{tid}-{career}')
            draft=deepcopy(m.store.state);draft.items.append(replace(draft.items[0],guid=999,position=8));m.store._commit(draft);m._restore()
            g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            cd=row['cooldown_ms']/1000;raw=request(tick=2,slot=8,actor=m.actor,indices=(),amounts=())
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('cooldown draw')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd
            if g.region_context is not None:
                bridge=g.region_context.travel.terrain;bridge.latest_player=(self.mono[0],bridge.latest_player[1])
            g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
            totals=Counter()
            for w in wallets:totals[w['currency']]+=w['count']
            for currency,amount in totals.items():
                cap=next((c['maximum']for c in row.get('wallet_capacity_checks',[])if c['currency']==currency),MAX_MONEY)
                for over in(0,1):
                    m,g,_=self.connect(tid,career=career,label=f'wallet-{tid}-{currency}-{over}');draft=deepcopy(m.store.state);draft.wallets[currency]=cap-amount+over;m.store._commit(draft);m._restore()
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets);packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
                    if over:self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    else:self.assertEqual(result(packets),0);self.assertEqual(m.store.state.wallets[currency],cap)
                    wallets_seen+=1
            m,g,_=self.connect(tid,career=career,count=count,free=[],label=f'bag-{tid}-{career}');before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
            code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
            if grants and (count>1 or len(grants)>1)or row.get('required_free_slots'):
                self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            else:self.assertEqual(code,0)
        self.assertGreater(wallets_seen,0);print('PHASE173_WALLET_BOUNDARIES',wallets_seen)

    def test_all_source_pool_control_drop_reward_policy_and_resource_guards(self):
        import gift_inventory_rules as module
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=self.policies;audit['npc_drop_client']['matches']=[]
        pools={int(k):v for k,v in self.original['pools'].items()};life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for tid in self.baseline['source_ids']:
            key=str(tid);row=self.rows[key]
            for change in(dict(condition='return Unknown()'),dict(skill=99),dict(other_effect=row['other_effect']+';Unknown()')):
                with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(row,**change),self.mall_catalog.items,audit,pools,life)
            saved=self.original['sources'][key]
            for cid in saved.get('control_ids',[]):
                for kind in('control','drop','reward'):
                    bad=dict(audit)
                    if kind=='control':bad['controls']=[dict(c,type=4)if c['id']==cid else c for c in audit['controls']]
                    elif kind=='drop':
                        did=self.original['weighted_controls'][str(cid)]['drop_ids'][0];bad['drops']=[dict(d,prob=d['prob']+1)if d['id']==did else d for d in audit['drops']]
                    else:
                        did=self.original['weighted_controls'][str(cid)]['drop_ids'][0];rid=str(self.original['weighted_drops'][str(did)]['reward_id']);bad['rewards']=dict(audit['rewards']);bad['rewards'][rid]=dict(bad['rewards'][rid],xiuwei=1)
                    with self.assertRaisesRegex(ValueError,'changed'):compile_original(row,self.mall_catalog.items,bad,pools,life)
            for variant in self.rules['items'][key].get('career_variants',[]):
                pid=variant['rule']['cached_pools'][0]['pool_id'];bad=dict(pools);bad[pid]=dict(pools[pid],is_limitplay=4)
                with self.assertRaisesRegex(ValueError,'pool changed'):compile_original(row,self.mall_catalog.items,audit,bad,life)
            target=str(reward_grants(self.rules['items'][key])[0]['template_id']);bad=dict(audit,item_policies=dict(self.policies));bad['item_policies'][target]=dict(self.policies[target],count_limit_id=1)
            with self.assertRaises(ValueError):compile_original(row,self.mall_catalog.items,bad,pools,life)
        path=self.root/'altered.json';path.write_bytes(module.SOURCE.read_bytes()+b' ');module.resources.cache_clear()
        with patch.object(module,'SOURCE',path):
            with self.assertRaisesRegex(ValueError,'resources changed'):module.resources()
        module.resources.cache_clear()

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_real_career_every_source_all28_pools_all222_rewards_and_segmented_cold_receipts(self):
        from static import test_career_session_integration as roles
        from native_role_store import save_roles
        opened=0;seen=set();segments=0
        for career in sorted({s['career']for s in self.samples}):
            case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
            role=dict(case.session.roles.roles[0],career=career,level=150);save_roles(case.root/'offline_roles.json',[role])
            session=case.fresh();case.login(session);case.select(session,role);store=session.active[2].store
            now=[store.mono_clock()+100];store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:self.wall[0]
            nonce=session.session_nonce;replays=[];tick=100000
            def cold_segment():
                nonlocal session,store,replays,segments
                wanted_state=deepcopy(store.state);wanted_state.items.sort(key=lambda i:i.position)
                with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**dict(kw,wall_clock=lambda:self.wall[0],mono_clock=lambda:now[0]))):
                    cold=case.fresh();cold.session_nonce=nonce;case.login(cold);case.select(cold,role)
                coldstore=cold.active[2].store;self.assertEqual(coldstore.state.items,wanted_state.items);self.assertEqual(coldstore.state.gift_pity,wanted_state.gift_pity)
                before,saved=deepcopy(coldstore.state),coldstore.path.read_bytes()
                with patch.object(cold.gifts,'randbelow',side_effect=AssertionError('real cold redraw')):
                    for raw in replays:self.assertEqual(result(cold.handle_request(0x3e80,raw)),0)
                self.assertEqual((coldstore.state,coldstore.path.read_bytes()),(before,saved));session.close();session=cold;store=coldstore
                store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:self.wall[0];replays=[];segments+=1
                draft=deepcopy(store.state);draft.receipts={};store._commit(draft);session.active[2]._restore()
            for s in[s for s in self.samples if s['career']==career]:
                tid=s['source'];row=self.rules['items'][str(tid)]if s['rule'].get('mode')==pity.MODE else s['rule']
                groups=[((pi,gi),len(group['choices']))for pi,pool in enumerate(row.get('cached_pools',[]))for gi,group in enumerate(pool['groups'])]
                if row.get('weighted_draws'):groups=[(None,len(row['weighted_draws'][0]['choices']))]
                if not groups:groups=[(None,1)]
                for group,size in groups:
                    for index in range(size):
                        now[0]+=10;tick+=1;draft=deepcopy(store.state);draft.items=[NormalItem(tid,5,1,7)];draft.gift_pity={};store._commit(draft);session.active[2]._restore()
                        if 'required_region'in row:session.gifts.region_context,_=self.region(row['required_region'],store.actor)
                        chosen=0 if row.get('mode')=='native_nonrepeat_reward'else index
                        grants,wallets,tickets,sizes,progress=plan(row,selected=chosen,group=group,store=store)
                        session.gifts.randbelow=Mock(side_effect=tickets);raw=request(tick=tick,slot=7,actor=store.actor,indices=(),amounts=())
                        want=wanted(session.active[2],session.gifts,row,draft.items[0],raw,grants,wallets,progress)
                        self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:]);self.assertEqual(store.state,want)
                        seen.update(g['template_id']for g in grants);replays.append(raw);opened+=1
                        if len(replays)>=50 and row.get('mode')!='native_nonrepeat_reward':cold_segment()
            if replays:cold_segment()
            session.close()
        self.assertEqual(seen,set(map(int,self.baseline['targets'])));self.assertGreater(opened,450)
        print('PHASE173_REAL_CAREER',opened,'COLD_SEGMENTS',segments)
