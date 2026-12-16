"""两款30天武器礼包：14门派完整开盒、双武器穿戴、绑定、计时与回滚。"""
from collections import Counter
from dataclasses import replace
import copy,hashlib,json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_native_gifts as gifts
import test_legacy_timed_appearances as legacy
from gift_catalog import load_catalog,parse_fixed
from gift_career_rules import BRANCH
from native_equipment_catalog import catalog,EquipmentError
from native_items import NormalItem,item_wire
from native_purchase_store import PurchaseStore
from native_growth_profile import compose_profile
from career_profiles import load_profiles
from role_fashion_projection import project_role_fashion
from role_appearance_protocol import encode_avatar
from serialized_appearance_catalog import SOURCE,SOURCE_SHA256
from test_native_mall import request as purchase_request

ROOT=Path(__file__).resolve().parents[1]
BOXES=(2490515,2490851)


class TimedCareerWeaponGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        legacy.LegacyAppearanceTests.setUpClass()
        cls.rules=load_catalog();cls.equipment=catalog();cls.profiles=load_profiles(130)
        cls.original=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.decoded=json.loads(SOURCE.read_bytes())

    def setUp(self):
        self.case=legacy.LegacyAppearanceTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.mall=self.case.mall;self.baseline=copy.deepcopy(self.case.baseline)

    def reset(self,box,career,flags=0,copies=1):
        state=copy.deepcopy(self.baseline);state.items=[NormalItem(box,5+i,1,7+i,flags=flags)for i in range(copies)]
        self.mall.store._commit(state);self.mall._restore();self.case.now=1000
        self.case.fixture.now[0]=100
        row=self.rules['items'][str(box)];targets=row['career_grants'][career]
        demand=set(self.equipment.row(targets[0]['template_id'])['sex_demand'])
        sex=next(iter(sorted(demand)))if demand else 1
        self.case.base=self.profiles[career]
        self.case.engine.role.update(career=career,level=130,model=(sex-1).to_bytes(4,'big').hex())
        handler=self.case.fixture.handler_for(self.mall,dict(self.case.engine.role))
        handler.catalog=self.rules
        return handler,targets

    def open(self,handler,tick=1):
        raw=gifts.request(tick=tick,batch=1)
        return handler.handle_request(0x3e80,raw),raw

    def wear(self,item,container=1,flow=1):
        slot=self.equipment.row(item.template_id)['allowed_slots'][0]
        raw=self.case.request(2,item.position,container,slot,flow)
        return self.case.send(raw),raw

    def test_full_original_233_fields_and_all_56_real_models_and_career_branches(self):
        folder=SOURCE.parent;proof=json.loads((folder/'equipment_decoding_verification.json').read_bytes())
        self.assertTrue(proof['read_to_eof']);self.assertEqual(proof['rows'],18585)
        self.assertEqual(proof['old_equipment_rows'],9421);self.assertEqual(proof['scalar_fields_equal'],1601570)
        self.assertEqual(hashlib.sha256(SOURCE.read_bytes()).hexdigest(),SOURCE_SHA256)
        found=set()
        for box in BOXES:
            row=self.rules['items'][str(box)];original=self.original[str(box)]
            self.assertEqual(row['script'],original['other_effect']);self.assertEqual(row['binding'],0)
            self.assertEqual(set(row['career_grants']),set(range(14)))
            for match in BRANCH.finditer(original['other_effect'].strip()):
                career=int(match[1]);expected=parse_fixed(match[2]);actual=row['career_grants'][career]
                self.assertEqual([{k:g[k]for k in('template_id','count','bound')}for g in actual],expected)
                slots=[]
                for grant in actual:
                    tid=grant['template_id'];found.add(str(tid));native=self.decoded[str(tid)];equipment=self.equipment.row(tid)
                    self.assertNotIn('raw_hex',equipment)
                    self.assertEqual(equipment['avatars'],{'avatar_'+s:native['szAvatar3D_'+s]for s in('b','c','d','z')})
                    self.assertEqual(equipment['allowed_slots'],native['szPositionArray']);slots+=equipment['allowed_slots']
                    self.assertEqual((equipment['expire_type'],equipment['expire_duration'],equipment['binding']),(3,2592000,1))
                self.assertEqual(set(slots),{23,24})
        self.assertEqual(found,set(self.decoded))

    def test_all_28_branches_both_source_bindings_and_both_pages_wear_reload_projection_and_unchanged_stats(self):
        cases=0
        for box in BOXES:
            for career in range(14):
                for flags in(0,1):
                    for container in(1,8):
                        with self.subTest(box=box,career=career,flags=flags,page=container):
                            handler,targets=self.reset(box,career,flags)
                            before=compose_profile(self.case.base,self.mall.store.state);wallets=dict(self.mall.store.state.wallets)
                            result,opening=self.open(handler);self.assertEqual(gifts.error(result),0)
                            self.assertEqual({i.template_id for i in self.mall.store.state.items},{g['template_id']for g in targets})
                            for source in list(self.mall.store.state.items):
                                self.assertEqual((source.flags,source.expire_time,source.expire_duration),(flags,0,2592000))
                                result,wearing=self.wear(source,container,source.position+1);self.assertEqual(gifts.error(result),0)
                                worn=next(i for i in self.mall.store.state.equipped if i.guid==source.guid)
                                self.assertEqual((worn.container,worn.flags,worn.expire_time,worn.expire_duration),(container,1,2593000,0))
                                self.assertIn(item_wire(worn),b''.join(result))
                                saved=self.mall.store.path.read_bytes();self.assertEqual(gifts.error(self.case.send(wearing)),0)
                                self.assertEqual(self.mall.store.path.read_bytes(),saved)
                            after=compose_profile(self.case.base,self.mall.store.state)
                            for k in('primary','primary_cache','fight','powers','_ratings','deco_ids'):self.assertEqual(after.get(k),before.get(k))
                            projection=project_role_fashion(self.mall.store.state,now=1001)
                            for target in targets:
                                tid=target['template_id'];slot=self.equipment.row(tid)['allowed_slots'][0]
                                self.assertEqual(projection['equipment'][slot],tid)
                                self.assertIn(tid.to_bytes(4,'big',signed=True),encode_avatar(projection['equipment']))
                            self.assertEqual(self.mall.store.state.fashion_owned,{})
                            self.assertEqual(self.mall.store.state.wallets,wallets)
                            loaded=PurchaseStore(self.mall.store.path,self.mall.actor,self.mall.store.policies,wall_clock=lambda:1001)
                            self.assertEqual(sorted(loaded.state.equipped,key=lambda i:(i.container,i.position)),
                                sorted(self.mall.store.state.equipped,key=lambda i:(i.container,i.position)))
                            with patch.object(self.mall,'store',loaded):
                                self.mall._restore()
                                loaded_handler=self.case.fixture.handler_for(self.mall,dict(self.case.engine.role))
                                saved=self.mall.store.path.read_bytes();self.assertEqual(gifts.error(loaded_handler.handle_request(0x3e80,opening)),0)
                                self.assertEqual(self.mall.store.path.read_bytes(),saved)
                            self.mall._restore()
                            cases+=1
        self.assertEqual(cases,112)

    def test_all_four_real_mall_products_charge_correct_wallet_then_open_and_wear(self):
        for product,box,currency,flags in[(4156,2490515,0,0),(4158,2490515,1,1),(6779,2490851,0,0),(6781,2490851,1,1)]:
            handler,_=self.reset(box,5,flags);state=copy.deepcopy(self.mall.store.state);state.items=[]
            self.mall.store._commit(state);self.mall._restore();wallets=dict(state.wallets)
            request=purchase_request([(product,1,19800,currency)])
            result=self.mall.handle_request(0x3a6b,request);reply=next(p for p in result if int.from_bytes(p[4:8],'big')==0x3a6c)
            self.assertEqual(int.from_bytes(reply[12:16],'big',signed=True),0)
            wallet='points'if currency==0 else'bound_points'
            self.assertEqual(self.mall.store.state.wallets,{**wallets,wallet:wallets[wallet]-19800})
            source=self.mall.store.state.items[0];self.assertEqual((source.template_id,source.flags),(box,flags))
            saved=self.mall.store.path.read_bytes();self.mall.handle_request(0x3a6b,request)
            self.assertEqual(self.mall.store.path.read_bytes(),saved)
            packet=gifts.request(slot=source.position,batch=1)
            self.assertEqual(gifts.error(handler.handle_request(0x3e80,packet)),0)
            paid=dict(self.mall.store.state.wallets)
            for item in list(self.mall.store.state.items):self.assertEqual(gifts.error(self.wear(item,flow=item.position+1)[0]),0)
            self.assertEqual(len(self.mall.store.state.equipped),2);self.assertEqual(self.mall.store.state.wallets,paid)

    def test_unwear_and_cross_page_rewear_preserve_original_deadline_and_expiry_removes_both_models(self):
        for box in BOXES:
            handler,_=self.reset(box,5);self.assertEqual(gifts.error(self.open(handler)[0]),0)
            sources=list(self.mall.store.state.items)
            for source in sources:self.assertEqual(gifts.error(self.wear(source,flow=source.position+1)[0]),0)
            first=next(i for i in self.mall.store.state.equipped if i.position==23);self.case.now=2000
            self.assertEqual(gifts.error(self.case.send(self.case.request(1,23,2,7,100))),0)
            self.case.now=3000;source=next(i for i in self.mall.store.state.items if i.guid==first.guid)
            self.assertEqual(gifts.error(self.wear(source,8,101)[0]),0)
            self.assertTrue(all(i.expire_time==2593000 for i in self.mall.store.state.equipped))
            self.case.now=2592999;self.assertEqual(self.case.engine.expire_items(),[])
            self.case.now=2593000;self.assertTrue(self.case.engine.expire_items())
            self.assertFalse(self.mall.store.state.equipped)
            projection=project_role_fashion(self.mall.store.state,now=self.case.now)
            self.assertEqual(projection['equipment'][23:25],[0,0])
            loaded=PurchaseStore(self.mall.store.path,self.mall.actor,self.mall.store.policies,wall_clock=lambda:self.case.now)
            self.assertFalse(loaded.state.equipped)

    def test_original_career_sex_slot_gates_and_failed_save_do_not_bind_or_start_clock(self):
        handler,targets=self.reset(2490515,0);self.assertEqual(gifts.error(self.open(handler)[0]),0)
        source=self.mall.store.state.items[0];saved=self.mall.store.path.read_bytes();before=copy.deepcopy(self.mall.store.state)
        self.case.engine.role['career']=1
        self.assertLess(gifts.error(self.wear(source)[0]),0)
        self.assertEqual(self.mall.store.path.read_bytes(),saved);self.assertEqual(self.mall.store.state,before)
        self.case.engine.role['career']=0
        self.assertLess(gifts.error(self.case.send(self.case.request(2,source.position,1,18,2))),0)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failed')):
            with self.assertRaises(OSError):self.wear(source,flow=3)
        self.assertEqual(self.mall.store.path.read_bytes(),saved);self.assertEqual(self.mall.store.state,before)
        handler,targets=self.reset(2490515,11);self.assertEqual(gifts.error(self.open(handler)[0]),0)
        source=self.mall.store.state.items[0];self.assertNotIn(1,self.equipment.row(source.template_id)['sex_demand'])
        self.case.engine.role['model']=bytes(4).hex();before=copy.deepcopy(self.mall.store.state);saved=self.mall.store.path.read_bytes()
        self.assertLess(gifts.error(self.wear(source)[0]),0)
        self.assertEqual(self.mall.store.path.read_bytes(),saved);self.assertEqual(self.mall.store.state,before)

    def test_full_bag_and_disk_failure_open_are_atomic_and_cooldown_remains_original(self):
        handler,_=self.reset(2490515,5)
        self.mall.items.bag.items.update({(2,p):NormalItem(2002018,100+p,9999,p)for p in range(32)if p!=7})
        self.mall.persist();saved=self.mall.store.path.read_bytes();before=copy.deepcopy(self.mall.store.state)
        self.assertLess(gifts.error(self.open(handler)[0]),0)
        self.assertEqual(self.mall.store.path.read_bytes(),saved);self.assertEqual(self.mall.store.state,before)
        handler,_=self.reset(2490851,5,copies=2);saved=self.mall.store.path.read_bytes();before=copy.deepcopy(self.mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failed')):
            io_failed, _ = self.open(handler)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.mall.store.path.read_bytes(),saved);self.assertEqual(self.mall.store.state,before)
        self.assertEqual(gifts.error(self.open(handler)[0]),0)
        source=next(i for i in self.mall.store.state.items if i.template_id==2490851)
        packet=gifts.request(tick=2,slot=source.position,batch=1);saved=self.mall.store.path.read_bytes()
        self.assertLess(gifts.error(handler.handle_request(0x3e80,packet)),0)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.case.fixture.now[0]+=.201
        self.assertEqual(gifts.error(handler.handle_request(0x3e80,packet)),0)


if __name__=='__main__':unittest.main()
