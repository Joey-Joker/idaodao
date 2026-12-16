"""使用临时真实存档和原解码器验证方案应用、差额结算和失败回滚。"""
from copy import deepcopy
from dataclasses import replace
from math import sqrt
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_placement as placement
import housing_villa_scheme_apply as apply
import native_purchase_store as saves
from housing_furniture import MAX_COUNT
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE
from housing_villa_auction import SAVE_FAILED
from native_items import NormalItem
from native_mall import Mall
from static.mall import test_housing_villa_schemes as fixtures
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaSchemeApplyTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaSchemeTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.fixture = self.base.fixture
        self.store = self.base.store
        self.housing = self.base.housing
        self.land = self.base.land
        self.item = self.base.item
        self.restored = []
        self.housing.mall._restore = lambda: self.restored.append(tuple(self.store.state.items))
        self.housing.mall.snapshot_packets = lambda: Mall.snapshot_packets(self.housing.mall)

    def save(self, index=0):
        return self.base.submit(fixtures.schemes.SAVE, self.base.save(index))

    def measure_surface(self, height):
        land = self.store.state.travel['instance']['id']
        villa = self.housing.villa
        villa.loaded(None)
        terrain = SimpleNamespace(player_sample=lambda *args: {'position': (0, 0, height)},
            request=lambda *args: 'measured-terrain',
            take=lambda *args: {'points': [dict(key=str(land), ok=True, physical_z=height)]})
        travel = SimpleNamespace(scene='measured-villa-scene', terrain=terrain)
        self.assertEqual(villa.poll(travel), [])
        self.assertTrue(villa.poll(travel))
        self.assertEqual(villa.surface_z, height)

    def change_owned_plot(self):
        # Fixture-only title change: recycle the source layout and enter another owned plot.
        import housing_villa_auction as auction

        target = list(placement.catalog.local_lands())[2]
        world = auction.world_state(self.store)
        world['lots'][str(target)] = world['lots'].pop(str(self.land))
        saves._replace_purchase_bytes(self.store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
        draft = deepcopy(self.store.state)
        placement.recycle(self.store, draft, placement.entities(draft.villa_furniture))
        draft.villa_furniture = {}
        draft.travel['instance']['id'] = target
        self.store._commit(draft)
        self.housing.villa.loaded(None)
        return target

    def command(self, *, pid=1, land=None, rotation=0):
        payload = struct.pack('>iQiQ', 0, pid, 1, self.land if land is None else land)
        payload += struct.pack('>I', 1)+b'\0'+struct.pack('>i', rotation)
        return self.base.packet(apply.APPLY, payload)

    def submit(self, command, error=0):
        replies = apply.handle(self.housing, command)
        self.assertEqual(struct.unpack_from('>iiQ', replies[0], 12),
                         (error, 0, struct.unpack_from('>Q', command, 32)[0]))
        for packet in replies:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (0x7211, 0x7212):
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
            elif mid in (apply.APPLY_REPLY, 0x7303, 0x72C0):
                self.base.decode(mid, packet[12:])
        return replies

    def test_restore_relogin_replay_and_apply_again_after_later_edits(self):
        self.save()
        self.fixture.submit(VILLA_MOVE, self.fixture.frame(VILLA_MOVE,
            rows=(replace(self.item, position=(88000., 318000., 23000.)),), version=1))
        before_stock = deepcopy(self.store.state.furniture)
        packet = self.command()
        replies = self.submit(packet)
        row, = placement.entities(self.store.state.villa_furniture).values()
        self.assertEqual((row.template, row.position, row.parent), (3021, self.item.position, self.land))
        self.assertNotEqual(row.rid, self.item.rid)
        self.assertEqual(self.store.state.furniture, before_stock)
        self.assertEqual(self.store.state.villa_furniture['version'], 3)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in replies],
                         [0x7292, 0x7212, 0x7211, 0x7303, 0x72C0])
        before = self.store.path.read_bytes()
        self.assertEqual(self.submit(packet), [replies[0]])
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.fixture.reopen().state.villa_furniture, self.store.state.villa_furniture)
        self.fixture.submit(VILLA_MOVE, self.fixture.frame(VILLA_MOVE,
            rows=(replace(row, position=(89000., 319000., 23000.)),), version=3))
        self.submit(packet)
        restored, = placement.entities(self.store.state.villa_furniture).values()
        self.assertEqual(restored.position, self.item.position)
        self.assertEqual(self.store.state.villa_furniture['version'], 5)
        self.assertEqual(self.store.state.furniture, before_stock)

    def test_all_four_rotations_keep_parent_graph_and_rotate_each_world_pose_once(self):
        child = replace(self.fixture.item, rid=self.fixture.item.rid+4, parent=self.item.rid,
                        position=(88000., 317500., 23100.))
        self.fixture.submit(VILLA_CREATE, self.fixture.frame(VILLA_CREATE, rows=(child,), version=1))
        self.save()
        original = list(placement.entities(self.store.state.villa_furniture).values())
        expected = [
            [(87000., 317000., 23000.), (88000., 317500., 23100.)],
            [(86600., 316200., 23000.), (87100., 315200., 23100.)],
            [(85800., 316600., 23000.), (84800., 316100., 23100.)],
            [(86200., 317400., 23000.), (85700., 318400., 23100.)],
        ]
        quats = [(0., 0., 0., 1.), (0., 0., -sqrt(.5), sqrt(.5)),
                 (0., 0., -1., 0.), (0., 0., -sqrt(.5), -sqrt(.5))]
        for rotation in range(4):
            with self.subTest(rotation=rotation):
                packets = self.submit(self.command(rotation=rotation))
                rows = list(placement.entities(self.store.state.villa_furniture).values())
                parent, child_row = rows
                self.assertEqual(parent.parent, self.land)
                self.assertEqual(child_row.parent, parent.rid)
                self.assertEqual([r.position for r in rows], expected[rotation])
                for row in rows:
                    for actual, wanted in zip(row.rotation, quats[rotation]):
                        self.assertAlmostEqual(actual, wanted, places=6)
                adds = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x7211]
                cpu = CPU(adds[0][12:])
                cpu.reg.update(rdx=0x7211, r8=STREAM, r9=1)
                self.assertEqual(cpu.run(0x3bba900), (0, len(adds[0])-12))
                self.assertEqual(cpu.read(OUTPUT, 4), 2)
                self.assertEqual(self.store.state.furniture[3021], 1)
        self.assertEqual(list(placement.entities(self.store.state.villa_schemes['slots']['0']['layout']).values()), original)

    def test_warehouse_reuse_does_not_overflow_full_stock_and_missing_stock_rolls_back(self):
        self.save()
        draft = deepcopy(self.store.state)
        draft.furniture[3021] = MAX_COUNT
        self.store._commit(draft)
        self.submit(self.command())
        self.assertEqual(self.store.state.furniture[3021], MAX_COUNT)
        draft = deepcopy(self.store.state)
        draft.villa_furniture = dict(draft.villa_furniture, entities=[], receipts={})
        draft.furniture[3021] = 0
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        self.submit(self.command(rotation=1), SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)

    def bag_schemes(self, *, bases=(0, 0)):
        self.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        self.store.policies[2002018] = saves.ItemPolicy('normal', 9999)
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(183001, draft.next_guid, 1, 0, flags=1, subtype=14,
                                 villa_furniture={'fs_value': 70}, furniture_fs=bases[0]),
                       NormalItem(183001, draft.next_guid+1, 1, 1, flags=0, subtype=14,
                                 villa_furniture={'fs_value': 90}, furniture_fs=bases[1])]
        draft.next_guid += 2
        self.store._commit(draft)
        row = replace(self.fixture.item, rid=self.fixture.item.rid+4, template=151,
                      parent=self.item.rid, fengshui=70)
        created = self.fixture.submit(VILLA_CREATE, self.fixture.frame(VILLA_CREATE, rows=(row,), version=1,
            sources=(struct.pack('>BBH', 1, 2, 0),)))[0]
        rid, = struct.unpack_from('>Q', created, 32)
        self.save(0)
        self.fixture.submit(VILLA_RECYCLE, self.fixture.frame(VILLA_RECYCLE, rows=(rid,), version=2))
        self.fixture.submit(VILLA_CREATE, self.fixture.frame(VILLA_CREATE, rows=(replace(row, fengshui=90),),
            version=3, sources=(struct.pack('>BBH', 1, 2, 1),)))
        self.save(1)

    def fill_bag(self):
        draft = deepcopy(self.store.state)
        occupied = {item.position for item in draft.items if item.container == 2}
        for slot in range(draft.bag_slots):
            if slot not in occupied:
                draft.items.append(NormalItem(2002018, draft.next_guid, 1, slot))
                draft.next_guid += 1
        self.store._commit(draft)

    def test_full_bag_net_exchange_and_reuse_keep_bound_flags_and_distinct_fengshui(self):
        self.bag_schemes()
        self.fill_bag()
        self.submit(self.command())
        sources = list(self.store.state.villa_furniture['bag_sources'].values())
        self.assertEqual(sources, [[183001, 1, 70]])
        returned, = [i for i in self.store.state.items if i.template_id == 183001]
        self.assertEqual((returned.flags, returned.villa_furniture, returned.furniture_fs), (0, {'fs_value': 90}, 0))
        before = deepcopy(self.store.state.items)
        restores = len(self.restored)
        self.submit(self.command(rotation=1))
        self.assertEqual(self.store.state.items, before)
        self.assertEqual(len(self.restored), restores)
        self.submit(self.command(pid=2))
        returned, = [i for i in self.store.state.items if i.template_id == 183001]
        self.assertEqual((returned.flags, returned.villa_furniture), (1, {'fs_value': 70}))
        self.assertEqual(list(self.store.state.villa_furniture['bag_sources'].values()), [[183001, 0, 90]])
        self.assertEqual(self.store.state.furniture[3021], 2)

    def test_bag_source_shortage_does_not_substitute_different_binding_fengshui_or_base_fs(self):
        self.bag_schemes()
        for flags, fs, base_fs in ((0, 70, 0), (1, 90, 0), (1, 70, 70)):
            with self.subTest(flags=flags, fs=fs, base_fs=base_fs):
                draft = deepcopy(self.store.state)
                candidate, = [i for i in draft.items if i.template_id == 183001]
                draft.items = [replace(candidate, flags=flags, furniture_fs=base_fs,
                                       villa_furniture={'fs_value': fs})]
                self.store._commit(draft)
                before = self.store.path.read_bytes()
                self.submit(self.command(), SAVE_FAILED)
                self.assertEqual(self.store.path.read_bytes(), before)

    def test_full_bag_return_and_disk_failure_are_atomic_and_can_retry(self):
        self.bag_schemes()
        draft = deepcopy(self.store.state)
        draft.items = []
        self.store._commit(draft)
        # slot2 captures an empty target, so applying it must return the currently placed bag furniture.
        empty = deepcopy(self.store.state)
        empty.villa_schemes['slots']['2'] = deepcopy(empty.villa_schemes['slots']['0'])
        empty.villa_schemes['slots']['2']['layout']['entities'] = []
        empty.villa_schemes['slots']['2']['layout'].pop('bag_sources')
        self.store._commit(empty)
        self.fill_bag()
        before = self.store.path.read_bytes()
        self.submit(self.command(pid=3), SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        draft = deepcopy(self.store.state)
        draft.items.pop()
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('apply disk full')):
            replies = self.submit(self.command(pid=3), SAVE_FAILED)
        self.assertIn(b'apply disk full', replies[1])
        self.assertEqual(self.store.path.read_bytes(), before)
        self.submit(self.command(pid=3))
        self.assertFalse(placement.entities(self.store.state.villa_furniture))
        returned, = [i for i in self.store.state.items if i.template_id == 183001]
        self.assertEqual((returned.flags, returned.villa_furniture), (0, {'fs_value': 90}))
        self.assertEqual(self.store.state.furniture[3021], 3)

    def test_observer_queue_full_rejects_before_save_then_delivers_entity_batch_once(self):
        self.save()
        viewer = SimpleNamespace(housing=object(), edits=[b'old'], entities={}, surfaces={}, owners={})
        before = self.store.path.read_bytes()
        with patch('housing_villa_scene.edit_observers', return_value=[viewer]), patch('native_raid_team.MAX_OUTBOX', 2):
            self.submit(self.command(), SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(viewer.edits, [b'old'])
        with patch('housing_villa_scene.edit_observers', return_value=[viewer]):
            replies = self.submit(self.command())
            notifications = viewer.edits[1:]
            self.assertEqual(notifications, replies[1:4])
            self.assertEqual(self.submit(self.command()), [replies[0]])
            self.assertEqual(viewer.edits, [b'old', *notifications])

    def test_invalid_wire_wrong_actor_missing_scheme_foreign_land_and_stale_session_do_not_save(self):
        self.save()
        command = self.command()
        payload = command[28:]
        before = self.store.path.read_bytes()
        for size in range(len(payload)):
            self.assertEqual(apply.handle(self.housing, request(apply.APPLY, payload[:size], actor=self.store.actor)), [])
        for invalid in (payload+b'\0', payload[:-4]+struct.pack('>i', -1),
                        payload[:-4]+struct.pack('>i', 4), payload[:24]+struct.pack('>I', 0)+payload[28:]):
            self.assertEqual(apply.handle(self.housing, request(apply.APPLY, invalid, actor=self.store.actor)), [])
        self.assertEqual(apply.handle(self.housing, request(apply.APPLY, payload, actor=self.store.actor+1)), [])
        self.submit(self.command(pid=9), SAVE_FAILED)
        foreign = next(land for land in placement.catalog.local_lands() if land != self.land)
        self.submit(self.command(land=foreign), placement.NOT_LOADED)
        self.assertEqual(self.store.path.read_bytes(), before)
        stale = self.fixture.reopen()
        draft = deepcopy(stale.state)
        stale._commit(draft)
        self.assertEqual(self.store.path.read_bytes(), before)
        draft = deepcopy(stale.state)
        draft.wallets['silver'] += 1
        stale._commit(draft)
        before = self.store.path.read_bytes()
        self.submit(command, SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_large_layout_splits_at_native_1000_record_boundary_and_keeps_parent_order(self):
        from housing_placement_protocol import pack_create_entity

        rows = [replace(self.fixture.item, rid=self.fixture.item.rid+i, template=663) for i in range(1000)]
        rows.append(replace(self.fixture.item, rid=self.fixture.item.rid+1000, template=664, parent=rows[0].rid))
        draft = deepcopy(self.store.state)
        draft.furniture = {3021: 3, 663: 0, 664: 0}
        draft.villa_furniture = dict(land=self.land, version=1,
            entities=[pack_create_entity(row).hex() for row in rows], receipts={})
        self.store._commit(draft)
        self.save()
        replies = apply.handle(self.housing, self.command())
        self.assertEqual(struct.unpack_from('>iiQ', replies[0], 12), (0, 0, 1))
        removed = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x7212]
        added = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x7211]
        self.assertEqual([struct.unpack_from('>i', p, 12)[0] for p in removed], [1000, 1])
        self.assertEqual([struct.unpack_from('>i', p, 12)[0] for p in added], [1000, 1])
        self.assertEqual(struct.unpack_from('>Q', removed[0], 16)[0], rows[-1].rid)
        restored = list(placement.entities(self.store.state.villa_furniture).values())
        self.assertEqual(len(restored), 1001)
        self.assertEqual(restored[-1].parent, restored[0].rid)
        self.assertEqual(self.store.state.furniture, {3021: 3, 663: 0, 664: 0})
        self.assertEqual(len({r.rid for r in restored}), 1001)

    def test_versions260_to262_migrate_and_invalid_application_history_is_rejected(self):
        import json

        self.save()
        for version in (260, 261, 262):
            doc = json.loads(self.store.path.read_bytes())
            doc['version'] = version
            self.store.path.write_text(json.dumps(doc), encoding='utf8')
            before = self.store.path.read_bytes()
            self.store = self.housing.store = self.fixture.reopen()
            self.assertEqual(self.store.path.read_bytes(), before)
            self.submit(self.command(rotation=version-260))
            self.assertEqual(json.loads(self.store.path.read_bytes())['version'], saves.VERSION)
        before = self.store.path.read_bytes()
        for applications in ([], {'bad': [self.land, 2, 'a'*64]}, {'a'*64: [True, 2, 'a'*64]},
                             {'a'*64: [self.land, 0, 'a'*64]}, {'a'*64: [self.land, 2**31, 'a'*64]},
                             {'a'*64: [self.land, 2, 'not a digest']}):
            draft = deepcopy(self.store.state)
            draft.villa_schemes['applications'] = applications
            with self.assertRaises(saves.PurchaseError):
                self.store._commit(draft)
            self.assertEqual(self.store.path.read_bytes(), before)

    def test_rotation_float32_overflow_rejects_before_commit(self):
        from housing_placement_protocol import pack_create_entity

        largest, = struct.unpack('>f', bytes.fromhex('7f7fffff'))
        draft = deepcopy(self.store.state)
        draft.villa_furniture['entities'] = [pack_create_entity(replace(self.item,
            rotation=(largest, largest, 0., 0.))).hex()]
        self.store._commit(draft)
        self.save()
        before = self.store.path.read_bytes()
        self.submit(self.command(rotation=1), SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_reused_land_version_with_different_layout_does_not_match_old_application(self):
        from housing_placement_protocol import pack_create_entity

        self.save()
        packet = self.command()
        self.submit(packet)
        draft = deepcopy(self.store.state)
        current, = placement.entities(draft.villa_furniture).values()
        draft.villa_furniture['entities'] = [pack_create_entity(replace(current,
            position=(88000., 318000., 23000.))).hex()]
        self.store._commit(draft)
        self.submit(packet)
        restored, = placement.entities(self.store.state.villa_furniture).values()
        self.assertEqual(restored.position, self.item.position)
        self.assertEqual(self.store.state.villa_furniture['version'], 3)

    def test_cross_plot_uses_measured_height_difference_all_rotations_and_original_sources(self):
        self.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = deepcopy(self.store.state)
        draft.items.append(NormalItem(183001, draft.next_guid, 1, 0, flags=1, subtype=14,
                                     villa_furniture={'fs_value': 70}))
        draft.next_guid += 1
        self.store._commit(draft)
        child = replace(self.fixture.item, rid=self.fixture.item.rid+4, template=151, parent=self.item.rid,
                        position=(88000., 317500., 23100.), fengshui=70)
        self.fixture.submit(VILLA_CREATE, self.fixture.frame(VILLA_CREATE, rows=(child,), version=1,
            sources=(struct.pack('>BBH', 1, 2, 0),)))
        self.measure_surface(22900.125)
        self.save()
        saved = deepcopy(self.store.state.villa_schemes['slots']['0'])
        target = self.change_owned_plot()
        self.measure_surface(50117.375)
        attributes = placement.catalog.lands()[placement.catalog.local_lands()[target][2]]
        tx = int(attributes['iPosX'])+int(attributes['iLengthX'])/2
        ty = int(attributes['iPosY'])+int(attributes['iLengthY'])/2
        offsets = [[(600., 200.), (1600., 700.)], [(200., -600.), (700., -1600.)],
                   [(-600., -200.), (-1600., -700.)], [(-200., 600.), (-700., 1600.)]]
        for rotation in range(4):
            command = self.command(land=target, rotation=rotation)
            self.submit(command)
            parent, attached = placement.entities(self.store.state.villa_furniture).values()
            self.assertEqual((parent.parent, attached.parent), (target, parent.rid))
            self.assertEqual([row.position for row in (parent, attached)],
                [(tx+x, ty+y, z) for (x, y), z in zip(offsets[rotation], (50217.25, 50317.25))])
            self.assertEqual(self.store.state.villa_furniture['bag_sources'], {str(attached.rid): [183001, 1, 70]})
            self.assertEqual(self.store.state.furniture[3021], 2)
            self.assertFalse(any(item.template_id == 183001 for item in self.store.state.items))
            before = self.store.path.read_bytes()
            self.assertEqual(len(self.submit(command)), 1)
            self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.villa_schemes['slots']['0'], saved)
        self.assertEqual(self.fixture.reopen().state.villa_furniture, self.store.state.villa_furniture)

    def test_cross_plot_legacy_source_or_unmeasured_destination_rejects_without_saving(self):
        self.save()
        target = self.change_owned_plot()
        command = self.command(land=target)
        before = self.store.path.read_bytes()
        replies = self.submit(command, SAVE_FAILED)
        self.assertIn('缺少原地块实测'.encode(), replies[1])
        self.assertEqual(self.store.path.read_bytes(), before)
        draft = deepcopy(self.store.state)
        draft.villa_schemes['slots']['0']['surface_z'] = 22900.125
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        self.submit(command, placement.NOT_LOADED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.measure_surface(50117.375)
        self.submit(command)
        self.assertEqual(self.store.state.villa_furniture['land'], target)

    def test_cross_plot_remeasured_height_and_changed_source_anchor_are_not_old_replays(self):
        self.measure_surface(22900.125)
        self.save()
        target = self.change_owned_plot()
        self.measure_surface(50117.375)
        command = self.command(land=target)
        self.submit(command)
        self.measure_surface(50118.375)
        self.submit(command)
        restored, = placement.entities(self.store.state.villa_furniture).values()
        self.assertEqual(restored.position[2], 50218.25)
        self.assertEqual(self.store.state.villa_furniture['version'], 2)
        draft = deepcopy(self.store.state)
        draft.villa_schemes['slots']['0']['surface_z'] = 22901.125
        self.store._commit(draft)
        self.submit(command)
        restored, = placement.entities(self.store.state.villa_furniture).values()
        self.assertEqual(restored.position[2], 50217.25)
        self.assertEqual(self.store.state.villa_furniture['version'], 3)
        self.assertEqual(self.store.state.furniture[3021], 2)

    def test_cross_plot_disk_failure_and_height_overflow_roll_back_inventory_and_layout(self):
        self.measure_surface(22900.125)
        self.save()
        target = self.change_owned_plot()
        self.measure_surface(50117.375)
        command = self.command(land=target)
        before = self.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk full')):
            self.submit(command, SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.furniture[3021], 3)
        draft = deepcopy(self.store.state)
        largest, = struct.unpack('>f', bytes.fromhex('7f7fffff'))
        draft.villa_schemes['slots']['0']['surface_z'] = -largest
        self.store._commit(draft)
        self.measure_surface(largest)
        before = self.store.path.read_bytes()
        self.submit(command, SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.villa_furniture, {})
        self.assertEqual(self.store.state.furniture[3021], 3)


if __name__ == '__main__':
    unittest.main()
