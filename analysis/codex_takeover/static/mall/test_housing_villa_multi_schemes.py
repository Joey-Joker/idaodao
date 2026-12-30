"""临时真实共建存档验证多地块方案快照、原详情协议及原子保存。"""
from copy import deepcopy
from dataclasses import replace
import json
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_placement as placement
import housing_villa_scheme_apply as apply
import housing_villa_schemes as schemes
import native_purchase_store as saves
from housing_placement_protocol import pack_create_entity
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_placement_protocol import request
from static.mall import test_housing_villa_scene as fixtures


class VillaMultiSchemeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.VillaSceneTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.store = self.fixture.store
        self.owner = self.fixture.owner_store
        self.housing = self.fixture.housing
        self.housing.villa = self.fixture.villa
        self.home, self.other = self.fixture.home, self.fixture.land
        self.lands = (self.other, self.home)
        self.row = replace(self.fixture.entity, rid=self.fixture.entity.rid+1, parent=self.home,
                           position=(87000., 317000., 50117.375))
        draft = deepcopy(self.store.state)
        draft.travel['instance']['id'] = self.home
        draft.villa_furniture = dict(land=self.home, version=2,
            entities=[pack_create_entity(self.row).hex()], receipts={})
        draft.furniture[3021] = 2
        self.store._commit(draft)
        self.housing.villa.ready = (self.home, 'multi-scheme-fixture')
        self.housing.villa.surface_z = 50117.375

    def client(self, name='共筑临溪'):
        desc = name.encode()+bytes(1)
        return struct.pack('>II', 0, len(desc))+desc+struct.pack('>ii', self.fixture.now, 0)

    def command(self, *, lands=None, index=0, name='共筑临溪'):
        lands = self.lands if lands is None else lands
        payload = struct.pack('>iii', 0, index, len(lands))+struct.pack(f'>{len(lands)}Q', *lands)+self.client(name)
        return request(schemes.SAVE, payload, actor=self.store.actor)

    def submit(self, command, error=0):
        packets = schemes.handle(self.housing, schemes.SAVE, command)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], error)
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (schemes.SAVE_REPLY, schemes.DETAIL_REPLY, 0x728A):
                self.decode(mid, packet[12:])
        return packets

    def decode(self, mid, payload):
        cpu = CPU(payload)
        cpu.reg.update(rdx=mid, r8=STREAM)
        self.assertEqual(cpu.run(0x3bac610), (0, len(payload)))
        return cpu

    def test_two_plots_capture_each_owner_and_query_rename_relogin_without_inventory_changes(self):
        before_inventory = deepcopy(self.store.state.items), deepcopy(self.store.state.furniture)
        owner_before = self.owner.path.read_bytes()
        packets = self.submit(self.command())
        self.assertEqual(struct.unpack_from('>iiii3Q', packets[0], 12), (0, 0, 1, 2, *self.lands, 1))
        record = deepcopy(self.store.state.villa_schemes['slots']['0'])
        self.assertEqual(record['pattern_type'], 2)
        self.assertEqual(record['owners'], [self.owner.actor, self.store.actor])
        self.assertEqual([layout['land'] for layout in record['layouts']], list(self.lands))
        self.assertEqual([layout['version'] for layout in record['layouts']], [7, 2])
        self.assertEqual([layout['receipts'] for layout in record['layouts']], [{}, {}])
        self.assertEqual(record['surfaces'], {str(self.home): 50117.375})
        self.assertEqual(placement.entities(record['layouts'][0]), {self.fixture.entity.rid: self.fixture.entity})
        self.assertEqual(placement.entities(record['layouts'][1]), {self.row.rid: self.row})
        self.assertEqual((self.store.state.items, self.store.state.furniture), before_inventory)
        self.assertEqual(self.owner.path.read_bytes(), owner_before)
        query = request(schemes.DETAIL, struct.pack('>iiQ', 0, 1, 1), actor=self.store.actor)
        detail, = schemes.handle(self.housing, schemes.DETAIL, query)
        cpu = self.decode(schemes.DETAIL_REPLY, detail[12:])
        self.assertEqual((cpu.read(OUTPUT+32, 4), cpu.read(OUTPUT+36, 4)), (2, 2))
        self.assertEqual([cpu.read(OUTPUT+40+i*8, 8) for i in range(2)], list(self.lands))
        self.assertEqual((cpu.read(OUTPUT+0x1e060, 2), cpu.read(OUTPUT+0x1e062, 2)), (3021, 2))
        rename = request(schemes.RENAME, struct.pack('>iQ', 0, 1)+self.client('共筑新名'), actor=self.store.actor)
        renamed = schemes.handle(self.housing, schemes.RENAME, rename)
        self.decode(schemes.RENAME_REPLY, renamed[0][12:])
        after = self.store.state.villa_schemes['slots']['0']
        self.assertEqual({key: value for key, value in after.items() if key != 'client'},
                         {key: value for key, value in record.items() if key != 'client'})
        reopened = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies, wall_clock=lambda: self.fixture.now)
        self.assertEqual(reopened.state.villa_schemes, self.store.state.villa_schemes)
        self.assertEqual(json.loads(self.store.path.read_bytes())['version'], saves.VERSION)

    def test_source_edits_after_save_do_not_change_frozen_foreign_layout(self):
        self.submit(self.command())
        record = deepcopy(self.store.state.villa_schemes['slots']['0'])
        draft = deepcopy(self.owner.state)
        moved = replace(self.fixture.entity, position=(86800., 298000., 50117.375))
        draft.villa_furniture.update(version=8, entities=[pack_create_entity(moved).hex()])
        self.owner._commit(draft)
        self.assertEqual(self.store.state.villa_schemes['slots']['0'], record)
        self.assertNotEqual(placement.entities(self.owner.state.villa_furniture),
                            placement.entities(record['layouts'][0]))

    def test_partner_bag_source_keeps_binding_fengshui_and_parent_inside_its_own_layout(self):
        child = replace(self.fixture.entity, rid=self.fixture.entity.rid+5, template=151,
                        parent=self.fixture.entity.rid, position=(86800., 298000., 50117.375), fengshui=70)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture['entities'].append(pack_create_entity(child).hex())
        draft.villa_furniture['bag_sources'] = {str(child.rid): [183001, 1, 70]}
        self.owner._commit(draft)
        before = self.owner.path.read_bytes()
        self.submit(self.command())
        saved = self.store.state.villa_schemes['slots']['0']['layouts'][0]
        self.assertEqual(saved['bag_sources'], {str(child.rid): [183001, 1, 70]})
        self.assertEqual(placement.entities(saved)[child.rid], child)
        self.assertEqual(self.owner.path.read_bytes(), before)

    def test_disk_failure_retry_and_old_replay_do_not_replace_newer_snapshot(self):
        command = self.command()
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk full')):
            self.submit(command, auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)
        first = self.submit(command)[0]
        self.submit(self.command(name='第二版'))
        record = deepcopy(self.store.state.villa_schemes)
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        self.assertEqual(self.submit(command), [first])
        self.assertEqual(self.store.state.villa_schemes, record)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)

    def test_missing_corrupt_or_wrong_plot_owner_save_never_creates_partial_scheme(self):
        owner_bytes = self.owner.path.read_bytes()
        actor_before = self.store.path.read_bytes()
        self.owner.path.unlink()
        self.submit(self.command(), auction.SAVE_FAILED)
        self.assertFalse(self.owner.path.exists())
        self.assertEqual(self.store.path.read_bytes(), actor_before)
        self.owner.path.write_bytes(b'broken json')
        self.submit(self.command(), auction.SAVE_FAILED)
        self.assertEqual(self.owner.path.read_bytes(), b'broken json')
        self.assertEqual(self.store.path.read_bytes(), actor_before)
        self.owner.path.write_bytes(owner_bytes)
        draft = deepcopy(self.owner.state)
        draft.villa_furniture = dict(land=self.home, version=2,
            entities=[pack_create_entity(self.row).hex()], receipts={})
        self.owner._commit(draft)
        wrong_owner = self.owner.path.read_bytes()
        self.submit(self.command(), auction.SAVE_FAILED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), (actor_before, wrong_owner))

    def test_unrelated_foreign_duplicate_and_truncated_land_requests_do_not_save(self):
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        payload = self.command()[28:]
        for size in range(len(payload)):
            self.assertEqual(schemes.handle(self.housing, schemes.SAVE,
                request(schemes.SAVE, payload[:size], actor=self.store.actor)), [])
        self.assertEqual(schemes.handle(self.housing, schemes.SAVE, self.command(lands=(self.home, self.home))), [])
        foreign = next(land for land in catalog.local_lands() if land not in self.lands)
        self.submit(self.command(lands=(self.home, foreign)), placement.NOT_LOADED)
        world = auction.world_state(self.store)
        world['formal_unions'] = []
        saves._replace_purchase_bytes(self.store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
        self.submit(self.command(), placement.NOT_LOADED)
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)

    def test_five_empty_owned_member_plots_capture_as_original_shape(self):
        source = json.loads((catalog.SOURCE.with_name('villa_union_shapes_original_20261201.json')).read_bytes())
        shape = next(row for row in source['patterns'] if len(row['slots']) == 5)
        lands = tuple(next(land for land, (grand, sub, tid) in catalog.local_lands().items()
                           if grand == 0 and int(catalog.lands()[tid]['iSlotID']) == slot) for slot in shape['slots'])
        actors = [self.store.actor, self.owner.actor, self.owner.actor+1, self.owner.actor+2, self.owner.actor+3]
        world = auction.world_state(self.store)
        lot = list(world['lots'][str(self.home)])
        world['lots'] = {key: row for key, row in world['lots'].items() if row[0] not in actors}
        for land, actor in zip(lands, actors):
            world['lots'][str(land)] = [actor, *lot[1:]]
        world['formal_unions'] = [dict(members=actors, created=self.fixture.now)]
        saves._replace_purchase_bytes(self.store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
        stores = [self.store, self.owner]+[saves.PurchaseStore(store_path(self.store.path.parent, actor), actor, {},
            wall_clock=lambda: self.fixture.now) for actor in actors[2:]]
        for land, source_store in zip(lands, stores):
            draft = deepcopy(source_store.state)
            draft.villa_furniture = {}
            if source_store is self.store:
                draft.travel['instance']['id'] = land
            source_store._commit(draft)
        self.housing.villa.loaded(None)
        before_others = [source_store.path.read_bytes() for source_store in stores[1:]]
        self.submit(self.command(lands=lands))
        record = self.store.state.villa_schemes['slots']['0']
        self.assertEqual(record['pattern_type'], shape['pattern_type'])
        self.assertEqual(record['owners'], actors)
        self.assertEqual([layout['entities'] for layout in record['layouts']], [[]]*5)
        self.assertNotIn('surfaces', record)
        self.assertEqual([source_store.path.read_bytes() for source_store in stores[1:]], before_others)

    def test_invalid_persisted_multi_shape_owners_layouts_and_surfaces_are_rejected(self):
        self.submit(self.command())
        valid = deepcopy(self.store.state.villa_schemes['slots']['0'])
        invalids = [dict(valid, pattern_type=1), dict(valid, owners=[self.store.actor]*2),
                    dict(valid, owners=[self.store.actor]), dict(valid, layouts=[]),
                    dict(valid, layouts=[valid['layouts'][0]]*2),
                    dict(valid, surfaces={str(self.home): float('nan')}), dict(valid, surfaces={'0': 0.})]
        before = self.store.path.read_bytes()
        for invalid in invalids:
            draft = deepcopy(self.store.state)
            draft.villa_schemes['slots']['0'] = invalid
            with self.assertRaises(saves.PurchaseError):
                self.store._commit(draft)
            self.assertEqual(self.store.path.read_bytes(), before)

    def test_native_summary_splits_100000_same_template_into_u16_rows(self):
        layouts = [dict(land=land) for land in list(catalog.local_lands())[:5]]
        record = dict(layouts=layouts, client=self.client().hex(), pattern_type=15)
        with patch('housing_villa_placement.entities', return_value=dict.fromkeys(range(20000), SimpleNamespace(template=3021))):
            packet = schemes.detail(self.store.actor, 1, record)
        cpu = self.decode(schemes.DETAIL_REPLY, packet[12:])
        self.assertEqual(cpu.read(OUTPUT+0x1e05c, 4), 2)
        self.assertEqual([cpu.read(OUTPUT+0x1e060+i*4, 2) for i in range(2)], [3021, 3021])
        self.assertEqual([cpu.read(OUTPUT+0x1e062+i*4, 2) for i in range(2)], [65535, 34465])

    def test_incomplete_multi_scheme_selection_is_rejected_without_mutating_any_owner(self):
        self.submit(self.command())
        before = self.store.path.read_bytes(), self.owner.path.read_bytes()
        for lands in ((self.home,), (self.other,)):
            payload = struct.pack('>iQi', 0, 1, len(lands))+struct.pack(f'>{len(lands)}Q', *lands)
            payload += struct.pack('>I', 1)+bytes(1)+struct.pack('>i', 0)
            self.decode(apply.APPLY, payload)
            replies = apply.handle(self.housing, request(apply.APPLY, payload, actor=self.store.actor))
            self.assertEqual(struct.unpack_from('>iiQ', replies[0], 12), (auction.SAVE_FAILED, 0, 1))
            self.decode(apply.APPLY_REPLY, replies[0][12:])
        self.assertIn('完整共建地块形状'.encode(), replies[1])
        self.assertEqual((self.store.path.read_bytes(), self.owner.path.read_bytes()), before)


if __name__ == '__main__':
    unittest.main()
