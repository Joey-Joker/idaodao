from copy import copy,deepcopy
from dataclasses import asdict,replace
from functools import cache
from hashlib import sha256
import json,struct,unittest
from pathlib import Path
from unittest.mock import Mock,patch

from gift_catalog import load_catalog
from gift_cached_random_rules import compile_cached
from gift_simple_rules import compile_simple,compile_xiuwei,XIUWEI_LIMIT_SOURCE
from gm_core import execute
from native_equipment_catalog import EquipmentCatalog
from native_items import EquipmentItem,build_used
from native_gifts import build_result
from native_mall_catalog import MallCatalog
from native_bag_expansion import bag_row
from xinfa_items import book_rules,quote_learn_item
from static import test_phase114_batch as common
from static import test_phase116_batch as equipment
from static import test_phase117_batch as previous
from static import test_phase118_batch as last
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
import serialized_appearance_catalog as serialized

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
@cache
def resources():return json.loads((OUT/'phase119_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_all15_parent_levels_batch_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_all_weight_interval_ends_rounds_and_probability_boundaries=previous.BatchRules.test_all_random_weight_ends_and_probability_boundaries
    def test_all_original_branches_both_flags_and_each_wallet_capacity(self):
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
                self.assertGreater(credit,0)
                for over in (0,1):
                    m,g,_=self.connect(tid,label=f'cap-{tid}-{currency}-{over}')
                    draft=deepcopy(m.store.state);draft.wallets[currency]=cap-credit+over
                    m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                    g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:
                        self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((code,m.store.state.wallets[currency]),(0,cap))

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_all17_sources_both_flags_full_state_atomic_retry_hot_cold(self):
        b=self.baseline;self.baseline=dict(b,cached_source_ids=b['candidate_ids'])
        common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold(self)

    def test_exact17_definitions15_pending_removed124_original_records3987_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4004,2455))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual((len(b['original_rows']),len(b['original_pools'])),(124,12))
        for key,rule in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],rule,key)
        for key,digest in b['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        for key,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233)
            self.assertFalse(any(v['policy'][k]for k in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')),key)
        for tid in b['candidate_ids']:
            r=b['original_rows'][str(tid)]['row'];self.assertFalse(any(r['nGCDGroupIDArray'])or any(r['fGCDLengthArray']),tid)

    def test_original_source_compilers_reject_unknown_calls_conditions_and_controls(self):
        b=self.baseline;rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        pol={k:v['policy']for k,v in b['original_rows'].items()};bindings={int(k):v['binding']for k,v in pol.items()}
        limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits)
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    if tid==2500005:compile_xiuwei(dict(row,**change),self.mall_catalog.items,bindings,json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())['tables']['xiuwei_limits'])
                    elif tid==1001658:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
                    else:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools={int(k):v for k,v in b['original_pools'].items()})
        for key in ('182447','2100208','2400150','2490114','2490548','1000666','20271048'):self.assertIn(key,self.rules['unsupported'])

    def test_original24_books18_combat_rows_bag_and_three_appearance_gates(self):
        b=self.baseline;eq=EquipmentCatalog()
        self.assertEqual(len(b['original_books']),24)
        for key,row in b['original_books'].items():self.assertEqual(book_rules()[int(key)],row)
        for key,row in b['original_combat_items'].items():self.assertEqual(eq.row(int(key)),row)
        self.assertEqual(bag_row(9554009),b['original_bag']);self.assertEqual(b['original_bag']['capacity'],18)
        current=eq._items|eq._legacy_items
        self.assertEqual(set(current)-set(b['existing_equipment_sha256']),set(map(str,b['original_equipment_ids'])))
        for key,value in b['existing_equipment_sha256'].items():self.assertEqual(sha256(json.dumps(current[key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for tid in b['original_equipment_ids']:
            row=eq.row(tid);original=b['original_rows'][str(tid)]['row']
            self.assertEqual((row['positions'],row['binding'],row['sex_demand']),(original['szPositionArray'],original['enumBinding'],original['enumSexDemandArray']))
            self.assertEqual(row['avatars'],{'avatar_'+v:original['szAvatar3D_'+v]for v in ('b','c','d','z')})
            for sex in (1,2,3):
                for container in (1,8):
                    for slot in row['positions']:eq.require_eligible(tid,slot,level=160,career=5,sex=sex,container=container)
            with self.assertRaises(ValueError):eq.require_eligible(tid,0,level=160,career=5,sex=1,container=1)
        read=Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==serialized.LEGACY_REWARD_SOURCE else read(p)):
            with self.assertRaisesRegex(ValueError,'Serialized appearance resource changed'):EquipmentCatalog()

    def test_new_xiuwei_default_max999_batch_exact50ms_and_money19_full38_wire(self):
        from money_protocol import build_money_sync
        for tid,currency,amount,offset in ((2500005,'xiuwei',20000,None),(1001658,'langwen_smelt_points',20,172)):
            rule=self.rules['items'][str(tid)]
            for flags in (0,1):
                for batch in sorted({0,1,rule['batch_max']}):
                    n=batch or 1;m,g,_=self.connect(tid,flags=flags,count=n,label=f'currency-{tid}-{flags}-{batch}')
                    m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
                    before=deepcopy(m.store.state);raw=request(batch=batch,slot=7,actor=m.actor,indices=(),amounts=())
                    expected=common.expected_gift(m,g,rule,before.items[0],raw,n,[],rule['wallet_grants'])
                    wire=bytearray(m.money())
                    if offset is not None:struct.pack_into('>Q',wire,offset,before.wallets.get(currency,0)+amount*n)
                    replies=g.handle_request(0x3e80,raw);self.assertEqual(result(replies),0,self.events[-3:]);self.assertEqual(m.store.state,expected)
                    if offset is not None:self.assertIn(bytes(wire),replies)
                    else:self.assertEqual([struct.unpack_from('>Q',p,12)[0]for p in replies if int.from_bytes(p[4:8],'big')==0xd39],[before.wallets.get(currency,0)+n*amount])
            m,g,_=self.connect(tid,count=2,label=f'currency-cd-{tid}');self.mono[0]=100
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=());cd=rule['cooldown_ms']/1000
            self.mono[0]=100+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100+cd;self.assertEqual(result(g.handle_request(0x3e80,raw)),0)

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
    material=previous.BatchSessions.material
    gem=common.BatchSessions.gem
    cv=common.BatchSessions.cv
    move=equipment.BatchSessions.move
    move_raw=equipment.BatchSessions.move_raw

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def source(self,f,s,m,tid,flags,**kw):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1190000000+f.tick:032x}')
        return self.gift(f,s,m,tid,**kw)

    def test_actual18_combat_rewards_both_flags_pve_pvp_rings_and_materials(self):
        seen=set();eq=EquipmentCatalog()
        for flags in (0,1):
            for parent in (1000824,1000825):
                f,s,m,_=self.make_fixture();history=[self.source(f,s,m,parent,flags)];moves=[]
                for item in [i for i in m.store.state.items if isinstance(i,EquipmentItem)]:
                    seen.add(item.template_id);slots=eq.positions(item.template_id)
                    slot=slots[1]if len(slots)>1 and flags else slots[0];container=8
                    if not flags:
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        rejected=self.move_raw(f,(item.container,item.position),(1,slot))
                        self.assertLess(result(s.handle_request(0x3e80,rejected)),0);self.unchanged(m,before,saved)
                    item,receipt=self.move(f,s,m,item,(container,slot));moves.append(receipt)
                    self.assertEqual((item.expire_time,item.expire_duration),(0,0))
                    free=next(n for n in range(m.store.state.bag_slots)if n not in {i.position for i in m.store.state.items})
                    _,receipt=self.move(f,s,m,item,(2,free));moves.append(receipt)
                for tid in (10701007,10702007,10703007,10701008,10702008,10703008):
                    if self.stock(m,tid):
                        for action in ('jinggong','zhuomo'):self.material(f,s,m,next(i for i in m.store.state.items if i.template_id==tid),action)
                s,m=self.cold(f,s,m);self.replay(s,m,history);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                for nonce,raw in moves:
                    old=copy(s.cultivation);old.nonce=nonce;self.assertEqual(result(old.handle_request(0x3e80,raw)),0)
                self.unchanged(m,before,saved);s.close()
        self.assertEqual(seen,set(map(int,self.baseline['original_combat_items'])))

    def test_actual_three_permanent_appearances_all_slots_pages_both_flags(self):
        eq=EquipmentCatalog();seen=set()
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[]
            for parent in (1000509,1000514,2400153):
                history.append(self.source(f,s,m,parent,flags))
                tid=next(g['template_id']for g in common.plan(self.rules['items'][str(parent)])[0]if g['template_id']in self.baseline['original_equipment_ids'])
                item=next(i for i in m.store.state.items if i.template_id==tid);seen.add(tid)
                for slot in eq.positions(tid):
                    for container in (1,8):
                        item,_=self.move(f,s,m,item,(container,slot));free=next(n for n in range(32)if n not in {i.position for i in m.store.state.items})
                        item,_=self.move(f,s,m,item,(2,free));self.assertEqual((item.expire_time,item.expire_duration),(0,0))
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()
        self.assertEqual(seen,set(self.baseline['original_equipment_ids']))

    def learn(self,f,s,m,item,*,failure=False):
        self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        plan=quote_learn_item(f.role,before.cultivation['xinfa'],item.template_id);expected.cultivation['xinfa']=plan['progress']
        expected.items.remove(item)
        if item.count>1:expected.items.append(replace(item,count=item.count-1))
        command=dict(action='learn_book',template_id=item.template_id,guid=item.guid,callback=99)
        reply=[plan['response'],build_used(item.template_id,1,item.flags&1),build_result(3,0,item.template_id,99)]
        expected.cultivation_history['cv_'+sha256(s.cultivation.nonce.encode()+b'\0xinfa\0'+raw).hexdigest()]=dict(system='xinfa',command=command,response=[p.hex()for p in reply])
        _,expected.powers=s.prepare_identity_profile(expected)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase119 book'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        replies=s.handle_request(0x3e80,raw);self.assertEqual(result(replies),0,f.case.events[-3:]);self.assertTrue(all(p in replies for p in reply))
        self.assertEqual(m.store.state,expected);saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,expected,saved)
        return s.cultivation.nonce,raw

    def test_both_original_book_pools_all24_actual_books_learning_duplicate_and_cold(self):
        for flags in (0,1):
            for parent in (1000880,1000919):
                f,s,m,_=self.make_fixture();history=[];learned=[];seen=set()
                rule=self.rules['items'][str(parent)];choices=[]
                for pi,pool in enumerate(rule['cached_pools']):
                    for gi,group in enumerate(pool['groups']):
                        for ci,choice in enumerate(group['choices']):
                            for grant in choice['grants']:
                                if str(grant['template_id'])in self.baseline['original_books']:choices.append((pi,gi,ci,grant['template_id']))
                self.assertEqual(len(choices),24)
                for pi,gi,ci,tid in choices:
                    history.append(self.source(f,s,m,parent,flags,selected=(pi,gi),index=ci))
                    item=next(i for i in m.store.state.items if i.template_id==tid)
                    learned.append(self.learn(f,s,m,item,failure=ci==0));seen.add(book_rules()[tid]['xinfa_id'])
                self.assertEqual({v['id']for v in m.store.state.cultivation['xinfa']['bag'].values()},seen)
                pi,gi,ci,tid=choices[0];history.append(self.source(f,s,m,parent,flags,selected=(pi,gi),index=ci))
                item=next(i for i in m.store.state.items if i.template_id==tid);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
                s,m=self.cold(f,s,m);self.replay(s,m,history);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                for nonce,raw in learned:
                    old=copy(s.cultivation);old.nonce=nonce;self.assertEqual(result(old.handle_request(0x3e80,raw)),0)
                self.unchanged(m,before,saved);s.close()

    def bag_move(self,f,s,m,item,*,install,right_click):
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        if install:
            self.assertEqual((before.bag_slots,before.installed_bags),(32,[]));expected.items.remove(item)
            expected.installed_bags.append(replace(item,container=3,position=0));destination=(3,0);expected.bag_slots=50
            expected.items=[replace(i,position=i.position+18)if i.position>=32 else i for i in expected.items]
        else:
            expected.installed_bags.remove(item);expected.bag_slots=32
            expected.items=[replace(i,position=i.position-18)if i.position>=50 else i for i in expected.items]
            position=next(p for p in range(32)if p not in {i.position for i in expected.items});destination=(2,position);expected.items.append(replace(item,container=2,position=position))
        if right_click:
            f.tick+=1;raw=request(tick=f.tick,slot=item.position,container=item.container,actor=f.actor,indices=(),amounts=());action=3
        else:raw=self.packet(f,0x3e80,struct.pack('>BBHBHHi',1,item.container,item.position,*destination,0,110));action=1
        callback=99 if right_click else 110;token='bag.'+s.bag_expansion.nonce+'.'+sha256(raw).hexdigest()
        expected.bag_expansion_history[token]=dict(action=action,template_id=9554009,guid=item.guid,callback=callback)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase119 bag'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        replies=s.handle_request(0x3e80,raw);self.assertEqual(result(replies),0);self.assertEqual(m.store.state,expected)
        capacities,=[p for p in replies if int.from_bytes(p[4:8],'big')==0x6f5];self.assertEqual(struct.unpack_from('>ii',capacities,20),(expected.bag_slots+300,8))
        saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,expected,saved)
        return s.bag_expansion.nonce,raw

    def test_actual18_slot_bag_install_remove_both_paths_rollback_guid_and_cold(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[self.source(f,s,m,1000506,flags)]
            item=next(i for i in m.store.state.items if i.template_id==9554009)
            install=self.bag_move(f,s,m,item,install=True,right_click=not flags);s,m=self.cold(f,s,m)
            installed,=m.store.state.installed_bags;self.assertEqual(installed.guid,item.guid)
            remove=self.bag_move(f,s,m,installed,install=False,right_click=not flags);s,m=self.cold(f,s,m);self.replay(s,m,history)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for nonce,raw in (install,remove):
                old=copy(s.bag_expansion);old.nonce=nonce;self.assertEqual(result(old.handle_request(0x3e80,raw)),0)
            self.unchanged(m,before,saved);s.close()

    def test_pooled_pill_rewards_and_qinglong_children_all_four_choices(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[self.source(f,s,m,t,flags)for t in (1000830,1000901)]
            self.assertEqual(self.stock(m,2500005),10);history.append(self.gift(f,s,m,2500005,count=10,failure=True));self.assertEqual(m.store.state.wallets['xiuwei'],200000)
            for item in [i for i in m.store.state.items if 110101<=i.template_id<=131203]:self.gem(f,s,m,item,failure=False)
            for index in range(4):
                history.append(self.source(f,s,m,2220161,flags,selected=(0,0),index=index))
                history.append(self.gift(f,s,m,1001658,failure=index==0));history.append(self.gift(f,s,m,150020,count=2))
                child=self.rules['items']['2220161']['cached_pools'][0]['groups'][0]['choices'][index]['grants'][0]['template_id']
                if child in (2490344,2490345):history.append(self.gift(f,s,m,child,failure=True))
            self.assertEqual(m.store.state.wallets['langwen_smelt_points'],80)
            self.assertEqual((self.stock(m,2490095),self.stock(m,2490335)),(10,10))
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()

if __name__=='__main__':unittest.main()
