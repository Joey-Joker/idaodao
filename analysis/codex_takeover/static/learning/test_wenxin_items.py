"""Replay original Wenxin equipment and inventory codecs against temporary saves."""
from dataclasses import replace
import copy
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import fusion_protocol as wenxin_wire
from native_cultivation import Cultivation
from native_fusion import adapter as fusion_adapter
from native_item_effects import ItemEffects
from native_items import EquipmentItem,Inventory,NormalItem,build_update,item_wire,decode_batch_transfer
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseError,PurchaseStore
from static.mall.emulate_empty_actor import CPU,OUTPUT
from wenxin_item import COLLECTION_CONTAINER,COLLECTION_SLOTS,catalog,client_equip_realms,fixed_identification_rules,validate_item


ACTOR=0x10000034fa033


class WenxinItemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies=MallCatalog().policies

    def cases(self):
        equipment,slots,rates,techniques=catalog()
        for tid,(xinjing,quality,with_teji) in sorted(equipment.items()):
            attrs=[min(group) for group in slots[xinjing]]
            teji=next(t for t,(pos,attr,_) in techniques.items() if (pos,attr)==(xinjing,attrs[0])) if with_teji else 0
            yield tid,dict(xinjing_id=xinjing,attr_ids=attrs,teji_id=teji,attr_rate=rates[quality][with_teji])

    def wenxin_fixture(self,path,items,nonce='wenxin-fixture',level=200,wallets=None):
        role={'actor_id':ACTOR,'career':5,'level':level}
        effect=ItemEffects(ACTOR,powers={0:(100,280),1:(100,500)})
        shell=SimpleNamespace(actor=ACTOR,save_path=path,bag=Inventory(items,(),effect),
                              transfers=SimpleNamespace(stack_limits={}))
        emit=lambda *args,**kwargs:None
        mall=Mall(shell,nonce,emit,catalog=MallCatalog(),wallets=wallets)
        adapter=fusion_adapter(role,profile_provider=lambda:{'id':5,'level':level})
        return mall,Cultivation(mall,role,nonce,emit,adapters={'fusion':adapter})

    def decompose_request(self,slots,*,container=2,sequence=1,actor=ACTOR):
        body=struct.pack(f'>ii{len(slots)}i',container,len(slots),*slots)
        return struct.pack('>IIQQI',28+len(body),0x1b3f,sequence,actor,0x1b3f)+body

    def identify_request(self,rows,sequence=1,actor=ACTOR):
        body=struct.pack('>i',len(rows))+b''.join(struct.pack('>iii',*row) for row in rows)
        return struct.pack('>IIQQI',28+len(body),0x1b3d,sequence,actor,0x1b3d)+body

    def identify_result(self,packets):
        packet,=[p for p in packets if p[4:8]==bytes.fromhex('00001b3e')]
        error,count=struct.unpack_from('>ii',packet,12)
        self.assertEqual(len(packet),20+count*8)
        return error,struct.unpack_from(f'>{count}Q',packet,20)

    def result_code(self,packets):
        results=[struct.unpack_from('>i',p,12)[0] for p in packets if p[4:8]==bytes.fromhex('00001b40')]
        self.assertEqual(len(results),1)
        return results[0]

    def move_request(self,rows,*,action,sequence=1,actor=ACTOR):
        body=struct.pack('>B',action)
        if action==6:body+=struct.pack('>I',len(rows))
        body+=b''.join(struct.pack('>BHBHH',*row) for row in rows)+struct.pack('>i',71)
        return struct.pack('>IIQQI',28+len(body),0x3e80,sequence,actor,0x3e80)+body

    def move_result(self,packets):
        result,=[p[12:] for p in packets if p[4:8]==bytes.fromhex('00003e81')]
        return struct.unpack('>BiIi',result)

    def test_ninety_original_equipment_variants_decode_and_reload(self):
        cases=list(self.cases())
        self.assertEqual(len(cases),90)
        with tempfile.TemporaryDirectory() as folder:
            for xinjing in range(1,10):
                cases_for_realm=[(tid,row) for tid,row in cases if row['xinjing_id']==xinjing]
                items=[EquipmentItem(tid,1000+n,n,0,flags=n%2,wenxin=row)
                       for n,(tid,row) in enumerate(cases_for_realm)]
                path=Path(folder)/f'xinjing-{xinjing}.json'
                store=PurchaseStore(path,ACTOR,self.policies,initial_items=items)
                store.commit_inventory(store.state.items,store.state.powers,store.state.ready_at)
                self.assertEqual(PurchaseStore(path,ACTOR,self.policies).state.items,items)
                packet=build_update(items)
                cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3b0c570),(0,len(packet)-12))
                for item in items:
                    with self.subTest(template=item.template_id):
                        raw=item_wire(item)
                        expected=(xinjing,*item.wenxin['attr_ids'],item.wenxin['teji_id'],item.wenxin['attr_rate'])
                        self.assertEqual(len(raw),103)
                        self.assertEqual(raw[66],7)
                        self.assertEqual(struct.unpack_from('>7i',raw,67),expected)
                        cpu=CPU(raw[67:95]);self.assertEqual(cpu.run(0x39007a0),(0,28))
                        self.assertEqual(tuple(cpu.read(OUTPUT+4*i,4) for i in range(7)),expected)

    def test_inconsistent_chapter_technique_and_container_rejected(self):
        tid,extension=next(self.cases())
        rate=extension['attr_rate']
        wrong=(dict(extension,xinjing_id=2),dict(extension,attr_rate=rate+100),
               dict(extension,attr_ids=[extension['attr_ids'][2],*extension['attr_ids'][1:]]),
               dict(extension,teji_id=1008))
        for row in wrong:
            with self.assertRaises(ValueError):validate_item(tid,row)
        item=EquipmentItem(tid,10,0,0,flags=1,wenxin=extension)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'role.json'
            with self.assertRaisesRegex(PurchaseError,'文心武学 container'):
                PurchaseStore(path,ACTOR,self.policies,initial_equipped=[replace(item,container=1)])
            self.assertFalse(path.exists())

    def test_existing_equipment_data_shape_stays_compatible(self):
        item=EquipmentItem(4080102,1000,0,0,flags=1)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'role.json'
            store=PurchaseStore(path,ACTOR,self.policies,initial_items=[item])
            store.commit_inventory(store.state.items,store.state.powers,store.state.ready_at)
            self.assertNotIn('wenxin',json.loads(path.read_bytes())['items'][0])
            self.assertEqual(PurchaseStore(path,ACTOR,self.policies).state.items,[item])
        self.assertEqual(len(item_wire(item)),75)

    def test_identify_and_plan_native_packet_layouts(self):
        identify=struct.pack('>I7i',0x1b3d,2,27,1,3,9,9,1)
        result=struct.pack('>IiiQQ',0x1b3e,0,2,0x102030405060708,0x102030405060709)
        first_name='试用'.encode()+b'\0';second_name=b'Plan 2\0'
        page1=struct.pack('>I',len(first_name))+first_name+struct.pack('>B2Q',2,0x102030405060708,0)
        page2=struct.pack('>I',len(second_name))+second_name+struct.pack('>B1Q',1,0x102030405060709)
        config=struct.pack('>IBB',0x1b41,1,2)+page1+page2
        for packet in (identify,result,config,struct.pack('>IB',0x1b31,0),struct.pack('>Ii',0x1b42,0)):
            with self.subTest(opcode=packet[:4].hex()):
                cpu=CPU(packet);cpu.reg['r8']=3
                self.assertEqual(cpu.run(0x3cbddd0),(0,len(packet)))
        cpu=CPU(identify);cpu.reg['r8']=3;cpu.run(0x3cbddd0)
        self.assertEqual(tuple(cpu.read(OUTPUT+4*n,4) for n in range(1,8)),(2,27,1,3,9,9,1))
        cpu=CPU(result);cpu.reg['r8']=3;cpu.run(0x3cbddd0)
        self.assertEqual(cpu.read(OUTPUT+12,8),0x102030405060708)
        self.assertEqual(cpu.read(OUTPUT+20,8),0x102030405060709)

    def test_27_fixed_identification_sources_charge_and_deliver_native_items(self):
        rules,_=fixed_identification_rules()
        self.assertEqual(len(rules),27)
        techniques=catalog()[3]
        with tempfile.TemporaryDirectory() as folder:
            for realm in range(1,10):
                sources=[(tid,rule) for tid,rule in rules.items() if rule[0]==realm]
                materials=[NormalItem(tid,120+n,2,n,flags=n%2) for n,(tid,_) in enumerate(sources)]
                path=Path(folder)/f'identify-{realm}.json'
                mall,system=self.wenxin_fixture(path,materials,wallets=dict(points=30,bound_points=50,score=0,silver=20_000_000,bound_silver=40))
                request=self.identify_request([(n,realm,2) for n in range(len(sources))])
                reply=system.handle_request(0x1b3d,request)
                error,guids=self.identify_result(reply)
                self.assertEqual((error,len(guids)),(0,6))
                self.assertEqual(len(set(guids)),6)
                packet=next(p for p in reply if p[4:8]==bytes.fromhex('00001b3e'))
                cpu=CPU(packet[8:]);cpu.reg['r8']=3
                self.assertEqual(cpu.run(0x3cbddd0),(0,len(packet)-8))
                self.assertLess(next(i for i,p in enumerate(reply) if p[4:8]==bytes.fromhex('00003e82')),reply.index(packet))
                store=mall.store;bag={item.guid:item for item in store.state.items}
                self.assertEqual(set(bag),set(guids))
                self.assertEqual(store.state.wallets,dict(points=30,bound_points=50,score=0,silver=2_000_000,bound_silver=40))
                history=store.state.cultivation['fusion']['fixed_identify_seen']
                for n,(source,(_,template,rate,bonus,fee)) in enumerate(sources):
                    self.assertEqual(fee,3_000_000)
                    targets=set()
                    for guid in guids[2*n:2*n+2]:
                        item=bag[guid];ext=item.wenxin
                        self.assertEqual((item.template_id,item.flags,ext['xinjing_id'],ext['attr_rate']),(template,n%2,realm,rate))
                        target_realm,target,factor=techniques[ext['teji_id']]
                        self.assertEqual((target_realm,factor,ext['attr_ids'].count(target)),(realm,bonus,2))
                        targets.add(target)
                    self.assertEqual(len(targets),2)
                    self.assertEqual(history[str(source)],sorted(targets))
                saved=store.path.read_bytes()
                self.assertEqual(self.identify_result(system.handle_request(0x1b3d,request)),(0,guids))
                self.assertEqual(saved,store.path.read_bytes())
                fresh,_=self.wenxin_fixture(path,[])
                self.assertEqual(fresh.store.state,store.state)

    def test_fixed_identification_history_survives_relogin_and_atomic_failures(self):
        tid=33350116;wallets=dict(points=30,bound_points=50,score=0,silver=200_000_000,bound_silver=40)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'identify-history.json'
            mall,system=self.wenxin_fixture(path,[NormalItem(tid,120,15,0)],wallets=wallets)
            store=mall.store
            request=self.identify_request([(0,1,1)])
            old=copy.deepcopy(store.state)
            for rows,error in (([(0,2,1)],-7822714), ([(0,1,1),(0,1,1)],-7822711), ([(0,1,31)],-7822711)):
                self.assertEqual(self.identify_result(system.handle_request(0x1b3d,self.identify_request(rows))),(error,()))
                self.assertEqual(store.state,old)
            with patch.object(store,'_commit',side_effect=OSError('disk full')):
                self.assertEqual(self.identify_result(system.handle_request(0x1b3d,request)),(-7822708,()))
            self.assertEqual(store.state,old)
            error,first=self.identify_result(system.handle_request(0x1b3d,request))
            self.assertEqual(error,0)
            item=next(i for i in store.state.items if i.guid==first[0])
            target=catalog()[3][item.wenxin['teji_id']][1]
            mall,system=self.wenxin_fixture(path,[],nonce='wenxin-relogged')
            store=mall.store
            request=self.identify_request([(0,1,11)],sequence=2)
            error,more=self.identify_result(system.handle_request(0x1b3d,request))
            self.assertEqual((error,len(more)),(0,11))
            targets={catalog()[3][i.wenxin['teji_id']][1] for i in store.state.items if i.guid in more}
            self.assertEqual(len(targets),11)
            self.assertNotIn(target,targets)
            self.assertEqual(store.state.cultivation['fusion']['fixed_identify_seen'][str(tid)],sorted(targets|{target}))
            one=next(i for i in store.state.items if i.guid==more[0])
            self.assertEqual(self.result_code(system.handle_request(0x1b3f,self.decompose_request([one.position]))),0)
            saved=store.path.read_bytes()
            self.assertEqual(self.identify_result(system.handle_request(0x1b3d,request)),(0,more[1:]))
            self.assertEqual(store.path.read_bytes(),saved)

    def test_fixed_identification_funds_bag_and_level_reject_without_writes(self):
        from original_bag_layout import ORDINARY_SLOTS
        tid=33350116
        wallet=dict(points=30,bound_points=50,score=0,silver=3_000_000,bound_silver=100_000_000)
        fillers=[NormalItem(33350031,121+n,1,n) for n in range(1,ORDINARY_SLOTS)]
        trials=([
            ('silver',[NormalItem(tid,120,2,0)],200,[(0,1,2)],-7822708),
            ('level',[NormalItem(tid,120,1,0)],91,[(0,1,1)],-7822706),
            ('space',[NormalItem(tid,120,2,0),*fillers],200,[(0,1,1)],-7822725),
            ('invalid',[NormalItem(33350031,120,1,0)],200,[(0,1,1)],-7822714),
        ])
        with tempfile.TemporaryDirectory() as folder:
            for label,items,level,rows,error in trials:
                with self.subTest(label=label):
                    path=Path(folder)/f'{label}.json'
                    mall,system=self.wenxin_fixture(path,items,level=level,wallets=wallet)
                    old=copy.deepcopy(mall.store.state)
                    self.assertEqual(self.identify_result(system.handle_request(0x1b3d,self.identify_request(rows))),(error,()))
                    self.assertEqual(mall.store.state,old)
                    self.assertFalse(mall.store.path.exists())
            path=Path(folder)/'freed-slot.json'
            mall,system=self.wenxin_fixture(path,[NormalItem(tid,120,1,0),*fillers],wallets=wallet)
            error,guids=self.identify_result(system.handle_request(0x1b3d,self.identify_request([(0,1,1)])))
            self.assertEqual(error,0)
            self.assertEqual(next(i.position for i in mall.store.state.items if i.guid==guids[0]),0)

    def test_plan_native_capacity_and_name_boundaries(self):
        name='沉著境武学试用方案甲'.encode()+b'1\0'
        self.assertEqual(len(name),32)
        slots=bytes(9*8)
        page=struct.pack('>I',len(name))+name+b'\x09'+slots
        maximum=struct.pack('>IBB',0x1b41,1,8)+page*8
        cpu=CPU(maximum);cpu.reg['r8']=3
        self.assertEqual(cpu.run(0x3cbddd0),(0,len(maximum)))
        invalid=(
            struct.pack('>IBB',0x1b41,1,9)+page*9,
            struct.pack('>IBB',0x1b41,1,1)+page[:36]+b'\x0a'+slots+bytes(8),
            struct.pack('>IBBI',0x1b41,1,1,33)+b'x'+name+b'\x09'+slots,
        )
        for packet in invalid:
            with self.subTest(packet_size=len(packet)):
                cpu=CPU(packet);cpu.reg['r8']=3
                self.assertNotEqual(cpu.run(0x3cbddd0)[0],0)

    def test_decompose_native_bag_selectors_and_capacity(self):
        for container in (2,54):
            with self.subTest(container=container):
                packet=struct.pack('>I32i',0x1b3f,container,30,*range(30))
                cpu=CPU(packet);cpu.reg['r8']=3
                self.assertEqual(cpu.run(0x3cbddd0),(0,len(packet)))
                self.assertEqual(tuple(cpu.read(OUTPUT+4*n,4) for n in range(1,33)),(container,30,*range(30)))
        invalid=struct.pack('>I33i',0x1b3f,2,31,*range(31))
        cpu=CPU(invalid);cpu.reg['r8']=3
        self.assertNotEqual(cpu.run(0x3cbddd0)[0],0)
        result=struct.pack('>Ii',0x1b40,0)
        cpu=CPU(result);cpu.reg['r8']=3
        self.assertEqual(cpu.run(0x3cbddd0),(0,len(result)))

    def test_decompose_all_equipment_templates_through_native_entry(self):
        equipment,_,_,_=catalog()
        expected_by_quality=dict(zip((f'ITEM_QUALITY_{q}' for q in range(2,7)),(1,2,5,20,100)))
        cases=list(self.cases())
        with tempfile.TemporaryDirectory() as folder:
            for start in range(0,len(cases),30):
                batch=cases[start:start+30]
                items=[EquipmentItem(tid,1000+n,n,0,flags=n%2,wenxin=ext)
                       for n,(tid,ext) in enumerate(batch)]
                path=Path(folder)/f'case-{start}.json'
                mall,engine=self.wenxin_fixture(path,items)
                request=self.decompose_request(range(30))
                expected={(tid,bound):sum(expected_by_quality[equipment[item.template_id][1]]
                                          for item in items if item.flags==bound)
                          for bound,tid in enumerate((33350031,33350032))}
                replies=engine.handle_request(0x1b3f,request)
                self.assertEqual(self.result_code(replies),0)
                self.assertTrue(any(p[4:8]==bytes.fromhex('00003e82') for p in replies))
                self.assertEqual({(i.template_id,i.flags):i.count for i in mall.store.state.items},expected)
                before=mall.store.path.read_bytes()
                self.assertEqual(self.result_code(engine.handle_request(0x1b3f,request)),0)
                self.assertEqual(mall.store.path.read_bytes(),before)
                loaded,_=self.wenxin_fixture(path,[],nonce='wenxin-relogin')
                self.assertEqual(loaded.store.state.items,mall.store.state.items)
                self.assertEqual(len(loaded.store.state.cultivation_history),1)

    def test_decompose_invalid_requests_rollback_and_stale_sessions_cannot_overwrite(self):
        tid,ext=next(self.cases())
        items=[EquipmentItem(tid,1000,0,0,flags=1,wenxin=ext),
               NormalItem(33350032,1001,12,1,flags=1)]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'role.json'
            mall,engine=self.wenxin_fixture(path,items)
            mall.persist()
            before=mall.store.path.read_bytes()
            for request,code in (
                (self.decompose_request([0,1]),-7822715),
                (self.decompose_request([0,0]),-7822711),
                (self.decompose_request([0],container=52),-7822717),
                (self.decompose_request([0],container=54),-7822715),
                (self.decompose_request([-1]),-7822711),
            ):
                self.assertEqual(self.result_code(engine.handle_request(0x1b3f,request)),code)
                self.assertEqual(mall.store.path.read_bytes(),before)
            foreign=self.decompose_request([0],actor=ACTOR+1)
            self.assertEqual(engine.handle_request(0x1b3f,foreign),[])
            stale_mall,stale_engine=self.wenxin_fixture(path,[],nonce='wenxin-stale')
            current=self.decompose_request([0],sequence=2)
            with patch('native_inventory_store.atomic_replace',side_effect=OSError('temporary write rejected')):
                self.assertEqual(self.result_code(engine.handle_request(0x1b3f,current)),-7822708)
            self.assertEqual(mall.store.path.read_bytes(),before)
            self.assertEqual(mall.store.state.items,items)
            self.assertEqual(self.result_code(engine.handle_request(0x1b3f,current)),0)
            latest=mall.store.path.read_bytes()
            self.assertEqual(self.result_code(stale_engine.handle_request(0x1b3f,current)),-7822708)
            self.assertEqual(stale_mall.store.path.read_bytes(),latest)
            self.assertEqual(mall.store.state.items,[replace(items[1],count=13)])

    def test_collection_transfer_and_replay_preserve_instance_and_current_slots(self):
        cases=list(self.cases())
        pair=(cases[0],next((tid,ext) for tid,ext in cases if ext['teji_id']))
        items=[EquipmentItem(tid,600+n,n,0,flags=n%2,wenxin=ext)
               for n,(tid,ext) in enumerate(pair)]
        last=COLLECTION_SLOTS-1
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'role.json'
            mall,engine=self.wenxin_fixture(path,items)
            mall.persist()
            stale,_=self.wenxin_fixture(path,[],nonce='stale-before-collection')
            for slot in (0,1):
                data=self.move_request([(2,slot,54,last-slot,0)],action=1)
                reply=engine.handle_request(0x3e80,data)
                self.assertEqual(self.move_result(reply),(1,0,items[slot].template_id,71))
            self.assertEqual(mall.store.state.items,[])
            collection=[replace(items[1],container=54,position=last-1),
                        replace(items[0],container=54,position=last)]
            loaded,again=self.wenxin_fixture(path,[],nonce='collection-relogin')
            self.assertEqual(loaded.store.state.wenxin_collection,collection)
            before=loaded.store.path.read_bytes()
            with self.assertRaisesRegex(PurchaseError,'其他会话'):
                stale.persist()
            self.assertEqual(loaded.store.path.read_bytes(),before)
            capacity=loaded.snapshot_packets()[0]
            cpu=CPU(capacity[12:])
            self.assertEqual(cpu.run(0x3adf170),(0,440))
            self.assertEqual(cpu.read(OUTPUT+4*54,4),COLLECTION_SLOTS)
            self.assertEqual(cpu.read(OUTPUT+4*(55+54),4),COLLECTION_SLOTS)
            invalid=self.move_request([(54,last,2,7,0),(54,last-1,2,7,0)],action=6)
            self.assertEqual(self.move_result(again.handle_request(0x3e80,invalid))[1],-120008)
            self.assertEqual(loaded.store.path.read_bytes(),before)
            extract=self.move_request([(54,last,2,7,0),(54,last-1,2,8,0)],action=6)
            with patch('native_inventory_store.atomic_replace',side_effect=OSError('transfer write failed')):
                with self.assertRaises(OSError):again.handle_request(0x3e80,extract)
            self.assertEqual(loaded.store.path.read_bytes(),before)
            replies=again.handle_request(0x3e80,extract)
            self.assertEqual(self.move_result(replies),(6,0,0,71))
            self.assertIn(build_update(clear=[(54,last-1),(54,last)]),replies)
            self.assertEqual(loaded.store.state.items,[replace(items[0],position=7),replace(items[1],position=8)])
            self.assertEqual(loaded.store.state.wenxin_collection,[])
            refill=self.move_request([(2,8,54,last,0)],action=1,sequence=2)
            self.assertEqual(self.move_result(again.handle_request(0x3e80,refill))[1],0)
            latest=loaded.store.path.read_bytes()
            replay=again.handle_request(0x3e80,extract)
            self.assertEqual(self.move_result(replay),(6,0,0,71))
            self.assertIn(build_update(clear=[(54,last-1)]),replay)
            self.assertNotIn(build_update(clear=[(54,last-1),(54,last)]),replay)
            self.assertEqual(loaded.store.path.read_bytes(),latest)

    def test_collection_realm_and_inventory_validation(self):
        tid,ext=next(self.cases())
        item=EquipmentItem(tid,600,0,0,flags=1,wenxin=ext)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'role.json'
            mall,engine=self.wenxin_fixture(path,[item],level=91)
            move=self.move_request([(2,0,54,0,0)],action=1)
            self.assertEqual(self.move_result(engine.handle_request(0x3e80,move))[1],-7822706)
            mall.persist()
            before=mall.store.path.read_bytes()
            for entry in (replace(item,container=54,wenxin=None),
                          replace(item,position=1,container=54),
                          replace(item,guid=601,position=COLLECTION_SLOTS,container=54),
                          replace(item,guid=602,container=2)):
                proposed=copy.deepcopy(mall.store.state)
                proposed.wenxin_collection=[entry]
                with self.assertRaises(PurchaseError):mall.store._commit(proposed)
                self.assertEqual(mall.store.path.read_bytes(),before)
            old=json.loads(before)
            old['version']=75
            path=Path(folder)/'legacy.mall.json'
            path.write_text(json.dumps(old),encoding='utf8')
            historical=path.read_bytes()
            migrated=PurchaseStore(path,ACTOR,self.policies)
            self.assertEqual(migrated.state.wenxin_collection,[])
            self.assertEqual(migrated.state.items,[item])
            self.assertEqual(path.read_bytes(),historical)

    def test_collection_decomposition_full_bag_and_slot_reuse(self):
        tid,ext=next(self.cases())
        item=EquipmentItem(tid,600,0,0,flags=1,wenxin=ext)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'role.json'
            mall,engine=self.wenxin_fixture(path,[item])
            move=self.move_request([(2,0,54,11,0)],action=1)
            self.assertEqual(self.move_result(engine.handle_request(0x3e80,move))[1],0)
            full=[NormalItem(150300,1000+n,1,n,flags=1) for n in range(mall.store.state.bag_slots)]
            mall.store.commit_inventory(full,mall.store.state.powers,mall.store.state.ready_at)
            mall._restore()
            before=mall.store.path.read_bytes()
            request=self.decompose_request([11],container=COLLECTION_CONTAINER)
            self.assertEqual(self.result_code(engine.handle_request(0x1b3f,request)),-7822725)
            self.assertEqual(mall.store.path.read_bytes(),before)
            mall.store.commit_inventory(full[1:],mall.store.state.powers,mall.store.state.ready_at)
            mall._restore()
            replies=engine.handle_request(0x1b3f,request)
            self.assertEqual(self.result_code(replies),0)
            self.assertIn(build_update(clear=[(54,11)]),replies)
            self.assertEqual(mall.store.state.wenxin_collection,[])
            self.assertTrue(any(i.template_id==33350032 and i.flags==1 and i.count==1 for i in mall.store.state.items))
            new_item=replace(item,guid=601,position=1)
            items=[i for i in mall.store.state.items if i.position!=1]+[new_item]
            mall.store.commit_inventory(items,mall.store.state.powers,mall.store.state.ready_at)
            mall._restore()
            refill=self.move_request([(2,1,54,11,0)],action=1,sequence=2)
            self.assertEqual(self.move_result(engine.handle_request(0x3e80,refill))[1],0)
            latest=mall.store.path.read_bytes()
            replies=engine.handle_request(0x1b3f,request)
            self.assertEqual(self.result_code(replies),0)
            self.assertNotIn(build_update(clear=[(54,11)]),replies)
            self.assertEqual(mall.store.state.wenxin_collection,[replace(new_item,position=11,container=54)])
            self.assertEqual(mall.store.path.read_bytes(),latest)

    def test_original_batch_transfer_decoder_contract(self):
        for count in (2,128,129):
            rows=[(54,i,2,i+8,0) for i in range(count)]
            request=self.move_request(rows,action=6)
            cpu=CPU(request[28:])
            if count>128:
                self.assertEqual(cpu.run(0x3b0c130),(0xfffffff9,5))
                with self.assertRaises(ValueError):decode_batch_transfer(request)
                continue
            self.assertEqual(cpu.run(0x3b0c130),(0,len(request)-28))
            decoded=decode_batch_transfer(request)
            self.assertEqual((decoded['action'],len(decoded['rows']),decoded['callback']),(6,count,71))
            self.assertEqual(cpu.read(OUTPUT+0x50a,4),decoded['callback'])

    def test_all_client_equip_templates_can_be_saved_in_original_realm_positions(self):
        cases=[(tid,ext) for tid,ext in self.cases() if tid in client_equip_realms()]
        self.assertEqual(len(cases),45)
        items=[EquipmentItem(tid,5000+n,n,0,container=54,flags=n%2,wenxin=ext)
               for n,(tid,ext) in enumerate(cases)]
        pages=[]
        for quality in range(2,7):
            by_realm={i.wenxin['xinjing_id']:i.guid for i in items if catalog()[0][i.template_id][1]==f'ITEM_QUALITY_{quality}'}
            pages.append(dict(name=f'武学方案{quality}',guids=[by_realm[realm] for realm in range(1,10)]))
        loadout=dict(active=4,pages=pages)
        body=wenxin_wire.encode_loadout(loadout)
        self.assertEqual(wenxin_wire.decode_loadout(body),loadout)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'role.json'
            mall,engine=self.wenxin_fixture(path,[])
            proposed=copy.deepcopy(mall.store.state);proposed.wenxin_collection=items
            mall.store._commit(proposed)
            raw=struct.pack('>IIQQI',28+len(body),0x1b41,1,ACTOR,0x1b41)+body
            replies=engine.handle_request(0x1b41,raw)
            self.assertIn(wenxin_wire.loadout_result(),replies)
            synced=next(p for p in replies if p[4:8]==bytes.fromhex('00001b32'))
            cpu=CPU(synced[8:]);cpu.reg['r8']=3
            self.assertEqual(cpu.run(0x3cbddd0),(0,len(synced)-8))
            self.assertEqual(wenxin_wire.decode_loadout(synced[45:-12]),loadout)
            loaded,_=self.wenxin_fixture(path,[],nonce='plan-relogin')
            self.assertEqual(loaded.store.state.cultivation['fusion']['loadout'],loadout)
            self.assertEqual(loaded.store.state.wenxin_collection,items)

    def test_loadout_invalid_slot_foreign_guid_and_stale_write_are_rejected(self):
        tid,ext=next(self.cases())
        item=EquipmentItem(tid,600,0,0,container=54,flags=1,wenxin=ext)
        def req(body,seq=1):
            return struct.pack('>IIQQI',28+len(body),0x1b41,seq,ACTOR,0x1b41)+body
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'role.json'
            mall,engine=self.wenxin_fixture(path,[])
            proposed=copy.deepcopy(mall.store.state);proposed.wenxin_collection=[item]
            mall.store._commit(proposed)
            before=mall.store.path.read_bytes()
            stale,other=self.wenxin_fixture(path,[],nonce='stale-before-plan')
            for guids,code in (([0,600],-7822710),([60000],-7822708)):
                data=wenxin_wire.encode_loadout(dict(active=0,pages=[dict(name='待选',guids=guids)]))
                self.assertEqual(engine.handle_request(0x1b41,req(data)),[wenxin_wire.loadout_result(code)])
                self.assertEqual(mall.store.path.read_bytes(),before)
            loadout=dict(active=0,pages=[dict(name='起式',guids=[600])])
            data=wenxin_wire.encode_loadout(loadout)
            self.assertEqual(engine.handle_request(0x1b41,req(b'\x01'+data[1:])),[wenxin_wire.loadout_result(-7822722)])
            with patch('native_inventory_store.atomic_replace',side_effect=OSError('plan write failed')):
                self.assertEqual(engine.handle_request(0x1b41,req(data)),[wenxin_wire.loadout_result(-7822708)])
            self.assertEqual(mall.store.path.read_bytes(),before)
            self.assertIn(wenxin_wire.loadout_result(),engine.handle_request(0x1b41,req(data)))
            saved=mall.store.path.read_bytes()
            self.assertEqual(other.handle_request(0x1b41,req(data)),[wenxin_wire.loadout_result(-7822708)])
            self.assertEqual(stale.store.path.read_bytes(),saved)
