"""47种来源原说明绑定、全部等级分支和已知奖励消费者统一验证。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
import json,re,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import draw_cached,LIFETIME
from gift_inventory_rules import resources,compile_original
from native_item_lifetime import initial_fields,activate,rules as lifetimes
from native_items import NormalItem,build_used
from native_mall_catalog import MallCatalog
from static import test_phase114_batch as common
from static import test_phase167_batch as limit_oracle
from static import test_phase188_batch as prior
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase199_inventory_batch_20261205'
read=lambda p:json.loads(Path(p).read_bytes())
canonical=lambda v:json.dumps(json.loads(json.dumps(v)),ensure_ascii=False,sort_keys=True)


def raw_groups(data,sample):
    for pid in re.findall(r'LuaActorUseRandomBox\((\d+)\)',sample['script']):
        pool=data['original_pools'][pid]
        for pi,parcel in enumerate(pool['m_vecNpcDropParcels']):
            for gi,group in enumerate(parcel['m_vecNpcDropItemGroups']):
                nodes=(data['drop_item_lists'][str(group['m_nItemListId'])]
                       if group['m_nItemListId']else group['m_vecNpcDropItems'])
                yield int(pid),pi,gi,pool,parcel,group,nodes


def raw_plan(data,sample,selected=None,index=0,edge=False,hit=True,quantity_edge=False):
    """直接读取原节点、原列表和精确说明，独立于编译结果计算整次奖励。"""
    grants=[];wallets=[];tickets=[];sizes=[];outcomes=[];fixed_wallets=0
    pattern=re.compile(r'\s*(?:(AddGoods|LuaAddActorMoney)\((\d+),(\d+)(?:,(true|false))?\)|LuaActorUseRandomBox\((\d+)\))\s*;?\s*')
    offset=0
    for match in pattern.finditer(sample['script']):
        assert match.start()==offset
        fn,tid,count,bound,pid=match.groups();offset=match.end()
        if pid is not None:continue
        tid,count=int(tid),int(count)
        if fn=='AddGoods':
            grants.append(dict(template_id=tid,count=count,bound=None if bound is None else bound=='true',binding=data['policies'][str(tid)]['binding']))
        else:
            wallets.append(dict(currency={0:'silver',1:'bound_silver',2:'bound_points',13:'shenbing_soul',15:'qingmei_tokens',19:'langwen_smelt_points'}[tid],count=count))
            fixed_wallets+=1
    assert offset==len(sample['script'])
    for pid,pi,gi,pool,parcel,group,nodes in raw_groups(data,sample):
        numerator,denominator=group['m_fPosibility'].as_integer_ratio()
        if not numerator:continue
        chosen=(pid,pi,gi)==selected
        if numerator<denominator:
            passed=hit if chosen else True
            tickets.append(numerator-1 if passed else numerator);sizes.append(denominator)
            if not passed:continue
        ii=index if chosen else 0
        node=nodes[ii];total=sum(n['m_nWeight']for n in nodes)
        ticket=sum(n['m_nWeight']for n in nodes[:ii])+(node['m_nWeight']-1 if edge else 0)
        for _ in range(group['m_nRound']):
            tickets.append(ticket);sizes.append(total)
            count=node['m_nCount']
            if node['m_nExtCount']:
                extra=node['m_nExtCount']if quantity_edge else 0
                tickets.append(extra);sizes.append(node['m_nExtCount']+1);count+=extra
            if node['m_enType']==2:
                wallets.append(dict(currency={0:'silver',1:'bound_silver',3:'bound_points'}[node['m_enMoneyType']],count=count))
            else:
                tid=node['m_nItemId'];binding=data['policies'][str(tid)]['binding']
                bound=pool['m_bBound']or parcel['m_bBound']or group['m_bBound']or node['m_bBound']
                if any((pool['m_iBoundSvrLevel'],pool['m_iBoundSealLevel'],group['m_iBoundSvrLevel'],group['m_iBoundSealLevel']))and not(bound or binding==2):
                    bound=data['binding_proofs'][str(pid)][f'{pi}:{gi}:{ii}']['bound']
                grants.append(dict(template_id=tid,count=count,bound=bound,binding=binding))
            outcomes.append(dict(pool_id=pid,parcel_index=pi,group_index=gi,item_index=ii))
    return grants,wallets,tickets,sizes,outcomes,fixed_wallets


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    mall=prior.BatchRules.mall
    unchanged=prior.BatchRules.unchanged

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.data=read(OUT/'oracle.json');cls.samples=cls.baseline['scenarios']

    def seed(self,m,base,tid,flags=0,count=1,deadline=None):
        draft=deepcopy(base);end,duration=initial_fields(tid,self.wall[0])
        draft.items=[NormalItem(tid,5,count,7,flags=flags,expire_time=end if deadline is None else deadline,expire_duration=duration)]
        m.store._commit(draft);m._restore();return draft.items[0]

    def test_complete_batch_delta_all6826_prior_rules_and_exact_original_fields(self):
        from mall_promotions import reward_item_roots
        from static.mall.decode_common_reward_ptt_20261112 import Reader
        b=self.baseline;ids=set(b['sources']);original=resources()
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(6873,902));self.assertEqual(len(ids),47)
        self.assertEqual(set(self.rules['items'])-b['accepted_rule_sha256'].keys(),ids)
        self.assertEqual(set(self.rules['unsupported']),set(b['unsupported'])-ids)
        self.assertEqual({k:self.rules['items'][k]for k in ids},b['expected_rules'])
        for k,h in b['accepted_rule_sha256'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for field,value in read(OUT/'inventory.before.json').items():
            if isinstance(value,dict):self.assertEqual({k:original[field][k]for k in value},value,field)
            else:self.assertEqual(original[field],value,field)
        fields=read(ROOT/'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json');raw={}
        for key,e in self.data['records'].items():
            if e['source_file']not in raw:raw[e['source_file']]=Path(e['source_file']).read_bytes()
            blob=raw[e['source_file']];self.assertEqual(len(e['row']),233,key)
            self.assertEqual(sha256(blob[e['offset']:e['offset']+e['size']]).hexdigest(),e['sha256'],key)
            r=Reader(blob);r.pos=e['offset'];self.assertEqual(r.number('<H'),233);decoded={}
            for field in fields:
                name,kind=field['name'],field['kind']
                if name in ('ExpireCronArray','ExpireCron2Array'):value=[r.field('qstring')for _ in range(r.number('<I'))]
                elif kind=='f32':value=r.number('<f')
                elif kind=='fvector':value=[r.number('<f')for _ in range(r.number('<I'))]
                else:value=r.field(kind)
                decoded[name]=value
            self.assertEqual(decoded,e['row'],key);self.assertEqual(r.pos,e['offset']+e['size'])
        self.assertTrue(ids<=self.data['records'].keys())
        self.assertEqual(self.data['policies'],{k:original['policies'][k]for k in self.data['policies']})
        self.assertEqual(set(b['outside_direct_mall_ids']),ids-reward_item_roots(ROOT/'static/mall'))
        self.assertEqual(lifetimes(),b['prior_lifetimes']|b['new_lifetimes'])
        for key in ids:
            saved=original['sources'][key]
            if saved['compiler']!='level':continue
            for level in range(1,201):
                branch=next(v for v in saved['level_branches']if v['min_level']<=level<=v['max_level'])
                rule=next(v['rule']for v in self.rules['items'][key]['level_variants']if v['min_level']<=level<=v['max_level'])
                self.assertEqual([v['pool_id']for v in rule['cached_pools']],list(map(int,re.findall(r'LuaActorUseRandomBox\((\d+)\)',branch['script']))))
        print('PHASE199_NEW_SOURCES',len(ids),'SCENARIOS',len(self.samples),'REDECODED233',len(self.data['records']),'OUTSIDE_MALL',len(b['outside_direct_mall_ids']))

    def test_original_all_weight_probability_quantity_endpoints_and_exact_bindings(self):
        cases=0
        for sample in self.samples:
            rule=sample['rule']
            for pid,pi,gi,pool,parcel,group,nodes in raw_groups(self.data,sample):
                for ii,node in enumerate(nodes):
                    for edge in (False,True):
                        for hit in ((False,True)if 0<group['m_fPosibility']<1 else(True,)):
                            for qe in ((False,True)if node['m_nExtCount']else(False,)):
                                grants,wallets,tickets,sizes,outcomes,fixed=raw_plan(self.data,sample,(pid,pi,gi),ii,edge,hit,qe)
                                rng=Mock(side_effect=tickets)
                                self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[fixed:]),(sample['source'],pid,pi,gi,ii))
                                self.assertEqual(rule.get('wallet_grants',[]),wallets[:fixed]);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);cases+=1
        self.assertGreater(cases,50);print('PHASE199_ORIGINAL_WEIGHT_EDGES',cases)

    def test_original_split_pool_slices_source_identity_and_all_new_proofs_are_required(self):
        import sys
        sys.path.insert(0,str(ROOT/'static/gifts/npc401_resources_20261112'))
        from decode_npc_drop_client import node,Reader
        from gift_cached_random_rules import CLIENT_POOL_SOURCE
        import gift_inventory_rules as original
        for pid,e in self.data['pool_evidence'].items():
            raw=Path(e['plain_path']).read_bytes();start=e['offset'];size=e['size']
            self.assertEqual(sha256(raw[start:start+size]).hexdigest(),e['slice_sha256'])
            reader=Reader(raw);reader.pos=start;self.assertEqual(node(reader,'group'),self.data['original_pools'][pid]);self.assertEqual(reader.pos,start+size)
        pools={v['m_nId']:v for v in read(CLIENT_POOL_SOURCE)}
        pools.update({int(k):v['pool']for k,v in original.resources()['extra_pools'].items()})
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json')
        audit['item_policies']=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json');audit['npc_drop_client']['matches']=[]
        life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetimes().items()}
        rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];saved=original.resources()
        for key in self.baseline['sources']:
            with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(rows[key],other_effect='unexpected()'),self.mall_catalog.items,audit,pools,life)
            pid=next(int(p)for p in re.findall(r'LuaActorUseRandomBox\((\d+)\)',rows[key]['other_effect']))
            bad=dict(pools);bad[pid]=dict(pools[pid],is_limitplay=4)
            with self.assertRaisesRegex(ValueError,'pool changed'):compile_original(rows[key],self.mall_catalog.items,audit,bad,life)
        for pid,proofs in self.data['new_binding_proofs'].items():
            for coordinate,proof in proofs.items():
                bad=deepcopy(saved);bad['binding_proofs'][pid][coordinate]['template_id']+=1
                with patch.object(original,'resources',return_value=bad):
                    with self.assertRaisesRegex(ValueError,'identity changed'):compile_original(rows[str(proof['source'])],self.mall_catalog.items,audit,pools,life)
        original.resources.cache_clear();read_bytes=Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==original.SOURCE else read_bytes(p)):
            with self.assertRaisesRegex(ValueError,'resources changed'):original.resources()
        original.resources.cache_clear();self.assertEqual(original.resources(),saved)
        print('PHASE199_SPLIT_POOLS_REDECODED',len(self.data['pool_evidence']),'NEW_BINDING_PROOFS',sum(map(len,self.data['new_binding_proofs'].values())))

    def test_all_sources_flags_default_single_save_rollback_retry_hot_and_cold(self):
        m,g,_=self.mall();base=deepcopy(m.store.state);cases=0
        for sample in self.samples:
            for level in sorted({sample['min_level'],sample['max_level']}):
                for flags in (0,1):
                    for batch in (0,1):
                        self.mono[0]+=1;tid=sample['source'];g.role['level']=level
                        item=self.seed(m,base,tid,flags,count=min(2,self.mall_catalog.policies[tid].stack_limit))
                        raw=request(tick=198000+cases,actor=prior.ACTOR,batch=batch,indices=(),amounts=())
                        grants,wallets,tickets,sizes,_,_=raw_plan(self.data,sample)
                        expected=limit_oracle.expected_gift(m,g,sample['rule'],item,raw,1,grants,wallets)
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase199 save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.unchanged(m,before,saved);g.randbelow=Mock(side_effect=tickets)
                        packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(tid,level,self.events[-3:]));self.assertEqual(m.store.state,expected)
                        self.assertIn(build_used(tid,1,int(bool(flags)or sample['rule']['binding']in(1,2))),packets)
                        self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot redraw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.unchanged(m,expected,saved)
                        cold,h,_=self.mall();expected.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,expected)
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.unchanged(cold,expected,saved);m,g=cold,h;cases+=1
        self.assertEqual(cases,8*len(self.samples));print('PHASE199_ATOMIC_HOT_COLD',cases)

    def test_request_gates_full_bag_exact_capacity_cooldown_and_explicit_expiry(self):
        m,g,_=self.mall();base=deepcopy(m.store.state);cases=0;capacities=0;cooldowns=0
        for sample in self.samples:
            tid=sample['source'];rule=sample['rule'];grants,wallets,tickets,_,_,_=raw_plan(self.data,sample)
            for change in (dict(action=7),dict(batch=2),dict(container=1),dict(indices=(0,),amounts=(1,))):
                self.mono[0]+=1;g.role['level']=sample['min_level'];self.seed(m,base,tid)
                raw=request(**(dict(tick=199000+cases,actor=prior.ACTOR,indices=(),amounts=())|change))
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid draw')):packets=g.handle_request(0x3e80,raw)
                if change.get('container')==1:self.assertIsNone(packets)
                else:self.assertLess(result(packets),0)
                self.unchanged(m,before,saved);cases+=1
            for deadline in (int(self.wall[0]),int(self.wall[0])-1):
                self.seed(m,base,tid,deadline=deadline);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(g.handle_request(0x3e80,request(tick=200000+cases,actor=prior.ACTOR,indices=(),amounts=()))),0);self.unchanged(m,before,saved);cases+=1
            if rule['min_level']>1:
                self.seed(m,base,tid);g.role['level']=rule['min_level']-1;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(g.handle_request(0x3e80,request(tick=200000+cases,actor=prior.ACTOR,indices=(),amounts=()))),0);self.unchanged(m,before,saved);cases+=1
            g.role['level']=sample['min_level'];self.seed(m,base,tid,count=min(2,self.mall_catalog.policies[tid].stack_limit));draft=deepcopy(m.store.state)
            draft.items.extend(NormalItem(2002018,100+p,9999,p)for p in range(draft.bag_slots)if p!=7)
            m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            g.randbelow=Mock(side_effect=tickets);code=result(g.handle_request(0x3e80,request(tick=200000+cases,actor=prior.ACTOR,indices=(),amounts=())))
            if grants:self.assertLess(code,0);self.unchanged(m,before,saved)
            else:self.assertEqual(code,0)
            cases+=1
            for check in rule.get('wallet_capacity_checks',[]):
                amount=sum(v['count']for v in wallets if v['currency']==check['currency']);required=max(check['required'],amount)
                if not required:continue
                for over in (0,1):
                    self.mono[0]+=1;self.seed(m,base,tid);draft=deepcopy(m.store.state);draft.wallets[check['currency']]=check['maximum']-required+over
                    m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(tick=201000+capacities,actor=prior.ACTOR,indices=(),amounts=())))
                    if over:self.assertLess(code,0);self.unchanged(m,before,saved)
                    else:self.assertEqual(code,0,(tid,self.events[-3:]))
                    capacities+=1
            if rule['cooldown_ms']and self.mall_catalog.policies[tid].stack_limit>=2:
                self.mono[0]+=1;self.seed(m,base,tid,count=2);g.randbelow=Mock(side_effect=tickets)
                first=request(tick=202000+cooldowns,actor=prior.ACTOR,indices=(),amounts=());self.assertEqual(result(g.handle_request(0x3e80,first)),0)
                next_raw=request(tick=203000+cooldowns,actor=prior.ACTOR,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.mono[0]+=rule['cooldown_ms']/1000-.00001;self.assertLess(result(g.handle_request(0x3e80,next_raw)),0);self.unchanged(m,before,saved)
                self.mono[0]+=.00002;g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,next_raw)),0,(tid,self.events[-3:]));cooldowns+=1
        print('PHASE199_GATES',cases,'WALLET_CAPACITY_EDGES',capacities,'COOLDOWNS',cooldowns)

    def test_GET48hours_birth_missing_exact_deadline_overflow_and_cold(self):
        from native_item_lifetime import MAX_TIME
        tid=2400116
        for now in (0,1,1796430600,2147483647,MAX_TIME-172800):self.assertEqual(initial_fields(tid,now),(now+172800,0))
        with self.assertRaisesRegex(ValueError,'exceeds native U32'):initial_fields(tid,MAX_TIME-172799)
        with self.assertRaisesRegex(ValueError,'legacy_get_birth_time_missing'):activate(NormalItem(tid,5,1,7),self.wall[0])
        m,g,_=self.mall();base=deepcopy(m.store.state);g.role['level']=30
        self.seed(m,base,tid,deadline=0);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        with patch.object(g,'randbelow',side_effect=AssertionError('missing birth redraw')):
            self.assertLess(result(g.handle_request(0x3e80,request(tick=204000,actor=prior.ACTOR,indices=(),amounts=()))),0)
        self.unchanged(m,before,saved)
        item=self.seed(m,base,tid);deadline=item.expire_time;self.assertEqual(deadline,int(self.wall[0])+172800)
        cold,h,_=self.mall();self.assertEqual(cold.store.state.items,[item]);saved=cold.store.path.read_bytes()
        for edge in (-1,0,1):
            if edge<0:self.assertEqual(activate(item,deadline+edge),item)
            else:
                with self.assertRaisesRegex(ValueError,'item_expired'):activate(item,deadline+edge)
        self.assertEqual(cold.store.path.read_bytes(),saved);print('PHASE199_GET_BOUNDARIES',11)


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.data=read(OUT/'oracle.json');cls.samples=cls.baseline['scenarios']

    def test_all_sources_real_sessions_reward_use_rollback_replay_and_cold(self):
        f,s,m=self.fixture(level=self.samples[0]['min_level']);base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;children=0;cold_count=0
        try:
            for sample in self.samples:
                if s.role['level']!=sample['min_level']:
                    s.close();f,s,m=self.fixture(level=sample['min_level']);base=deepcopy(m.store.state);base.items=[];base.equipped=[]
                for flags in (0,1):
                    tid=sample['source'];f.mono[0]+=1;f.tick+=1
                    draft=deepcopy(base);end,duration=initial_fields(tid,f.wall[0]);draft.items=[NormalItem(tid,5,1,7,flags=flags,expire_time=end,expire_duration=duration)]
                    m.store._commit(draft);m._restore();raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
                    grants,wallets,tickets,_,_,_=raw_plan(self.data,sample);s.gifts.randbelow=Mock(side_effect=tickets)
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase199 session save'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));s.gifts.randbelow=Mock(side_effect=tickets)
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(tid,f.case.events[-3:]));self.assertIn(build_used(tid,1,int(bool(flags)or sample['rule']['binding']in(1,2))),packets)
                    expected=Counter()
                    for grant in grants:expected[(grant['template_id'],int(bool(grant['bound'])or grant['binding']==2))]+=grant['count']
                    self.assertEqual(Counter({key:sum(getattr(i,'count',1)for i in m.store.state.items if (i.template_id,i.flags)==key)for key in {(i.template_id,i.flags)for i in m.store.state.items}}),expected)
                    after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(after,saved))
                    nonce=s.gifts.nonce;s,m=self.cold(f,s);cold_count+=1;self.assertEqual(m.store.state,after)
                    current=s.gifts.nonce;s.gifts.nonce=nonce;self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current
                    self.assertEqual(m.store.path.read_bytes(),saved);cases+=1
            print('PHASE199_REAL_SESSIONS',cases,'CHILD_USE',children,'COLD_LOGINS',cold_count)
        finally:s.close()

    def test_all52_existing_reward_consumers_two_flags_real_use_failure_retry_cold(self):
        from native_purchase_store import PurchaseStore
        from native_mall_catalog import MallCatalog
        f,s,m=self.fixture(level=200);base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0
        try:
            for key,rule in self.data['binding_child_rules'].items():
                for flags in (0,1):
                    tid=int(key);f.mono[0]+=1;f.tick+=1;draft=deepcopy(base)
                    deadline,duration=initial_fields(tid,f.wall[0]);item=NormalItem(tid,5,1,7,flags=flags,expire_time=deadline,expire_duration=duration)
                    draft.items=[item];m.store._commit(draft);m._restore()
                    raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());grants,wallets,tickets,_,_=common.plan(rule)
                    expected=None
                    if not any(k in rule for k in ('footprint','charm_unlock')):expected=limit_oracle.expected_gift(m,s.gifts,rule,item,raw,1,grants,wallets)
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.gifts.randbelow=Mock(side_effect=tickets)
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase199 child save'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));s.gifts.randbelow=Mock(side_effect=tickets)
                    self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(key,f.case.events[-3:]))
                    if expected is not None:
                        expected.items.sort(key=lambda i:i.position);self.assertEqual(m.store.state,expected,key)
                    else:
                        self.assertFalse(m.store.state.items)
                        if 'footprint'in rule:self.assertEqual(m.store.state.footprints,{rule['footprint']:int(f.wall[0])+rule['footprint_duration']})
                        else:self.assertEqual(m.store.state.achievements['titles'][str(rule['charm_unlock']['title'])],int(f.wall[0]))
                    after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(after,saved))
                    loaded=PurchaseStore(m.store.path,m.actor,MallCatalog().policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state,after);cases+=1
            after=deepcopy(m.store.state);s,m=self.cold(f,s);self.assertEqual(m.store.state,after)
            self.assertEqual(cases,104);print('PHASE199_EXISTING_CHILD_ACTUAL_USE',cases,'DISTINCT',len(self.data['binding_child_rules']))
        finally:s.close()
