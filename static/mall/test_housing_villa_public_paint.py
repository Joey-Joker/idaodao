"""公摊草皮/地面紧排行距、世界账本与混合事务；只使用临时存档。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from housing_furniture import HousingFurniture
import housing_villa_auction as auction
import housing_villa_grass as grass
import housing_villa_ground as ground
import housing_villa_shared_water as shared
import native_purchase_store as saves
from skill_protocol import response
from static.mall import test_housing_villa_public_water as fixtures
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.inspect_villa_public_paint_20261202 import dimensions as native_dimensions
from static.mall.test_housing_placement_protocol import native_decode, request
from static.mall.test_housing_villa_grass import land_payload as grass_payload
from static.mall.test_housing_villa_ground import land_payload as ground_payload


class VillaPublicPaintTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPublicWaterTests()
        self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa, self.travel = self.base.housing, self.base.villa, self.base.travel
        self.home, self.land, self.public = self.base.home, self.base.land, self.base.public

    def frame(self, codec, rows=None, *, housing=None, style=1, add=1):
        housing = self.housing if housing is None else housing
        if rows is None:
            slots = ((1, 1, 5),) if codec is grass else ((1, 1, (5,4,3,2,1)),)
            rows = [(self.public, slots, self.base.version(self.public))]
        payloads = [grass_payload(land, version, slots=slots, style=style, add=add) if codec is grass
                    else ground_payload(land, version, slots=slots) for land, slots, version in rows]
        return request(codec.REQUEST, struct.pack('>i', len(rows))+b''.join(payloads), actor=housing.store.actor)

    def submit(self, codec, packet=None, *, error=0, housing=None):
        housing = self.housing if housing is None else housing
        packet = self.frame(codec, housing=housing) if packet is None else packet
        packets = HousingFurniture.handle_request(housing, codec.REQUEST, packet)
        self.assertEqual(codec.decode_reply(packets[0][12:])[0], error)
        for p in packets:
            mid = int.from_bytes(p[4:8], 'big')
            if mid in (codec.REPLY, codec.SYNC, 0x7303):
                self.assertEqual(native_decode(mid, p[12:]), (0, len(p)-12))
        return packets

    def mixed(self, codec):
        slots = ((1, 1, 5),) if codec is grass else ((1, 1, (5,4,3,2,1)),)
        return self.frame(codec, [(land, slots, self.base.version(land))
                                 for land in (self.home, self.public, self.land)])

    def configure(self, slot):
        sources = self.base.configure_public(slot)
        self.home, self.land, self.public = self.base.home, self.base.land, self.base.public
        return sources

    def test_all_catalog_dimensions_match_original_native_arithmetic(self):
        for tid, row in fixtures.catalog.lands().items():
            for codec in (grass, ground):
                land = 0x7300000000000000 | tid
                got = native_dimensions('grass' if codec is grass else 'ground',
                                        int(row['iLengthX']), int(row['iLengthY']))
                self.assertEqual(codec.dimensions(land), tuple(got['grid']))

    def test_horizontal_grass_compact_persistence_full_wire_and_native_nibbles(self):
        slots = ((0,0,1),(1,0,2),(93,0,3),(0,1,4),(93,1,15))
        packets = self.submit(grass, self.frame(grass, [(self.public, slots, 0)]))
        data = bytes.fromhex(self.base.saved()['grass']['1'])
        self.assertEqual(len(data), 94)
        self.assertEqual((data[0],data[46],data[47],data[-1]), (0x21,0x30,0x04,0xF0))
        cpu = CPU(packets[1][12:]);cpu.reg.update(rdx=grass.SYNC, r8=STREAM)
        self.assertEqual(cpu.run(0x3BB73C0), (0, len(packets[1])-12))
        self.assertEqual(cpu.read(OUTPUT+16,4), 4418)
        self.assertEqual(cpu.bytes(OUTPUT+20,94), data)
        self.assertEqual(cpu.bytes(OUTPUT+20+94,4418-94), bytes(4418-94))

    def test_vertical_grass_uses_two_pixel_rows_and_rejects_third_column(self):
        self.configure(34)
        self.submit(grass, self.frame(grass, [(self.public,((0,1,7),(1,93,11)),0)]))
        data = bytes.fromhex(self.base.saved()['grass']['1'])
        self.assertEqual((len(data), data[1], data[93]), (94,7,0xB0))
        before = self.base.snapshot()
        for x,y in ((2,0),(0,94)):
            self.submit(grass,self.frame(grass,[(self.public,((x,y,5),),1)]),error=-1)
            self.assertEqual(self.base.snapshot(),before)

    def test_intersection_grass_and_ground_require_four_holders_and_no_role_custodian(self):
        sources = self.configure(57);before = [s.path.read_bytes() for s in sources]
        self.submit(grass)
        self.assertEqual(self.base.saved()['grass']['1'], '0050')
        self.submit(ground)
        self.assertEqual(self.base.saved()['ground'], [[1,1,5,4,3,2,1]])
        self.assertEqual(len(self.base.saved()['holders']),4)
        self.assertEqual(self.base.saved()['next_guid'],1)
        self.assertEqual([s.path.read_bytes() for s in sources],before)

    def test_ground_keeps_full_17672_byte_layers_and_actual_width_stride(self):
        slots = ((0,0,(1,2,3,4,5)),(1,0,(15,14,13,12,11)),
                 (187,0,(7,6,5,4,3)),(0,1,(8,7,6,5,4)),(187,3,(0,0,0,0,15)))
        packets = self.submit(ground,self.frame(ground,[(self.public,slots,0)]))
        cpu = CPU(packets[1][12:]);cpu.reg.update(rdx=ground.SYNC,r8=STREAM)
        self.assertEqual(cpu.run(0x3BB73C0),(0,len(packets[1])-12))
        for channel in range(5):
            base = OUTPUT+12+channel*(17672+4)
            self.assertEqual(cpu.read(base,4),17672)
            for x,y,values in slots:
                i=y*188+x
                self.assertEqual(cpu.read(base+4+i//2,1) >> (i%2*4)&15,values[channel])
        self.assertEqual(self.base.saved()['ground'],[[x,y,*v] for x,y,v in slots])

    def test_vertical_ground_uses_four_pixel_rows(self):
        self.configure(34)
        slots=((0,1,(1,2,3,4,5)),(3,187,(15,14,13,12,11)))
        packets=self.submit(ground,self.frame(ground,[(self.public,slots,0)]))
        for channel in range(5):
            data=packets[1][28+channel*(17672+4):28+channel*(17672+4)+17672]
            self.assertEqual(grass.density(data,4),slots[0][2][channel])
            self.assertEqual(grass.density(data,751),slots[1][2][channel])
        before=self.base.snapshot()
        for x,y in ((4,0),(0,188)):
            self.submit(ground,self.frame(ground,[(self.public,((x,y,(5,)),),1)]),error=-1)
            self.assertEqual(self.base.snapshot(),before)

    def test_public_grass_is_delta_saturates_and_erase_updates_all_styles(self):
        self.submit(grass);self.submit(grass)
        self.submit(grass);self.submit(grass)
        self.submit(grass,self.frame(grass,style=5))
        self.submit(grass,self.frame(grass,style=-1,add=0))
        self.assertEqual(grass.density(bytes.fromhex(self.base.saved()['grass']['1']),95),10)
        self.assertNotIn('5',self.base.saved()['grass'])
        packets=self.submit(grass,self.frame(grass,style=-1,add=0))
        self.assertEqual(grass.density(bytes.fromhex(self.base.saved()['grass']['1']),95),5)
        packets=self.submit(grass,self.frame(grass,style=-1,add=0))
        self.assertNotIn('grass',self.base.saved())
        self.assertEqual(grass.visible(packets[1]),(self.public,False))

    def test_public_ground_absolute_partial_channels_zero_channels_and_explicit_zero(self):
        self.submit(ground);self.submit(ground)
        self.assertEqual(self.base.saved()['ground'],[[1,1,5,4,3,2,1]])
        self.submit(ground,self.frame(ground,[(self.public,((1,1,(8,)),),2)]))
        self.assertEqual(self.base.saved()['ground'],[[1,1,8,0,0,0,0]])
        self.submit(ground,self.frame(ground,[(self.public,((1,1,(0,0,0,0,0)),),3)]))
        self.assertEqual(self.base.saved()['ground'],[[1,1,0,0,0,0,0]])
        packets=self.submit(ground,self.frame(ground,[(self.public,((1,1,()),),4)]))
        self.assertNotIn('ground',self.base.saved())
        self.assertEqual(ground.visible(packets[1]),(self.public,False))

    def test_public_only_saves_world_and_leaves_role_inventory_money_and_ids_unchanged(self):
        before=self.base.snapshot()
        self.submit(grass);self.submit(ground)
        self.assertEqual(self.base.snapshot()[:2],before[:2])
        self.assertEqual((self.store.state,self.owner.state),before[3:])
        self.assertEqual((self.base.saved()['version'],self.base.saved()['next_guid']),(2,1))
        fresh=saves.PurchaseStore(self.store.path,self.store.actor,self.store.policies)
        self.assertEqual(auction.world_state(fresh),self.base.world())

    def test_mixed_world_and_two_role_transactions_preserve_each_other(self):
        self.base.submit(self.base.frame(self.base.seam()))
        water={land:deepcopy((self.base.saved() if land==self.public else
            (self.store if land==self.home else self.owner).state.villa_furniture)['water'])
               for land in (self.home,self.public,self.land)}
        for codec,field in ((grass,'grass'),(ground,'ground')):
            packets=self.submit(codec,self.mixed(codec))
            self.assertEqual(len(packets),7)
            for land,version in codec.decode_reply(packets[0][12:])[1]:
                layout=self.base.saved() if land==self.public else (self.store if land==self.home else self.owner).state.villa_furniture
                self.assertEqual(layout['version'],version)
                self.assertIn(field,layout)
                self.assertEqual(layout['water'],water[land])
        for layout in (self.base.saved(),self.store.state.villa_furniture,self.owner.state.villa_furniture):
            self.assertIn('grass',layout);self.assertIn('ground',layout)

    def test_later_water_edit_preserves_both_paint_fields_and_shared_version(self):
        self.submit(grass);self.submit(ground)
        before=deepcopy(self.base.saved())
        self.base.submit()
        after=self.base.saved()
        self.assertEqual((after['grass'],after['ground']),(before['grass'],before['ground']))
        self.assertEqual(after['version'],3)

    def test_replay_survives_later_other_terrain_edits_and_has_no_notifications(self):
        partner,observer,travel=self.base.partner()
        commands=[]
        for codec in (grass,ground):
            packet=self.mixed(codec);packets=self.submit(codec,packet)
            commands.append((codec,packet,packets[0]));observer.poll(travel)
        self.base.submit();observer.poll(travel)
        before=self.base.snapshot()
        for codec,packet,ack in commands:
            self.assertEqual(self.submit(codec,packet),[ack])
            self.assertEqual(observer.edits,[])
            self.assertEqual(self.base.snapshot(),before)

    def test_stale_version_and_version_limit_reject_without_writes(self):
        for codec in (grass,ground):
            self.submit(codec)
            before=self.base.snapshot()
            slots=((1,0,3),) if codec is grass else ((1,0,(3,)),)
            self.submit(codec,self.frame(codec,[(self.public,slots,0)]),error=-1)
            self.assertEqual(self.base.snapshot(),before)
        world=self.base.world();world['shared_water'][str(self.public)]['version']=2**31-1
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
        before=self.base.snapshot()
        for codec in (grass,ground):
            self.submit(codec,error=-1);self.assertEqual(self.base.snapshot(),before)

    def test_unmeasured_public_and_owner_mismatch_or_loaded_scope_are_rejected(self):
        before=self.base.snapshot()
        self.villa.surfaces.pop(self.public)
        for codec in (grass,ground):self.submit(codec,error=-1)
        self.villa.surfaces[self.public]=50117.75
        self.villa.owners[self.public]=self.store.actor
        for codec in (grass,ground):self.submit(codec,error=-1)
        self.villa.owners[self.public]=0;self.villa.access.pop(self.public)
        for codec in (grass,ground):self.submit(codec,error=-1)
        self.assertEqual(self.base.snapshot(),before)

    def test_invalid_second_area_rolls_back_every_role_and_world(self):
        before=self.base.snapshot()
        for codec in (grass,ground):
            slots=((0,2,1),) if codec is grass else ((0,4,(1,)),)
            good=((1,1,5),) if codec is grass else ((1,1,(5,)),)
            self.submit(codec,self.frame(codec,[(self.home,good,0),(self.public,slots,0)]),error=-1)
            self.assertEqual(self.base.snapshot(),before)

    def test_public_invalid_duplicate_density_and_request_counts_do_not_write(self):
        before=self.base.snapshot()
        for codec in (grass,ground):
            slots=((1,1,16),) if codec is grass else ((1,1,(16,)),)
            self.submit(codec,self.frame(codec,[(self.public,slots,0)]),error=-1)
            slots=((1,1,5),)*2 if codec is grass else ((1,1,(5,)),)*2
            self.submit(codec,self.frame(codec,[(self.public,slots,0)]),error=-1)
            p=self.frame(codec)
            for bad in (p[:-1],p+b'\0',request(codec.REQUEST,struct.pack('>i',12),actor=self.store.actor)):
                self.assertEqual(HousingFurniture.handle_request(self.housing,codec.REQUEST,bad),[])
        self.assertEqual(self.base.snapshot(),before)

    def test_observers_once_and_cumulative_queue_check_happens_before_commit(self):
        _,observer,travel=self.base.partner()
        for codec in (grass,ground):
            before=self.base.snapshot()
            with patch('native_raid_team.MAX_OUTBOX',5):self.submit(codec,self.mixed(codec),error=-1)
            self.assertEqual(self.base.snapshot(),before);self.assertEqual(observer.edits,[])
            packets=self.submit(codec,self.mixed(codec))
            self.assertEqual(observer.poll(travel)[:6],packets[1:])
            self.assertEqual(observer.poll(travel),[])

    def test_journal_precommit_failure_preserves_both_roles_world_and_observer(self):
        _,observer,_=self.base.partner();before=self.base.snapshot()
        original=saves._replace_purchase_bytes
        def fail(path,data):
            if path.name==saves._FAMILY_JOURNAL:raise OSError('isolated public-paint precommit')
            return original(path,data)
        with patch.object(saves,'_replace_purchase_bytes',side_effect=fail):
            for codec in (grass,ground):self.submit(codec,self.mixed(codec),error=-1)
        self.assertEqual(self.base.snapshot(),before);self.assertEqual(observer.edits,[])
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())

    def test_world_failure_after_durable_journal_recovers_mixed_transaction_and_replay(self):
        original=saves._replace_purchase_bytes
        def fail(path,data):
            if path.name==auction.WORLD_FILE:raise OSError('isolated public-paint durable world')
            return original(path,data)
        for codec,field in ((grass,'grass'),(ground,'ground')):
            packet=self.mixed(codec)
            with patch.object(saves,'_replace_purchase_bytes',side_effect=fail):packets=self.submit(codec,packet)
            self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
            self.assertIn(field,self.base.saved())
            for source in (self.store,self.owner):
                fresh=saves.PurchaseStore(source.path,source.actor,source.policies)
                self.assertIn(field,fresh.state.villa_furniture)
            before=self.base.snapshot()
            self.assertEqual(self.submit(codec,packet),[packets[0]])
            self.assertEqual(self.base.snapshot(),before)

    def test_role_failure_after_durable_journal_recovers_mixed_changes(self):
        original=saves._replace_purchase_bytes
        def fail(path,data):
            if path==self.owner.path:raise OSError('isolated public-paint durable owner')
            return original(path,data)
        for codec,field in ((grass,'grass'),(ground,'ground')):
            packet=self.mixed(codec)
            with patch.object(saves,'_replace_purchase_bytes',side_effect=fail):packets=self.submit(codec,packet)
            self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
            fresh=saves.PurchaseStore(self.owner.path,self.owner.actor,self.owner.policies)
            self.assertIn(field,fresh.state.villa_furniture);self.assertIn(field,self.base.saved())
            self.assertEqual(self.submit(codec,packet),[packets[0]])

    def test_public_only_world_failure_after_journal_recovers_without_role_writes(self):
        original=saves._replace_purchase_bytes;roles=self.base.snapshot()[:2]
        def fail(path,data):
            if path.name==auction.WORLD_FILE:raise OSError('isolated world-only paint recovery')
            return original(path,data)
        for codec in (grass,ground):
            packet=self.frame(codec)
            with patch.object(saves,'_replace_purchase_bytes',side_effect=fail):packets=self.submit(codec,packet)
            self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
            self.assertEqual(self.base.saved()['version'],1 if codec is grass else 2)
            self.assertEqual(self.base.snapshot()[:2],roles)
            before=self.base.snapshot();self.assertEqual(self.submit(codec,packet),[packets[0]])
            self.assertEqual(self.base.snapshot(),before)

    def test_intersection_ground_last_pixel_and_invalid_terrain_dimensions(self):
        self.configure(58)
        packets=self.submit(ground,self.frame(ground,[(self.public,((3,3,(1,2,3,4,5)),),0)]))
        for channel in range(5):
            self.assertEqual(packets[1][28+channel*(17672+4)+7] >> 4,channel+1)
        before=self.base.snapshot()
        self.submit(ground,self.frame(ground,[(self.public,((4,0,(1,)),),1)]),error=-1)
        self.submit(grass,self.frame(grass,[(self.public,((2,0,1),),1)]),error=-1)
        self.assertEqual(self.base.snapshot(),before)

    def test_same_grass_and_ground_packets_with_new_connection_nonce_are_stale(self):
        for codec in (grass,ground):
            packet=self.frame(codec);self.submit(codec,packet);before=self.base.snapshot()
            nonce=self.housing.nonce;self.housing.nonce+='-new-connection'
            try:self.submit(codec,packet,error=-1)
            finally:self.housing.nonce=nonce
            self.assertEqual(self.base.snapshot(),before)

    def test_receipt_history_is_shared_by_water_grass_and_ground(self):
        self.base.submit();water=self.base.saved()['water'];guid=self.base.saved()['next_guid']
        for codec in (grass,ground,grass,ground):
            with patch('housing_villa_placement.EDIT_HISTORY',3):self.submit(codec)
        record=self.base.saved()
        self.assertEqual(len(record['receipts']),3)
        self.assertEqual(record['version'],5)
        self.assertEqual(record['water'],water);self.assertEqual(record['next_guid'],guid)

    def test_cross_actor_grass_and_ground_same_version_have_one_winner(self):
        partner,_,_=self.base.partner()
        for first,second in ((grass,ground),(ground,grass)):
            p=self.frame(first);q=self.frame(second,housing=partner)
            with ThreadPoolExecutor(max_workers=2) as pool:
                jobs=[pool.submit(HousingFurniture.handle_request,h,c.REQUEST,packet)
                      for h,c,packet in ((self.housing,first,p),(partner,second,q))]
                codes=[c.decode_reply(job.result(timeout=10)[0][12:])[0] for c,job in zip((first,second),jobs)]
            self.assertEqual(sorted(codes),[-1,0])
        self.assertEqual(self.base.saved()['version'],2)

    def test_full_query_reload_and_idle_poll_restore_paint_without_writes(self):
        self.submit(grass);self.submit(ground);before=self.base.snapshot()
        packets=self.villa.building_query(request(0x71B5,bytes(4),actor=self.store.actor))
        for codec,field in ((grass,'grass'),(ground,'ground')):
            self.assertIn(codec.snapshot(self.public,self.base.saved()[field]),packets)
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel),[])
        packets=self.villa.poll(self.travel)
        for codec,field in ((grass,'grass'),(ground,'ground')):
            self.assertIn(codec.snapshot(self.public,self.base.saved()[field]),packets)
        self.assertEqual(self.villa.poll(self.travel),[])
        self.assertEqual(self.base.snapshot(),before)

    def test_revocation_clears_paint_and_permission_rejoin_restores_same_holders(self):
        self.submit(grass);self.submit(ground);saved=deepcopy(self.base.saved())
        self.base.union(False);packets=self.villa.poll(self.travel)
        for codec in (grass,ground):
            self.assertIn(codec.snapshot(self.public),packets)
            self.submit(codec,error=-1)
        self.assertEqual(self.base.saved(),saved)
        self.base.union(True);self.assertEqual(self.villa.poll(self.travel),[])
        packets=self.villa.poll(self.travel)
        self.assertIn(grass.snapshot(self.public,saved['grass']),packets)
        self.assertIn(ground.snapshot(self.public,saved['ground']),packets)
        self.assertEqual(self.base.saved(),saved)

    def test_new_holder_gets_empty_generation_and_old_replay_cannot_paint_it(self):
        from role_appearance_store import store_path
        old=[]
        for codec in (grass,ground):
            p=self.frame(codec);self.submit(codec,p);old.append((codec,p))
        saved=deepcopy(self.base.saved());actor=self.owner.actor+1
        buyer=saves.PurchaseStore(store_path(self.store.path.parent,actor),actor,{},wall_clock=self.store.wall_clock)
        buyer._commit(deepcopy(buyer.state))
        world=self.base.world();world['lots'][str(self.land)][0]=actor
        world['formal_unions']=[dict(members=[self.store.actor,actor],created=self.base.base.base.now)]
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
        for codec,p in old:self.submit(codec,p,error=-1)
        self.villa.poll(self.travel);self.assertEqual(self.villa.poll(self.travel),[])
        packets=self.villa.poll(self.travel)
        holders=shared.eligible(self.base.world(),self.store.actor)[self.public]
        blank=shared.layout(self.base.world(),self.public,holders)
        self.assertEqual(blank['version'],3);self.assertNotIn('grass',blank);self.assertNotIn('ground',blank)
        for codec,p in old:self.submit(codec,p,error=-1)
        self.assertEqual(self.base.saved(),saved)
        self.submit(grass,self.frame(grass,[(self.public,((0,0,7),),3)]))
        self.assertEqual(self.base.saved()['version'],4)
        self.assertNotIn('ground',self.base.saved())
        self.assertEqual(self.base.saved()['grass']['1'][:2],'07')
        self.assertEqual(self.base.saved()['next_guid'],saved['next_guid'])

    def test_world_validation_rejects_wrong_shape_pixels_and_receipt_domain(self):
        self.submit(grass);self.submit(ground);original=self.base.world();before=self.base.snapshot()
        for mutate in (lambda r:r.__setitem__('grass',{'1':'00'*4418}),
                       lambda r:r.__setitem__('grass',{'6':'00'*94}),
                       lambda r:r.__setitem__('ground',[[0,4,1,2,3,4,5]]),
                       lambda r:r.__setitem__('ground',[[188,0,1,2,3,4,5]]),
                       lambda r:r.__setitem__('receipts',{'a'*64:grass.reply(((self.public,3),)).hex()}),
                       lambda r:r.__setitem__('receipts',{'a'*64:ground.reply(((self.public,2),(9,1))).hex()}),
                       lambda r:r.__setitem__('receipts',{'a'*64:grass.reply(((self.public,1),),error=-1).hex()})):
            world=deepcopy(original);mutate(world['shared_water'][str(self.public)])
            with self.assertRaises(saves.PurchaseError):auction.encode_world(world)
        self.assertEqual(self.base.snapshot(),before)

    def test_partial_or_inconsistent_shared_receipts_fail_closed(self):
        for codec in (grass,ground):
            packet=self.mixed(codec);self.submit(codec,packet)
            world=self.base.world();record=world['shared_water'][str(self.public)]
            token=next(reversed(record['receipts']));encoded=record['receipts'].pop(token)
            saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
            before=self.base.snapshot();self.submit(codec,packet,error=-1)
            self.assertEqual(self.base.snapshot(),before)
            versions=codec.decode_reply(bytes.fromhex(encoded)[12:])[1]
            record['receipts'][token]=codec.reply(tuple((land,version) for land,version in versions if land!=self.home)).hex()
            saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
            before=self.base.snapshot();self.submit(codec,packet,error=-1)
            self.assertEqual(self.base.snapshot(),before)


if __name__ == '__main__':
    unittest.main()
