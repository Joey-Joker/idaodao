from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,re,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_simple_rules import apply_simple_rules,compile_simple
from native_mall_catalog import MallCatalog
from native_item_lifetime import initial_fields,rules as lifetime_rules
from native_equipment_catalog import EquipmentCatalog
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase119_batch as branches
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
@cache
def resources():return json.loads((OUT/'phase126_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_all68_level_single_batch_bag_capacity_and_exact_cooldown=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_every_cached_choice_both_flags_and_wallet_capacity=branches.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])

    def test_exact31_definitions95_original_rows_and4101_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4169,2299))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual((len(b['candidate_ids']),len(b['original_rows']),len(b['original_pools'])),(68,95,2))
        for key,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],r,key)
        for key,digest in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        for key,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233,key);self.assertFalse(v['policy']['count_limit_id'])
        for key in map(str,b['candidate_ids']):
            row=b['original_rows'][key]['row'];self.assertFalse(any(row['nGCDGroupIDArray']) or any(row['fGCDLengthArray']))


    def test_all_weight_interval_ends_rounds_and_probability_hit_miss(self):
        checks=0
        for rule in self.baseline['expected_rules'].values():
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge)
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
                    n,d=group['probability']['numerator'],group['probability']['denominator']
                    if 0<n<d:
                        for hit,ticket in ((True,0),(True,n-1),(False,n),(False,d-1)):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),hit=hit)
                            tickets[next(i for i,size in enumerate(sizes)if size==d)]=ticket
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(v)for v in sizes])
        self.assertEqual(checks,16)

    def test_original_scripts_unknown_conditions_and_cached_time_controls_rejected(self):
        b=resources()[0];rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        pol={k:v['policy']for k,v in b['original_rows'].items()};bindings={int(k):v['binding']for k,v in pol.items()}
        limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits)
        pools={int(k):v for k,v in b['original_pools'].items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    if tid in b['cached_source_ids']:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools)
                    else:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
        for tid in b['cached_source_ids']:
            row=rows[str(tid)]
            for key in {str(g['template_id'])for g in reward_grants(b['expected_rules'][str(tid)])}&b['timed_lifetimes'].keys():
                for field,value in (('expire_type',2),('expire_duration',1),('expire_type2',3),('expire_duration2',1),('expire_cron_bytes',1),('expire_cron2_bytes',1),('count_limit_id',1)):
                    changed=deepcopy(audit);changed['item_policies'][key][field]=value
                    with self.assertRaisesRegex(ValueError,'cached_reward_lifetime_or_limit'):compile_cached(row,self.mall_catalog.items,changed,decoded_pools=pools)
        for key in ('182447','2100208','2400150','2490114','2490548','20271048'):self.assertIn(key,self.rules['unsupported'])


    def test_all68_both_flags_full_state_failed_save_retry_hot_cold_and_use_clocks(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for flags in (0,1):
                label=f'open-{tid}-{flags}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                grants,wallets,tickets,sizes,_=common.plan(rule);expected=common.expected_gift(m,g,rule,before.items[0],raw,1,grants,wallets)
                with patch.object(g,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase126 gift'))as failed:
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:]);self.assertEqual(m.store.state,expected)
                self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
                for item in m.store.state.items:self.assertEqual((item.expire_time,item.expire_duration),initial_fields(item.template_id,self.wall[0]))
                saved=m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('hot replay redrew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved))
                cold,handler,_=self.connect(tid,flags=flags,label=label);expected.items.sort(key=lambda i:i.position)
                self.assertEqual(cold.store.state,expected)
                with patch.object(handler,'randbelow',side_effect=AssertionError('cold replay redrew')):self.assertEqual(result(handler.handle_request(0x3e80,raw)),0)
                self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(expected,saved))

    def test_original_wallet_calls_and_all38_metadata_both_flags_default_and_single(self):
        from money_protocol import build_money_sync
        kinds={1:'bound_silver',5:'dangjian',13:'shenbing_soul',17:'martial_tokens',21:'villa_shells'}
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            calls=[(int(k),int(n))for k,n in re.findall(r'LuaAddActorMoney\(\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*true\s*)?\)',rule['script'])]
            self.assertEqual(rule['wallet_grants'],[dict(currency=kinds[k],count=n)for k,n in calls])
            for flags in (0,1):
                m,g,_=self.connect(tid,flags=flags,label=f'wire-{tid}-{flags}')
                m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
                wire=bytearray(m.money());grants,wallets,tickets,sizes,_=common.plan(rule)
                for kind,amount in calls:struct.pack_into('>Q',wire,20+kind*8,m.store.state.wallets.get(kinds[kind],0)+amount)
                g.randbelow=Mock(side_effect=tickets)
                replies=g.handle_request(0x3e80,request(slot=7,batch=flags,actor=m.actor,indices=(),amounts=()))
                self.assertEqual(result(replies),0,self.events[-2:]);self.assertIn(bytes(wire),replies)

    def test_new_literal_currency_registration_binding_and_original_limit_guards(self):
        b=self.baseline;rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        pol={k:v['policy']for k,v in b['original_rows'].items()};bindings={int(k):v['binding']for k,v in pol.items()}
        limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
        for kind,value in b['original_wallet_limits'].items():
            actual={struct.unpack_from('<q',bytes.fromhex(row['raw_hex']),0x10 if kind=='1'else value['offset'])[0]for row in limits}
            self.assertEqual(actual,{value['maximum']},kind)
        for kind,tid in ((5,1000993),(17,2490860)):
            row=rows[str(tid)]
            for script in (f'LuaAddActorMoney({kind},100,false)',f'LuaAddActorMoney({kind},100,ture)',f'LuaAddActorMoney({kind},100,2)'):
                with self.assertRaises(ValueError):compile_simple(dict(row,other_effect=script),self.mall_catalog.items,bindings,money_limits=limits)
            with self.assertRaisesRegex(ValueError,'unrecovered_currency_rule'):
                compile_simple(dict(row,id=99999999,other_effect=f'LuaAddActorMoney({kind},100)'),self.mall_catalog.items,bindings,money_limits=limits)
        for change in ('nonzero_cap','missing_level','missing_limits'):
            changed=deepcopy(limits)
            if change=='nonzero_cap':
                raw=bytearray.fromhex(changed[0]['raw_hex']);struct.pack_into('<q',raw,0x78,1);changed[0]['raw_hex']=raw.hex()
            elif change=='missing_level':changed.pop()
            else:changed=None
            with self.assertRaisesRegex(ValueError,'unrecovered_original_dangjian_rule'):
                compile_simple(rows['1000993'],self.mall_catalog.items,bindings,money_limits=changed)
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits);pools={int(k):v for k,v in b['original_pools'].items()}
        row=rows['2220194']
        for change in (dict(id=99999999),dict(other_effect='LuaAddActorMoney(21,100,false);LuaActorUseRandomBox(30292)')):
            with self.assertRaisesRegex(ValueError,'unrecovered_cached_currency'):compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools)
        for kind,tid in ((17,2490860),(21,2220194)):
            changed=deepcopy(limits);offset=0xd8 if kind==17 else 0xf8
            for limit in changed:
                raw=bytearray.fromhex(limit['raw_hex']);struct.pack_into('<q',raw,offset,0);limit['raw_hex']=raw.hex()
            with self.assertRaisesRegex(ValueError,'unsupported_original_gift_money_limits'):
                if kind==17:compile_simple(rows[str(tid)],self.mall_catalog.items,bindings,money_limits=changed)
                else:compile_cached(rows[str(tid)],self.mall_catalog.items,dict(audit,money_limits=changed),decoded_pools=pools)

    def test_original_zero_carrying_cap_does_not_remove_u64_atomic_overflow(self):
        from native_purchase_store import MAX_MONEY
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)];credit=sum(g['count']for g in rule['wallet_grants']if g['currency']=='dangjian')
            if not credit:continue
            self.assertFalse(any(check['currency']=='dangjian'for check in rule.get('wallet_capacity_checks',[])))
            for over in (0,1):
                m,g,_=self.connect(tid,label=f'dangjian-max-{tid}-{over}');draft=deepcopy(m.store.state);draft.wallets['dangjian']=MAX_MONEY-credit+over;m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                else:self.assertEqual((code,m.store.state.wallets['dangjian']),(0,MAX_MONEY))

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
    material=sessions.BatchSessions.material
    stock=sessions.BatchSessions.stock
    use_token=sessions.BatchSessions.use_token
    recover_receipt=sessions.BatchSessions.recover_receipt
    shenbing=sessions.BatchSessions.shenbing
    affix_plan=sessions.BatchSessions.affix_plan
    assert_plan=sessions.BatchSessions.assert_plan
    ack=sessions.BatchSessions.ack
    error=sessions.BatchSessions.error
    draw=sessions.BatchSessions.draw
    confirm=sessions.BatchSessions.confirm
    replay_affix=sessions.BatchSessions.replay_affix
    cv=common.BatchSessions.cv
    gem=common.BatchSessions.gem

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def dye(self,f,s,m,row):
        from fashion_dye_protocol import decode_dye
        from fashion_dye_catalog import basic_cost,material_counts
        fid=row['fashion_id'];dye=bytes.fromhex(row['wire']);cost=material_counts(basic_cost(fid,0,decode_dye(dye),save=True))
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        raw=self.packet(f,0x48a,struct.pack('>BiiiBB',5,1,fid,0,0,1)+dye+struct.pack('>i',f.tick+1))
        code=lambda replies:int.from_bytes(next(p for p in replies if int.from_bytes(p[4:8],'big')==0x48b and p[16]==5)[12:16],'big',signed=True)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase126 dye'))as failed:self.assertLess(code(s.handle_request(0x48a,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(code(s.handle_request(0x48a,raw)),0,f.case.events[-3:]);self.assertEqual(m.store.state.fashion_dyes[fid]['current'],row['normalized'])
        for tid,count in cost.items():self.assertEqual(self.stock(m,tid),sum(item.count for item in before.items if item.template_id==tid)-count)
        self.assertEqual(m.store.state.wallets,before.wallets);after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(code(s.handle_request(0x48a,raw)),0);self.unchanged(m,after,saved)
        return raw

    def test_actual_eight_material_tiers_both_gem_mothers_pills_refine_child_and_cold(self):
        from gm_core import execute
        from native_purchase_store import PurchaseStore
        self.baseline=dict(self.baseline,original_affix_zero_ticket_target=json.loads((OUT/'phase99_affix_fashion_bundles_baseline_20261202.json').read_bytes())['original_affix_zero_ticket_target'])
        cases=((1000993,10701018),(2400193,10701019),(2460012,10701021),(1001285,10701022),(2490716,10701023),(3000163,10701024),(2490860,10701025),(3000217,10701026),(2400210,None),(1002119,None),(1001194,None))
        for flags in (0,1):
            f,s,m,base=self.make_fixture();seen=set()
            try:
                execute(m,dict(action='grant',template_id=500010020,count=1,bound=0),'126a'*8);base=deepcopy(m.store.state)
                for parent,material in cases:
                    m.store._commit(deepcopy(base));m._restore();history=[self.source(f,s,m,parent,flags)]
                    if parent==2490860:history.append(self.gift(f,s,m,2490861,failure=True))
                    if material:
                        count=self.stock(m,material)
                        for action in ('jinggong','zhuomo'):
                            self.advance(f);item=next(i for i in m.store.state.items if i.template_id==material);self.material(f,s,m,item,action)
                        self.assertEqual(self.stock(m,material),count-2);seen.add(material)
                    for tid in (150020,150021,1000927):
                        if not self.stock(m,tid):continue
                        before=dict(m.store.state.wallets);history.append(self.gift(f,s,m,tid,failure=True));grant=self.rules['items'][str(tid)]['wallet_grants'][0]
                        self.assertEqual(m.store.state.wallets[grant['currency']],before.get(grant['currency'],0)+grant['count']);seen.add(tid)
                    for tid in (140102,140103):
                        if self.stock(m,tid):self.gem(f,s,m,next(i for i in m.store.state.items if i.template_id==tid),failure=flags==1);seen.add(tid)
                    if self.stock(m,150241):
                        count=self.stock(m,150241);pending,entry,_=self.draw(f,s,m,failure=True);confirm=self.confirm(f,s,m,pending,failure=True);self.assertEqual(self.stock(m,150241),count-1);seen.add(150241)
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0])
                    self.assertEqual(loaded.state.cultivation,m.store.state.cultivation);self.assertEqual(loaded.state.wallets,m.store.state.wallets)
                self.assertEqual(seen,{10701018,10701019,10701021,10701022,10701023,10701024,10701025,10701026,140102,140103,150020,150021,1000927,150241})
                s,m=self.cold(f,s,m);self.replay(s,m,history)
            finally:s.close()

    def test_actual_retired_mail_pet_family_shenbing_membership_and_two_dyes(self):
        from gm_core import execute
        from copy import copy
        from static.test_phase113_batch import BatchSessions as old
        from static import test_npc_shops as shops
        import family_drunk_mail_protocol as wire
        import meridian_item_compensation as compensation
        import pet_lifetime
        from static.test_phase67_retired_appraisal_bundles import RetiredAppraisalSessions
        self.use_request=sessions.BatchSessions.use_request.__get__(self,type(self))
        pet_original=json.loads((OUT/'phase61_pet_life_bundles_baseline_20261201.json').read_bytes())
        dyes=[json.loads((OUT/'phase112_lotus_bundle_baseline_20261202.json').read_bytes())['original_dye_consumers']['2490091'],pet_original['original_dye_consumers']['2490092']]
        shops.ShopTests.setUpClass()
        for flags in (0,1):
            f,s,m,_=self.make_fixture(family=True)
            try:
                # Owned pet, shenbing level0 and dye fashions are consumer prerequisites.
                execute(m,dict(action='grant',template_id=30101161,count=1,bound=1),'126b'*8);self.advance(f);f.use(s,m,30101161)
                draft=deepcopy(m.store.state);pet,=draft.identity['activities']['pets']['owned'].values();seconds=pet_original['original_pet_items']['11']['type_param'];pet.update(birth_time=int(f.wall[0])-seconds-1,frozen_time=int(f.wall[0]))
                draft.shenbing=deepcopy(pet_original['original_shenbing_plans']['1082002']['progress']);draft.shenbing['rows']={int(key):row for key,row in draft.shenbing['rows'].items()};draft.wallets['shenbing_soul']=1000
                draft.fashion_owned.update({350:0,386:0});draft.fashion_sets={1:build_set_wire([350]+[0]*34).hex()};draft.fashion_active=1
                _,draft.powers=s.prepare_identity_profile(draft);m.store._commit(draft);m._restore();s,m=self.cold(f,s,m)
                history=[self.source(f,s,m,tid,flags)for tid in (3000246,3000209,3000244)]
                self.assertEqual(self.stock(m,1083911),50)
                item=next(i for i in m.store.state.items if i.template_id==3000008);family_receipt=(s.session_nonce,self.use_token(f,s,m,item,item.count,failure=True))
                before=self.stock(m,1082002);self.shenbing(f,s,m,dict(action='levelup_shenbing',value=1),failure=True);self.assertEqual(self.stock(m,1082002),before-1)
                pet,=m.store.state.identity['activities']['pets']['owned'].values();before=deepcopy(m.store.state);saved=m.store.path.read_bytes();raw=self.packet(f,0x48db,struct.pack('>BQi',11,pet['rid'],30105003))
                code=lambda replies:int.from_bytes(next(p for p in replies if int.from_bytes(p[4:8],'big')==0x48dc and p[16]==11)[12:16],'big',signed=True)
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase126 pet'))as failed:self.assertLess(code(s.handle_request(0x48db,raw)),0)
                self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertEqual(code(s.handle_request(0x48db,raw)),0,f.case.events[-3:])
                actual=m.store.state.identity['activities']['pets']['owned'][str(pet['rid'])];self.assertEqual(actual,dict(pet,birth_time=pet['birth_time']+seconds));self.assertEqual(self.stock(m,30105003),0)
                sale, sale_raw=old.sell(self,f,s,m,9554002,1350)
                dye_raws=[]
                for row in dyes:
                    ids=[0]*35;ids[0]=row['fashion_id'];s.fashion.commit(sets={1:build_set_wire(ids).hex()},active=1);dye_raws.append(self.dye(f,s,m,row))
                s.handle_request(wire.LIST_REQ,RetiredAppraisalSessions.mail_request(self,f,wire.LIST_REQ));self.assertEqual(self.stock(m,1083911),0)
                row,=[row for row in compensation.incoming(m.store.state.meridian_compensation_mail,f.actor)if row['item']==1083911]
                self.assertEqual((row['mail_template'],row['money_attachments']),(10007,((1,500000),)))
                claim=RetiredAppraisalSessions.mail_request(self,f,wire.CLAIM_REQ,row,wire.CLAIM_MONEY);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase126 mail'))as failed:self.assertNotIn(wire.claim_result(row['id']),s.handle_request(wire.CLAIM_REQ,claim))
                self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertIn(wire.claim_result(row['id']),s.handle_request(wire.CLAIM_REQ,claim));self.assertEqual(m.store.state.wallets['bound_silver'],before.wallets['bound_silver']+500000)
                s,m=self.cold(f,s,m);self.replay(s,m,history);self.recover_receipt(f,s,m,*family_receipt)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(wire.CLAIM_REQ,claim)
                for dye_raw in dye_raws:s.handle_request(0x48a,dye_raw)
                sale.mall=m;sale.handle_request(0x37de,sale_raw);self.unchanged(m,before,saved)
            finally:s.close()

    def test_both_original_pools_actual_children_and_six_real_freely_dye_materials(self):
        from fashion_dye_catalog import catalog,basic_cost,material_counts
        from fashion_dye_protocol import decode_dye
        dye_resources=catalog();area=next(v for v in dye_resources['areas'].values()if v['fashion_id']==4350 and v['item']==2490908)
        scheme=next(v for v in dye_resources['schemes'].values()if v['fashion_id']==4350 and v['gender']==0 and area['id']in v['areas'])
        prefab=next(v for v in dye_resources['prefabs'].values()if v['fashion_id']==4350 and v['genders'][0])
        values=bytearray(12);values[scheme['areas'].index(area['id'])*4]=50
        dye=struct.pack('>BHHihI',3,prefab['id'],scheme['id'],1,area['id'],12)+bytes(values)+bytes(12)
        self.assertEqual(material_counts(basic_cost(4350,0,decode_dye(dye),save=True)),{2490908:6})
        for flags in (0,1):
            f,s,m,base=self.make_fixture()
            try:
                for parent in self.baseline['cached_source_ids']:
                    m.store._commit(deepcopy(base));m._restore();draft=deepcopy(m.store.state);draft.fashion_owned[4350]=0;m.store._commit(draft);m._restore();history=[]
                    for index in range(4):
                        for repeat in range(6 if index==0 else 1):history.append(self.source(f,s,m,parent,flags,selected=(0,0),index=index))
                        child=self.rules['items'][str(parent)]['cached_pools'][0]['groups'][0]['choices'][index]['grants'][0]['template_id']
                        if child!=2490908:history.append(self.gift(f,s,m,child,failure=True))
                    self.assertEqual(self.stock(m,2490908),6);raw=self.dye(f,s,m,dict(fashion_id=4350,wire=dye.hex(),normalized=dye.hex()));self.assertEqual(self.stock(m,2490908),0)
                    before=dict(m.store.state.wallets);count=self.stock(m,150020);history.append(self.gift(f,s,m,150020,count=count));self.assertEqual(m.store.state.wallets['xiuwei'],before['xiuwei']+count*100000)
                    self.assertEqual(m.store.state.wallets['villa_shells'],base.wallets.get('villa_shells',0)+900)
                    s,m=self.cold(f,s,m);self.replay(s,m,history);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(0x48a,raw);self.unchanged(m,before,saved)
            finally:s.close()
