"""进场后新增私地家具仍需避让同场景邻地保留的旧编号。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_template_books as templates
import housing_villa_placement as place
import housing_villa_scheme_apply as apply
import housing_villa_schemes as schemes
import native_purchase_store as saves
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from housing_placement_protocol import VILLA_CREATE, ENTITY_ADD, CREATE_ROW, pack_create_entity
from static.mall import test_housing_villa_public_furniture_20261203 as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaLiveSceneIdentityTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPublicFurnitureTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.villa, self.travel = self.base.villa, self.base.travel
        probe = deepcopy(self.store.state)
        self.candidate = place.allocate_entity_guid(self.store, probe, self.base.home, set())
        self.original = next(iter(place.entities(self.owner.state.villa_furniture).values()))
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'] = [pack_create_entity(replace(self.original, rid=self.candidate)).hex()]
        self.owner._commit(draft)
        draft = deepcopy(self.store.state)
        draft.travel['instance']['id'] = self.base.home
        self.store._commit(draft)
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        self.assertEqual(self.villa.entities[self.candidate].position, self.original.position)

    def create_frame(self):
        row = replace(self.base.row, parent=place.floor_rid(self.base.home),
                      position=(87000., 317000., 50118.25))
        return self.base.frame(rows=(row,), lands=((self.base.home, self.store.state.villa_furniture.get('version', 0)),))

    def check_packets(self, packets):
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (0x7211, 0x7212, 0x7303, 0x71B6, 0x72C0, 0x71AE):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))

    def save(self, multi=False):
        row = replace(self.base.row, rid=self.base.row.rid+1, parent=self.base.home,
                      position=(87000., 317000., 50118.25))
        draft = deepcopy(self.store.state)
        draft.villa_furniture = dict(land=self.base.home, version=1,
            entities=[pack_create_entity(row).hex()], receipts={})
        draft.furniture[3021] -= 1
        self.store._commit(draft)
        lands = (self.base.home, self.base.land) if multi else (self.base.home,)
        desc = b'live scene IDs\0'
        client = struct.pack('>II', 0, len(desc))+desc+struct.pack('>ii', self.base.base.base.base.now, 0)
        packet = request(schemes.SAVE, struct.pack('>iii', 0, 0, len(lands))+
                         struct.pack(f'>{len(lands)}Q', *lands)+client, actor=self.store.actor)
        packets = schemes.handle(self.base.housing, schemes.SAVE, packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        return request(apply.APPLY, struct.pack('>iQi', 0, 1, len(lands))+
                       struct.pack(f'>{len(lands)}Q', *lands)+struct.pack('>I', 1)+b'\0'+
                       struct.pack('>i', 0), actor=self.store.actor)

    def test_private_create_keeps_neighbor_entity_and_allocates_distinct_id(self):
        packet = self.create_frame()
        before_neighbor = self.owner.path.read_bytes()
        packets = place.edit_land(self.base.housing, VILLA_CREATE, packet)
        self.check_packets(packets)
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12)[1], 0)
        _, created = struct.unpack_from('>QQ', packets[0], 24)
        self.assertNotEqual(created, self.candidate, '新增私地家具不能复用已加载邻地旧RID')
        self.assertEqual(self.villa.entities[self.candidate].position, self.original.position)
        self.assertEqual(self.villa.entities[created].position, (87000., 317000., 50118.25))
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)
        self.assertEqual(self.store.state.furniture[3021], 2)
        before = self.store.path.read_bytes()
        self.assertEqual(place.edit_land(self.base.housing, VILLA_CREATE, packet), [packets[0]])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_single_scheme_skips_retained_neighbor_id_without_spending_more_stock(self):
        command = self.save()
        before_neighbor = self.owner.path.read_bytes()
        stock = deepcopy(self.store.state.furniture)
        packets = apply.handle(self.base.housing, command)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.check_packets(packets)
        self.assertNotIn(self.candidate, place.entities(self.store.state.villa_furniture))
        self.assertEqual(self.villa.entities[self.candidate].position, self.original.position)
        self.assertEqual(self.store.state.furniture, stock)
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)
        before = self.base.base.snapshot()
        self.assertEqual(apply.handle(self.base.housing, command), [packets[0]])
        self.assertEqual(self.base.base.snapshot(), before)

    def test_multi_scheme_does_not_reuse_another_plots_id_before_it_is_removed(self):
        command = self.save(multi=True)
        old = set(place.entities(self.owner.state.villa_furniture))
        old.update(place.entities(self.store.state.villa_furniture))
        packets = apply.handle(self.base.housing, command)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.check_packets(packets)
        added = [CREATE_ROW.unpack_from(packet, 16+i*CREATE_ROW.size)[0] for packet in packets
                 if int.from_bytes(packet[4:8], 'big') == ENTITY_ADD
                 for i in range(struct.unpack_from('>i', packet, 12)[0])]
        self.assertFalse(set(added) & old)
        self.assertEqual(len(set(added)), len(added))
        self.assertEqual(set(added), set(place.entities(self.store.state.villa_furniture)) |
                         set(place.entities(self.owner.state.villa_furniture)))

    def test_template_uses_distinct_live_scene_ids(self):
        draft = deepcopy(self.store.state)
        draft.furniture.update({502: 1, 601: 1})
        self.store._commit(draft)
        packet = request(templates.TEMPLATE_APPLY, struct.pack('>iQiQI', 1, 1, 1, self.base.home, 1)+
                         b'\0'+struct.pack('>i', 0), actor=self.store.actor)
        packets = templates.reconstructed_request(self.store, self.base.housing, templates.TEMPLATE_APPLY, packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.check_packets(packets)
        self.assertNotIn(self.candidate, place.entities(self.store.state.villa_furniture))
        self.assertEqual(self.villa.entities[self.candidate].position, self.original.position)

    def test_template_replaces_water_with_owner_sync_and_preserves_neighbor(self):
        water = self.base.base
        water.submit(water.frame([(self.base.home, ((3, 4, 0, 1),), 1, 0)]))
        draft = deepcopy(self.store.state)
        draft.furniture.update({502: 1, 601: 1})
        self.store._commit(draft)
        packet = request(templates.TEMPLATE_APPLY, struct.pack('>iQiQI', 1, 1, 1, self.base.home, 1)+
                         b'\0'+struct.pack('>i', 0), actor=self.store.actor)
        before_neighbor = self.owner.path.read_bytes()
        packets = templates.reconstructed_request(self.store, self.base.housing, templates.TEMPLATE_APPLY, packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
        self.check_packets(packets)
        building, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71B6]
        self.assertEqual(struct.unpack_from('>QQi', building, 12),
                         (self.base.home, self.store.actor, self.store.state.villa_furniture['version']))
        self.assertNotIn('water', self.store.state.villa_furniture)
        self.assertEqual({row.template for row in place.entities(self.store.state.villa_furniture).values()}, {502, 601})
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)
        self.assertEqual((self.store.state.furniture[502], self.store.state.furniture[601]), (0, 0))
        cpu = CPU(packets[0][12:])
        cpu.reg.update(rdx=templates.TEMPLATE_APPLY_REPLY, r8=STREAM)
        self.assertEqual(cpu.run(0x3BAC610), (0, len(packets[0])-12))
        self.assertEqual(cpu.read(OUTPUT, 4), 0)
        before = self.base.base.snapshot()
        self.assertEqual(templates.reconstructed_request(self.store, self.base.housing,
                         templates.TEMPLATE_APPLY, packet), [packets[0]])
        self.assertEqual(self.base.base.snapshot(), before)

    def test_neighbor_water_border_is_reserved_even_outside_entity_cache(self):
        water = self.base.base
        water.submit(water.frame([(self.base.land, ((3, 4, 0, 1),), 1, water.version(self.base.land))]))
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'] = [pack_create_entity(self.original).hex()]
        draft.villa_furniture['water']['borders'][0][1] = self.candidate
        self.owner._commit(draft)
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        self.assertNotIn(self.candidate, self.villa.entities)
        before_neighbor = self.owner.path.read_bytes()
        packets = place.edit_land(self.base.housing, VILLA_CREATE, self.create_frame())
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12)[1], 0)
        self.check_packets(packets)
        self.assertNotIn(self.candidate, place.entities(self.store.state.villa_furniture))
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)

    def test_disk_failure_keeps_scene_and_counter_then_retry_skips_neighbor_id(self):
        packet = self.create_frame()
        before = self.base.base.snapshot(), deepcopy(self.villa.entities)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated live RID write failure')):
            failed = place.edit_land(self.base.housing, VILLA_CREATE, packet)
        self.assertNotEqual(struct.unpack_from('>i', failed[0], 16)[0], 0)
        self.assertEqual((self.base.base.snapshot(), self.villa.entities), before)
        packets = place.edit_land(self.base.housing, VILLA_CREATE, packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        self.assertNotIn(self.candidate, place.entities(self.store.state.villa_furniture))

    def test_missing_measured_neighbor_save_rejects_before_material_deduction(self):
        self.owner.path.unlink()
        before = self.store.path.read_bytes(), deepcopy(self.villa.entities), list(self.villa.edits)
        packets = place.edit_land(self.base.housing, VILLA_CREATE, self.create_frame())
        self.assertNotEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        self.assertEqual((self.store.path.read_bytes(), self.villa.entities, self.villa.edits), before)
        self.assertFalse(self.owner.path.exists())

    def test_unmeasured_neighbor_does_not_require_its_save(self):
        self.owner.path.unlink()
        self.travel.terrain.take.return_value = {'points': [dict(key=str(self.base.home), ok=True, physical_z=50118.25)]}
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        packets = place.edit_land(self.base.housing, VILLA_CREATE, self.create_frame())
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        self.assertEqual(self.store.state.furniture[3021], 2)
        self.assertFalse(self.owner.path.exists())

    def test_latest_neighbor_id_and_previous_visible_id_are_both_reserved(self):
        previous = deepcopy(self.owner.state.villa_furniture)
        changed = replace(self.original, rid=self.candidate+1)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'] = [pack_create_entity(changed).hex()]
        draft.villa_furniture['version'] += 1
        self.owner._commit(draft)
        self.villa.edits.extend(apply.layout_notifications(previous, self.owner.state.villa_furniture,
                                                          union_surface=True, owner=self.owner.actor))
        draft = deepcopy(self.store.state)
        draft.next_guid += 1
        self.store._commit(draft)
        self.assertNotIn(changed.rid, self.villa.entities)
        before_neighbor = self.owner.path.read_bytes()
        packets = place.edit_land(self.base.housing, VILLA_CREATE, self.create_frame())
        self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
        self.assertFalse(set(place.entities(self.store.state.villa_furniture)) & {self.candidate, changed.rid})
        self.assertEqual(self.villa.entities[changed.rid].position, self.original.position)
        self.assertNotIn(self.candidate, self.villa.entities)
        self.assertEqual(self.owner.path.read_bytes(), before_neighbor)


if __name__ == '__main__':
    unittest.main()
