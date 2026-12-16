"""公摊共同权属、窄网格、三地接水及世界/角色事务；全部临时存档。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from housing_furniture import HousingFurniture
import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_dig_protocol as wire
import housing_villa_scene as scene
import housing_villa_shared_water as shared
import housing_villa_water as water
import native_purchase_store as saves
from static.mall import test_housing_villa_water as fixtures
from static.mall.inspect_villa_edit_access_20261202 import decode_rows, permission_probe
from static.mall.test_housing_villa_dig_protocol import land_payload
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaPublicWaterTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaWaterTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa, self.travel = self.base.housing, self.base.villa, self.base.base.travel
        self.home, self.land = self.base.home, self.base.land
        self.public = 0x7300000000000021
        self.points = [dict(key=str(land), ok=True, physical_z=height) for land, height in
                       ((self.home, 50118.25), (self.land, 50117.375), (self.public, 50117.75))]
        self.travel.terrain.take.return_value = {'points': deepcopy(self.points)}
        self.villa.loaded(None)
        self.assertEqual(self.villa.poll(self.travel), [])
        self.initial = self.villa.poll(self.travel)
        self.assertIn(self.public, self.villa.surfaces)

    def world(self):
        return auction.world_state(self.store)

    def saved(self):
        return self.world()['shared_water'][str(self.public)]

    def snapshot(self):
        return (self.store.path.read_bytes(), self.owner.path.read_bytes(),
                (self.store.path.parent/auction.WORLD_FILE).read_bytes(),
                deepcopy(self.store.state), deepcopy(self.owner.state))

    def version(self, land):
        if land == self.public:
            return self.world().get('shared_water', {}).get(str(land), {}).get('version', 0)
        return (self.store if land == self.home else self.owner).state.villa_furniture.get('version', 0)

    def frame(self, rows=None, *, housing=None):
        housing = self.housing if housing is None else housing
        if rows is None:
            rows = [(self.public, ((3, 0, 0, 1),), 1, self.version(self.public))]
        body = struct.pack('>i', len(rows))+b''.join(land_payload(land, operation=20+i,
            version=version, mode=mode, cubes=cubes, borders=())
            for i, (land, cubes, mode, version) in enumerate(rows))
        return request(wire.REQUEST, body, actor=housing.store.actor)

    def submit(self, packet=None, *, error=0, housing=None):
        housing = self.housing if housing is None else housing
        packet = self.frame(housing=housing) if packet is None else packet
        packets = HousingFurniture.handle_request(housing, wire.REQUEST, packet)
        got, rows = wire.decode_reply(packets[0][12:])
        self.assertEqual(got, error)
        for p in packets:
            mid = int.from_bytes(p[4:8], 'big')
            if mid in (wire.REPLY, 0x71B6, 0x71BF, 0x7303):
                self.assertEqual(native_decode(mid, p[12:]), (0, len(p)-12))
        return packets, rows

    def seam(self):
        return [(self.home, ((3, 0, 0, 1),), 1, self.version(self.home)),
                (self.public, ((3, 0, 0, 1),), 1, self.version(self.public)),
                (self.land, ((3, 46, 0, 1),), 1, self.version(self.land))]

    def borders(self, land):
        if land == self.public:
            layout = self.saved()
        else:
            layout = (self.store if land == self.home else self.owner).state.villa_furniture
        return {row[0]: row for row in layout.get('water', {}).get('borders', ())}

    def partner(self):
        housing, villa, travel = self.base.base.owner_view()
        housing.villa = villa
        travel.terrain.take.return_value = {'points': deepcopy(self.points)}
        villa.loaded(None)
        self.assertEqual(villa.poll(travel), [])
        self.assertTrue(villa.poll(travel))
        return housing, villa, travel

    def union(self, enabled):
        world = self.world()
        world['formal_unions'] = ([dict(members=[self.store.actor, self.owner.actor],
                                        created=self.base.base.now)] if enabled else [])
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))

    def configure_public(self, slot):
        from role_appearance_store import store_path
        required = catalog.shared_private_slots()[slot]
        self.public = 0x7300000000000000 | slot
        self.home, self.land = (0x7300000000000000 | private for private in required[:2])
        actors = [self.store.actor+i for i in range(len(required))]
        sources = [self.store, self.owner]
        sources.extend(saves.PurchaseStore(store_path(self.store.path.parent, actor), actor, {},
                                          wall_clock=self.store.wall_clock) for actor in actors[2:])
        world = self.world();world['lots'] = {};world['shared_water'] = {}
        begin = self.base.base.now+catalog.bid_terms()['iShowTime']*60
        end = begin+catalog.bid_terms()['iFreeBidTime']*60
        self.points = []
        for private, actor, source in zip(required, actors, sources):
            rid = 0x7300000000000000 | private
            world['lots'][str(rid)] = [actor, 500000, begin, end, True]
            draft = deepcopy(source.state);draft.villa_furniture = {}
            if source is self.store:
                draft.travel['instance']['id'] = self.home
            source._commit(draft)
            self.points.append(dict(key=str(rid), ok=True, physical_z=50117.375))
        world['formal_unions'] = [dict(members=actors, created=self.base.base.now)]
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.points.append(dict(key=str(self.public), ok=True, physical_z=50117.75))
        self.travel.terrain.take.return_value = {'points': deepcopy(self.points)}
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        return sources

    def test_scene_registers_measured_public_rectangle_owner_zero_and_native_permission(self):
        scenes = [p for p in self.initial if int.from_bytes(p[4:8], 'big') == 0x72F6]
        self.assertEqual(struct.unpack_from('>i', scenes[0], 24)[0], 3)
        access, = [p for p in self.initial if int.from_bytes(p[4:8], 'big') == 0x7304]
        status, consumed, rows = decode_rows(access[12:])
        self.assertEqual((status, consumed), (0, len(access)-12))
        public, = [row for row in rows if row[0] == self.public]
        self.assertEqual(public, (self.public, 0, 0, 1, 0, 1, 0, 33))
        self.assertTrue(permission_probe(self.public, 0, self.store.actor, tuple(r[0] for r in rows))['permitted'])
        self.assertEqual(self.villa.owners[self.public], 0)
        self.assertNotIn('shared_water', self.world())

    def test_public_only_paint_uses_world_ledger_without_role_custodian(self):
        before = self.snapshot()
        packets, rows = self.submit()
        self.assertEqual((rows[0].land, rows[0].version, rows[0].pools), (self.public, 1, ((4, 1, 3, 0),)))
        current = self.saved()
        self.assertEqual(current['holders'], [[self.home, self.store.actor], [self.land, self.owner.actor]])
        self.assertEqual(current['water']['cells'], [[3, 0, 1]])
        self.assertEqual(self.snapshot()[:2], before[:2])
        self.assertEqual((self.store.state, self.owner.state), before[3:])
        self.assertEqual(current['next_guid'], 2)
        self.assertEqual(current['water']['borders'][0][1] >> 48, 0x7D00)
        self.assertEqual(self.villa.water[self.public], (0, 1, 33, 50117.75))
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x71BA, 0x71BF, 0x7303])

    def test_native_bitmap_keeps_47_stride_on_horizontal_public_strip(self):
        self.submit(self.frame([(self.public, ((46, 0, 0, 1),), 1, 0)]))
        bitmap, pools, _ = water.snapshot(self.saved()['water'])
        self.assertEqual(len(bitmap), 277)
        self.assertEqual(bitmap[2162//8], 1 << (2162%8))
        self.assertEqual(sum(b.bit_count() for b in bitmap), 1)
        self.assertEqual(pools, ((47, 1, 46, 0),))

    def test_vertical_public_strip_uses_one_column_and_native_bitmap_stride(self):
        self.configure_public(34)
        self.submit(self.frame([(self.public, ((0, 46, 0, 1),), 1, 0)]))
        bitmap, pools, _ = water.snapshot(self.saved()['water'])
        self.assertEqual(bitmap[46//8], 1 << (46%8))
        self.assertEqual(sum(b.bit_count() for b in bitmap), 1)
        self.assertEqual(pools, ((2163, 1, 0, 46),))
        self.assertEqual(set(self.borders(self.public)), {2162})
        before = self.snapshot()
        self.submit(self.frame([(self.public, ((1, 0, 0, 1),), 1, 1)]), error=-1)
        self.assertEqual(self.snapshot(), before)

    def test_single_cell_intersection_requires_four_private_owners_and_saves_world_only(self):
        sources = self.configure_public(57)
        self.assertEqual(catalog.shared_slots()[57], (36, 39))
        self.assertEqual(catalog.shared_private_slots()[57], (6, 7, 8, 9))
        before = [s.path.read_bytes() for s in sources]
        self.submit(self.frame([(self.public, ((0, 0, 0, 1),), 1, 0)]))
        self.assertEqual(len(self.saved()['holders']), 4)
        self.assertEqual(self.saved()['water']['cells'], [[0, 0, 1]])
        self.assertEqual([s.path.read_bytes() for s in sources], before)
        world = self.world();group = world['formal_unions'][0];group['members'].pop()
        self.assertNotIn(self.public, shared.eligible(world, self.store.actor))

    def test_public_full_query_reload_and_world_restart_preserve_ownerless_state_without_writes(self):
        self.submit();before = self.snapshot()
        packets = self.villa.building_query(request(0x71B5, bytes(4), actor=self.store.actor))
        public, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71B6
                   and struct.unpack_from('>Q', p, 12)[0] == self.public]
        self.assertEqual(struct.unpack_from('>QQi', public, 12), (self.public, 0, 1))
        self.assertEqual(native_decode(0x71B6, public[12:]), (0, len(public)-12))
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel), [])
        self.assertIn(public, self.villa.poll(self.travel))
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies,
                                    wall_clock=self.store.wall_clock)
        world = auction.world_state(fresh)
        self.assertEqual(shared.layout(world, self.public, shared.eligible(world, fresh.actor)[self.public]), self.saved())
        self.assertEqual(self.snapshot(), before)

    def test_inactive_shared_water_is_not_deleted_by_unrelated_world_maintenance(self):
        self.submit();saved = deepcopy(self.saved());self.union(False)
        world = self.world();self.assertEqual(world['shared_water'][str(self.public)], saved)
        encoded = auction.encode_world(world)
        self.assertEqual(json.loads(encoded)['shared_water'][str(self.public)], saved)

    def test_private_layout_replacement_reconciles_public_edge_on_next_poll(self):
        from housing_villa_scheme_apply import layout_notifications
        self.submit(self.frame(self.seam()))
        previous = deepcopy(self.store.state.villa_furniture)
        draft = deepcopy(self.store.state);draft.villa_furniture.pop('water')
        draft.villa_furniture['version'] += 1;self.store._commit(draft)
        notifications = layout_notifications(previous, self.store.state.villa_furniture,
                                               union_surface=True, owner=self.store.actor)
        scene.sent_updates(self.housing, notifications)
        self.assertTrue(self.villa.water_topology_pending)
        packets = self.villa.poll(self.travel)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x71BF, 0x7303])
        self.assertEqual(struct.unpack_from('>Q', packets[0], 12)[0], self.public)
        self.assertEqual(self.version(self.public), 2)
        self.assertEqual(self.borders(self.public)[3][2], 1057)
        self.assertFalse(self.villa.water_topology_pending)
        self.assertEqual(self.villa.poll(self.travel), [])

    def test_empty_private_layouts_still_rebuild_old_public_edge_on_entry(self):
        self.submit(self.frame(self.seam()))
        for source in (self.store, self.owner):
            draft = deepcopy(source.state);draft.villa_furniture.pop('water')
            draft.villa_furniture['version'] += 1;source._commit(draft)
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel), [])
        self.assertTrue(self.villa.poll(self.travel))
        self.assertEqual(self.borders(self.public)[3][2], 1058)
        self.assertEqual(self.version(self.public), 2)

    def test_public_exact_replay_returns_ack_without_writes_or_allocations(self):
        packet = self.frame()
        packets, _ = self.submit(packet)
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [packets[0]])
        self.assertEqual(self.snapshot(), before)

    def test_private_public_private_same_batch_uses_final_topology_and_atomic_versions(self):
        before = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                  for s in (self.store, self.owner)]
        packets, rows = self.submit(self.frame(self.seam()))
        self.assertEqual([(r.land, r.version) for r in rows], [(self.home, 1), (self.public, 1), (self.land, 8)])
        self.assertEqual(self.borders(self.home)[3][2], 1057)
        self.assertEqual(self.borders(self.public)[3][2], 1062)
        self.assertEqual(self.borders(self.land)[2165][2], 1057)
        self.assertEqual(len(packets), 7)
        self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets) for s in (self.store, self.owner)], before)
        self.assertEqual(len({next(iter(self.borders(land).values()))[1] for land in (self.home, self.public, self.land)}), 3)

    def test_public_paint_rebuilds_both_private_edges_not_explicitly_in_request(self):
        rows = [row for row in self.seam() if row[0] != self.public]
        self.submit(self.frame(rows))
        previous = self.borders(self.home)[3][1], self.borders(self.land)[2165][1]
        self.assertEqual(self.borders(self.home)[3][2], 1058)
        _, results = self.submit()
        self.assertEqual(len(results), 1)
        self.assertEqual((self.version(self.home), self.version(self.land)), (2, 9))
        self.assertEqual(self.borders(self.public)[3][2], 1062)
        self.assertEqual(self.borders(self.home)[3][2], 1057)
        self.assertNotEqual(previous, (self.borders(self.home)[3][1], self.borders(self.land)[2165][1]))

    def test_public_erase_rebuilds_private_caps_and_retains_monotonic_world_record(self):
        self.submit(self.frame(self.seam()))
        old_next = self.saved()['next_guid']
        self.submit(self.frame([(self.public, ((3, 0, 0, 0),), 0, 1)]))
        self.assertNotIn('water', self.saved())
        self.assertEqual((self.saved()['version'], self.saved()['next_guid']), (2, old_next))
        self.assertEqual(self.borders(self.home)[3][2], 1058)
        self.assertEqual(self.borders(self.land)[2165][2], 1058)
        self.assertEqual((self.version(self.home), self.version(self.land)), (2, 9))
        self.assertNotIn(self.public, self.villa.water)

    def test_private_erase_rebuilds_public_edge_in_same_transaction(self):
        self.submit(self.frame(self.seam()))
        old = self.borders(self.public)[3][1]
        self.submit(self.frame([(self.home, ((3, 0, 0, 0),), 0, 1)]))
        self.assertEqual(self.version(self.public), 2)
        self.assertEqual(self.borders(self.public)[3][2], 1057)
        self.assertNotEqual(self.borders(self.public)[3][1], old)

    def test_invalid_narrow_coordinates_and_z_roll_back_all_stores(self):
        before = self.snapshot()
        for cubes in (((0, 1, 0, 1),), ((47, 0, 0, 1),), ((0, 0, 1, 1),), ((3, 0, 0, 1),)*2):
            self.submit(self.frame([(self.public, cubes, 1, 0)]), error=-1)
            self.assertEqual(self.snapshot(), before)

    def test_unmeasured_public_area_cannot_be_edited(self):
        before = self.snapshot()
        self.villa.surfaces.pop(self.public)
        self.submit(error=-1)
        self.assertEqual(self.snapshot(), before)

    def test_two_private_plots_do_not_connect_over_empty_public_strip(self):
        self.submit(self.frame([row for row in self.seam() if row[0] != self.public]))
        self.assertEqual(self.borders(self.home)[3][2], 1058)
        self.assertEqual(self.borders(self.land)[2165][2], 1058)

    def test_second_style_unlock_applies_to_public_and_preserves_separate_styles(self):
        packet = self.frame([(self.public, ((3, 0, 0, 2),), 1, 0)])
        before = self.snapshot()
        self.submit(packet, error=-1)
        self.assertEqual(self.snapshot(), before)
        draft = deepcopy(self.store.state);draft.furniture[1063] = 0;self.store._commit(draft)
        self.submit(packet)
        self.assertEqual(self.borders(self.public)[3][2], 1067)

    def test_public_observers_receive_updates_once_and_queue_capacity_is_cumulative(self):
        _, observer, travel = self.partner()
        before = self.snapshot()
        with patch('native_raid_team.MAX_OUTBOX', 5):
            self.submit(self.frame(self.seam()), error=-1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(observer.edits, [])
        packet = self.frame(self.seam())
        replies, _ = self.submit(packet)
        expected = replies[1:]
        received = observer.poll(travel)
        self.assertEqual(received[:6], expected)
        self.assertEqual(observer.poll(travel), [])
        self.submit(packet)
        self.assertEqual(observer.edits, [])

    def test_world_journal_failure_before_commit_rolls_back_role_versions_and_ids(self):
        before = self.snapshot()
        replace_bytes = saves._replace_purchase_bytes
        def fail(path, data):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('isolated public-water precommit')
            return replace_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            self.submit(self.frame(self.seam()), error=-1)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())

    def test_durable_world_failure_recovers_mixed_world_and_two_role_saves_once(self):
        packet = self.frame(self.seam())
        replace_bytes = saves._replace_purchase_bytes
        def fail(path, data):
            if path.name == auction.WORLD_FILE:
                raise OSError('isolated public-water durable world failure')
            return replace_bytes(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            packets, _ = self.submit(packet)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.saved()['version'], 1)
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.assertEqual((self.version(self.home), self.version(self.land)), (1, 8))
        before = self.snapshot()
        self.assertEqual(self.submit(packet)[0], [packets[0]])
        self.assertEqual(self.snapshot(), before)

    def test_concurrent_public_edits_have_one_winner_across_two_actors(self):
        partner, _, _ = self.partner()
        first, second = self.frame(), self.frame([(self.public, ((5, 0, 0, 1),), 1, 0)], housing=partner)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(HousingFurniture.handle_request, h, wire.REQUEST, p)
                       for h, p in ((self.housing, first), (partner, second))]
            packets = [f.result(timeout=10) for f in futures]
        self.assertEqual(sorted(wire.decode_reply(p[0][12:])[0] for p in packets), [-1, 0])
        self.assertEqual(self.saved()['version'], 1)
        self.assertEqual(self.saved()['next_guid'], 2)

    def test_implicit_private_version_limit_rejects_entire_public_edit(self):
        self.submit(self.frame([row for row in self.seam() if row[0] != self.public]))
        draft = deepcopy(self.owner.state);draft.villa_furniture['version'] = 2**31-1;self.owner._commit(draft)
        before = self.snapshot()
        self.submit(error=-1)
        self.assertEqual(self.snapshot(), before)

    def test_revocation_hides_public_and_rejoin_restores_same_holders_data(self):
        self.submit()
        saved = deepcopy(self.saved())
        self.union(False)
        clear = self.villa.poll(self.travel)
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x7304 for p in clear))
        self.assertNotIn(self.public, scene.area_access(self.store))
        self.submit(error=-1)
        self.assertEqual(self.saved(), saved)
        self.union(True)
        self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        public = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71B6
                  and struct.unpack_from('>Q', p, 12)[0] == self.public]
        self.assertEqual(len(public), 1)
        self.assertEqual(self.saved(), saved)

    def test_revocation_rebuilds_own_private_border_and_rejoin_reconnects_it(self):
        self.submit(self.frame(self.seam()))
        saved = deepcopy(self.saved())
        draft = deepcopy(self.store.state);draft.travel['instance']['id'] = self.home;self.store._commit(draft)
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel), []);self.assertTrue(self.villa.poll(self.travel))
        self.union(False);self.villa.poll(self.travel)
        self.assertEqual(self.villa.poll(self.travel), []);self.assertTrue(self.villa.poll(self.travel))
        self.assertEqual(self.borders(self.home)[3][2], 1058)
        self.assertEqual(self.saved(), saved)
        self.union(True);self.villa.poll(self.travel)
        self.assertEqual(self.villa.poll(self.travel), []);self.assertTrue(self.villa.poll(self.travel))
        self.assertEqual(self.borders(self.home)[3][2], 1057)

    def test_changing_holder_does_not_restore_previous_holders_water_or_replay(self):
        self.submit()
        world = self.world();holders = shared.eligible(world, self.store.actor)[self.public]
        other = deepcopy(holders);other[1][1] += 100
        layout = shared.layout(world, self.public, other)
        self.assertNotIn('water', layout)
        self.assertEqual(layout['receipts'], {})
        self.assertEqual((layout['version'], layout['next_guid']), (2, 2))
        self.assertEqual(shared.layout(world, self.public, holders), self.saved())

    def test_changed_public_holder_rejects_old_loaded_scope_and_stale_generation(self):
        from role_appearance_store import store_path
        self.submit();old_saved = deepcopy(self.saved())
        actor = self.owner.actor+1
        buyer = saves.PurchaseStore(store_path(self.store.path.parent, actor), actor, {}, wall_clock=self.store.wall_clock)
        buyer._commit(deepcopy(buyer.state))
        world = self.world();world['lots'][str(self.land)][0] = actor
        world['formal_unions'] = [dict(members=[self.store.actor, actor], created=self.base.base.now)]
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        before = self.snapshot()
        stale = self.frame([(self.public, ((4, 0, 0, 1),), 1, 1)])
        self.submit(stale, error=-1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.saved(), old_saved)
        self.villa.poll(self.travel);self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        public, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71B6
                   and struct.unpack_from('>Q', p, 12)[0] == self.public]
        self.assertEqual(struct.unpack_from('>i', public, 28)[0], 2)
        self.assertFalse(any(public[48:325]))
        self.submit(stale, error=-1)
        self.submit(self.frame([(self.public, ((4, 0, 0, 1),), 1, 2)]))
        self.assertEqual(self.saved()['version'], 3)
        self.assertEqual(self.saved()['water']['cells'], [[4, 0, 1]])
        self.assertNotEqual(self.saved()['holders'], old_saved['holders'])
        self.assertGreater(self.saved()['water']['borders'][0][1], old_saved['water']['borders'][0][1])

    def test_world_validation_rejects_bad_shared_ownership_cells_guids_and_receipts(self):
        self.submit();original = self.world();before = self.snapshot()
        for mutate in (lambda r:r['holders'][0].__setitem__(0, self.land),
                       lambda r:r.__setitem__('version', 0),
                       lambda r:r['water']['cells'][0].__setitem__(1, 1),
                       lambda r:r['water']['borders'][0].__setitem__(1, self.base.base.entity.rid),
                       lambda r:r.__setitem__('next_guid', 1),
                       lambda r:r.__setitem__('receipts', {'a'*64:'00'})):
            world = deepcopy(original);mutate(world['shared_water'][str(self.public)])
            with self.assertRaises(saves.PurchaseError):auction.encode_world(world)
        self.assertEqual(self.snapshot(), before)

    def test_neighbor_coordinates_match_all_retained_original_native_probes(self):
        contract = json.loads(Path(__file__).with_name('villa_public_neighbors_contract_20261201.json').read_bytes())
        for probe in contract['native_neighbor_probes']:
            source = 0x7300000000000000 | probe['source_slot']
            target = 0x7300000000000000 | probe['target_slot']
            direction = probe['direction'];dx, dy = {1:(1,0),2:(1,1),4:(0,1),8:(-1,1),16:(-1,0),32:(-1,-1),64:(0,-1),128:(1,-1)}[direction]
            x, y = probe['point'];nx, ny = probe['remapped']
            areas = {source:{}, target:{(nx, ny):2}}
            self.assertEqual(water.neighbor_style(source, x+dx, y+dy, areas), 2, probe)
            self.assertIsNone(water.neighbor_style(source, x+dx, y+dy, {source:{}}))

    def test_all_original_public_relations_require_every_private_holder_in_same_formal_group(self):
        for slot, required in catalog.shared_private_slots().items():
            world = self.world();world['lots'] = {};members = []
            for i, private in enumerate(required):
                actor = self.store.actor+i;members.append(actor)
                world['lots'][str(0x7300000000000000 | private)] = [actor, 1, 1, 2, True]
            world['formal_unions'] = [dict(members=members, created=1)]
            self.assertIn(0x7300000000000000 | slot, shared.eligible(world, members[0]))
            world['formal_unions'] = []
            self.assertEqual(shared.eligible(world, members[0]), {})


if __name__ == '__main__':
    unittest.main()
