"""临时存档验证原地面五层绝对密度、默认层和正确土地事务。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_grass as grass
import housing_villa_ground as ground
import housing_villa_placement as placement
import native_purchase_store as saves
from housing_furniture import HousingFurniture
from housing_placement_protocol import VILLA_MOVE, VILLA_RECYCLE
from skill_protocol import response
from static.mall import test_housing_villa_water as fixtures
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_placement_protocol import native_decode, request


VALUES = (5, 4, 3, 2, 1)


def land_payload(land, version, *, slots=((3, 4, VALUES),)):
    return ground.LAND.pack(version, land, len(slots))+b''.join(
        bytes((x, y, len(values)))+bytes(values) for x, y, values in slots)


class VillaGroundTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaWaterTests(); self.base.setUp(); self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa = self.base.housing, self.base.villa
        self.land, self.home = self.base.land, self.base.home

    def frame(self, *, land=None, version=None, slots=((3, 4, VALUES),)):
        land = self.land if land is None else land
        source = self.store if land == self.home else self.owner
        version = source.state.villa_furniture.get('version', 0) if version is None else version
        return request(ground.REQUEST, struct.pack('>i', 1)+land_payload(land, version, slots=slots), actor=self.store.actor)

    def multi(self, *, second_slots=((3, 4, VALUES),)):
        return request(ground.REQUEST, struct.pack('>i', 2)+land_payload(self.home,
            self.store.state.villa_furniture.get('version', 0), slots=((1, 2, (0, 15, 0, 0, 0)),))
            +land_payload(self.land, self.owner.state.villa_furniture['version'], slots=second_slots), actor=self.store.actor)

    def submit(self, packet=None, *, error=0):
        packet = self.frame() if packet is None else packet
        packets = HousingFurniture.handle_request(self.housing, ground.REQUEST, packet)
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), ground.REPLY)
        code, rows = ground.decode_reply(packets[0][12:]); self.assertEqual(code, error)
        return packets, rows

    def test_native_request_reply_and_full_snapshot_offsets(self):
        slots = ((0, 0, VALUES), (1, 0, (1, 2, 3, 4, 5)), (187, 0, (0, 15, 0, 0, 0)),
                 (0, 1, (0, 0, 15, 0, 0)), (187, 187, (0, 0, 0, 0, 15)))
        packet = self.frame(slots=slots)
        self.assertEqual(native_decode(ground.REQUEST, packet[28:]), (0, len(packet)-28))
        packets, rows = self.submit(packet)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x71C1, 0x71C2, 0x7303])
        self.assertEqual(rows, ((self.land, 8),))
        self.assertEqual(struct.unpack_from('>iQ', packets[0], 20), (8, self.land))
        for packet in packets:
            self.assertEqual(native_decode(int.from_bytes(packet[4:8], 'big'), packet[12:]), (0, len(packet)-12))
        cpu = CPU(packets[1][12:]); cpu.reg.update(rdx=ground.SYNC, r8=STREAM)
        self.assertEqual(cpu.run(0x3BB73C0), (0, 88392))
        self.assertEqual((cpu.read(OUTPUT, 8), cpu.read(OUTPUT+8, 4)), (self.land, 5))
        for channel in range(5):
            base = OUTPUT+12+channel*(17672+4)
            self.assertEqual(cpu.read(base, 4), 17672)
            self.assertEqual(cpu.read(base+4, 1), VALUES[channel] | (channel+1)<<4)
            for x, y, values in slots:
                index = y*188+x
                self.assertEqual(cpu.read(base+4+index//2, 1) >> (index%2*4) & 15, values[channel])
            self.assertEqual(cpu.read(base+4+3000, 1), 255 if channel == 0 else 0)
        self.assertEqual(self.owner.state.villa_furniture['ground'], [[x,y,*v] for x,y,v in slots])

    def test_absolute_density_replaces_and_partial_channels_match_original_defaults(self):
        self.submit(); self.submit(self.frame(slots=((3, 4, (1, 2, 3, 4, 5)),)))
        self.assertEqual(self.owner.state.villa_furniture['ground'], [[3,4,1,2,3,4,5]])
        for count in range(1, 6):
            values = tuple(range(1, count+1)); self.submit(self.frame(slots=((3, 4, values),)))
            self.assertEqual(self.owner.state.villa_furniture['ground'], [[3,4,*values,*([0]*(5-count))]])
        packets, _ = self.submit(self.frame(slots=((3, 4, ()),)))
        self.assertNotIn('ground', self.owner.state.villa_furniture)
        self.assertEqual(struct.unpack_from('>Qi', packets[1], 12), (self.land, 0))
        self.assertNotIn(self.land, self.villa.ground)

    def test_explicit_five_zero_channels_are_distinct_from_default_ground(self):
        packets, _ = self.submit(self.frame(slots=((3,4,(0,0,0,0,0)),)))
        self.assertEqual(self.owner.state.villa_furniture['ground'], [[3,4,0,0,0,0,0]])
        self.assertEqual(ground.visible(packets[1]), (self.land, True))
        self.assertIn(self.land, self.villa.ground)
        self.submit(self.frame(slots=((3,4,ground.DEFAULT),)))
        self.assertNotIn('ground', self.owner.state.villa_furniture)

    def test_owner_save_replay_after_later_edit_preserves_materials_and_guid(self):
        own_before = self.store.path.read_bytes()
        inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets), s.state.next_guid)
                     for s in (self.store, self.owner)]
        packet = self.frame(); packets, _ = self.submit(packet)
        self.submit(self.frame(slots=((10,11,(0,0,0,15,0)),)))
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture, self.owner.state.villa_furniture)
        before = self.base.snapshot(); self.assertEqual(self.submit(packet)[0], [packets[0]])
        self.assertEqual(self.base.snapshot(), before); self.assertEqual(self.store.path.read_bytes(), own_before)
        self.assertEqual([(s.state.items,s.state.furniture,s.state.wallets,s.state.next_guid)
                          for s in (self.store,self.owner)], inventory)

    def test_two_hundred_distinct_slots_persist_without_channel_normalization(self):
        slots = tuple((i%188, i//188, (15,15,15,15,15)) for i in range(200))
        packet = self.frame(slots=slots)
        self.assertEqual(native_decode(ground.REQUEST, packet[28:]), (0,len(packet)-28))
        self.submit(packet); self.assertEqual(len(self.owner.state.villa_furniture['ground']), 200)
        self.assertEqual(self.owner.state.villa_furniture['ground'][-1], [11,1,15,15,15,15,15])

    def test_invalid_density_coordinates_duplicates_and_stale_version_do_not_write(self):
        before = self.base.snapshot()
        for packet in (self.frame(version=6), self.frame(slots=()), self.frame(slots=((188,4,VALUES),)),
                self.frame(slots=((3,188,VALUES),)), self.frame(slots=((3,4,(16,0,0,0,0)),)),
                self.frame(slots=((3,4,VALUES),)*2)):
            with self.subTest(body=packet[28:].hex()):
                self.submit(packet,error=-1); self.assertEqual(self.base.snapshot(),before)
        draft = deepcopy(self.owner.state); draft.villa_furniture['version']=2**31-1; self.owner._commit(draft)
        before = self.base.snapshot(); self.submit(error=-1); self.assertEqual(self.base.snapshot(),before)

    def test_malformed_actor_counts_and_trailing_bytes_do_not_write(self):
        packet = self.frame(); before = self.base.snapshot()
        malformed = [packet[:-1],packet+b'\0',request(ground.REQUEST,packet[28:],actor=self.owner.actor)]
        malformed += [request(ground.REQUEST,struct.pack('>i',n),actor=self.store.actor) for n in (-1,12)]
        malformed += [request(ground.REQUEST,struct.pack('>i',1)+ground.LAND.pack(7,self.land,n),
                      actor=self.store.actor) for n in (-1,201)]
        malformed += [self.frame(slots=((3,4,(0,0,0,0,0,0)),))]
        for row in malformed:
            self.assertEqual(HousingFurniture.handle_request(self.housing,ground.REQUEST,row),[])
            self.assertEqual(self.base.snapshot(),before)
        self.submit(request(ground.REQUEST,struct.pack('>i',2)+packet[32:]*2,actor=self.store.actor),error=-1)
        self.assertEqual(self.base.snapshot(),before)

    def test_measurements_ready_scene_and_permission_are_required(self):
        packet=self.frame(); before=self.base.snapshot(); height=self.villa.surfaces.pop(self.land)
        self.submit(packet,error=-1); self.villa.surfaces[self.land]=height
        ready=self.villa.ready; self.villa.ready=None; self.submit(packet,error=-1);self.villa.ready=ready
        self.store.state.travel['instance']['phase']='loading';self.submit(packet,error=-1)
        self.store.state.travel['instance']['phase']='active'
        world=auction.world_state(self.store);world['formal_unions']=[]
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
        self.submit(packet,error=-1);self.assertEqual(self.base.snapshot(),before)

    def test_two_owner_atomic_save_and_replay(self):
        packet=self.multi();packets,rows=self.submit(packet)
        self.assertEqual(rows,((self.home,1),(self.land,8)))
        self.assertEqual(self.store.state.villa_furniture['ground'],[[1,2,0,15,0,0,0]])
        self.assertEqual(self.owner.state.villa_furniture['ground'],[[3,4,*VALUES]])
        for source in (self.store,self.owner):
            fresh=saves.PurchaseStore(source.path,source.actor,source.policies)
            self.assertEqual(fresh.state.villa_furniture,source.state.villa_furniture)
        before=self.base.snapshot();self.assertEqual(self.submit(packet)[0],[packets[0]])
        self.assertEqual(self.base.snapshot(),before)

    def test_invalid_second_land_does_not_commit_first(self):
        before=self.base.snapshot();self.submit(self.multi(second_slots=((188,4,VALUES),)),error=-1)
        self.assertEqual(self.base.snapshot(),before)

    def test_observer_once_and_cumulative_queue_limits(self):
        from native_raid_team import MAX_OUTBOX
        _,observer,travel=self.base.base.owner_view()
        packet=self.frame();packets,_=self.submit(packet)
        self.assertEqual(observer.poll(travel),[*packets[1:],placement.warehouse_snapshot(self.owner.state)])
        self.assertEqual(observer.poll(travel),[]);self.submit(packet);self.assertEqual(observer.poll(travel),[])
        self.assertIn(self.land,observer.ground)
        observer.edits=[b'pending']*(MAX_OUTBOX-1);before=self.base.snapshot()
        self.submit(error=-1);self.assertEqual(self.base.snapshot(),before)
        self.assertEqual(len(observer.edits),MAX_OUTBOX-1);observer.edits.clear()
        travel.terrain.take.return_value['points'].append(dict(key=str(self.home),ok=True,physical_z=50118.25))
        observer.loaded(None);self.assertEqual(observer.poll(travel),[]);self.assertTrue(observer.poll(travel))
        observer.edits=[b'pending']*(MAX_OUTBOX-3);before=self.base.snapshot()
        self.submit(self.multi(),error=-1);self.assertEqual(self.base.snapshot(),before)
        self.assertEqual(len(observer.edits),MAX_OUTBOX-3)

    def test_precommit_failure_preserves_saves_and_queue(self):
        _,observer,_=self.base.base.owner_view();before=self.base.snapshot()
        with patch.object(saves,'_replace_purchase_bytes',side_effect=OSError('isolated ground save failure')):
            self.submit(error=-1)
        self.assertEqual(self.base.snapshot(),before);self.assertEqual(observer.edits,[])

    def test_durable_partial_save_recovers_without_world_reread(self):
        import housing_villa_scene as scene
        replace_bytes,visitable=saves._replace_purchase_bytes,scene.visitable;durable=False
        def fail_owner(path,data):
            nonlocal durable
            if path==self.owner.path:
                durable=True;raise OSError('isolated durable ground failure')
            return replace_bytes(path,data)
        def before_commit_only(store):
            self.assertFalse(durable,'world reread after durable commit');return visitable(store)
        packet=self.multi()
        with patch.object(saves,'_replace_purchase_bytes',side_effect=fail_owner),patch.object(scene,'visitable',side_effect=before_commit_only):
            packets,_=self.submit(packet)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        fresh=saves.PurchaseStore(self.owner.path,self.owner.actor,self.owner.policies)
        self.assertEqual(fresh.state.villa_furniture['ground'],[[3,4,*VALUES]])
        before=self.base.snapshot();self.assertEqual(self.submit(packet)[0],[packets[0]])
        self.assertEqual(self.base.snapshot(),before)

    def test_same_version_concurrency_has_one_winner(self):
        packets=[self.frame(slots=((i,4,VALUES),)) for i in (3,5)]
        with ThreadPoolExecutor(max_workers=2) as executor:
            results=list(executor.map(lambda p:HousingFurniture.handle_request(self.housing,ground.REQUEST,p),packets))
        self.assertEqual(sorted(ground.decode_reply(r[0][12:])[0] for r in results),[-1,0])
        self.assertEqual(self.owner.state.villa_furniture['version'],8)
        self.assertEqual(len(self.owner.state.villa_furniture['ground']),1)

    def test_schema_269_migrates_and_corrupt_ground_or_receipt_is_rejected(self):
        document=json.loads(self.owner.path.read_bytes());document['version']=269
        self.owner.path.write_text(json.dumps(document,ensure_ascii=False),encoding='utf8')
        self.owner=saves.PurchaseStore(self.owner.path,self.owner.actor,self.owner.policies)
        self.base.owner=self.owner;self.base.base.owner_store=self.owner
        self.submit();self.assertEqual(json.loads(self.owner.path.read_bytes())['version'],saves.VERSION)
        original=self.owner.state.villa_furniture
        for bad in ({},[[3,4,1]],[[188,4,*VALUES]],[[3,4,True,4,3,2,1]],[[3,4,*VALUES]]*2,[[3,4,16,4,3,2,1]]):
            layout=deepcopy(original);layout['ground']=bad
            with self.assertRaises(ValueError):placement.validate(layout,self.owner.state.furniture)
        for body in (b'',struct.pack('>ii',0,1),struct.pack('>ii',0,12),struct.pack('>iiiQ',0,1,0,self.land)):
            layout=deepcopy(original);layout['receipts']={'a'*64:response(ground.REPLY,body).hex()}
            with self.assertRaises(ValueError):placement.validate(layout,self.owner.state.furniture)

    def test_water_grass_and_furniture_changes_preserve_ground_and_status(self):
        draft=deepcopy(self.owner.state);draft.villa_furniture['statuses']=[[self.base.base.entity.rid,30,1]]
        self.owner._commit(draft);self.submit();original=deepcopy(self.owner.state.villa_furniture['ground'])
        self.base.submit()
        grass_packet=request(grass.REQUEST,struct.pack('>i',1)+grass.LAND.pack(
            self.owner.state.villa_furniture['version'],self.land,1,1,1)+bytes((3,4,5)),actor=self.store.actor)
        self.assertEqual(grass.decode_reply(HousingFurniture.handle_request(self.housing,grass.REQUEST,grass_packet)[0][12:])[0],0)
        water=deepcopy(self.owner.state.villa_furniture['water']);grass_state=deepcopy(self.owner.state.villa_furniture['grass'])
        self.submit(self.frame(slots=((5,6,(0,0,15,0,0)),)))
        self.assertEqual(self.owner.state.villa_furniture['water'],water)
        self.assertEqual(self.owner.state.villa_furniture['grass'],grass_state)
        moved=replace(self.base.base.entity,position=(86500.,297600.,50117.375))
        self.base.base.edit(self.housing,mid=VILLA_MOVE,entity=moved,version=self.owner.state.villa_furniture['version'])
        self.assertEqual(self.owner.state.villa_furniture['ground'],original+[[5,6,0,0,15,0,0]])
        self.assertEqual(self.owner.state.villa_furniture['statuses'],[[moved.rid,30,1]])

    def test_full_query_and_scene_reload_restore_ground_without_writes(self):
        self.submit();before=self.base.snapshot()
        packets=self.villa.building_query(request(0x71B5,bytes(4),actor=self.store.actor))
        full=[p for p in packets if int.from_bytes(p[4:8],'big')==ground.SYNC];self.assertEqual(len(full),1)
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.base.base.travel),[])
        packets=self.villa.poll(self.base.base.travel);self.assertIn(full[0],packets)
        self.assertEqual(self.villa.ground,{self.land});self.assertEqual(self.base.snapshot(),before)

    def test_access_revocation_restores_default_ground_before_entity_removal(self):
        self.submit();packet=self.frame();before=self.base.snapshot()
        world=auction.world_state(self.store);world['formal_unions']=[]
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
        packets=self.villa.poll(self.base.base.travel)
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x71C2,0x7212,0x72F6,0x7304])
        self.assertEqual(ground.visible(packets[0]),(self.land,False));self.assertEqual(self.villa.ground,set())
        self.submit(packet,error=-1);self.assertEqual(self.base.snapshot(),before)


class VillaGroundSchemeTests(unittest.TestCase):
    def test_real_saved_scheme_four_rotations_and_default_restore(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests
        f=VillaSchemeApplyTests();f.setUp();self.addCleanup(f.doCleanups);f.measure_surface(50117.375)
        packet=request(ground.REQUEST,struct.pack('>i',1)+land_payload(f.land,f.store.state.villa_furniture['version']),actor=f.store.actor)
        self.assertEqual(ground.decode_reply(HousingFurniture.handle_request(f.housing,ground.REQUEST,packet)[0][12:])[0],0)
        f.save();saved=deepcopy(f.store.state.villa_schemes['slots']['0'])
        for rotation,expected in enumerate(((3,4),(4,184),(184,183),(183,3))):
            packets=f.submit(f.command(rotation=rotation))
            self.assertEqual(f.store.state.villa_furniture['ground'],[[*expected,*VALUES]])
            self.assertEqual(f.store.state.villa_schemes['slots']['0'],saved)
        draft=deepcopy(f.store.state);draft.villa_furniture.pop('ground');f.store._commit(draft)
        f.save(index=1);f.submit(f.command(pid=1));self.assertIn('ground',f.store.state.villa_furniture)
        packets=f.submit(f.command(pid=2));self.assertNotIn('ground',f.store.state.villa_furniture)
        full=next(p for p in packets if int.from_bytes(p[4:8],'big')==ground.SYNC)
        self.assertEqual(ground.visible(full),(f.land,False))

    def test_own_land_furniture_recycling_preserves_ground(self):
        from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests
        f=VillaSchemeApplyTests();f.setUp();self.addCleanup(f.doCleanups);f.measure_surface(50117.375)
        packet=request(ground.REQUEST,struct.pack('>i',1)+land_payload(f.land,f.store.state.villa_furniture['version']),actor=f.store.actor)
        HousingFurniture.handle_request(f.housing,ground.REQUEST,packet);original=deepcopy(f.store.state.villa_furniture['ground'])
        f.fixture.submit(VILLA_RECYCLE,f.fixture.frame(VILLA_RECYCLE,rows=(f.item.rid,),version=f.store.state.villa_furniture['version']))
        self.assertEqual(f.store.state.villa_furniture['ground'],original)
        self.assertEqual(placement.entities(f.store.state.villa_furniture),{})

    def test_two_owner_saved_scheme_half_turn_maps_ground_to_opposite_land(self):
        from static.mall.test_housing_villa_multi_transform import VillaMultiTransformTests
        f=VillaMultiTransformTests();f.setUp();self.addCleanup(f.doCleanups);f.measure(f.heights)
        sources=(f.store,f.owner)
        body=struct.pack('>i',2)+b''.join(land_payload(s.state.villa_furniture['land'],s.state.villa_furniture['version'],
            slots=((3+2*i,4+2*i,tuple(15 if channel==i+1 else 0 for channel in range(5))),)) for i,s in enumerate(sources))
        packets=HousingFurniture.handle_request(f.housing,ground.REQUEST,request(ground.REQUEST,body,actor=f.store.actor))
        self.assertEqual(ground.decode_reply(packets[0][12:])[0],0)
        saved=f.base.save();inventory=[(deepcopy(s.state.items),deepcopy(s.state.furniture),deepcopy(s.state.wallets)) for s in sources]
        command=f.base.command(rotation=2);packets=f.base.submit(command)
        self.assertEqual(f.store.state.villa_furniture['ground'],[[182,181,0,0,15,0,0]])
        self.assertEqual(f.owner.state.villa_furniture['ground'],[[184,183,0,15,0,0,0]])
        self.assertEqual([(s.state.items,s.state.furniture,s.state.wallets) for s in sources],inventory)
        self.assertEqual(f.store.state.villa_schemes['slots']['0'],saved)
        before=tuple(s.path.read_bytes() for s in sources)
        self.assertEqual(f.base.submit(command),[packets[0]]);self.assertEqual(tuple(s.path.read_bytes() for s in sources),before)


if __name__=='__main__':
    unittest.main()
