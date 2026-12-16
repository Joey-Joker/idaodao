"""40种非商城礼包及原区域条件整批回归，存档写入限系统Temp。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace as NS
import json,math,struct,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_inventory_rules import resources,compile_original,in_required_region
from gift_cached_random_rules import LIFETIME,draw_cached
from gift_weighted_rules import compile_weighted,draw_weighted
from gift_decoded_cached_rules import compile_pool
from native_items import NormalItem
from native_item_lifetime import initial_fields,activate,rules as lifetime_rules
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer,PurchaseStore
from identity_fishing_regions import contains_row
from npc_terrain import TerrainBridge
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static import test_phase170_batch as phase170
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase171_region_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


def plan(row,*,selected=0,edge=False,group=None,hit=True):
    if row.get('cached_pools'):
        g,w,t,s,_=common.plan(row,selected=group,index=selected,edge=edge,hit=hit)
        return g,w,t,s
    return phase170.plan(row,selected=selected,edge=edge)


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')
        cls.samples=cls.baseline['scenarios']

    def region(self,required,actor):
        area=self.original['region_areas'][f"{required['map_id']}:{required['area_id']}"][0]
        xy=(int(area['x']),int(area['y']))
        self.assertTrue(contains_row(area,xy))
        bridge=TerrainBridge(clock=lambda:self.mono[0])
        bridge.context=bridge._context('phase171-scene',actor,required['map_id'])
        bridge.latest_player=(self.mono[0],dict(position=(*xy,area['z'],0)))
        return NS(scene_ready=True,instance_id=0,npcs=NS(scene='phase171-scene'),travel=NS(
            deadline=None,terrain=bridge,location=dict(map_id=required['map_id'],x=-1000000,y=-1000000))),area

    def connect(self,tid,**kwargs):
        m,g,role=previous.BatchRules.connect(self,tid,**kwargs)
        if 'required_region'in self.rules['items'][str(tid)]:
            g.region_context,_=self.region(self.rules['items'][str(tid)]['required_region'],m.actor)
        return m,g,role

    def test_exact40_nonmall_delta_all5293_prior_rules_and_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5333,1155))
        self.assertEqual(len(keys),40);self.assertEqual(b['source_ids'],b['outside_direct_mall_ids'])
        self.assertEqual(b['source_modes'],dict(cached=5,simple=27,weighted=8))
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r,k)
        records=read(OUT/'original_records.json')
        self.assertEqual((len(records['records']),len(records['equipment_slices'])),(86,16))
        self.assertEqual(set(records['records'])|set(records['equipment_slices']),keys|set(b['targets']))
        self.assertTrue(all(len(v['row'])==233 for v in records['records'].values()))
        self.assertTrue(records['pool_redecode']['all_rows_equal']and records['pool_redecode']['eof'])
        self.assertEqual(records['pool_redecode']['rows'],1685)
        self.assertFalse(b['pending_child_rewards']);self.assertFalse(b['affected_prior_rewards'])
        self.assertEqual((len(b['targets']),len(self.original['sources'])),(64,390))

    def test_all40_levels_flags_default_single_atomic_retry_and_moved_hot_cold_receipts(self):
        cases=0
        for s in self.samples:
            tid=s['source'];row=s['rule']
            for endpoint,level in enumerate((s['min_level'],s['max_level'])):
                for flags in(0,1):
                    for batch in(0,1):
                        label=f'atomic-{tid}-{endpoint}-{flags}-{batch}'
                        m,g,_=self.connect(tid,level=level,flags=flags,label=label)
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                        grants,wallets,tickets,sizes=plan(row)
                        want=previous.expected_gift(m,g,row,before.items[0],raw,1,grants,wallets)
                        g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase171 save'))as failed:
                            self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        g.randbelow=Mock(side_effect=tickets)
                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                        self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
                        g.region_context=None
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot redraw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                        cold,h,_=self.connect(tid,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                        self.assertEqual(cold.store.state,want);h.region_context=None
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);cases+=1
        self.assertEqual(cases,320)

    def test_all8_weighted_original_intervals_complete_fixed_rewards_and_batch_max(self):
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json')
        controls={r['id']:r for r in audit['controls']};drops={r['id']:r for r in audit['drops']};cases=0;seen=0
        for s in self.samples:
            row=s['rule'];tid=s['source']
            if not row.get('weighted_draws'):continue
            seen+=1;draw,=row['weighted_draws'];ctrl=controls[draw['control_id']]
            self.assertEqual((ctrl['type'],ctrl['put_back_refresh']),(5,0));self.assertEqual(ctrl['drop_ids'],[v['drop_id']for v in draw['choices']])
            for ci,c in enumerate(draw['choices']):
                drop=drops[c['drop_id']];reward=audit['rewards'][str(c['reward_id'])]
                self.assertEqual(c['weight'],drop['prob']);self.assertEqual(drop['reward_id'],reward['id'])
                self.assertEqual([(g['template_id'],g['count'],g['bound'])for g in c['grants']],list(zip(reward['item_ids'],reward['item_counts'],map(bool,reward['item_bind']))))
                for edge in(False,True):
                    grants,wallets,tickets,sizes=plan(row,selected=ci,edge=edge);rng=Mock(side_effect=tickets)
                    planned,outcomes=draw_weighted(row,1,{},rng)
                    self.assertEqual(planned,[(g,1)for g in grants]);self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
                    for flags in(0,1):
                        m,g,_=self.connect(tid,flags=flags,label=f'weight-{cases}');g.randbelow=Mock(side_effect=tickets)
                        raw=request(slot=7,actor=m.actor,indices=(),amounts=());want=previous.expected_gift(m,g,row,m.store.state.items[0],raw,1,grants,wallets)
                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);cases+=1
            batch=row['batch_max'];self.assertLessEqual(batch,self.mall_catalog.policies[tid].stack_limit)
            for flags in(0,1):
                m,g,_=self.connect(tid,flags=flags,count=batch,label=f'batch-{tid}-{flags}')
                grants,wallets,tickets,sizes=plan(row,selected=len(draw['choices'])-1,edge=True)
                g.randbelow=Mock(side_effect=tickets*batch);raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                want=previous.expected_gift(m,g,row,m.store.state.items[0],raw,batch,grants,wallets)
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                actual=m.store.state
                for field in vars(want):
                    if field!='receipts':self.assertEqual(getattr(actual,field),getattr(want,field),field)
                self.assertEqual(actual.receipts.keys(),want.receipts.keys())
                token=g._request_token(raw)
                def receipt_totals(state):
                    totals=Counter()
                    for i,line in enumerate(m.store._receipt_lines(state.receipts[token])):
                        self.assertEqual(line['product_id'],f'use.{tid}.{int(bool(flags)or row["binding"]in(1,2))}.{i}')
                        totals[(line['template_id'],line['flags'])]+=line['pack_count']*line['quantity']
                    return totals
                self.assertEqual(receipt_totals(actual),receipt_totals(want))
                self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]*batch)
                saved=m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('batch hot redraw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual(m.store.path.read_bytes(),saved)
                cold,h,_=self.connect(tid,flags=flags,count=batch,label=f'batch-{tid}-{flags}')
                with patch.object(h,'randbelow',side_effect=AssertionError('batch cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                self.assertEqual(cold.store.path.read_bytes(),saved)
        self.assertEqual(seen,8);print('PHASE171_WEIGHTED_EDGES',cases)

    def test_all5_cached_original_nodes_weights_probability_edges_and_runtime_rewards(self):
        seen=0;cases=0;visits=0
        for s in self.samples:
            row=s['rule'];tid=s['source']
            if not row.get('cached_pools'):continue
            seen+=1
            for pi,pool in enumerate(row['cached_pools']):
                raw=self.original['pools'][str(pool['pool_id'])]
                for gi,group in enumerate(pool['groups']):
                    parcel=raw['m_vecNpcDropParcels'][group['parcel_index']];source=parcel['m_vecNpcDropItemGroups'][group['group_index']]
                    nodes=self.original['drop_item_lists'][str(source['m_nItemListId'])]if source['m_nItemListId']else source['m_vecNpcDropItems']
                    n,d=source['m_fPosibility'].as_integer_ratio()
                    self.assertEqual((group['rounds'],group['probability']),(source['m_nRound'],dict(numerator=n,denominator=d)))
                    self.assertEqual(len(nodes),len(group['choices']));self.assertEqual(group['total_weight'],sum(v['m_nWeight']for v in nodes))
                    for ci,(node,choice)in enumerate(zip(nodes,group['choices'])):
                        self.assertEqual((choice['index'],choice['weight']),(ci,node['m_nWeight']));visits+=1
                        if node['m_enType']==2:self.assertEqual(choice['wallet_grants'],[dict(currency={1:'bound_silver',3:'bound_points'}[node['m_enMoneyType']],count=node['m_nCount'])])
                        else:self.assertEqual(choice['grants'],[dict(template_id=node['m_nItemId'],count=node['m_nCount'],bound=any(v['m_bBound']for v in(raw,parcel,source,node)),binding=self.policies[str(node['m_nItemId'])]['binding'])])
                        for edge in(False,True):
                            grants,wallets,tickets,sizes=plan(row,selected=ci,edge=edge,group=(pi,gi));rng=Mock(side_effect=tickets)
                            planned,_,money=draw_cached(row,rng,include_wallets=True)
                            self.assertEqual((planned,money),([(g,1)for g in grants],wallets));self.assertEqual(rng.call_args_list,[call(v)for v in sizes])
                            for flags in(0,1):
                                m,g,_=self.connect(tid,flags=flags,label=f'cached-{cases}');g.randbelow=Mock(side_effect=tickets)
                                raw_request=request(slot=7,actor=m.actor,indices=(),amounts=());want=previous.expected_gift(m,g,row,m.store.state.items[0],raw_request,1,grants,wallets)
                                self.assertEqual(result(g.handle_request(0x3e80,raw_request)),0,self.events[-3:]);self.assertEqual(m.store.state,want);cases+=1
                    if 0<n<d:
                        grants,wallets,tickets,sizes=plan(row,group=(pi,gi),hit=False);rng=Mock(side_effect=tickets)
                        planned,_,money=draw_cached(row,rng,include_wallets=True)
                        self.assertEqual((planned,money),([(g,1)for g in grants],wallets));self.assertEqual(rng.call_args_list,[call(v)for v in sizes])
        self.assertEqual(seen,5);print('PHASE171_CACHED_EDGES',cases,'NODES',visits)

    def test_all27_regions_real_freshness_map_scene_plane_transition_and_notices(self):
        cases=0;seen=0
        for s in self.samples:
            row=s['rule'];tid=s['source']
            if 'required_region'not in row:continue
            seen+=1
            for tag in('missing','scene','map','outside','expired_sample','future_sample','wrong_scene','wrong_actor','wrong_map','plane','transition','terrain'):
                self.mono[0]=100.
                m,g,_=self.connect(tid,label=f'region-{tid}-{tag}');ctx=g.region_context;travel=ctx.travel;bridge=travel.terrain
                if tag=='missing':g.region_context=None
                elif tag=='scene':ctx.scene_ready=False
                elif tag=='map':travel.location['map_id']+=1
                elif tag=='outside':bridge.latest_player=(100.,dict(position=(-1000000,-1000000,0,0)))
                elif tag=='expired_sample':self.mono[0]=101.001
                elif tag=='future_sample':self.mono[0]=99.999
                elif tag=='wrong_scene':ctx.npcs.scene='other'
                elif tag=='wrong_actor':bridge.context=bridge._context(ctx.npcs.scene,m.actor+1,travel.location['map_id'])
                elif tag=='wrong_map':bridge.context=bridge._context(ctx.npcs.scene,m.actor,travel.location['map_id']+1)
                elif tag=='plane':ctx.instance_id=1
                elif tag=='transition':travel.deadline=105.
                elif tag=='terrain':travel.terrain=None
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('rejected region drew')):
                    packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
                self.assertLess(result(packets),0,tag);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                self.assertTrue(any(row['required_region']['notice'].encode()in p for p in packets));cases+=1
            self.mono[0]=100.;m,g,_=self.connect(tid,label=f'fresh-edge-{tid}');self.mono[0]=101.
            self.assertTrue(in_required_region(g.region_context,m.actor,row['required_region']))
        self.assertEqual((seen,cases),(27,324))

    def test_all11_geometry_unions_original_circle_rectangle_boundaries_and_provenance(self):
        geometry=read(ROOT/'static/identity/fishing_geometry_catalog.json');sources=self.original['region_geometry_sources']
        self.assertEqual((len(self.original['region_areas']),len(sources)),(11,8))
        shapes=Counter()
        for key,areas in self.original['region_areas'].items():
            mid,aid=map(int,key.split(':'))
            self.assertEqual(areas,[v for v in geometry['maps'][str(mid)]['rows']if v['area_id']==aid])
            proof=sources[str(mid)];self.assertTrue(proof['original_frame_redecoded'])
            self.assertEqual(sha256((ROOT/'static/identity'/proof['source']['file']).read_bytes()).hexdigest(),proof['source']['sha256'])
            for area in areas:
                x,y=area['x'],area['y'];self.assertTrue(contains_row(area,(x,y)));shapes[area['shape']]+=1
                if area['shape']=='AREA_SHAPE_CIRCLE':
                    r=area['radius'];self.assertFalse(contains_row(area,(x+r,y)));self.assertTrue(contains_row(area,(x+r-.1,y)))
                else:
                    self.assertTrue(contains_row(area,(x+area['half_x'],y+area['half_y'])))
                    self.assertFalse(contains_row(area,(x+area['half_x']+.1,y)))
        self.assertTrue(shapes);print('PHASE171_GEOMETRY_SHAPES',dict(shapes))

    def test_source_resource_generic_special_control_and_conditional_binding_guards(self):
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=self.policies;audit['npc_drop_client']['matches']=[]
        pools={int(k):v for k,v in self.original['pools'].items()};life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for tid in self.baseline['source_ids']:
            row=self.rows[str(tid)]
            for change in(dict(condition='return Unknown()'),dict(skill=99),dict(other_effect=row['other_effect']+';Unknown()')):
                with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(row,**change),self.mall_catalog.items,audit,pools,life)
            saved=self.original['sources'][str(tid)]
            if 'generic_normal'in saved:
                cfg=saved['generic_normal'];part=dict(row,condition='')
                with self.assertRaisesRegex(ValueError,'control_type'):compile_weighted(part,self.mall_catalog.items,audit)
                for field,value in(('total_weight',cfg['total_weight']+1),('batch_max',cfg['batch_max']+1),('drop_ids',cfg['drop_ids'][::-1])):
                    with self.assertRaises(ValueError):compile_weighted(part,self.mall_catalog.items,audit,generic_normal=dict(cfg,**{field:value}))
                bad=deepcopy(audit);control=next(c for c in bad['controls']if c['id']==cfg['control_id'])
                drop=next(d for d in bad['drops']if d['id']==control['drop_ids'][0]);drop['generic_not_put_back']=1
                with self.assertRaisesRegex(ValueError,'special_gift_drop'):compile_weighted(part,self.mall_catalog.items,bad,generic_normal=cfg)
        for s in self.samples:
            for compiled in s['rule'].get('cached_pools',[]):
                p=deepcopy(pools[compiled['pool_id']])
                for parcel in p['m_vecNpcDropParcels']:
                    for group in parcel['m_vecNpcDropItemGroups']:
                        if group['m_nItemListId']:
                            group['m_vecNpcDropItems']=deepcopy(self.original['drop_item_lists'][str(group['m_nItemListId'])]);group['m_nItemListId']=0
                bad=deepcopy(p);bad['is_limitplay']=4
                with self.assertRaisesRegex(ValueError,'drop_group'):compile_pool(bad,self.mall_catalog.items,self.policies,item_template=s['source'])
                bad=deepcopy(p);group=bad['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0];group['m_nDropCtrlId']=12
                with self.assertRaisesRegex(ValueError,'group_control'):compile_pool(bad,self.mall_catalog.items,self.policies,item_template=s['source'])
                for field in('m_iBoundSvrLevel','m_iBoundSealLevel'):
                    bad=deepcopy(p);bad['m_bBound']=False
                    for parcel in bad['m_vecNpcDropParcels']:
                        parcel['m_bBound']=False
                        for group in parcel['m_vecNpcDropItemGroups']:
                            group['m_bBound']=False;group[field]=100
                            for node in group['m_vecNpcDropItems']:
                                node['m_bBound']=False
                    policies=deepcopy(self.policies)
                    for parcel in bad['m_vecNpcDropParcels']:
                        for group in parcel['m_vecNpcDropItemGroups']:
                            for node in group['m_vecNpcDropItems']:
                                if node['m_enType']in(0,1):policies[str(node['m_nItemId'])]['binding']=0
                    with self.assertRaisesRegex(ValueError,'conditional_decoded_binding'):compile_pool(bad,self.mall_catalog.items,policies,item_template=s['source'])

    def test_all6_date_lifetimes_delivery_explicit_cutoff_and_cold_load(self):
        self.assertEqual(len(self.baseline['new_lifetimes']),6)
        for key,p in self.baseline['new_lifetimes'].items():
            tid=int(key);now=self.wall[0]
            self.assertEqual(p,{f:self.policies[key][f]for f in LIFETIME[:-1]});self.assertEqual(p['expire_type'],1)
            self.assertEqual(initial_fields(tid,now),(0,0))
            m,_,_=self.connect(1000648,label=f'date-deliver-{tid}');m.store.policies=self.mall_catalog.policies
            draft=deepcopy(m.store.state);draft.items=[];m.store._deliver(draft,Offer(f'phase171.{tid}',tid,1,'points',0,1),1);m.store._commit(draft)
            item=m.store.state.items[0];self.assertEqual((item.expire_time,item.expire_duration),(0,0));self.assertEqual(activate(item,now+86400),item)
            explicit=replace(item,expire_time=int(now)+2);self.assertEqual(activate(explicit,now+1),explicit)
            with self.assertRaisesRegex(ValueError,'item_expired'):activate(explicit,now+2)
            cold=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0]);self.assertEqual(cold.state.items,[item])

    def test_nested_1000648_1000649_1000650_actual_opening_chain(self):
        m,g,_=self.connect(1000648,label='nested-chain');m.store.policies=self.mall_catalog.policies
        for index,tid in enumerate((1000648,1000649,1000650)):
            item=next(i for i in m.store.state.items if i.template_id==tid);row=self.rules['items'][str(tid)]
            grants,wallets,tickets,sizes=plan(row);g.randbelow=Mock(side_effect=tickets)
            raw=request(tick=index+1,slot=item.position,actor=m.actor,indices=(),amounts=());want=previous.expected_gift(m,g,row,item,raw,1,grants,wallets)
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
            self.mono[0]+=10

    def test_all40_original_levels_batch_bag_cooldown_and_explicit_source_expiry(self):
        for s in self.samples:
            tid=s['source'];row=s['rule'];grants,wallets,tickets,sizes=plan(row)
            count=min(2,self.mall_catalog.policies[tid].stack_limit)
            totals=Counter()
            for grant in grants:totals[grant['template_id']]+=grant['count']
            slots=sum((amount+self.mall_catalog.policies[tid].stack_limit-1)//self.mall_catalog.policies[tid].stack_limit for tid,amount in totals.items())
            for tag,batch,delta,full,level in(('level',1,None,False,s['min_level']-1),('batch',row['batch_max']+1,None,False,s['min_level']),('expired',1,0,False,s['min_level']),('after',1,-1,False,s['min_level']),('bag',1,None,True,s['min_level'])):
                m,g,_=self.connect(tid,count=count,level=level,label=f'guard-{tid}-{tag}',free=[]if full else None)
                if delta is not None:
                    draft=deepcopy(m.store.state);draft.items[0]=replace(draft.items[0],expire_time=int(self.wall[0])+delta);m.store._commit(draft);m._restore()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=());code=result(g.handle_request(0x3e80,raw))
                if tag=='bag'and slots<=(1 if count==1 else 0):self.assertEqual(code,0)
                else:self.assertLess(code,0,self.events[-3:]);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,count=count,label=f'cooldown-{tid}');slot=7
            if count==1:
                draft=deepcopy(m.store.state);draft.items.append(replace(draft.items[0],guid=999,position=8));m.store._commit(draft);m._restore();slot=8
            g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0,self.events[-3:])
            cd=row['cooldown_ms']/1000;raw=request(tick=2,slot=slot,actor=m.actor,indices=(),amounts=())
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('cooldown redraw')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd
            if g.region_context is not None:
                bridge=g.region_context.travel.terrain;bridge.latest_player=(self.mono[0],bridge.latest_player[1])
            g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])

    def test_wallet_full_batch_capacity_overflow_and_original_money_condition(self):
        from money_protocol import build_money_sync
        from native_purchase_store import MAX_MONEY
        seen=0
        for s in self.samples:
            row=s['rule'];tid=s['source'];grants,wallets,tickets,sizes=plan(row)
            if not wallets:continue
            batch=row['batch_max']if row.get('weighted_draws')else 1
            totals=Counter()
            for w in wallets:totals[w['currency']]+=w['count']*batch
            caps={c['currency']:c['maximum']for c in row.get('wallet_capacity_checks',[])}
            for currency,amount in totals.items():
                cap=caps.get(currency,MAX_MONEY)
                for over in(0,1):
                    m,g,_=self.connect(tid,count=batch,label=f'capacity-{tid}-{currency}-{over}');draft=deepcopy(m.store.state)
                    draft.wallets[currency]=cap-amount+over;m.store._commit(draft);m._restore()
                    m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
                    expected_wire=bytearray(m.money());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=());g.randbelow=Mock(side_effect=tickets*batch)
                    packets=g.handle_request(0x3e80,raw)
                    if over:self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    else:
                        self.assertEqual((result(packets),m.store.state.wallets[currency]),(0,cap),self.events[-3:])
                        for name in totals:struct.pack_into('>Q',expected_wire,20+8*{'bound_silver':1,'bound_points':2}[name],m.store.state.wallets[name])
                        self.assertIn(bytes(expected_wire),packets)
                    seen+=1
        self.assertGreater(seen,0)
        row=self.rules['items']['2491131'];self.assertEqual(row['condition'],'return LuaCanAddActorMoney(1,3000000)')
        self.assertEqual(next(c['required']for c in row['wallet_capacity_checks']if c['currency']=='bound_silver'),3000000)

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_real_career_all40_sources_region_context_and_moved_cold_receipts(self):
        from static import test_career_session_integration as roles
        from native_role_store import save_roles
        case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        role=dict(case.session.roles.roles[0],level=150);save_roles(case.root/'offline_roles.json',[role])
        session=case.fresh();case.login(session);case.select(session,role)
        self.assertIs(session.gifts.region_context,session);store=session.active[2].store;now=[store.mono_clock()+100]
        store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:self.wall[0]
        nonce=session.session_nonce;replays=[];seen=set();tick=90000
        for s in self.samples:
            tid=s['source'];row=s['rule'];tick+=1;now[0]+=10;draft=deepcopy(store.state)
            draft.items=[NormalItem(tid,5,1,7)];draft.wallets={k:0 for k in draft.wallets};store._commit(draft);session.active[2]._restore()
            if 'required_region'in row:
                ctx,area=self.region(row['required_region'],store.actor)
                session.scene_ready=True;session.instance_id=0;session.npcs.scene=ctx.npcs.scene
                session.travel.location=ctx.travel.location;session.travel.terrain=ctx.travel.terrain;session.travel.deadline=None
            grants,wallets,tickets,sizes=plan(row);session.gifts.randbelow=Mock(side_effect=tickets)
            raw=request(tick=tick,slot=7,actor=store.actor,indices=(),amounts=());want=previous.expected_gift(session.active[2],session.gifts,row,draft.items[0],raw,1,grants,wallets)
            self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:]);self.assertEqual(store.state,want)
            self.assertEqual(session.gifts.randbelow.call_args_list,[call(n)for n in sizes]);seen.add(tid);replays.append(raw)
        session.scene_ready=False
        want=deepcopy(store.state);want.items.sort(key=lambda i:i.position)
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**dict(kw,wall_clock=lambda:self.wall[0],mono_clock=lambda:now[0]))):
            cold=case.fresh();cold.session_nonce=nonce;case.login(cold);case.select(cold,role)
        fresh=cold.active[2].store;self.assertEqual(fresh.state.items,want.items)
        before,saved=deepcopy(fresh.state),fresh.path.read_bytes();cold.gifts.region_context=None
        with patch.object(cold.gifts,'randbelow',side_effect=AssertionError('real cold redraw')):
            for raw in replays:self.assertEqual(result(cold.handle_request(0x3e80,raw)),0)
        self.assertEqual((fresh.state,fresh.path.read_bytes()),(before,saved));self.assertEqual(seen,set(self.baseline['source_ids']))
        cold.close();session.close()
