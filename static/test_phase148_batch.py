from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog
from gift_cached_random_rules import draw_cached
from gift_hunyuan_box_rules import compile_original,draw_pool,resources as source_resources
from native_mall_catalog import MallCatalog
import yulingong_gear as gear
from static import test_phase114_batch as common
from static import test_phase147_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
@cache
def resources():return read(OUT/'phase148_batch_baseline_20261204.json'),load_catalog(),MallCatalog()

def plan(tid,*,mask=3,selected=0,index=0,edge=False):
    b,_,_=resources();rule=b['expected_rules'][str(tid)];pool=b['original_pools'][str(rule['cached_pools'][0]['pool_id'])]
    grants=[];tickets=[];sizes=[];outcomes=[]
    for pi,parcel in enumerate(pool['m_vecNpcDropParcels']):
        n,d=parcel['m_fPosibility'].as_integer_ratio();hit=bool(mask&(1<<pi))
        if n<d:tickets.append(n-1 if hit else n);sizes.append(d)
        if not hit:continue
        for gi,group in enumerate(parcel['m_vecNpcDropItemGroups']):
            assert group['m_fPosibility']==1 and group['m_nRound']==1 and not group['m_vecNpcDropItems']
            choices=b['item_lists'][str(group['m_nItemListId'])];ci=index if pi==selected else 0;node=choices[ci]
            ticket=sum(x['m_nWeight']for x in choices[:ci])+(node['m_nWeight']-1 if edge else 0);tickets.append(ticket);sizes.append(sum(x['m_nWeight']for x in choices))
            binding=b['equipment_slices'][str(node['m_nItemId'])]['policy']['binding'];bound=any(x['m_bBound']for x in(pool,parcel,group,node))
            grants.append(dict(template_id=node['m_nItemId'],count=node['m_nCount'],bound=bound,binding=binding))
            outcomes.append(dict(pool_id=pool['m_nId'],parcel_index=pi,group_index=gi,item_index=ci))
    return grants,[],tickets,sizes,outcomes

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def test_24_backlog_repairs_all4638_prior_rules_original24_sources381_equipment(self):
        b=self.baseline;self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4662,1825));self.assertEqual(b['additional_consumer_ids'],[])
        self.assertEqual(set(self.rules['items'])-b['existing_rule_sha256'].keys(),set(b['expected_rules']));self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual((len(b['candidate_ids']),len(b['original_rows']),len(b['equipment_slices']),len(b['original_pools']),len(b['item_lists'])),(24,24,381,16,8))
        self.assertEqual({k:v['rows']for k,v in b['provenance'].items()},{'DropItemListTable':243,'NpcDropTable':1255});self.assertTrue(all(v['eof']for v in b['provenance'].values()))
        raw={p:(ROOT/p).read_bytes()for p in{v['source']for v in[*b['original_rows'].values(),*b['equipment_slices'].values()]}}
        for k,v in(b['original_rows']|b['equipment_slices']).items():
            p=v['policy'];self.assertEqual(sha256(raw[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
    def test_complete_source_pool_and_protected_list_controls_reject_mutation(self):
        b=self.baseline;doc=source_resources();pol=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json');audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'])
        for k,e in doc['items'].items():
            pool=doc['pools'][str(e['pool_id'])]
            for change in(dict(condition='return Unknown()'),dict(other_effect=e['row']['other_effect']+'Unknown()'),dict(skill=99),dict(cost_item=1),dict(batch_max=2)):
                with self.assertRaisesRegex(ValueError,'definition changed'):compile_original(dict(e['row'],**change),self.mall_catalog.items,audit,pool)
            for field,value in(('m_enDispatchMode',2),('m_fDispatchParam1',.5),('is_limitplay',4),('m_bNeedCheckPickCondion',True)):
                modified=deepcopy(pool);modified[field]=value
                with self.assertRaisesRegex(ValueError,'definition changed'):compile_original(e['row'],self.mall_catalog.items,audit,modified)
            for path,value in(('m_fPosibility',.125),('m_nItemGroupListId',1)):
                modified=deepcopy(pool);modified['m_vecNpcDropParcels'][0][path]=value
                with self.assertRaisesRegex(ValueError,'definition changed'):compile_original(e['row'],self.mall_catalog.items,audit,modified)
            modified=deepcopy(pool);modified['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_nItemListId']=3
            with self.assertRaisesRegex(ValueError,'definition changed'):compile_original(e['row'],self.mall_catalog.items,audit,modified)
        for tid in(1001616,1001692,1001387,1001903,1001232,2410303,17007,17008,17009,17010,17011):self.assertIn(str(tid),self.rules['unsupported'])
    def test_all2301_choice_weight_endpoints_and_original_parcel_probability_edges(self):
        count=0
        for tid in self.baseline['candidate_ids']:
            row=self.rules['items'][str(tid)];pool=row['cached_pools'][0]
            for pi,group in enumerate(pool['groups']):
                for ci in range(len(group['choices'])):
                    for edge in(False,True):
                        grants,wallets,tickets,sizes,outcomes=plan(tid,mask=1<<pi,selected=pi,index=ci,edge=edge);rng=Mock(side_effect=tickets)
                        self.assertEqual(draw_cached(row,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets));self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);count+=1
            for pi,parcel in enumerate(pool['parcels']):
                n,d=parcel['probability']['numerator'],parcel['probability']['denominator']
                for hit,ticket in((True,0),(True,n-1),(False,n),(False,d-1)):
                    mask=(1<<pi)if hit else 0;grants,wallets,tickets,sizes,outcomes=plan(tid,mask=mask);tickets[pi]=ticket;rng=Mock(side_effect=tickets)
                    self.assertEqual(draw_cached(row,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets));self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);count+=1
        self.assertEqual(count,4794)
    def test_all4602_original_source_choice_both_flags_full_state(self):
        count=0
        for tid in self.baseline['candidate_ids']:
            row=self.rules['items'][str(tid)]
            for flags in(0,1):
                m,g,_=self.connect(tid,flags=flags,label=f'branches-{tid}-{flags}');base=deepcopy(m.store.state)
                for pi,group in enumerate(row['cached_pools'][0]['groups']):
                    for ci in range(len(group['choices'])):
                        m.store._commit(deepcopy(base));m._restore();raw=request(slot=7,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=plan(tid,mask=1<<pi,selected=pi,index=ci);want=common.expected_gift(m,g,row,m.store.state.items[0],raw,1,grants,wallets);rng=Mock(side_effect=tickets)
                        with patch.object(g,'randbelow',rng):self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                        self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);count+=1
        self.assertEqual(count,4602)
    def test_all384_masks_flags_default_single_atomic_retry_hot_cold(self):
        count=0
        for tid in self.baseline['candidate_ids']:
            row=self.rules['items'][str(tid)]
            for flags in(0,1):
                for mask in range(4):
                    for batch in(0,1):
                        label=f'atomic-{tid}-{flags}-{mask}-{batch}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=plan(tid,mask=mask);want=common.expected_gift(m,g,row,before.items[0],raw,1,grants,wallets)
                        with patch.object(g,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase148 atomic'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        with patch.object(g,'randbelow',Mock(side_effect=tickets)):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes()
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,flags=flags,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));count+=1
        self.assertEqual(count,384)
    def test_all24_levels_batch200ms_and_branch_specific_bag_capacity(self):
        for tid in self.baseline['candidate_ids']:
            row=self.rules['items'][str(tid)];self.assertEqual((row['min_level'],row['batch_max'],row['cooldown_ms']),(120,1,200))
            for label,level,batch in(('level',119,1),('batch',150,2)):
                m,g,_=self.connect(tid,label=f'{label}-{tid}',level=level);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,label=f'cooldown-{tid}');draft=deepcopy(m.store.state);draft.items.append(replace(draft.items[0],guid=m.store.allocate_guid(draft,{i.guid for i in draft.items}),position=8));m.store._commit(draft);m._restore();_,_,tickets,_,_=plan(tid,mask=0)
            with patch.object(g,'randbelow',Mock(side_effect=tickets)):self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=8,actor=m.actor,indices=(),amounts=());self.mono[0]=100.199;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.mono[0]=100.2
            with patch.object(g,'randbelow',Mock(side_effect=tickets)):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            for mask in range(4):
                m,g,_=self.connect(tid,label=f'bag-{tid}-{mask}',count=2,free=[]);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();_,_,tickets,_,_=plan(tid,mask=mask)
                with patch.object(g,'randbelow',Mock(side_effect=tickets)):code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if mask:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                else:self.assertEqual(code,0);self.assertEqual(next(i for i in m.store.state.items if i.template_id==tid).count,1)
    def test_parcel_gate_shared_by_children_and_group_gate_not_flattened(self):
        row=self.rules['items'][str(self.baseline['candidate_ids'][0])];pool=deepcopy(row['cached_pools'][0]);pool['parcels']=pool['parcels'][:1];pool['parcels'][0]['group_indices']=[0,1];pool['groups'][1]['probability']=dict(numerator=1,denominator=2);chance=pool['parcels'][0]['probability'];n,d=chance['numerator'],chance['denominator']
        rng=Mock(side_effect=[n]);self.assertEqual(draw_pool(pool,rng),([],[]));self.assertEqual(rng.call_args_list,[call(d)])
        rng=Mock(side_effect=[n-1,0,1]);grants,outcomes=draw_pool(pool,rng);self.assertEqual(len(grants),1);self.assertEqual([r['group_index']for r in outcomes],[0]);self.assertEqual(rng.call_args_list,[call(d),call(pool['groups'][0]['total_weight']),call(2)])
        pool['parcels'][0]['probability']=dict(numerator=0,denominator=1);rng=Mock(side_effect=AssertionError('zero gate drew'));self.assertEqual(draw_pool(pool,rng),([],[]));rng.assert_not_called()

class BatchSessions(unittest.TestCase):
    enter=previous.BatchSessions.enter
    cold=previous.BatchSessions.cold
    advance=previous.BatchSessions.advance
    unchanged=previous.BatchSessions.unchanged
    replay=previous.BatchSessions.replay
    make_fixture=previous.BatchSessions.make_fixture
    grant=previous.BatchSessions.grant
    stock=previous.BatchSessions.stock
    gm=previous.BatchSessions.gm
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def gift(self,f,s,m,tid,*,mask=3,selected=0,index=0,failure=False):
        row=self.rules['items'][str(tid)];item=next(i for i in m.store.state.items if i.template_id==tid);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=plan(tid,mask=mask,selected=selected,index=index);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=common.expected_gift(m,s.gifts,row,item,raw,1,grants,wallets)
        if failure:
            with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase148 actual gift'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        rng=Mock(side_effect=tickets)
        with patch.object(s.gifts,'randbelow',rng):self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:])
        self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('actual replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,want,saved);return s.gifts.nonce,raw
    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_all24_actual_career_sources_both_flags_four_masks_and_cold(self):
        self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture(family=False)
            try:
                for tid in self.baseline['candidate_ids']:
                    for mask in range(4):
                        m.store._commit(deepcopy(base));m._restore();self.grant(f,m,tid,flags=flags);nonce,raw=self.gift(f,s,m,tid,mask=mask,failure=mask in(0,3));self.consumer_cases.append(dict(source=tid,flags=flags,mask=mask,career_session=True,reward_items=mask.bit_count()))
                want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,[(nonce,raw)]);self.assertEqual((m.store.state.travel,m.store.state.wallets),(want.travel,want.wallets))
            finally:s.close()
        self.assertEqual(len(self.consumer_cases),192)
    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_all93_new_equipment_from_real_boxes_native_decompose_or_four_input_fusion(self):
        prior=read(OUT/'phase147_batch_baseline_20261203.json');needed=set(self.baseline['equipment_slices'])-prior['equipment_slices'].keys();self.assertEqual(len(needed),93);self.consumer_cases=[];catalog=gear.catalog();seen=set();f,s,m,base=self.make_fixture(family=False)
        try:
            for tid in self.baseline['candidate_ids']:
                for pi,group in enumerate(self.rules['items'][str(tid)]['cached_pools'][0]['groups']):
                    for ci,choice in enumerate(group['choices']):
                        target=choice['grants'][0]['template_id']
                        if str(target)not in needed or target in seen:continue
                        flags=len(seen)%2;m.store._commit(deepcopy(base));m._restore();self.grant(f,m,tid,flags=flags);self.gift(f,s,m,tid,mask=1<<pi,selected=pi,index=ci,failure=not seen);item=next(i for i in m.store.state.items if i.template_id==target);self.assertEqual((item.container,item.flags),(2,int(choice['grants'][0]['bound']or choice['grants'][0]['binding']==2)))
                        if str(target)in catalog['cards']:
                            self.gm(f,s,m,dict(action='yulingong_gear',operation='decompose',item_guid=str(item.guid),bag_pos=item.position),failure=not seen);self.assertEqual(self.stock(m,target),0);self.assertGreater(self.stock(m,19000),0);operation='decompose'
                        else:
                            for _ in range(3):self.grant(f,m,tid,flags=flags);self.gift(f,s,m,tid,mask=1<<pi,selected=pi,index=ci)
                            inputs=[i for i in m.store.state.items if i.template_id==target];self.assertEqual(len(inputs),4);ids={i.guid for i in inputs};outcome=self.gm(f,s,m,dict(action='yulingong_gear',operation='fuse',items=[dict(item_guid=str(i.guid),bag_pos=i.position)for i in inputs]),failure=not any(c['consumer']=='fuse'for c in self.consumer_cases));self.assertFalse(ids&{i.guid for i in m.store.state.items});self.assertEqual(set(outcome['outcome']['removed_guids']),set(map(str,ids)));operation='fuse'
                        self.consumer_cases.append(dict(source=tid,parcel=pi,choice=ci,flags=flags,reward=target,consumer=operation,career_session=True));seen.add(target)
            self.assertEqual(set(map(str,seen)),needed);want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.assertEqual((m.store.state.travel,m.store.state.wallets),(want.travel,want.wallets))
        finally:s.close()

if __name__=='__main__':unittest.main()
