"""共建私地请求隐式包含公摊地形，所有写入均使用临时角色档。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from housing_placement_protocol import pack_create_entity
import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_grass as grass
import housing_villa_ground as ground
import housing_villa_placement as placement
import housing_villa_scheme_apply as apply
import housing_villa_scheme_terrain as terrain
import housing_villa_schemes as schemes
import housing_villa_shared_water as shared
import housing_villa_water as water
import native_purchase_store as saves
from static.mall import test_housing_villa_public_paint as fixtures
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaSchemeTerrainTests(unittest.TestCase):
    def setUp(self):
        self.base=fixtures.VillaPublicPaintTests();self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.store,self.owner=self.base.store,self.base.owner
        self.housing,self.villa,self.travel=self.base.housing,self.base.villa,self.base.travel
        self.home,self.land,self.public=self.base.home,self.base.land,self.base.public
        draft=deepcopy(self.store.state);draft.travel['instance']['id']=self.home
        other=next(iter(placement.entities(self.owner.state.villa_furniture).values()))
        attributes=catalog.lands()[catalog.local_lands()[self.home][2]]
        row=replace(other,rid=other.rid+1,parent=self.home,
                    position=(int(attributes['iPosX'])+800.,int(attributes['iPosY'])+800.,50118.25))
        draft.furniture.setdefault(row.template,0)
        draft.villa_furniture=dict(land=self.home,version=1,entities=[pack_create_entity(row).hex()],receipts={})
        self.store._commit(draft)
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel),[]);self.assertTrue(self.villa.poll(self.travel))
        self.lands=(self.home,self.land)

    def world(self):return auction.world_state(self.store)

    def public_record(self):return self.world()['shared_water'][str(self.public)]

    def seed(self):
        self.base.submit(grass,self.base.frame(grass,[(self.public,((93,1,11),),self.base.base.version(self.public))]))
        self.base.submit(ground,self.base.frame(ground,[(self.public,((187,3,(1,2,3,4,5)),),self.base.base.version(self.public))]))
        self.base.base.submit(self.base.base.frame([(self.public,((46,0,0,1),),1,self.base.base.version(self.public))]))

    def clear(self):
        self.base.submit(grass,self.base.frame(grass,[(self.public,((93,1,15),),self.base.base.version(self.public))],style=-1,add=0))
        self.base.submit(ground,self.base.frame(ground,[(self.public,((187,3,()),),self.base.base.version(self.public))]))
        self.base.base.submit(self.base.base.frame([(self.public,((46,0,0,0),),0,self.base.base.version(self.public))]))

    def save_frame(self,index=0):
        desc=b'public terrain\0';client=struct.pack('>II',0,len(desc))+desc+struct.pack('>ii',1795840000,0)
        return request(schemes.SAVE,struct.pack('>iii',0,index,len(self.lands))+
                       struct.pack(f'>{len(self.lands)}Q',*self.lands)+client,actor=self.store.actor)

    def save(self,index=0):
        packets=schemes.handle(self.housing,schemes.SAVE,self.save_frame(index))
        self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
        return deepcopy(self.store.state.villa_schemes['slots'][str(index)])

    def command(self,rotation=0):
        access=b'local\0'
        return request(apply.APPLY,struct.pack('>iQi',0,1,len(self.lands))+
                       struct.pack(f'>{len(self.lands)}Q',*self.lands)+struct.pack('>I',len(access))+access+
                       struct.pack('>i',rotation),actor=self.store.actor)

    def submit(self,packet=None,error=0):
        packets=apply.handle(self.housing,self.command() if packet is None else packet)
        self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],error)
        for p in packets:
            mid=int.from_bytes(p[4:8],'big')
            if mid==apply.APPLY_REPLY:
                cpu=CPU(p[12:]);cpu.reg.update(rdx=mid,r8=STREAM)
                self.assertEqual(cpu.run(0x3BAC610),(0,len(p)-12))
            elif mid in (0x71B6,grass.SYNC,ground.SYNC,0x7303):
                self.assertEqual(native_decode(mid,p[12:]),(0,len(p)-12))
        return packets

    def test_original_52_shapes_close_to_exact_shared_slots_in_all_four_grands(self):
        shapes=json.loads(catalog.SOURCE.with_name('villa_union_shapes_original_20261201.json').read_bytes())['patterns']
        for shape in shapes:
            for grand in range(4):
                ids=[0x7300000000000000 | grand<<32 | slot for slot in shape['slots']]
                self.assertEqual(terrain.shared_lands(ids),sorted(0x7300000000000000 | grand<<32 | slot for slot in shape['shared_slots']))
        self.assertEqual(terrain.shared_lands([self.home]),[])

    def test_private_only_request_freezes_all_public_fields_without_runtime_ownership_or_ids(self):
        self.seed();before=self.public_record();record=self.save()
        saved=record['public_terrain'][str(self.public)]
        self.assertEqual(set(saved),{'water','grass','ground'})
        self.assertEqual(saved['water'],{field:before['water'][field] for field in ('height','cells')})
        self.assertEqual((saved['grass'],saved['ground']),(before['grass'],before['ground']))
        self.assertEqual([row['land'] for row in record['layouts']],list(self.lands))
        self.assertEqual(self.public_record(),before)
        self.clear();self.assertEqual(self.store.state.villa_schemes['slots']['0'],record)

    def test_save_query_rename_reopen_and_native_detail_keep_private_land_array(self):
        self.seed();record=self.save()
        detail=schemes.detail(self.store.actor,1,record)
        cpu=CPU(detail[12:]);cpu.reg.update(rdx=schemes.DETAIL_REPLY,r8=STREAM)
        self.assertEqual(cpu.run(0x3BAC610),(0,len(detail)-12))
        self.assertEqual(cpu.read(OUTPUT+36,4),2)
        self.assertEqual([cpu.read(OUTPUT+40+i*8,8) for i in range(2)],list(self.lands))
        client=bytes.fromhex(record['client'])
        renamed=schemes.handle(self.housing,schemes.RENAME,request(schemes.RENAME,struct.pack('>iQ',0,1)+client,actor=self.store.actor))
        self.assertEqual(struct.unpack_from('>i',renamed[0],12)[0],0)
        fresh=saves.PurchaseStore(self.store.path,self.store.actor,self.store.policies)
        self.assertEqual(fresh.state.villa_schemes['slots']['0']['public_terrain'],record['public_terrain'])

    def test_schema_270_read_only_compatibility_and_next_save_writes_current(self):
        document=json.loads(self.store.path.read_bytes());document['version']=270
        original=json.dumps(document,ensure_ascii=False).encode()
        self.store.path.write_bytes(original)
        fresh=saves.PurchaseStore(self.store.path,self.store.actor,self.store.policies)
        self.assertEqual(self.store.path.read_bytes(),original)
        self.assertEqual(fresh.state.villa_furniture,self.store.state.villa_furniture)
        self.assertEqual(fresh.state.villa_schemes,self.store.state.villa_schemes)
        self.store=fresh;self.housing.store=fresh
        self.save();self.assertEqual(json.loads(self.store.path.read_bytes())['version'],saves.VERSION)

    def test_apply_restores_water_grass_ground_and_single_version_per_area(self):
        self.seed();saved=self.save()['public_terrain'][str(self.public)];self.clear()
        version=self.public_record()['version'];private=[s.state.villa_furniture.get('version',0) for s in (self.store,self.owner)]
        self.submit();actual=self.public_record()
        for field in ('grass','ground'):self.assertEqual(actual[field],saved[field])
        self.assertEqual(actual['water']['cells'],saved['water']['cells'])
        self.assertEqual(actual['version'],version+1)
        self.assertEqual([s.state.villa_furniture['version'] for s in (self.store,self.owner)],[v+1 for v in private])

    def test_half_turn_rotates_narrow_public_pixels_and_regenerates_native_water_edges(self):
        self.seed();self.save();counter=self.public_record()['next_guid']
        self.submit(self.command(2));actual=self.public_record()
        self.assertEqual(bytes.fromhex(actual['grass']['1'])[0],11)
        self.assertEqual(actual['ground'],[[0,0,1,2,3,4,5]])
        self.assertEqual(actual['water']['cells'],[[0,0,1]])
        self.assertEqual(actual['water']['borders'][0][0],0)
        self.assertEqual(actual['water']['borders'][0][1]>>48,0x7D00)
        self.assertGreater(actual['next_guid'],counter)

    def test_all_rotations_keep_compact_nibble_grids_and_ground_sparse_coordinates(self):
        for width,height in ((94,2),(2,94),(2,2)):
            data=bytearray(width*height//2);grass.set_density(data,(height-1)*width+width-1,13)
            for rotation in range(4):
                target_width=height if rotation%2 else width
                tx,ty=((width-1,height-1),(height-1,0),(0,0),(0,width-1))[rotation]
                rotated=grass.rotated({'1':data.hex()},rotation,(width,height))
                bitmap=bytes.fromhex(rotated['1'])
                self.assertEqual(len(bitmap),width*height//2)
                self.assertEqual(grass.density(bitmap,ty*target_width+tx),13)
                self.assertEqual(sum(grass.density(bitmap,i) for i in range(width*height)),13)
        for rotation,xy in enumerate(((3,187),(187,0),(0,0),(0,3))):
            self.assertEqual(ground.rotated([[3,187,1,2,3,4,5]],rotation,(4,188)),[[*xy,1,2,3,4,5]])

    def test_quarter_turn_maps_horizontal_public_to_vertical_original_rectangle(self):
        source=[0x7300000000000001,0x7300000000000003]
        target=[0x7300000000000002,0x7300000000000003]
        mapped=apply.multi_land_mapping([*source,*terrain.shared_lands(source)],
                                       [*target,*terrain.shared_lands(target)],1)
        self.assertEqual(set(mapped[:2]),set(target))
        self.assertEqual(mapped[2:],terrain.shared_lands(target))
        self.assertEqual(grass.dimensions(mapped[2]),(2,94))

    def change_target(self, *, measured=True):
        target=0x7300000000000002
        world=self.world();world['lots'][str(target)]=world['lots'].pop(str(self.home))
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
        draft=deepcopy(self.store.state);row=next(iter(placement.entities(draft.villa_furniture).values()))
        attributes=catalog.lands()[catalog.local_lands()[target][2]]
        row=replace(row,parent=target,position=(int(attributes['iPosX'])+800.,int(attributes['iPosY'])+800.,50123.))
        draft.villa_furniture.update(land=target,entities=[pack_create_entity(row).hex()])
        draft.travel['instance']['id']=target;self.store._commit(draft)
        self.home,self.public=target,0x7300000000000022;self.lands=(target,self.land)
        points=[dict(key=str(rid),ok=True,physical_z=z) for rid,z in ((target,50123.),(self.land,50117.375))]
        if measured:points.append(dict(key=str(self.public),ok=True,physical_z=50144.5))
        self.travel.terrain.take.return_value={'points':points}
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel),[]);self.assertTrue(self.villa.poll(self.travel))

    def test_real_quarter_turn_translates_public_water_height_and_both_paint_grids(self):
        self.seed();record=self.save();old_public=self.public;old=deepcopy(self.public_record())
        self.change_target();self.submit(self.command(1));actual=self.public_record()
        self.assertEqual(actual['water']['height'],50144.5)
        self.assertEqual(actual['water']['cells'],[[0,0,1]])
        self.assertEqual(grass.density(bytes.fromhex(actual['grass']['1']),1),11)
        self.assertEqual(actual['ground'],[[3,0,1,2,3,4,5]])
        self.assertEqual(actual['water']['borders'][0][1]>>48,0x7D01)
        self.assertEqual(self.world()['shared_water'][str(old_public)],old)
        self.assertEqual(self.store.state.villa_schemes['slots']['0'],record)

    def test_cross_public_water_restore_requires_measured_target_height(self):
        self.seed();self.save();self.change_target(measured=False)
        before=self.base.base.snapshot();self.submit(self.command(1),error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(),before)
        self.assertNotIn(str(self.public),self.world()['shared_water'])

    def test_five_private_plot_scheme_captures_and_restores_six_public_areas(self):
        from role_appearance_store import store_path
        sources=self.base.configure(57)
        self.home,self.land,self.public=self.base.home,self.base.land,self.base.public
        actor=self.store.actor+4;extra=saves.PurchaseStore(store_path(self.store.path.parent,actor),actor,{},wall_clock=self.store.wall_clock)
        extra._commit(deepcopy(extra.state));sources.append(extra)
        world=self.world();lot=list(world['lots'][str(self.home)])
        fifth=0x730000000000000A;world['lots'][str(fifth)]=[actor,*lot[1:]]
        world['formal_unions'][0]['members'].append(actor)
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
        self.lands=tuple(0x7300000000000000 | slot for slot in (6,7,8,9,10))
        record=self.save();self.assertEqual(len(record['layouts']),5)
        self.assertEqual({int(land)&0xFFFFFFFF for land in record['public_terrain']},{36,37,38,39,40,57})
        self.submit()
        self.assertEqual([source.state.villa_furniture['version'] for source in sources],[1]*5)
        self.assertEqual([self.world()['shared_water'][land]['version'] for land in record['public_terrain']],[1]*6)

    def test_public_saved_second_water_style_retains_existing_unlock_requirement(self):
        draft=deepcopy(self.store.state);draft.furniture[1063]=0;self.store._commit(draft)
        self.base.base.submit(self.base.base.frame([(self.public,((3,0,0,2),),1,0)]));self.save()
        draft=deepcopy(self.store.state);draft.furniture.pop(1063);self.store._commit(draft)
        before=self.base.base.snapshot();self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(),before)

    def test_empty_saved_public_clears_later_paint_and_water_without_guid_rollback(self):
        record=self.save();self.assertEqual(record['public_terrain'],{str(self.public):{}})
        self.seed();counter=self.public_record()['next_guid'];packets=self.submit()
        actual=self.public_record();self.assertFalse(actual.keys()&{'water','grass','ground'})
        self.assertEqual(actual['next_guid'],counter)
        self.assertIn(grass.snapshot(self.public),packets);self.assertIn(ground.snapshot(self.public),packets)

    def test_inventory_money_and_saved_scheme_stay_unchanged_and_public_receipts_are_reset(self):
        self.seed();record=self.save();self.clear()
        inventory=[(deepcopy(s.state.items),deepcopy(s.state.furniture),deepcopy(s.state.wallets)) for s in (self.store,self.owner)]
        self.assertTrue(self.public_record()['receipts']);self.submit()
        self.assertEqual(self.public_record()['receipts'],{})
        self.assertEqual(self.store.state.villa_schemes['slots']['0'],record)
        self.assertEqual([(s.state.items,s.state.furniture,s.state.wallets) for s in (self.store,self.owner)],inventory)

    def test_replay_checks_public_state_and_does_not_write_or_notify_twice(self):
        self.seed();self.save();_,observer,travel=self.base.base.partner()
        command=self.command(2);packets=self.submit(command);observer.poll(travel)
        before=self.base.base.snapshot()
        self.assertEqual(self.submit(command),[packets[0]])
        self.assertEqual(self.base.base.snapshot(),before);self.assertEqual(observer.edits,[])
        self.base.submit(grass);observer.poll(travel)
        # 相同方案请求在目标公摊已变化后是重新恢复，不应错误命中旧回执。
        self.assertGreater(len(self.submit(command)),1)

    def test_concurrent_identical_scheme_applications_only_commit_once(self):
        self.seed();self.save();before=self.public_record()['version'];command=self.command(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(apply.handle,self.housing,command) for _ in range(2)]
            packets=[j.result(timeout=15) for j in jobs]
        self.assertEqual(sorted(len(p) for p in packets)[0],1)
        self.assertEqual(self.public_record()['version'],before+1)

    def test_unused_new_public_height_does_not_invalidate_same_area_replay(self):
        self.seed();self.save();command=self.command();packets=self.submit(command)
        self.villa.surfaces[self.public]+=1
        before=self.base.base.snapshot();self.assertEqual(self.submit(command),[packets[0]])
        self.assertEqual(self.base.base.snapshot(),before)

    def test_final_water_topology_includes_private_public_private_before_single_commit(self):
        self.base.base.submit(self.base.base.frame(self.base.base.seam()));self.save()
        self.base.base.submit(self.base.base.frame([(self.public,((3,0,0,0),),0,self.base.base.version(self.public))]))
        versions={land:self.base.base.version(land) for land in (self.home,self.public,self.land)}
        self.submit()
        self.assertEqual((self.base.base.borders(self.home)[3][2],self.base.base.borders(self.public)[3][2],
                          self.base.base.borders(self.land)[2165][2]),(1057,1062,1057))
        self.assertEqual({land:self.base.base.version(land) for land in versions},{land:v+1 for land,v in versions.items()})

    def test_revocation_rejects_restore_and_retains_inactive_world_and_frozen_scheme(self):
        self.seed();record=self.save();saved=self.public_record();self.base.base.union(False)
        before=self.base.base.snapshot();self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(),before)
        self.assertEqual(self.public_record(),saved);self.assertEqual(self.store.state.villa_schemes['slots']['0'],record)

    def test_changed_private_holder_cannot_apply_old_common_scheme(self):
        self.seed();self.save();world=self.world();world['lots'][str(self.land)][0]=self.owner.actor+100
        world['formal_unions']=[]
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
        before=self.base.base.snapshot();self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(),before)

    def test_public_version_limit_rolls_back_private_transform_and_guid_allocation(self):
        self.seed();self.save();world=self.world();world['shared_water'][str(self.public)]['version']=2**31-1
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE,auction.encode_world(world))
        before=self.base.base.snapshot();self.submit(self.command(2),error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(),before)

    def test_precommit_failure_keeps_world_roles_and_observer_queue(self):
        self.seed();self.save();_,observer,_=self.base.base.partner();before=self.base.base.snapshot()
        original=saves._replace_purchase_bytes
        def fail(path,data):
            if path.name==saves._FAMILY_JOURNAL:raise OSError('isolated public scheme precommit')
            return original(path,data)
        with patch.object(saves,'_replace_purchase_bytes',side_effect=fail):self.submit(self.command(2),error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(),before);self.assertEqual(observer.edits,[])

    def test_durable_world_failure_recovers_all_area_versions_and_replay_once(self):
        self.seed();self.save();self.clear();before=self.public_record()['version'];command=self.command()
        original=saves._replace_purchase_bytes
        def fail(path,data):
            if path.name==auction.WORLD_FILE:raise OSError('isolated public scheme world recovery')
            return original(path,data)
        with patch.object(saves,'_replace_purchase_bytes',side_effect=fail):packets=self.submit(command)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.public_record()['version'],before+1)
        fresh=saves.PurchaseStore(self.store.path,self.store.actor,self.store.policies)
        self.assertTrue(fresh.state.villa_schemes['applications'])
        snapshot=self.base.base.snapshot();self.assertEqual(self.submit(command),[packets[0]])
        self.assertEqual(self.base.base.snapshot(),snapshot)

    def test_durable_role_failure_recovers_public_world_without_second_application(self):
        self.seed();self.save();command=self.command(2);original=saves._replace_purchase_bytes
        def fail(path,data):
            if path==self.owner.path:raise OSError('isolated public scheme owner recovery')
            return original(path,data)
        with patch.object(saves,'_replace_purchase_bytes',side_effect=fail):packets=self.submit(command)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        fresh=saves.PurchaseStore(self.owner.path,self.owner.actor,self.owner.policies)
        self.assertEqual(self.public_record()['water']['cells'],[[0,0,1]])
        self.assertEqual(self.submit(command),[packets[0]])

    def test_cumulative_private_plus_public_notification_limit_is_checked_precommit(self):
        self.seed();self.save();_,observer,_=self.base.base.partner();before=self.base.base.snapshot()
        # 私地包均能单独放入，连同公摊地形包的累计容量则超限。
        with patch('native_raid_team.MAX_OUTBOX',8):self.submit(self.command(2),error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(),before);self.assertEqual(observer.edits,[])

    def test_observer_receives_complete_public_terrain_once_and_reload_preserves_it(self):
        self.seed();self.save();_,observer,travel=self.base.base.partner();self.submit(self.command(2))
        packets=observer.poll(travel)
        for codec,field in ((grass,'grass'),(ground,'ground')):
            self.assertEqual(packets.count(codec.snapshot(self.public,self.public_record()[field])),1)
        self.assertEqual(observer.poll(travel),[])
        before=self.base.base.snapshot();self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel),[])
        packets=self.villa.poll(self.travel)
        self.assertIn(grass.snapshot(self.public,self.public_record()['grass']),packets)
        self.assertEqual(self.base.base.snapshot(),before)

    def test_legacy_record_without_public_capture_preserves_current_world(self):
        self.seed();self.save();draft=deepcopy(self.store.state)
        draft.villa_schemes['slots']['0'].pop('public_terrain');self.store._commit(draft)
        world=(self.store.path.parent/auction.WORLD_FILE).read_bytes();self.submit(self.command(2))
        self.assertEqual((self.store.path.parent/auction.WORLD_FILE).read_bytes(),world)

    def test_corrupt_public_capture_rejects_missing_extra_area_fields_and_density(self):
        self.seed();record=self.save();before=self.base.base.snapshot()
        for mutate in (lambda r:r.__setitem__('public_terrain',{}),
                       lambda r:r['public_terrain'].__setitem__(str(self.home),{}),
                       lambda r:r['public_terrain'][str(self.public)].__setitem__('holders',[]),
                       lambda r:r['public_terrain'][str(self.public)].__setitem__('grass',{'1':'00'*4418}),
                       lambda r:r['public_terrain'][str(self.public)]['ground'][0].__setitem__(1,4),
                       lambda r:r['public_terrain'][str(self.public)]['water'].__setitem__('borders',[])):
            invalid=deepcopy(self.store.state);mutate(invalid.villa_schemes['slots']['0'])
            with self.assertRaises(saves.PurchaseError):self.store._commit(invalid)
        self.assertEqual(self.base.base.snapshot(),before)


if __name__ == '__main__':unittest.main()
