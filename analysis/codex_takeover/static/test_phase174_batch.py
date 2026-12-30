"""通用奖池整组验收；全部角色测试只写系统Temp。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict,replace
from hashlib import sha256
import json,unittest
from pathlib import Path
from unittest.mock import Mock,call,patch

from achievement_events import record_changes
from gift_catalog import load_catalog,reward_grants
from gift_inventory_rules import resources,compile_original
from gift_cached_random_rules import draw_cached,LIFETIME
import gift_generic_batch_rules as generic
from native_items import NormalItem
from native_item_lifetime import rules as lifetime_rules,activate
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer,PurchaseStore,PurchaseError,VERSION,MAX_LINES
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase174_generic_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


def plan(row,state,*,batch=1,selected_pool=0,index=0,edge=False,ordinary=False,extra=0):
    """逐个原条目计算预期票段；不调用生产抽取器。"""
    if row.get('cached_pools'):
        grants,wallets,tickets,sizes,outcomes=common.plan(row)
        grants=[dict(g,count=g['count']+extra)if g.get('random_count')else g for g in grants]
        tickets.append(extra);sizes.append(3)
        return [(g,1)for g in grants],wallets,tickets,sizes,outcomes,deepcopy(state.gift_generic)
    if not row.get('weighted_draws'):
        return [(g,batch)for g in row['grants']],row.get('wallet_grants',[]),[],[],[],deepcopy(state.gift_generic)
    planned=[(g,batch if g['batch_scaled']else 1)for g in row['grants']]
    wallets=[dict(currency=g['currency'],count=g['count']*(batch if g['batch_scaled']else 1))for g in row.get('wallet_grants',[])]
    tickets=[];sizes=[];outcomes=[];progress=deepcopy(state.gift_generic)
    held={i.template_id for i in (*state.items,*state.equipped)}
    for pi,pool in enumerate(row['weighted_draws']):
        entry=progress.setdefault(str(pool['control_id']),dict(opened=0,received=[]))
        for _ in range(batch if pool['batch_scaled']else 1):
            opening=entry['opened']+1
            options=[c for c in pool['choices']if c['drop_id']not in entry['received']and not(
                c.get('wardrobe')and all(t in held or any(state.fashion_owned.get(f)==0 for f in fs)for t,fs in c['wardrobe']))]
            due=sorted([c for c in options if c.get('guarantee',0)and c['guarantee']<=opening],key=lambda c:c['guarantee'])
            if due:chosen=due[0]
            else:
                chosen=next(c for c in reversed(options)if not c.get('once'))if ordinary else options[index if pi==selected_pool else 0]
                weights=[]
                for c in options:
                    w=c['weight']
                    if 'weight_step'in c:
                        left,right,length,inc=c['weight_step'];w+=max(0,min(opening,right)-left)//length*inc
                    weights.append(w)
                where=options.index(chosen);tickets.append(sum(weights[:where])+(weights[where]-1 if edge else 0));sizes.append(sum(weights))
            planned.extend((g,1)for g in chosen['grants'])
            outcomes.append(dict(control_id=pool['control_id'],drop_id=chosen['drop_id'],reward_id=chosen['reward_id'],opening=opening,guaranteed=bool(due)))
            entry['opened']=opening
            if chosen.get('once'):entry['received'].append(chosen['drop_id'])
    if len(planned)>MAX_LINES:
        order=[];counts=Counter();grants={}
        for g,q in planned:
            k=canonical(g)
            if k not in grants:order.append(k);grants[k]=g
            counts[k]+=q
        planned=[(grants[k],q)for k in order for q in ([65535]*(counts[k]//65535)+([counts[k]%65535]if counts[k]%65535 else[]))]
    return planned,wallets,tickets,sizes,outcomes,progress


def wanted(m,g,row,item,raw,batch,planned,wallets,progress):
    before=m.store.state;draft=deepcopy(before);draft.items.remove(item)
    if item.count>batch:draft.items.append(replace(item,count=item.count-batch))
    flag=int(bool(item.flags&1)or row['binding']in(1,2));entries=[]
    for i,(grant,q)in enumerate(planned):
        bound=flag if grant['bound']is None else grant['bound']
        offer=Offer(f'use.{item.template_id}.{flag}.{i}',grant['template_id'],grant['count'],'points',0,int(bool(bound)or grant['binding']==2))
        m.store._deliver(draft,offer,q);entries.append(dict(asdict(offer),quantity=q))
    for w in wallets:draft.wallets[w['currency']]=draft.wallets.get(w['currency'],0)+w['count']
    draft.receipts[g._request_token(raw)]=dict(lines=entries)
    draft.gift_ready_at={t:end for t,end in draft.gift_ready_at.items()if end>g.clock()}
    if row['cooldown_ms']:draft.gift_ready_at[item.template_id]=g.clock()+row['cooldown_ms']/1000
    draft.gift_generic=progress
    record_changes(before,draft,m.store)
    return draft


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')
        cls.samples=cls.baseline['scenarios']

    def connect(self,tid,*,career=1,**kwargs):
        m,g,role=previous.BatchRules.connect(self,tid,**kwargs);role['career']=career
        return m,g,role

    def test_exact_batch_prior5413_rules90_original_records_and_all_pending_sources(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5430,1058))
        self.assertEqual(len(keys),17);self.assertEqual(b['source_modes'],dict(generic_batch=15,career_tail=1,cached_quantity=1))
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,r in b['expected_rules'].items():self.assertEqual(canonical(self.rules['items'][k]),canonical(r),k)
        old=read(OUT/'inventory_gift_resources_20261204.json.before')
        self.assertEqual((len(old['sources']),len(self.original['sources'])),(470,487))
        for field,values in old.items():
            if type(values)is dict:
                for k,v in values.items():self.assertEqual(self.original[field][k],v,(field,k))
            else:self.assertEqual(self.original[field],values)
        records=read(OUT/'original_records.json')
        self.assertEqual((len(records['records']),len(records['equipment_slices'])),(55,35))
        self.assertEqual(set(records['records'])|set(records['equipment_slices']),keys|set(b['targets']))
        self.assertTrue(all(len(v['row'])==233 for v in records['records'].values()))
        self.assertTrue(records['pool_redecode']['all_rows_equal']and records['pool_redecode']['eof'])
        self.assertEqual(records['pool_redecode']['rows'],1685)
        for k in('2491510','2491521','2490973'):self.assertIn(k,self.rules['unsupported'])
        self.assertEqual(self.rows['2491510']['reward_id'],1906359)
        self.assertEqual(self.rows['2491521']['reward_id'],1908130)

    def test_all25_scenarios_two_levels_flags_default_single_full_rollback_retry_and_hot_cold(self):
        cases=0
        for s in self.samples:
            tid,row,career=s['source'],s['rule'],s['career']
            for endpoint,level in enumerate((s['min_level'],s['max_level'])):
                for flags in(0,1):
                    for batch in(0,1):
                        label=f'atomic-{tid}-{career}-{endpoint}-{flags}-{batch}'
                        m,g,_=self.connect(tid,career=career,level=level,flags=flags,label=label)
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                        planned,wallets,tickets,sizes,rolls,progress=plan(row,before)
                        want=wanted(m,g,row,before.items[0],raw,1,planned,wallets,progress)
                        g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase174 atomic'))as failed:
                            self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                        self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);self.assertEqual(m.store.state,want)
                        saved=m.store.path.read_bytes()
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot redraw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                        cold,h,_=self.connect(tid,career=career,level=level,flags=flags,label=label)
                        want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));cases+=1
        self.assertEqual(cases,200);print('PHASE174_ATOMIC_COLD',cases)

    def test_all195_original_drop_weight_edges_step_boundaries_and_exact_rewards(self):
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');drops={v['id']:v for v in audit['drops']}
        cases=0
        for s in self.samples:
            row=s['rule']
            if row.get('mode')!=generic.MODE:continue
            m,_,_=self.connect(s['source'],label=f'weights-{s["source"]}')
            for pi,pool in enumerate(row['weighted_draws']):
                self.assertEqual([c['drop_id']for c in pool['choices']],self.original['weighted_controls'][str(pool['control_id'])]['drop_ids'])
                for index,c in enumerate(pool['choices']):
                    d=drops[c['drop_id']];r=audit['rewards'][str(d['reward_id'])]
                    self.assertEqual([(g['template_id'],g['count'],g['bound'])for g in c['grants']],list(zip(r['item_ids'],r['item_counts'],map(bool,r['item_bind']))))
                    self.assertEqual(c['weight'],d['prob']);self.assertEqual(c.get('once',False),d['type']==4)
                    for opening in(1,2,3):
                        for edge in(False,True):
                            state=deepcopy(m.store.state)
                            if opening>1:state.gift_generic={str(p['control_id']):dict(opened=opening-1,received=[])for p in row['weighted_draws']}
                            planned,wallets,tickets,sizes,rolls,progress=plan(row,state,selected_pool=pi,index=index,edge=edge)
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(generic.draw(row,1,state,rng),(planned,rolls,[]))
                            self.assertEqual(state.gift_generic,progress);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);cases+=1
        self.assertGreater(cases,1100);print('PHASE174_WEIGHT_BOUNDARIES',cases)

    def test_max99_999_batches_all_pools_atomic_retry_cold_and_no_repeated_once_drops(self):
        cases=0
        for s in self.samples:
            row=s['rule'];tid=s['source'];batch=row.get('batch_max',1)
            if batch==1:continue
            for flags in(0,1):
                label=f'bulk-{tid}-{flags}';m,g,_=self.connect(tid,count=batch,flags=flags,label=label,free=range(128))
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=())
                planned,wallets,tickets,sizes,rolls,progress=plan(row,before,batch=batch,ordinary=True)
                want=wanted(m,g,row,before.items[0],raw,batch,planned,wallets,progress)
                g.randbelow=Mock(side_effect=tickets)
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase174 bulk'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
                for pool in row['weighted_draws']:
                    once={c['drop_id']for c in pool['choices']if c.get('once')}
                    hits=[r['drop_id']for r in rolls if r['control_id']==pool['control_id']and r['drop_id']in once]
                    self.assertEqual(set(hits),{c['drop_id']for c in pool['choices']if c.get('once')and c['guarantee']<=batch})
                    self.assertEqual(len(hits),len(set(hits)))
                    self.assertEqual(progress[str(pool['control_id'])]['opened'],batch)
                saved=m.store.path.read_bytes()
                cold,h,_=self.connect(tid,count=batch,flags=flags,label=label,free=range(128));want.items.sort(key=lambda i:i.position)
                self.assertEqual(cold.store.state,want)
                with patch.object(h,'randbelow',side_effect=AssertionError('bulk cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));cases+=1
        self.assertEqual(cases,28);print('PHASE174_MAX_BATCHES',cases)

    def test_one_time_guarantees_each_deadline_durable_discard_duplicate_templates_and_shared_control(self):
        verified=0
        for s in self.samples:
            row=s['rule']
            if row.get('mode')!=generic.MODE:continue
            for pool in row['weighted_draws']:
                once=[c for c in pool['choices']if c.get('once')]
                if not once:continue
                local=dict(row,grants=[],wallet_grants=[],weighted_draws=[pool])
                m,_,_=self.connect(s['source'],label=f'guarantee-{s["source"]}-{pool["control_id"]}')
                for opening in range(1,max(c['guarantee']for c in once)+2):
                    before=deepcopy(m.store.state);planned,wallets,tickets,sizes,rolls,progress=plan(local,before,ordinary=True)
                    draft=deepcopy(before);actual=generic.draw(local,1,draft,Mock(side_effect=tickets))
                    self.assertEqual(actual,(planned,rolls,[]));self.assertEqual(draft.gift_generic,progress)
                    draft.items=[];m.store._commit(draft)
                    cold=PurchaseStore(m.store.path,m.actor,m.catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])
                    self.assertEqual(cold.state.gift_generic,progress);m.store=cold
                    if rolls[0]['guaranteed']:self.assertEqual(rolls[0]['opening'],next(c['guarantee']for c in once if c['drop_id']==rolls[0]['drop_id']))
                    # 同一控制换来源号后仍继续原进度，不读取礼包来源的回执数量。
                    local=dict(local,id=9990000+opening)
                self.assertEqual(set(m.store.state.gift_generic[str(pool['control_id'])]['received']),{c['drop_id']for c in once});verified+=len(once)
        self.assertGreater(verified,40)
        for tid in(1801725,2491367,2491431,2491483):
            row=self.rules['items'][str(tid)];pool=row['weighted_draws'][-1]
            once=[c for c in pool['choices']if c.get('once')];counts=Counter(g['template_id']for c in once for g in c['grants'])
            self.assertGreater(max(counts.values()),1);self.assertEqual(len({c['drop_id']for c in once}),len(once))
        print('PHASE174_DURABLE_ONCE_ROWS',verified)

    def test_owned_direct_fashion_excluded_wrapper_identities_kept_and_receipts_do_not_change_opening(self):
        for s in self.samples:
            row=s['rule']
            if row.get('mode')!=generic.MODE:continue
            m,_,_=self.connect(s['source'],label=f'owned-{s["source"]}')
            for pool in row['weighted_draws']:
                for c in pool['choices']:
                    if not c.get('wardrobe'):continue
                    state=deepcopy(m.store.state)
                    for _,fids in c['wardrobe']:
                        for fid in fids:state.fashion_owned[fid]=0
                    part=dict(row,grants=[],weighted_draws=[pool]);planned,wallets,tickets,sizes,rolls,progress=plan(part,state,ordinary=True)
                    actual=generic.draw(part,1,state,Mock(side_effect=tickets));self.assertEqual(actual,(planned,rolls,[]))
                    self.assertNotEqual(rolls[0]['drop_id'],c['drop_id']);self.assertEqual(rolls[0]['opening'],1)

    def test_progress_persistence_schema_migration_and_invalid_original_drop_ids_reject(self):
        self.assertGreaterEqual(VERSION,279)
        invalid=[None,[],{'bad':dict(opened=1,received=[])},{'1119':dict(opened=0,received=[])},
                 {'1119':dict(opened=True,received=[])},{'1119':dict(opened=1,received=[True])},
                 {'1119':dict(opened=1,received=[11096])},{'1119':dict(opened=2,received=[11096,11096])},
                 {'1119':dict(opened=1,received=[],extra=1)}]
        for p in invalid:
            with self.assertRaises(ValueError):generic.validate(p)
        m,_,_=self.connect(1801723,label='schema');doc=read(m.store.path)
        self.assertNotIn('gift_generic',doc);doc['version']=278
        m.store.path.write_text(json.dumps(doc),encoding='utf8')
        cold=PurchaseStore(m.store.path,m.actor,m.catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])
        self.assertEqual(cold.state.gift_generic,{})
        draft=deepcopy(cold.state);did=next(iter(generic.definitions()['1119']));draft.gift_generic={'1119':dict(opened=1,received=[did])};cold._commit(draft)
        self.assertEqual(read(cold.path)['gift_generic'],draft.gift_generic)
        valid=cold.path.read_bytes();bad=read(cold.path);bad['gift_generic']['1119']['received']=[123]
        cold.path.write_text(json.dumps(bad),encoding='utf8')
        with self.assertRaises(PurchaseError):PurchaseStore(cold.path,m.actor,m.catalog.policies)
        cold.path.write_bytes(valid)
        bad=read(cold.path);bad['version']=278;cold.path.write_text(json.dumps(bad),encoding='utf8')
        with self.assertRaises(PurchaseError):PurchaseStore(cold.path,m.actor,m.catalog.policies)

    def test_random_quantity_all_three_counts_source_binding_and_unrelated_controls_rejected(self):
        row=self.rules['items']['2400054']
        for flags in(0,1):
            m,_,_=self.connect(2400054,flags=flags,label=f'qty-{flags}')
            for extra in range(3):
                planned,wallets,tickets,sizes,rolls,_=plan(row,m.store.state,extra=extra);rng=Mock(side_effect=tickets)
                self.assertEqual(draw_cached(row,rng,include_wallets=True),(planned,rolls,wallets))
                self.assertEqual(planned[0][0]['count'],3+extra);self.assertTrue(planned[0][0]['bound'])
                self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
        from gift_decoded_cached_rules import compile_pool
        p=deepcopy(self.original['pools']['405'])
        with self.assertRaises(ValueError):compile_pool(p,self.mall_catalog.items,self.policies,item_template=2400054)
        for field in('m_nIndepDropCtrlId','m_nValueLevelMin','m_nValueLevelMax','m_eEquipPosition','m_eEquipType'):
            bad=deepcopy(p);bad['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_vecNpcDropItems'][0][field]=1
            with self.assertRaises(ValueError):compile_pool(bad,self.mall_catalog.items,self.policies,item_template=2400054,allow_random_counts=True)

    def test_nine_careers_include_all_tail_rewards_and_missing_careers_preserve_entire_source(self):
        mapping={0:6100211,1:6100207,2:6100208,3:6100209,4:6100210,5:6100213,7:6100212,8:6100214,9:6100709}
        variants=self.rules['items']['2410301']['career_variants']
        self.assertEqual({v['career']for v in variants},set(mapping))
        for v in variants:
            self.assertEqual([(g['template_id'],g['count'],g['bound'])for g in v['rule']['grants']],
                [(mapping[v['career']],1,True),(150020,20,True),(3000008,4,True),(140103,5,True),(2410302,5,True)])
            self.assertEqual(v['rule']['wallet_grants'],[dict(currency='bound_silver',count=1000000)])
        for career in(6,10,11,99):
            m,g,_=self.connect(2410301,career=career,label=f'bad-career-{career}');before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_all_source_controls_rewards_policies_and_lifetimes_are_frozen(self):
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=self.policies;audit['npc_drop_client']['matches']=[]
        pools={int(k):v for k,v in self.original['pools'].items()};life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for tid in self.baseline['source_ids']:
            key=str(tid);row=self.rows[key]
            for change in(dict(condition='return Unknown()'),dict(reward_id=123),dict(other_effect=row['other_effect']+';Unknown()')):
                with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(row,**change),self.mall_catalog.items,audit,pools,life)
            for cid in self.original['sources'][key].get('control_ids',[]):
                for kind in('control','drop','reward'):
                    bad=dict(audit);did=self.original['weighted_controls'][str(cid)]['drop_ids'][0]
                    if kind=='control':bad['controls']=[dict(c,type=3)if c['id']==cid else c for c in audit['controls']]
                    elif kind=='drop':bad['drops']=[dict(d,generic_not_put_back=0,guarantee_cycle=1)if d['id']==did else d for d in audit['drops']]
                    else:
                        rid=str(self.original['weighted_drops'][str(did)]['reward_id']);bad['rewards']=dict(audit['rewards']);bad['rewards'][rid]=dict(bad['rewards'][rid],xiuwei=1)
                    with self.assertRaisesRegex(ValueError,'changed'):compile_original(row,self.mall_catalog.items,bad,pools,life)
        bad=dict(pools);bad[405]=deepcopy(pools[405]);bad[405]['m_iBoundSealLevel']+=1
        with self.assertRaisesRegex(ValueError,'pool changed'):compile_original(self.rows['2400054'],self.mall_catalog.items,audit,bad,life)
        from gift_weighted_rules import compile_weighted
        for tid in(1801152,1801153,1801155,1801158,1801454,2220432,3330899,3330900,2491510,2491521):
            with self.assertRaises(ValueError):compile_weighted(self.rows[str(tid)],self.mall_catalog.items,audit,generic_controls=[self.rows[str(tid)]['gift_drop_ctrl']],restored_lifetimes=life)

    def test_levels_batches_explicit_expiry_cooldown_full_bag_and_wallet_capacity(self):
        wallet_cases=0
        for s in self.samples:
            tid,row,career=s['source'],s['rule'],s['career']
            for label,level,batch in(('level',s['min_level']-1,1),('batch',150,row.get('batch_max',1)+1)):
                m,g,_=self.connect(tid,career=career,level=level,count=batch,label=f'{label}-{tid}-{career}')
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('guard drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            m,g,_=self.connect(tid,career=career,count=2,label=f'expiry-{tid}-{career}')
            draft=deepcopy(m.store.state);draft.items=[replace(draft.items[0],expire_time=int(self.wall[0]))];m.store._commit(draft);m._restore()
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(g,'randbelow',side_effect=AssertionError('expired drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            m,g,_=self.connect(tid,career=career,count=2,label=f'cooldown-{tid}-{career}')
            _,_,tickets,_,_,_=plan(row,m.store.state);g.randbelow=Mock(side_effect=tickets);start=self.mono[0]
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0,self.events[-3:])
            raw=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=());cd=row['cooldown_ms']/1000
            if cd:
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.mono[0]=start+cd-.00001
                with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=start+cd;_,_,tickets,_,_,_=plan(row,m.store.state);g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
            m,g,_=self.connect(tid,career=career,count=2,free=[],label=f'full-{tid}-{career}')
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();_,_,tickets,_,_,_=plan(row,before);g.randbelow=Mock(side_effect=tickets)
            self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            for check in row.get('wallet_capacity_checks',[]):
                for over in(0,1):
                    m,g,_=self.connect(tid,career=career,label=f'money-{tid}-{career}-{over}')
                    planned,wallets,tickets,_,_,_=plan(row,m.store.state);gain=sum(w['count']for w in wallets if w['currency']==check['currency'])
                    draft=deepcopy(m.store.state);draft.wallets[check['currency']]=check['maximum']-max(gain,check['required'])+over;m.store._commit(draft);m._restore()
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    else:self.assertEqual(code,0,self.events[-3:])
                    wallet_cases+=1
        self.assertGreater(wallet_cases,20);print('PHASE174_WALLET_BOUNDARIES',wallet_cases)

    def test_timed_headwear_all_four_exact30_days_delivery_cold_activation_and_expiry(self):
        row=self.rules['items']['1801460']
        from timed_fashion_catalog import aliases
        for index,c in enumerate(row['weighted_draws'][0]['choices']):
            m,g,_=self.connect(1801460,label=f'timed-{index}');planned,_,tickets,_,_,_=plan(row,m.store.state,index=index);g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            item,=m.store.state.items;self.assertEqual((item.expire_time,item.expire_duration),(0,2592000))
            self.assertEqual(aliases().get(str(item.template_id)),self.baseline['headwear_aliases'][str(item.template_id)])
            cold=PurchaseStore(m.store.path,m.actor,m.catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0]);self.assertEqual(cold.state.items,[item])
            started=activate(item,self.wall[0]);self.assertEqual((started.expire_time,started.expire_duration),(int(self.wall[0])+2592000,0))
            self.assertEqual(activate(started,started.expire_time-1),started)
            with self.assertRaises(ValueError):activate(started,started.expire_time)

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_real_career_every_source_all73_rewards_all_pools_quantity_and_segmented_cold_receipts(self):
        from static import test_career_session_integration as roles
        from native_role_store import save_roles
        opened=0;seen=set();segments=0
        for career in sorted({s['career']for s in self.samples}):
            case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
            role=dict(case.session.roles.roles[0],career=career,level=150);save_roles(case.root/'offline_roles.json',[role])
            session=case.fresh();case.login(session);case.select(session,role);store=session.active[2].store
            now=[store.mono_clock()+100];store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:self.wall[0]
            nonce=session.session_nonce;replays=[];tick=200000
            def cold_segment():
                nonlocal session,store,replays,segments
                want=deepcopy(store.state);want.items.sort(key=lambda i:i.position)
                with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**dict(kw,wall_clock=lambda:self.wall[0],mono_clock=lambda:now[0]))):
                    cold=case.fresh();cold.session_nonce=nonce;case.login(cold);case.select(cold,role)
                cs=cold.active[2].store;self.assertEqual(cs.state.items,want.items);self.assertEqual(cs.state.gift_generic,want.gift_generic)
                before,saved=deepcopy(cs.state),cs.path.read_bytes()
                with patch.object(cold.gifts,'randbelow',side_effect=AssertionError('real cold redraw')):
                    for raw in replays:self.assertEqual(result(cold.handle_request(0x3e80,raw)),0)
                self.assertEqual((cs.state,cs.path.read_bytes()),(before,saved));session.close();session=cold;store=cs
                store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:self.wall[0];replays=[];segments+=1
                draft=deepcopy(store.state);draft.receipts={};store._commit(draft);session.active[2]._restore()
            for s in[s for s in self.samples if s['career']==career]:
                tid,row=s['source'],s['rule'];groups=[(pi,len(p['choices']))for pi,p in enumerate(row.get('weighted_draws',[]))]or[(0,3 if tid==2400054 else 1)]
                for pi,size in groups:
                    for index in range(size):
                        for flags in(0,1):
                            now[0]+=10;tick+=1;draft=deepcopy(store.state);draft.items=[NormalItem(tid,5,1,7,flags=flags)];draft.gift_generic={}
                            store._commit(draft);session.active[2]._restore()
                            planned,wallets,tickets,sizes,rolls,progress=plan(row,draft,selected_pool=pi,index=index if tid!=2400054 else 0,extra=index if tid==2400054 else 0)
                            session.gifts.randbelow=Mock(side_effect=tickets);raw=request(tick=tick,slot=7,actor=store.actor,indices=(),amounts=())
                            want=wanted(session.active[2],session.gifts,row,draft.items[0],raw,1,planned,wallets,progress)
                            self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:]);self.assertEqual(store.state,want)
                            self.assertEqual(session.gifts.randbelow.call_args_list,[call(n)for n in sizes]);seen.update(g['template_id']for g,_ in planned)
                            replays.append(raw);opened+=1
                            if len(replays)>=50:cold_segment()
            if replays:cold_segment()
            session.close()
        self.assertEqual(seen,set(map(int,self.baseline['targets'])));self.assertGreater(opened,400)
        print('PHASE174_REAL_CAREER',opened,'COLD_SEGMENTS',segments)


class BatchSessions(unittest.TestCase):
    from static.test_phase142_batch import BatchSessions as _prior
    enter=_prior.enter
    packet=_prior.packet
    cold=_prior.cold
    unchanged=_prior.unchanged
    replay=_prior.replay
    ack=_prior.ack
    collect=_prior.collect

    @classmethod
    def setUpClass(cls):
        b=read(OUT/'baseline.json');cls.baseline=dict(b,original_aliases=b['headwear_aliases'])
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog()

    def test_four_headwear_eight_actual_open_collect_equip_failed_save_cold_and_exact_expiry(self):
        from static import test_phase54_mixed_gender_gift as mixed
        from fashion_protocol import build_set_wire
        from role_fashion_projection import project_role_fashion
        import struct
        f=mixed.MixedGenderConsumers();f.setUp();self.addCleanup(f.doCleanups);f.role['level']=150
        s,m=self.enter(f);base=deepcopy(m.store.state);base.items=[];base.equipped=[];seen=set();history=[]
        try:
            row=self.rules['items']['1801460']
            for index in range(4):
                for flags in(0,1):
                    draft=deepcopy(base);draft.items=[NormalItem(1801460,5,1,7,flags=flags)];m.store._commit(draft);m._restore()
                    s.fashion.completed.clear();s.fashion.expiry_seen.clear();f.wall[0]+=10;f.mono[0]+=10
                    planned,wallets,tickets,sizes,rolls,progress=plan(row,draft,index=index)
                    s.gifts.randbelow=Mock(side_effect=tickets);raw=self.packet(f,0x3e80,struct.pack('>BBHBIHHHi',3,2,7,0,0,1,0,0,77))
                    self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);item,=m.store.state.items
                    self.assertEqual(item.template_id,planned[0][0]['template_id']);history=[(s.gifts.nonce,raw)]
                    _,_,alias,end=self.collect(f,s,m,item,legacy=bool(flags),failure=True)
                    ids=[0]*35;slot=alias['positions'][0];ids[slot-16]=alias['fashion_id'];wire=build_set_wire(ids)
                    self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+wire+bytes(4)))),0)
                    self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,1,0)))),0)
                    owned=deepcopy(m.store.state.fashion_owned)
                    self.assertEqual(owned[alias['fashion_id']],end)
                    for when in(f.wall[0],end-1,end):
                        self.assertEqual(project_role_fashion(m.store.state,now=when)['equipment'][slot],alias['canonical_template']if when<end else 0)
                    s,m=self.cold(f,s,m);self.assertEqual(m.store.state.fashion_owned,owned);self.replay(s,m,history)
                    self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][slot],alias['canonical_template'])
                    with patch.object(m.store,'wall_clock',return_value=end):self.assertTrue(s.fashion.expire())
                    self.assertEqual(m.store.state.fashion_owned,owned);seen.add((item.template_id,flags))
        finally:s.close()
        self.assertEqual(len(seen),8);print('PHASE174_ACTUAL_TIMED_HEADWEAR',len(seen))

    def test_eight_full233_headwear_records_prior_aliases_and_lifetimes_unchanged(self):
        from timed_fashion_catalog import aliases
        from gift_timed_fashion_aliases import resources as pairs
        e=read(OUT/'headwear_equivalence.json');raw=(ROOT/e['source_binary']).read_bytes()
        self.assertEqual(len(e['all_eight_original233_records']),8)
        self.assertEqual(aliases(),e['previous_aliases']|e['expected_aliases'])
        self.assertEqual(lifetime_rules(),e['previous_lifetimes'])
        for key,pair in e['pairs'].items():
            a,b=pair['original']['row'],pair['canonical']['row']
            self.assertFalse({f for f in a if a[f]!=b[f]}-{'dwStringID','szName','szExplain','enumExpireType','nExpireDuration'})
            self.assertEqual(a['enumBinding'],b['enumBinding'])
            self.assertEqual(pair['fashion']['persist_behavior'],e['canonical_persist_behaviors_preserved'][str(pair['fashion']['fashion_id'])])
            self.assertEqual(pairs()[0][key],e['expected_aliases'][key])
        for key,entry in e['all_eight_original233_records'].items():
            self.assertEqual(len(entry['row']),233);p=entry['policy']
            self.assertEqual(sha256(raw[p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),entry['slice_sha256'])
