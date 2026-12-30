from collections import Counter
from copy import copy,deepcopy
from dataclasses import asdict,replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock,call,patch

from achievement_events import record_changes,record_child_skill
from gift_catalog import load_catalog
from gift_cached_random_rules import compile_cached,draw_cached
from gift_decoded_cached_rules import compile_pool
from gm_core import execute
from native_items import EquipmentItem,build_update
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from native_equipment_catalog import EquipmentCatalog,catalog as equipment_catalog
from native_item_lifetime import activate,initial_fields
from fashion_protocol import build_set_wire,decode_set_wire
from fashion_dye_protocol import EMPTY_DYE
from role_fashion_projection import project_role_fashion
from static import test_phase114_batch as common
from static import test_phase115_batch as previous
from static import test_phase111_victory_charm as physical
from static import test_phase112_lotus_bundle as lotus
from static import test_phase88_tiger_rebate_bundles as shenbing
from static import test_phase76_exchange_supply_bundles as runes
from static import test_phase73_child_golden_bundles as children
from static import test_phase99_affix_fashion_bundles as affixes
from static import test_campaign_coin_exchange as exchange
from static.test_native_market import error as market_error
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
import native_equipment
import equipment_protocol
import native_langwen
import serialized_appearance_catalog as serialized

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE=OUT/'phase116_batch_baseline_20261203.json'

@cache
def resources():return json.loads(BASELINE.read_bytes()),load_catalog(),MallCatalog()


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_all12_sources_both_flags_full_state_rollback_retry_hot_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_all12_source_levels_batch_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources()
        cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])

    def test_exact12_definitions_97_original_records_and_all3902_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3914,2543))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual(len(b['candidate_ids']),12)
        self.assertEqual(len(b['original_rows']),97)
        for key,rule in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],rule,key)
        for key,value in b['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertTrue(all(len(v['row'])==233 for v in b['original_rows'].values()))

    def test_all_weight_interval_ends_and_exact_probability_hit_miss_boundaries(self):
        checks=0
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge)
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1) for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(n) for n in sizes]);checks+=1
                    n,d=group['probability']['numerator'],group['probability']['denominator']
                    if n<d:
                        for hit,ticket in [(True,0),(True,n-1),(False,n),(False,d-1)]:
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),hit=hit)
                            position=next(i for i,size in enumerate(sizes) if size==d);tickets[position]=ticket
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1) for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(v) for v in sizes]);checks+=1
        self.assertGreater(checks,120)

    def test_every_source_branch_both_flags_full_state_and_separate_wallet_caps(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for flags in (0,1):
                            mall,gifts,_=self.connect(tid,flags=flags,label=f'branch-{tid}-{pi}-{gi}-{ci}-{flags}')
                            raw=request(slot=7,actor=mall.actor,indices=(),amounts=())
                            grants,wallets,tickets,sizes,_=common.plan(rule,selected=(pi,gi),index=ci)
                            expected=common.expected_gift(mall,gifts,rule,mall.store.state.items[0],raw,1,grants,wallets)
                            gifts.randbelow=Mock(side_effect=tickets)
                            self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0,self.events[-2:])
                            self.assertEqual(mall.store.state,expected)
                            self.assertEqual(gifts.randbelow.call_args_list,[call(n) for n in sizes])
            for grant in rule.get('wallet_grants',[]):
                currency,credit=grant['currency'],grant['count']
                cap=next(c['maximum'] for c in rule['wallet_capacity_checks'] if c['currency']==currency)
                for over in (0,1):
                    mall,gifts,_=self.connect(tid,label=f'cap-{tid}-{currency}-{over}')
                    draft=deepcopy(mall.store.state);draft.wallets[currency]=cap-credit+over
                    mall.store._commit(draft);mall._restore();saved=mall.store.path.read_bytes()
                    _,_,tickets,_,_=common.plan(rule);gifts.randbelow=Mock(side_effect=tickets)
                    code=result(gifts.handle_request(0x3e80,request(slot=7,actor=mall.actor,indices=(),amounts=())))
                    if over:
                        self.assertLess(code,0);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((code,mall.store.state.wallets[currency]),(0,cap))

    def test_strict_original_scripts_pool_controls_and_unrelated_rejections(self):
        b=self.baseline;pol={k:v['policy'] for k,v in b['original_rows'].items()}
        rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]))
        decoded={int(k):v for k,v in b['original_pools'].items()}
        for tid in b['candidate_ids']:
            if tid==2490834:continue
            row=rows[str(tid)]
            for change in (dict(condition='return IsVIP()'),dict(other_effect=row['other_effect']+';UnknownCall()')):
                with self.assertRaises(ValueError):compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=decoded)
        for pool in decoded.values():
            changed=deepcopy(pool);changed['is_limitplay']=4
            with self.assertRaises(ValueError):compile_pool(changed,self.mall_catalog.items,pol)
        for key in ('182447','2100208','2400150','2490114','2490548'):self.assertIn(key,self.rules['unsupported'])

    def test_six_equipment_only_additions_exact_sex_slots_lifetimes_and_hash_guards(self):
        current=EquipmentCatalog();load=serialized.load_items
        sources={serialized.REWARD_GIFT_TIMED_SOURCE,serialized.FEEDBACK_GIFT_SOURCE}
        with patch.object(serialized,'load_items',side_effect=lambda source,sha,**kw:{} if source in sources else load(source,sha,**kw)):
            prior=EquipmentCatalog()
        ids=set(map(str,[6003994,6004994,6005994,6008994,6032045,6032046]))
        self.assertEqual(current._items,prior._items)
        self.assertEqual(set(current._legacy_items)-set(prior._legacy_items),ids)
        for key,row in prior._legacy_items.items():self.assertEqual(current._legacy_items[key],row,key)
        for key in ids:
            row=current.row(int(key));original=self.baseline['original_rows'][key]['row']
            self.assertEqual((row['positions'],row['expire_type'],row['expire_duration'],row['sex_demand']),
                             (original['szPositionArray'],original['enumExpireType'],original['nExpireDuration'],original['enumSexDemandArray']))
            self.assertEqual(initial_fields(int(key),1000),(0,604800) if key in self.baseline['original_equipment'] else (0,0))
            for sex in (1,2,3):
                for container in (1,8):
                    if sex in row['sex_demand']:current.require_eligible(int(key),row['positions'][0],level=160,career=5,sex=sex,container=container)
                    else:
                        with self.assertRaises(ValueError):current.require_eligible(int(key),18,level=160,career=5,sex=sex,container=container)
        read=Path.read_bytes
        for source in sources:
            with patch.object(Path,'read_bytes',lambda p:b'{}' if p==source else read(p)):
                with self.assertRaisesRegex(ValueError,'Serialized appearance resource changed'):EquipmentCatalog()


class BatchSessions(unittest.TestCase):
    make_fixture=previous.BatchSessions.make_fixture
    enter=previous.BatchSessions.enter
    packet=previous.BatchSessions.packet
    cold=previous.BatchSessions.cold
    advance=previous.BatchSessions.advance
    unchanged=previous.BatchSessions.unchanged
    replay=previous.BatchSessions.replay
    material=previous.BatchSessions.material
    dose=previous.BatchSessions.dose
    use_raw=previous.BatchSessions.use_raw
    use_request=lotus.LotusSessions.use_request
    use_token=lotus.LotusSessions.use_token
    recover_receipt=lotus.LotusSessions.recover_receipt
    transact=runes.ExchangeSupplySessions.transact
    shenbing=shenbing.TigerRebateSessions.shenbing
    skill_error=children.ChildGoldenBundleSessions.skill_error
    skill_raw=children.ChildGoldenBundleSessions.skill_raw
    consume=children.ChildGoldenBundleSessions.consume
    affix_plan=affixes.AffixFashionSessions.affix_plan
    assert_plan=affixes.AffixFashionSessions.assert_plan
    ack=affixes.AffixFashionSessions.ack
    error=affixes.AffixFashionSessions.error
    draw=affixes.AffixFashionSessions.draw
    confirm=affixes.AffixFashionSessions.confirm
    replay_affix=affixes.AffixFashionSessions.replay_affix
    move_raw=physical.VictorySessions.move_raw

    @classmethod
    def setUpClass(cls):
        cls.baseline,cls.rules,cls.mall_catalog=resources()
        old=json.loads((OUT/'phase99_affix_fashion_bundles_baseline_20261202.json').read_bytes())
        cls.baseline=dict(cls.baseline,original_affix_zero_ticket_target=old['original_affix_zero_ticket_target'])

    def source(self,f,s,m,tid,flags,**kwargs):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1160000000+f.tick:032x}')
        return self.gift(f,s,m,tid,**kwargs)

    def gift(self,f,s,m,tid,*,count=1,selected=None,index=0,choice=None,hit=True,failure=False):
        item=next(i for i in m.store.state.items if i.template_id==tid);rule=self.rules['items'][str(tid)]
        self.advance(f);f.tick+=1
        raw=request(tick=f.tick,slot=item.position,batch=count,actor=f.actor,
                    indices=() if choice is None else (choice,),amounts=() if choice is None else (count,))
        grants,wallets,tickets,sizes,_=common.plan(dict(rule,grants=rule.get('grants',[])),selected=selected,index=index,hit=hit)
        if rule.get('mode')=='native_gender':grants=rule['gender_grants'][int.from_bytes(bytes.fromhex(f.role['model'])[:4],'big')]
        if choice is not None:grants=rule['choices'][choice]['grants']
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        expected=common.expected_gift(m,s.gifts,rule,item,raw,count,grants,wallets)
        if 'child_skill' in rule:
            expected.children['skills']['entries'].append([rule['child_skill'],0,0])
            expected.children['skills']['collect_value']+=rule['child_skill_collection']
            record_child_skill(expected,rule['child_skill']);record_changes(before,expected,m.store)
            _,expected.powers=s.prepare_identity_profile(expected)
        if failure:
            with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)):
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase116 gift')) as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        rng=Mock(side_effect=tickets)
        with patch.object(s.gifts,'randbelow',rng):self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:])
        self.assertEqual(rng.call_args_list,[call(n) for n in sizes]);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('phase116 replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,expected,saved)
        return s.gifts.nonce,raw

    def move(self,f,s,m,item,destination):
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
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase116 wear')) as failed:
            with self.assertRaises(OSError):s.handle_request(0x3e80,raw)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(0x3e80,raw);self.unchanged(m,expected,saved)
        return target,(s.cultivation.nonce,raw)

    def test_two_actual_eagle_sources_both_flags_wear_unwear_cold_and_seven_day_expiry(self):
        for tid in (1000610,1000917):
            for flags in (0,1):
                f,s,m,_=self.make_fixture();history=[self.source(f,s,m,tid,flags),self.gift(f,s,m,1000591)]
                history.append(self.gift(f,s,m,40102152,count=10));moves=[]
                for item in [i for i in m.store.state.items if isinstance(i,EquipmentItem)]:
                    self.assertEqual((item.expire_time,item.expire_duration),(0,604800))
                    slot=equipment_catalog().positions(item.template_id)[0]
                    worn,receipt=self.move(f,s,m,item,(1,slot));moves.append(receipt)
                    self.assertEqual((worn.expire_time,worn.expire_duration),(int(f.wall[0])+604800,0))
                first=next(i for i in m.store.state.equipped if str(i.template_id) in self.baseline['original_equipment']);deadline=first.expire_time
                free=next(n for n in range(32) if n not in {i.position for i in m.store.state.items})
                item,receipt=self.move(f,s,m,first,(2,free));moves.append(receipt)
                self.advance(f,10);item,receipt=self.move(f,s,m,item,(8,first.position));moves.append(receipt)
                self.assertEqual(item.expire_time,deadline)
                s,m=self.cold(f,s,m);self.replay(s,m,history)
                self.advance(f,deadline-f.wall[0]-1);self.assertEqual(s.cultivation.expire_items(),[])
                self.advance(f,1);before=deepcopy(m.store.state)
                expired={i.guid for i in before.equipped if i.expire_time==deadline}
                self.assertTrue(s.cultivation.expire_items())
                self.assertFalse(expired & {i.guid for i in (*m.store.state.items,*m.store.state.equipped)})
                projected=project_role_fashion(m.store.state,now=f.wall[0])['equipment']
                for key,row in self.baseline['original_equipment'].items():self.assertNotEqual(projected[row['positions'][0]],int(key))
                self.assertEqual(m.store.state.wallets,before.wallets);s.close()

    def test_feedback_actual_rare_outfits_three_bodies_two_flags_and_recovery_medicines(self):
        for gender in range(3):
            for flags in (0,1):
                f,s,m,_=self.make_fixture();s.close()
                f.role['model']=(struct.pack('>I',gender)+bytes.fromhex(f.role['model'])[4:]).hex();s,m=self.enter(f)
                history=[self.source(f,s,m,1000850,flags),self.gift(f,s,m,1000849),self.gift(f,s,m,150200,count=5)]
                tid=6032046 if gender==0 else 6032045;item=next(i for i in m.store.state.items if i.template_id==tid)
                for container in (1,8):
                    item,_=self.move(f,s,m,item,(container,18))
                    self.assertEqual((item.expire_time,item.expire_duration),(0,0))
                    free=next(n for n in range(32) if n not in {i.position for i in m.store.state.items})
                    item,_=self.move(f,s,m,item,(2,free))
                s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[self.source(f,s,m,1000610,flags)]
            for tid in (9554005,9554006):self.dose(f,s,m,tid)
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()

    def test_five_actual_blue_books_both_flags_original_learning_and_cold_receipts(self):
        import child_adoption,child_care
        for flags in (0,1):
            f,s,m,_=self.make_fixture();draft=deepcopy(m.store.state)
            owner=child_adoption.new_child(dict(name='礼包批量验收',nickname='师兄',trend=3,powers=[6,9]),slot=1,rid=0x100000020116,now=int(f.wall[0]),career=5)
            draft.children['children']=[owner];child_care.settle(draft.children,int(f.wall[0]))
            m.store._commit(draft);m._restore();history=[]
            for choice in range(5):
                history.append(self.source(f,s,m,1090141,flags,selected=(0,0),index=choice))
                history.append(self.gift(f,s,m,1083201+choice,failure=choice==0))
            self.assertEqual([r[0] for r in m.store.state.children['skills']['entries']],list(range(20101,20502,100)))
            s,m=self.cold(f,s,m);self.replay(s,m,history);s.close()

    def path(self,f,s,m,ids,history):
        for tid in ids:history.append(self.gift(f,s,m,tid))

    def stock(self,m,tid):return sum(i.count for i in m.store.state.items if i.template_id==tid)

    def buy(self,f,s,m,shop,shelf):
        from weekly_calendar_events import record
        s.handle_request(0x37de,exchange.request(f.actor,1,shop,sequence=f.tick))
        f.tick+=1;raw=exchange.request(f.actor,2,shop,shelf=shelf,count=1,sequence=f.tick)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        offer,_=s.market.quote(s.market.catalog['shelves'][str(shelf)])
        if offer.currency.startswith('item.'):
            tid=int(offer.currency[5:]);needed=offer.unit_price
            for item in sorted((i for i in before.items if i.template_id==tid),key=lambda i:(not bool(i.flags&1),i.position)):
                take=min(needed,item.count);expected.items.remove(item)
                if item.count>take:expected.items.append(replace(item,count=item.count-take))
                needed-=take
                if not needed:break
            self.assertEqual(needed,0)
        else:expected.wallets[offer.currency]-=offer.unit_price
        m.store._deliver(expected,offer,1)
        expected.receipts['market:'+s.market.nonce+':'+sha256(raw).hexdigest()]=dict(lines=[dict(asdict(offer),quantity=1)])
        record(expected,7094,1,f.role['level'],f.wall[0]);record_changes(before,expected,m.store)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase116 market')) as failed:
            with self.assertRaises(OSError):s.handle_request(0x37de,raw)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(market_error(s.handle_request(0x37de,raw)),0);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(0x37de,raw);self.unchanged(m,expected,saved)
        return s.market.nonce,shop,raw,offer.template_id

    def dye(self,f,s,m,tid):
        gender=int.from_bytes(bytes.fromhex(f.role['model'])[:4],'big');row=self.baseline['dye_consumers'][f'{tid}.{gender}']
        fid=row['fashion_id'];wire=bytes.fromhex(row['wire']);slot=17 if tid==2490689 else 0
        raw=self.packet(f,0x48a,struct.pack('>BiiiBB',5,1,fid,0,0,1)+wire+struct.pack('>i',f.tick+1))
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before);needed=row['count']
        for item in sorted((i for i in before.items if i.template_id==tid),key=lambda i:(not bool(i.flags&1),i.position)):
            take=min(needed,item.count);expected.items.remove(item)
            if item.count>take:expected.items.append(replace(item,count=item.count-take))
            needed-=take
            if not needed:break
        self.assertEqual(needed,0)
        record=dict(flag=1,current=wire.hex(),saved=[wire.hex(),*([None]*15)],history={sha256(raw).hexdigest():int.from_bytes(raw[-4:],'big')})
        expected.fashion_dyes[fid]=record
        outfit=bytearray.fromhex(expected.fashion_sets[1]);name=decode_set_wire(outfit)['name']
        struct.pack_into('>i',outfit,145+len(name)+4*slot,1);expected.fashion_sets[1]=outfit.hex()
        record_changes(before,expected,m.store)
        def code(packets):
            p,=[p for p in packets if int.from_bytes(p[4:8],'big')==0x48b and p[16]==5]
            return struct.unpack_from('>i',p,12)[0]
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase116 dye')) as failed:self.assertLess(code(s.handle_request(0x48a,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(code(s.handle_request(0x48a,raw)),0);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();self.assertEqual(code(s.handle_request(0x48a,raw)),0);self.unchanged(m,expected,saved)
        return raw

    def test_all_mixed_sources_pooled_materials_dyes_purple_exchange_child_pages_family_and_refine(self):
        import child_adoption,child_care
        from affix_catalog import resources as affix_resources
        for flags in (0,1):
            f,s,m,_=self.make_fixture(family=True)
            # 已有发型、衣服、师妹及已学心法、白卡是消费前置，不是礼包所得。
            execute(m,dict(action='grant',template_id=500010020,count=1,bound=0),'116c'*8)
            draft=deepcopy(m.store.state);draft.fashion_owned.update({350:0,4047:0})
            outfit=[0]*35;outfit[0]=350;outfit[17]=4047;draft.fashion_sets={1:build_set_wire(outfit).hex()};draft.fashion_active=1
            owner=child_adoption.new_child(dict(name='礼包残页验收',nickname='师兄',trend=3,powers=[6,9]),slot=1,rid=0x100000020117,now=int(f.wall[0]),career=5)
            draft.children['children']=[owner];child_care.settle(draft.children,int(f.wall[0]))
            for i,skill in enumerate(children.SKILLS[:4]):
                draft.children['skills']['entries'].append([skill,0,0])
                draft.children['skills']['collect_value']+=self.rules['items'][str(1083401+i)]['child_skill_collection']
            _,draft.powers=s.prepare_identity_profile(draft);m.store._commit(draft);m._restore()
            history=[];cv=[];shops=[];dyes=[]
            for _ in range(10):
                history.append(self.source(f,s,m,1001614,flags))
                self.path(f,s,m,[2490756,2490698],history)
            self.assertEqual(self.stock(m,2490689),10)
            dyes.append(self.dye(f,s,m,2490689));self.assertEqual(self.stock(m,2490689),0)
            for index in range(3):
                history.append(self.source(f,s,m,1001614,flags,selected=(0,0),index=3))
                history.append(self.gift(f,s,m,2490757,selected=(0,0),index=index))
                history.append(self.gift(f,s,m,1410012+index))
            self.shenbing(f,s,m,dict(action='activate_shenbing',value=13))
            self.assertTrue(all(self.stock(m,t)==0 for t in (1081301,1081302,1081303)))
            history.append(self.source(f,s,m,1801060,flags));self.path(f,s,m,[2490399],history)
            self.assertEqual(self.stock(m,2490154),10);dyes.append(self.dye(f,s,m,2490154))
            history.append(self.source(f,s,m,2490638,flags,selected=(0,0),index=1));self.path(f,s,m,[2490345,1000928],history)
            shops.append(self.buy(f,s,m,4127,16403));card=next(i for i in m.store.state.items if i.template_id==shops[-1][3])
            definition=affix_resources()['items'][str(card.template_id)];equip=definition['AllowEquipPosArray'][0];slot=definition['AllowPosArray'][0]
            raw=self.transact(f,s,m,'affix',dict(action='load',bag=2,position=card.position,equip=equip,slot=slot),0x45dd,struct.pack('>4i',2,card.position,equip,slot),failure=True)
            cv.append((s.cultivation.nonce,0x45dd,raw))
            history.append(self.source(f,s,m,2220174,flags));self.path(f,s,m,[2220171,1090153,1083005],history)
            history.append(self.source(f,s,m,2220179,flags,selected=(0,0),index=1));self.path(f,s,m,[2220172,1090170,1083008],history)
            history.append(self.source(f,s,m,2220179,flags,selected=(0,0),index=6));self.path(f,s,m,[2460138,1083009],history)
            history.append(self.source(f,s,m,2490834,flags));history.append(self.gift(f,s,m,2490835,selected=(0,0),index=1))
            self.path(f,s,m,[2490839,1090169,1083007,2490543],history)
            history.append(self.source(f,s,m,2490861,flags,selected=(0,0),index=4));self.path(f,s,m,[2490840,1090153,1083005],history)
            for tid in (10701024,10701025,10701027,10701028):
                for action in ('jinggong','zhuomo'):
                    item=next(i for i in m.store.state.items if i.template_id==tid);cv.append(self.material(f,s,m,item,action))
            item=next(i for i in m.store.state.items if i.template_id==150020)
            history.append(self.gift(f,s,m,150020,count=item.count))
            skills=[]
            for skill in children.SKILLS[:4]:skills.append(self.consume(f,s,m,skill))
            self.advance(f);token=next(i for i in m.store.state.items if i.template_id==3000008)
            family=(s.session_nonce,self.use_token(f,s,m,token,token.count,failure=True))
            pending,draw,_=self.draw(f,s,m,failure=True);confirm=self.confirm(f,s,m,pending,failure=True)
            shops.append(self.buy(f,s,m,4226,11068));rune=next(i for i in m.store.state.items if i.template_id==shops[-1][3]);cv.extend(self.rune(f,s,m,rune))
            s,m=self.cold(f,s,m);self.replay(s,m,history);self.replay_affix(s,m,[draw,confirm]);self.recover_receipt(f,s,m,*family)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for mid,raw in skills:self.assertEqual(self.skill_error(s.handle_request(mid,raw),mid),0)
            for nonce,mid,raw in cv:
                old=copy(s.cultivation);old.nonce=nonce;old.handle_request(mid,raw)
            for nonce,shop,raw,_ in shops:
                old=copy(s.market);old.nonce=nonce;old.opened={shop};self.assertEqual(market_error(old.handle_request(0x37de,raw)),0)
            for raw in dyes:s.handle_request(0x48a,raw)
            self.unchanged(m,before,saved);s.close()

    def rune(self,f,s,m,item):
        resources=native_langwen.catalog();row=resources['items'][item.template_id]
        kind=str(resources['groups'][int(row['nGroupId'])]['nTypeId'])
        slot,position=next(k for k,r in resources['sockets'].items() if kind in r['nAllowLangwenTypeId'].split(';') and f.role['level']>=int(r['nUnlockLevel']))
        receipts=[]
        if position not in dict(m.store.state.cultivation['longzhu']['slots'][slot].get('langwen',[])):
            raw=self.transact(f,s,m,'longzhu',dict(action='langwen_unlock',slot=slot,position=position),0x4356,struct.pack('>ii',slot,position))
            receipts.append((s.cultivation.nonce,0x4356,raw))
        for operation in (0,1):
            commands=[dict(type=operation,slot=slot,position=position,id=item.template_id,source_id=0)]
            costs=[] if operation else [dict(position=item.position,count=1,in_bag=1)]
            body=struct.pack('>i5ii',1,operation,slot,position,item.template_id,0,len(costs))
            if costs:body+=struct.pack('>iiB',item.position,1,1)
            raw=self.transact(f,s,m,'longzhu',dict(action='langwen_operation',operations=commands,costs=costs),0x4358,body,failure=not operation)
            receipts.append((s.cultivation.nonce,0x4358,raw))
            self.assertEqual(native_langwen.base_attribute_ids(m.store.state.cultivation['longzhu']),[] if operation else [int(row['nAttribId'])])
        return receipts

    def test_actual_gold_six_selects_three_chaos_outcomes_mount_unmount_and_cold(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[];cv=[];seen=set()
            for choice in range(6):
                history.append(self.source(f,s,m,2220174,flags,selected=(0,0),index=3))
                history.append(self.gift(f,s,m,1801191,choice=choice,failure=choice==0))
                tid=self.rules['items']['1801191']['choices'][choice]['grants'][0]['template_id']
                item=next(i for i in m.store.state.items if i.template_id==tid);cv.extend(self.rune(f,s,m,item));seen.add(tid)
            for choice in range(3):
                history.append(self.source(f,s,m,2220179,flags,selected=(0,0),index=4))
                history.append(self.gift(f,s,m,2220163,selected=(0,0),index=choice))
                box=next(g['template_id'] for g in common.plan(self.rules['items']['2220163'],selected=(0,0),index=choice)[0])
                tid=box
                while tid not in native_langwen.catalog()['items']:
                    history.append(self.gift(f,s,m,tid));tid=self.rules['items'][str(tid)]['grants'][0]['template_id']
                item=next(i for i in m.store.state.items if i.template_id==tid);cv.extend(self.rune(f,s,m,item));seen.add(tid)
            self.assertEqual(len(seen),9);s,m=self.cold(f,s,m);self.replay(s,m,history)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for nonce,mid,raw in cv:
                old=copy(s.cultivation);old.nonce=nonce;old.handle_request(mid,raw)
            self.unchanged(m,before,saved);s.close()

    def test_pooled_actual_twenty_stones_ten_flames_original_upgrade_exchange_and_teji(self):
        import zhenpai_protocol
        for flags in (0,1):
            f,s,m,_=self.make_fixture();history=[]
            # 四个已有炉子仅补齐原特技消耗，不计作礼包奖励。
            execute(m,dict(action='grant',template_id=180904,count=4,bound=1),'116f'*8)
            while self.stock(m,180932)<20:
                history.append(self.source(f,s,m,1001614,flags,selected=(0,0),index=2));self.path(f,s,m,[2490761,1410008],history)
            raw=self.packet(f,0x45eb,struct.pack('>i',0));before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
            needed=20
            for item in [i for i in before.items if i.template_id==180932]:
                take=min(needed,item.count);expected.items.remove(item)
                if item.count>take:expected.items.append(replace(item,count=item.count-take))
                needed-=take
                if not needed:break
            self.assertEqual(needed,0);cost=111000000;bound=min(cost,before.wallets['bound_silver'])
            expected.wallets['bound_silver']-=bound;expected.wallets['silver']-=cost-bound
            expected.cultivation['zhenpai']=dict(slots={'0':dict(group=70500,level=1,cuixing=False)})
            expected.fashion_owned[4517]=0;record_changes(before,expected,m.store)
            token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0zhenpai\0'+raw).hexdigest()
            expected.cultivation_history[token]=dict(system='zhenpai',command=dict(action='upgrade',position=0),response=[zhenpai_protocol.operation('upgrade',0).hex()])
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase116 stone')) as failed:
                self.assertNotIn(zhenpai_protocol.operation('upgrade',0),s.handle_request(0x45eb,raw))
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
            self.assertIn(zhenpai_protocol.operation('upgrade',0),s.handle_request(0x45eb,raw));self.assertEqual(m.store.state,expected)
            cv=[(s.cultivation.nonce,0x45eb,raw)]
            while self.stock(m,180908)<10:
                history.append(self.source(f,s,m,1801060,flags,selected=(0,0),index=2));self.path(f,s,m,[1410009],history)
            shop=self.buy(f,s,m,4108,6419)
            furnace=next(i for i in m.store.state.items if i.template_id==180904);self.assertEqual(furnace.count,5)
            body=struct.pack('>IHBH',4,5,2,furnace.position)
            probe=self.packet(f,0x433a,body);command=s.cultivation.adapters['longzhu'].decode_request(probe,f.actor)
            raw=self.priced_teji(f,s,m,command,body);cv.append((s.cultivation.nonce,0x433a,raw))
            self.assertEqual(m.store.state.cultivation['longzhu']['slots'][4]['teji_id'],27101)
            self.assertEqual(self.stock(m,180904),0);s,m=self.cold(f,s,m);self.replay(s,m,history)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for nonce,mid,raw in cv:
                old=copy(s.cultivation);old.nonce=nonce;old.handle_request(mid,raw)
            old=copy(s.market);old.nonce=shop[0];old.opened={4108};old.handle_request(0x37de,shop[2])
            self.unchanged(m,before,saved);s.close()

    def priced_teji(self,f,s,m,command,body):
        import native_longzhu
        raw=self.packet(f,0x433a,body);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        role=dict(f.role,inventory=[asdict(i) for i in before.items],next_guid=before.next_guid,bag_slots=before.bag_slots)
        plan=native_longzhu.quote(role,before.cultivation['longzhu'],command,f.wall[0]);expected=deepcopy(before)
        expected.cultivation['longzhu']=plan['progress']
        for consume in plan.get('consumes',[]):
            item=next(i for i in expected.items if i.guid==consume['guid']);expected.items.remove(item)
            if item.count>consume['count']:expected.items.append(replace(item,count=item.count-consume['count']))
        for material in plan.get('materials',[]):
            remaining=material['count']
            for item in sorted((i for i in before.items if i.template_id==material['template_id']),key=lambda i:(not bool(i.flags&1),i.position)):
                take=min(remaining,item.count);expected.items.remove(item)
                if item.count>take:expected.items.append(replace(item,count=item.count-take))
                remaining-=take
                if not remaining:break
            self.assertEqual(remaining,0)
        for currency,cost in plan.get('costs',{}).items():
            if currency=='silver_total':
                bound=min(cost,expected.wallets['bound_silver']);expected.wallets['bound_silver']-=bound;expected.wallets['silver']-=cost-bound
            else:expected.wallets[currency]-=cost
        _,expected.powers=s.prepare_identity_profile(expected);record_changes(before,expected,m.store)
        token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0longzhu\0'+raw).hexdigest()
        expected.cultivation_history[token]=dict(system='longzhu',command=command,response=[plan['response'].hex()])
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase116 priced teji')) as failed:self.assertNotIn(plan['response'],s.handle_request(0x433a,raw))
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertIn(plan['response'],s.handle_request(0x433a,raw));self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(0x433a,raw);self.unchanged(m,expected,saved)
        return raw
