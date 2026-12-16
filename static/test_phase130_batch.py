from dataclasses import asdict
from native_item_lifetime import activate
from native_items import build_update
from achievement_events import record_changes
import native_equipment,equipment_protocol
from copy import copy,deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_simple_rules import compile_simple
from native_mall_catalog import MallCatalog
from native_equipment_catalog import EquipmentCatalog
from native_item_lifetime import rules as lifetime_rules,initial_fields
from native_purchase_store import PurchaseStore
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase119_batch as branches
from static import test_phase124_batch as timed
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
@cache
def resources():return read(OUT/'phase130_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    test_all16_both_flags_full_state_atomic_retry_hot_cold_and_reward_clocks=timed.BatchRules.test_all31_both_flags_full_state_failed_save_retry_hot_cold_and_use_clocks
    def test_all16_levels_batch_bag_capacity_and_exact_cooldown(self):
        original=common.NormalItem;get_sources={int(key)for key,value in self.baseline['new_lifetimes'].items()if value['expire_type']==2}
        def acquired(*args,**kwargs):
            item=original(*args,**kwargs)
            return replace(item,expire_time=initial_fields(item.template_id,self.wall[0])[0])if item.template_id in get_sources else item
        with patch.object(common,'NormalItem',side_effect=acquired):common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns(self)
    def test_all_cached_choices_both_flags_and_every_wallet_capacity(self):
        from unittest.mock import call
        from gift_simple_rules import unbound_silver_limits
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for flags in (0,1):
                            m,g,_=self.connect(tid,flags=flags,label=f'branch-{tid}-{pi}-{gi}-{ci}-{flags}')
                            raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                            grants,wallets,tickets,sizes,_=common.plan(rule,selected=(pi,gi),index=ci)
                            expected=common.expected_gift(m,g,rule,m.store.state.items[0],raw,1,grants,wallets)
                            g.randbelow=Mock(side_effect=tickets)
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:])
                            self.assertEqual(m.store.state,expected)
                            self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
            grants,wallets,tickets,_,_=common.plan(rule)
            capacities={c['currency']:c['maximum']for c in rule.get('wallet_capacity_checks',[])}
            if any(g['currency']=='silver'for g in wallets):capacities['silver']=unbound_silver_limits()[149]
            plans=[common.plan(rule)]
            plans.extend(common.plan(rule,selected=(pi,gi),index=ci)for pi,pool in enumerate(rule.get('cached_pools',[]))for gi,group in enumerate(pool['groups'])for ci in range(len(group['choices'])))
            for currency,cap in capacities.items():
                grants,wallets,tickets,_,_=max(plans,key=lambda p:sum(g['count']for g in p[1]if g['currency']==currency))
                credit=sum(g['count']for g in wallets if g['currency']==currency)
                required=max(credit,next((row['required']for row in rule.get('wallet_capacity_checks',[])if row['currency']==currency),0))
                self.assertGreater(required,0)
                for over in (0,1):
                    m,g,_=self.connect(tid,label=f'cap-{tid}-{currency}-{over}')
                    draft=deepcopy(m.store.state);draft.wallets[currency]=cap-required+over
                    m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                    g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:
                        self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((code,m.store.state.wallets[currency]),(0,cap-required+credit))
    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])
    def connect(self,tid,*args,**kwargs):
        m,g,r=common.BatchRules.connect(self,tid,*args,**kwargs)
        if str(tid)in self.baseline['new_lifetimes']and self.baseline['new_lifetimes'][str(tid)]['expire_type']==2:
            m.store.state.items=[replace(item,expire_time=initial_fields(tid,self.wall[0])[0])if item.template_id==tid and not(item.expire_time or item.expire_duration)else item for item in m.store.state.items];m._restore()
        return m,g,r
    def test_exact16_definitions68_records4320_old_rules_and_backlog(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4336,2132))
        self.assertEqual((len(b['expected_rules']),len(b['original_rows']),len(b['original_pools'])),(16,68,14))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for key,row in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],row,key)
        for key,value in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for key,value in b['original_rows'].items():
            self.assertEqual(len(value['row']),233);self.assertFalse(value['policy']['count_limit_id'])
            if key in b['expected_rules']:self.assertFalse(any(value['row']['nGCDGroupIDArray'])or any(value['row']['fGCDLengthArray']))
        for key in ('1000742','1000749','1000851','1000857','1000895','1001018','1002035'):self.assertIn(key,self.rules['unsupported'])
    def test_exact14_new_clocks13_original_equipment_and_old_catalogs_preserved(self):
        b=self.baseline;life=lifetime_rules();eq=EquipmentCatalog();gear=eq._items|eq._legacy_items
        self.assertEqual((len(b['new_lifetimes']),len(b['original_equipment_ids'])),(14,13))
        for key,value in b['existing_lifetimes'].items():self.assertEqual(life[key],value,key)
        for key,value in b['new_lifetimes'].items():
            self.assertEqual(life[key],value,key)
            self.assertEqual(initial_fields(int(key),1700000000),(1700000000+value['expire_duration'],0)if value['expire_type']==2 else(0,value['expire_duration']))
        self.assertEqual(set(gear)-set(b['existing_equipment_sha256']),set(map(str,b['original_equipment_ids'])))
        for key,value in b['existing_equipment_sha256'].items():self.assertEqual(sha256(json.dumps(gear[key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for key,row in b['original_equipment'].items():
            self.assertEqual(eq.row(int(key)),row,key);raw=b['original_rows'][key]['row']
            self.assertEqual((row['positions'],row['binding'],row['avatars']),(raw['szPositionArray'],raw['enumBinding'],{'avatar_'+v:raw['szAvatar3D_'+v]for v in('b','c','d','z')}))
            for sex in(1,2,3):
                for container in(1,8):
                    for slot in row['positions']:eq.require_eligible(int(key),slot,level=150,career=5,sex=sex,container=container)
            with self.assertRaises(ValueError):eq.require_eligible(int(key),0,level=150,career=5,sex=1,container=1)
    def test_all_weight_weight_interval_ends_rounds_and_probability_boundaries(self):
        checks=0
        for rule in self.baseline['expected_rules'].values():
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in(False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]));self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
                    n,d=group['probability']['numerator'],group['probability']['denominator']
                    if 0<n<d:
                        for hit,ticket in((True,0),(True,n-1),(False,n),(False,d-1)):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),hit=hit);tickets[next(i for i,size in enumerate(sizes)if size==d)]=ticket;rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]));self.assertEqual(rng.call_args_list,[call(v)for v in sizes])
        self.assertEqual(checks,read(OUT/'phase130_test_plan_20261203.json')['weight_interval_endpoint_checks'])
    def test_all16_wallet_or_material_full38_wire_metadata_both_flags(self):
        from money_protocol import build_money_sync
        from gift_simple_rules import MONEY
        kinds={currency:index for index,currency in MONEY.items()}
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for flags in(0,1):
                m,g,_=self.connect(tid,flags=flags,label=f'wire-{tid}-{flags}');m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
                wire=bytearray(m.money());_,wallets,tickets,_,_=common.plan(rule)
                for wallet in wallets:struct.pack_into('>Q',wire,20+kinds[wallet['currency']]*8,m.store.state.wallets.get(wallet['currency'],0)+sum(w['count']for w in wallets if w['currency']==wallet['currency']))
                g.randbelow=Mock(side_effect=tickets);replies=g.handle_request(0x3e80,request(slot=7,batch=flags,actor=m.actor,indices=(),amounts=()));self.assertEqual(result(replies),0,self.events[-3:])
                if wallets:self.assertIn(bytes(wire),replies)
                else:self.assertEqual(m.money(),bytes(wire));self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x6cd for p in replies))
    def test_one_get_source_deadline_last_second_cold_no_reset_and_atomic_rejection(self):
        for key,life in self.baseline['new_lifetimes'].items():
            if life['expire_type']!=2:continue
            tid=int(key)
            for flags in(0,1):
                label=f'get-deadline-{tid}-{flags}';m,g,_=self.connect(tid,flags=flags,count=2,label=label);m.persist();source=m.store.state.items[0];end=source.expire_time
                self.assertEqual(end,int(self.wall[0])+life['expire_duration']);self.wall[0]=end-1;raw=request(slot=7,actor=m.actor,indices=(),amounts=());_,_,tickets,_,_=common.plan(self.rules['items'][key]);g.randbelow=Mock(side_effect=tickets)
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);remaining=next(i for i in m.store.state.items if i.guid==source.guid);self.assertEqual((remaining.count,remaining.expire_time),(1,end))
                cold,h,_=self.connect(tid,flags=flags,count=2,label=label);self.assertIn(remaining,cold.store.state.items);before,saved=deepcopy(cold.store.state),cold.store.path.read_bytes();self.wall[0]=end;self.mono[0]+=1
                with patch.object(h,'randbelow',side_effect=AssertionError('expired or receipt request drew')):
                    self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertLess(result(h.handle_request(0x3e80,request(tick=2,slot=remaining.position,actor=cold.actor,indices=(),amounts=()))),0)
                self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(before,saved));self.assertEqual(self.events[-1][1]['reason'],'item_expired')
    def test_unknown_scripts_conditions_costs_lifetimes_and_resource_hashes_rejected(self):
        import serialized_appearance_catalog as serialized
        import native_item_lifetime as lifetime
        b=resources()[0];rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol={k:v['policy']for k,v in b['original_rows'].items()};bindings={int(k):v['binding']for k,v in pol.items()};limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'];audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits);pools={int(k):v for k,v in b['original_pools'].items()};restored={key:{f:value[f]or 0 for f in('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes')}for key,value in lifetime_rules().items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    if tid in b['cached_source_ids']:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools,restored_lifetimes=restored)
                    else:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
        for tid in b['cached_source_ids']:
            targets={str(tid),*[str(g['template_id'])for g in reward_grants(b['expected_rules'][str(tid)])]}&b['new_lifetimes'].keys()
            for key in targets:
                for field,value in(('expire_duration',1),('expire_type2',3),('expire_duration2',1),('expire_cron_bytes',1),('count_limit_id',1)):
                    changed=deepcopy(audit);changed['item_policies'][key][field]=value
                    with self.assertRaisesRegex(ValueError,'cached_reward_lifetime_or_limit'):compile_cached(rows[str(tid)],self.mall_catalog.items,changed,decoded_pools=pools,restored_lifetimes=restored)
        original_read=Path.read_bytes
        for source in(serialized.CONTINUED_GIFT_PERMANENT_SOURCE,serialized.CONTINUED_GIFT_TIMED_SOURCE):
            with patch.object(Path,'read_bytes',lambda p:b'{}'if p==source else original_read(p)):
                with self.assertRaisesRegex(ValueError,'Serialized appearance resource changed'):EquipmentCatalog()
        lifetime.rules.cache_clear()
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==lifetime.BATCH_GIFT_SOURCE else original_read(p)):
            with self.assertRaisesRegex(ValueError,'Original batch gift lifetime resources changed'):lifetime.rules()
        lifetime.rules.cache_clear();self.assertEqual(lifetime.rules(),self.baseline['existing_lifetimes']|self.baseline['new_lifetimes'])

    def test_original_enum_wallet_and_scoped_suit_category_guards(self):
        from gift_decoded_cached_rules import compile_pool
        import serialized_appearance_catalog as serialized
        b=self.baseline;pol={k:v['policy']for k,v in b['original_rows'].items()};seen=set()
        for pool in b['original_pools'].values():
            for parcel in pool['m_vecNpcDropParcels']:
                for group in parcel['m_vecNpcDropItemGroups']:
                    for node in group['m_vecNpcDropItems']:
                        if node['m_enType']!=2:continue
                        kind=node['m_enMoneyType'];seen.add(kind)
                        if kind in(1,3):
                            for flag in(False,True):
                                local=deepcopy(pool);part=deepcopy(parcel);grp=deepcopy(group);item=dict(node,m_bBound=flag);grp['m_vecNpcDropItems']=[item];part['m_vecNpcDropItemGroups']=[grp];local['m_vecNpcDropParcels']=[part]
                                compiled=compile_pool(local,self.mall_catalog.items,pol);wallet=compiled['groups'][0]['choices'][0]['wallet_grants']
                                self.assertEqual(wallet,[dict(currency={1:'bound_silver',3:'bound_points'}[kind],count=node['m_nCount'])])
                        for bad in(0,2,4,37):
                            local=deepcopy(pool);local['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_vecNpcDropItems']=[dict(node,m_enMoneyType=bad)]
                            with self.assertRaisesRegex(ValueError,'unrecovered_decoded_wallet_reward'):compile_pool(local,self.mall_catalog.items,pol)
        self.assertEqual(seen,{1,3})
        key=next(k for k in b['new_equipment']if b['original_rows'][k]['row']['szTypeTips']=='套装');row=b['original_rows'][key];data={key:dict(row['row'],_offset=row['policy']['source_offset'],_size=row['policy']['source_size'])};original=Path.read_bytes
        raw=json.dumps(data).encode()
        with patch.object(Path,'read_bytes',lambda p:raw if p in(serialized.SOURCE,serialized.CONTINUED_GIFT_TIMED_SOURCE)else original(p)):
            with self.assertRaisesRegex(ValueError,'Unsupported serialized appearance effect'):serialized.load_items(serialized.SOURCE,sha256(raw).hexdigest())
            self.assertEqual(serialized.load_items(serialized.CONTINUED_GIFT_TIMED_SOURCE,sha256(raw).hexdigest()),{key:b['new_equipment'][key]})
        data[key]['Property1']=100015;raw=json.dumps(data).encode()
        with patch.object(Path,'read_bytes',lambda p:raw if p==serialized.CONTINUED_GIFT_TIMED_SOURCE else original(p)):
            with self.assertRaisesRegex(ValueError,'Unsupported serialized appearance effect'):serialized.load_items(serialized.CONTINUED_GIFT_TIMED_SOURCE,sha256(raw).hexdigest())

    def test_cached_bound_points_signed64_limit_and_atomic_rejection(self):
        from native_purchase_store import MAX_MONEY
        covered=set()
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)];plans=[(None,0)]+[((pi,gi),ci)for pi,pool in enumerate(rule.get('cached_pools',[]))for gi,group in enumerate(pool['groups'])for ci in range(len(group['choices']))]
            selected,index=max(plans,key=lambda case:sum(w['count']for w in common.plan(rule,selected=case[0],index=case[1])[1]if w['currency']=='bound_points'))
            _,wallets,tickets,_,_=common.plan(rule,selected=selected,index=index);credit=sum(w['count']for w in wallets if w['currency']=='bound_points')
            if not credit:continue
            covered.add(tid)
            for flags in(0,1):
                for over in(0,1):
                    m,g,_=self.connect(tid,flags=flags,label=f'max64-{tid}-{flags}-{over}');draft=deepcopy(m.store.state);draft.wallets['bound_points']=MAX_MONEY-credit+over;m.store._commit(draft);m._restore();saved=m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((code,m.store.state.wallets['bound_points']),(0,MAX_MONEY))
        self.assertGreater(len(covered),8)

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
    move=sessions.BatchSessions.move
    move_raw=sessions.BatchSessions.move_raw
    ack=timed.BatchSessions.ack
    collect=timed.BatchSessions.collect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def wear(self,f,s,m,item,destination,*,failure=False):
        raw=self.move_raw(f,(item.container,item.position),destination)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();command=equipment_protocol.decode_request(0x3e80,raw,f.actor)
        plan=native_equipment.quote(dict(s.cultivation.role,inventory=[asdict(i) for i in before.items],equipped=[asdict(i) for i in before.equipped],bag_slots=before.bag_slots),before.cultivation['equipment'],command,f.wall[0])
        expected=deepcopy(before);(expected.items if item.container==2 else expected.equipped).remove(item)
        incoming=activate(item,f.wall[0]) if destination[0] in (1,8) else item
        target=replace(incoming,container=destination[0],position=destination[1],flags=plan['equipment_move']['flags'].get(str(item.guid),item.flags))
        self.assertFalse(any((i.container,i.position)==destination for i in (*expected.items,*expected.equipped)))
        (expected.items if destination[0]==2 else expected.equipped).append(target)
        responses=[build_update([target],clear=[(item.container,item.position)]),*plan['response']]
        token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0equipment\0'+raw).hexdigest()
        expected.cultivation_history[token]=dict(system='equipment',command=command,response=[p.hex() for p in responses])
        _,expected.powers=s.prepare_identity_profile(expected);record_changes(before,expected,m.store)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase116 wear')) as failed:
                with self.assertRaises(OSError):s.handle_request(0x3e80,raw)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertEqual(m.store.state,expected)
        if failure:
            saved=m.store.path.read_bytes();s.handle_request(0x3e80,raw);self.unchanged(m,expected,saved)
        return target,(s.cultivation.nonce,raw)

    def test_all13_actual_source_rewards_wear_both_flags_atomic_representatives_and_cold(self):
        plan=read(OUT/'phase130_test_plan_20261203.json')['cases'];required=set(map(str,self.baseline['original_equipment_ids']))
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set();atomic=set()
            try:
                for case in plan:
                    selected=tuple(case['selected'])if case['selected']is not None else None;grants=common.plan(self.rules['items'][str(case['parent'])],selected=selected,index=case['index'])[0]
                    if not({str(g['template_id'])for g in grants}&required)-seen:continue
                    m.store._commit(deepcopy(base));m._restore();history=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])]
                    for item in [i for i in m.store.state.items if str(i.template_id)in required-seen]:
                        row=self.baseline['original_equipment'][str(item.template_id)];slot=row['positions'][0];container=(1,8)[flags];kind=(row['expire_type'],row['expire_duration'],tuple(row['positions']))
                        occupied=next((i for i in m.store.state.equipped if(i.container,i.position)==(container,slot)),None)
                        if occupied is not None:
                            free=next(n for n in range(32)if n not in{i.position for i in m.store.state.items});self.wear(f,s,m,occupied,(2,free))
                        initial=initial_fields(item.template_id,f.wall[0]);self.assertEqual((item.expire_time,item.expire_duration),initial)
                        worn,_=self.wear(f,s,m,item,(container,slot),failure=kind not in atomic);atomic.add(kind);seen.add(str(item.template_id))
                        self.assertEqual((worn.expire_time,worn.expire_duration),(int(f.wall[0])+row['expire_duration'],0)if row['expire_type']==3 else(0,0))
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(sorted(loaded.state.equipped,key=lambda i:i.guid),sorted(m.store.state.equipped,key=lambda i:i.guid))
                self.assertEqual(seen,required);s,m=self.cold(f,s,m);self.replay(s,m,history)
            finally:s.close()

    def test_two_original_lifetime_kinds_all_slots_containers_rollback_cold_and_expiry(self):
        plan=read(OUT/'phase130_test_plan_20261203.json')['cases'];required=set(map(str,self.baseline['original_equipment_ids']));representatives={}
        for case in plan:
            selected=tuple(case['selected'])if case['selected']is not None else None
            for grant in common.plan(self.rules['items'][str(case['parent'])],selected=selected,index=case['index'])[0]:
                key=str(grant['template_id'])
                if key in required:
                    row=self.baseline['original_equipment'][key];representatives.setdefault((row['expire_type'],row['expire_duration']),(case,int(key)))
        self.assertEqual(set(representatives),{(3,604800),(3,2592000)})
        for flags in(0,1):
            for kind,(case,tid)in representatives.items():
                f,s,m,_=self.make_fixture()
                try:
                    selected=tuple(case['selected'])if case['selected']is not None else None;history=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])];item=next(i for i in m.store.state.items if i.template_id==tid);row=self.baseline['original_equipment'][str(tid)];first_end=0
                    for slot in row['positions']:
                        for container in(1,8):
                            worn,_=self.move(f,s,m,item,(container,slot))
                            if row['expire_type']==3:
                                if not first_end:first_end=int(f.wall[0])+row['expire_duration']
                                self.assertEqual((worn.expire_time,worn.expire_duration),(first_end,0))
                            else:self.assertEqual((worn.expire_time,worn.expire_duration),(0,0))
                            free=next(n for n in range(32)if n not in{i.position for i in m.store.state.items});item,_=self.move(f,s,m,worn,(2,free));self.advance(f,10)
                    item,_=self.move(f,s,m,item,(1,row['positions'][0]));s,m=self.cold(f,s,m);self.replay(s,m,history)
                    if first_end:
                        self.advance(f,first_end-f.wall[0]-1);self.assertEqual(s.cultivation.expire_items(),[]);self.advance(f,1);self.assertTrue(s.cultivation.expire_items());self.assertNotIn(item.guid,{i.guid for i in(*m.store.state.items,*m.store.state.equipped)})
                        s.close();s,m=self.enter(f);self.replay(s,m,history);self.assertNotIn(item.guid,{i.guid for i in(*m.store.state.items,*m.store.state.equipped)})
                finally:s.close()

    def test_one_actual_timed_collections_presets_projection_atomic_cold_expiry(self):
        plan=read(OUT/'phase130_test_plan_20261203.json')['cases'];required=set(self.baseline['original_aliases'])
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set();last=[]
            try:
                for case in plan:
                    selected=tuple(case['selected'])if case['selected']is not None else None;grants=common.plan(self.rules['items'][str(case['parent'])],selected=selected,index=case['index'])[0]
                    if not({str(g['template_id'])for g in grants}&required)-seen:continue
                    m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();s.fashion.expiry_seen.clear();last=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])];ids=[0]*35;ends={}
                    for index,item in enumerate([i for i in m.store.state.items if str(i.template_id)in required]):
                        _,_,alias,end=self.collect(f,s,m,item,legacy=bool((index+flags)%2),failure=index==0);seen.add(str(item.template_id));slot=alias['positions'][0];ids[slot-16]=alias['fashion_id'];ends[slot]=(alias,end)
                    wire=build_set_wire(ids);s.fashion.commit(sets={1:wire.hex()},active=1);owned=deepcopy(m.store.state.fashion_owned)
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.fashion_owned,owned)
                    for slot,(alias,end)in ends.items():
                        self.assertEqual(project_role_fashion(loaded.state,now=end-1)['equipment'][slot],alias['canonical_template']);self.assertEqual(project_role_fashion(loaded.state,now=end)['equipment'][slot],0)
                self.assertEqual(seen,required);s,m=self.cold(f,s,m);self.replay(s,m,last);self.assertEqual(m.store.state.fashion_owned,owned)
                self.advance(f,max(end for _,end in ends.values())-f.wall[0]);s.close();s,m=self.enter(f);self.replay(s,m,last);self.assertEqual(m.store.state.fashion_owned,owned)
                for slot in ends:self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][slot],0)
            finally:s.close()

    def bag_move(self,f,s,m,item,*,install,right_click):
        capacity=self.baseline['original_bags'][str(item.template_id)]['capacity'];before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        if install:
            self.assertEqual((before.bag_slots,before.installed_bags),(32,[]));expected.items.remove(item)
            expected.installed_bags.append(replace(item,container=3,position=0));destination=(3,0);expected.bag_slots=32+capacity
            expected.items=[replace(i,position=i.position+capacity)if i.position>=32 else i for i in expected.items]
        else:
            expected.installed_bags.remove(item);expected.bag_slots=32
            expected.items=[replace(i,position=i.position-capacity)if i.position>=32+capacity else i for i in expected.items]
            position=next(p for p in range(32)if p not in {i.position for i in expected.items});destination=(2,position);expected.items.append(replace(item,container=2,position=position))
        if right_click:
            f.tick+=1;raw=request(tick=f.tick,slot=item.position,container=item.container,actor=f.actor,indices=(),amounts=());action=3
        else:raw=self.packet(f,0x3e80,struct.pack('>BBHBHHi',1,item.container,item.position,*destination,0,110));action=1
        callback=99 if right_click else 110;token='bag.'+s.bag_expansion.nonce+'.'+sha256(raw).hexdigest()
        expected.bag_expansion_history[token]=dict(action=action,template_id=item.template_id,guid=item.guid,callback=callback)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase119 bag'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        replies=s.handle_request(0x3e80,raw);self.assertEqual(result(replies),0);self.assertEqual(m.store.state,expected)
        capacities,=[p for p in replies if int.from_bytes(p[4:8],'big')==0x6f5];self.assertEqual(struct.unpack_from('>ii',capacities,20),(expected.bag_slots+300,8))
        saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,expected,saved)
        return s.bag_expansion.nonce,raw

    def test_eight_actual_permanent_wardrobe_rewards_collection_presets_rollback_and_cold(self):
        required=set(self.baseline['original_direct_fashions']);plan=read(OUT/'phase130_test_plan_20261203.json')['cases']
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set()
            try:
                for case in plan:
                    selected=tuple(case['selected'])if case['selected']is not None else None
                    if not({str(g['template_id'])for g in common.plan(self.rules['items'][str(case['parent'])],selected=selected,index=case['index'])[0]}&required-seen):continue
                    m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();history=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])]
                    for item in [i for i in m.store.state.items if str(i.template_id)in required-seen]:
                        definition=self.baseline['original_direct_fashions'][str(item.template_id)];fid=definition['fashion_id'];raw=self.packet(f,0x48a,struct.pack('>BBHi',1,2,item.position,123));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase130 permanent collect'))as failed:self.assertLess(self.ack(s.handle_request(0x48a,raw)),0)
                        self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertEqual(self.ack(s.handle_request(0x48a,raw)),0,f.case.events[-3:]);self.assertEqual(m.store.state.fashion_owned.get(fid),0);self.assertEqual(m.store.state.wallets,before.wallets);self.assertNotIn(item.guid,{i.guid for i in m.store.state.items})
                        expected,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(self.ack(s.handle_request(0x48a,raw)),0);self.unchanged(m,expected,saved)
                        for slot in definition['allowed_set_slots']:
                            ids=[0]*35;ids[slot]=fid;wire=build_set_wire(ids);self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+wire+bytes(4)))),0);self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,1,0)))),0);self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][slot+16],item.template_id)
                        seen.add(str(item.template_id))
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.fashion_owned,m.store.state.fashion_owned);self.assertEqual(loaded.state.fashion_sets,m.store.state.fashion_sets)
                self.assertEqual(seen,required);owned=deepcopy(m.store.state.fashion_owned);s,m=self.cold(f,s,m);self.assertEqual(m.store.state.fashion_owned,owned);self.replay(s,m,history)
            finally:s.close()

    def test_three_actual_original_bags_install_remove_both_paths_guid_rollback_and_cold(self):
        plan=read(OUT/'phase130_test_plan_20261203.json')['cases'];required=set(self.baseline['original_bags'])
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set()
            try:
                for key in sorted(required):
                    case=next(case for case in plan if key in{str(g['template_id'])for g in common.plan(self.rules['items'][str(case['parent'])],selected=tuple(case['selected'])if case['selected']is not None else None,index=case['index'])[0]});m.store._commit(deepcopy(base));m._restore();history=[self.source(f,s,m,case['parent'],flags,selected=tuple(case['selected'])if case['selected']is not None else None,index=case['index'])];item=next(i for i in m.store.state.items if str(i.template_id)==key)
                    install=self.bag_move(f,s,m,item,install=True,right_click=not flags);s,m=self.cold(f,s,m);installed,=m.store.state.installed_bags;self.assertEqual(installed.guid,item.guid);remove=self.bag_move(f,s,m,installed,install=False,right_click=not flags);s,m=self.cold(f,s,m);self.replay(s,m,history);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    for nonce,raw in(install,remove):
                        old=copy(s.bag_expansion);old.nonce=nonce;self.assertEqual(result(old.handle_request(0x3e80,raw)),0)
                    self.unchanged(m,before,saved);self.assertEqual(next(i for i in m.store.state.items if i.guid==item.guid).template_id,item.template_id);seen.add(key)
                self.assertEqual(seen,required)
            finally:s.close()
