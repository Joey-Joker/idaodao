"""临时真实存档验证别业编辑事务，不启动客户端或接触正式角色。"""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_placement as place
import native_purchase_store as saves
from housing_furniture import HousingFurniture, OWNED_REQUEST
from housing_placement_protocol import (
    MERGE_ROW, VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE, MOVE_ROW, EntityCreate, pack_create_entity,
)
from role_appearance_store import store_path
from native_items import NormalItem, item_wire
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaPlacementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.actor = 0x10000034fa031
        self.now = [1795840000]
        self.store = self.reopen()
        self.mall = SimpleNamespace(store=self.store, actor=self.actor, emit=lambda *a, **kw: None)
        self.housing = SimpleNamespace(store=self.store, mall=self.mall, nonce='isolated-villa-session')
        self.land = next(iter(catalog.local_lands()))
        auction.world_state(self.store, open_today=True)
        self.now[0] += 600
        self.assertEqual(auction.bid(self.mall, self.land, 500_000, level=100), 0)
        self.now[0] = auction.world_state(self.store)['lots'][str(self.land)][3]
        self.assertIn(self.land, auction.owned(self.store))
        draft = deepcopy(self.store.state)
        origin = dict(map_id=10010, x=165600, y=66883, z=300, layer=0, direction=0.)
        target = dict(origin, map_id=catalog.MAP, x=87000, y=317000, z=23000)
        draft.travel.update(location=origin, instance=dict(id=self.land, plane_id=catalog.PLANE,
            map_id=catalog.MAP, origin=origin, location=target, created=self.now[0], phase='active',
            session='isolated-villa-session', hp={}, dead=[], casts=[]))
        draft.furniture = {3021: 3}
        self.store._commit(draft)
        self.item = EntityCreate(0x7500000000000001, 3021, self.land, (87000., 317000., 23000.),
                                 (0., 0., 0., 1.), 0, 10, 0, 0, 0, bytes(4))

    def reopen(self):
        store = saves.PurchaseStore(store_path(self.root, self.actor), self.actor, {},
                                    initial_wallets={'silver': 10_000_000}, wall_clock=lambda: self.now[0])
        if store.persisted_sha256 is None:
            store._commit(deepcopy(store.state))
        return store

    def frame(self, mid, *, version=0, rows=None, operation=7, sources=None, unbound_only=0,
              merged=()):
        rows = (self.item,) if rows is None else rows
        payload = struct.pack('>ii', operation, len(rows))
        if mid == VILLA_CREATE:
            payload += b''.join(pack_create_entity(row) for row in rows)
            payload += (b''.join(struct.pack('>BHBH', 2, row.template, 0, 1) for row in rows)
                        if sources is None else b''.join(sources))
        elif mid == VILLA_MOVE:
            payload += b''.join(MOVE_ROW.pack(row.rid, *row.position, *row.rotation, row.parent,
                row.mask, row.scale, row.attach_index, row.mirror, row.color) for row in rows)
        else:
            payload += b''.join(struct.pack('>Q', row) for row in rows)
        payload += struct.pack('>i', len(merged)) + b''.join(MERGE_ROW.pack(*row) for row in merged)
        payload += (bytes((0, unbound_only)) if mid == VILLA_CREATE else b'')
        payload += struct.pack('>BQi', 1, self.land, version)
        self.assertEqual(native_decode(mid, payload), (0, len(payload)))
        return request(mid, payload, actor=self.actor)

    def test_merged_rows_are_saved_and_remapped_without_duplicate_inventory(self):
        merged = ((self.item.rid, 3021, 0., 0., 1., 0.),)
        before = self.store.path.read_bytes()
        packets = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, merged=merged))
        update, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x7211]
        count, = struct.unpack_from('>i', update, 12)
        merged_at = 16 + count * place.CREATE_ROW.size
        merged_count, = struct.unpack_from('>i', update, merged_at)
        self.assertEqual(merged_count, 1)
        rid, = struct.unpack_from('>Q', packets[0], 32)
        self.assertEqual(MERGE_ROW.unpack_from(update, merged_at + 4), (rid, *merged[0][1:]))
        self.assertEqual(self.reopen().state.villa_furniture['merged'], [[rid, *merged[0][1:]]])
        self.assertEqual(len(place.entities(self.store.state.villa_furniture)), 1)
        self.assertEqual(self.store.state.furniture[3021], 2)
        self.assertNotEqual(self.store.path.read_bytes(), before)

    def submit(self, mid, packet, error=0):
        packets = place.edit_land(self.housing, mid, packet)
        reply = packets[0]
        self.assertEqual(struct.unpack_from('>ii', reply, 12), (7, error))
        for response in packets:
            op = int.from_bytes(response[4:8], 'big')
            if op in (mid+1, 0x7211, 0x7212, 0x7213):
                self.assertEqual(native_decode(op, response[12:]), (0, len(response)-12))
        return packets

    def test_create_move_recycle_replay_and_reload_preserve_stock(self):
        create = self.frame(VILLA_CREATE)
        reply = self.submit(VILLA_CREATE, create)[0]
        local, rid = struct.unpack_from('>QQ', reply, 24)
        self.assertEqual(local, self.item.rid)
        self.assertEqual(self.store.state.furniture[3021], 2)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.submit(VILLA_CREATE, create), [reply])
        self.assertEqual(self.store.path.read_bytes(), saved)
        row = replace(self.item, rid=rid, position=(88000., 318000., 23000.))
        self.submit(VILLA_MOVE, self.frame(VILLA_MOVE, rows=(row,), version=1))
        fresh = self.reopen()
        self.assertEqual(place.entities(fresh.state.villa_furniture)[rid].position, row.position)
        self.assertEqual(fresh.state.furniture[3021], 2)
        self.submit(VILLA_RECYCLE, self.frame(VILLA_RECYCLE, rows=(rid,), version=2))
        self.assertEqual(place.entities(self.store.state.villa_furniture), {})
        self.assertEqual(self.reopen().state.furniture[3021], 3)
        self.assertEqual(self.store.state.villa_furniture['version'], 3)

    def test_native_floor_parent_is_translated_to_persistent_land_and_back(self):
        root = place.floor_rid(self.land)
        source = replace(self.item, parent=root)
        created = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(source,)))
        rid = struct.unpack_from('>QQ', created[0], 24)[1]
        stored = place.entities(self.store.state.villa_furniture)[rid]
        self.assertEqual(stored.parent, self.land)
        self.assertIn(struct.pack('>Q', root), created[1])

        moved = replace(source, rid=rid, parent=root, position=(87500., 318000., 23000.))
        packets = self.submit(VILLA_MOVE, self.frame(VILLA_MOVE, rows=(moved,), version=1))
        stored = place.entities(self.store.state.villa_furniture)[rid]
        self.assertEqual((stored.parent, stored.position), (self.land, moved.position))
        self.assertIn(struct.pack('>Q', root), packets[1])

    def test_warehouse_sync_counts_placed_furniture_after_edit_and_reload(self):
        def counts(packet):
            self.assertEqual(native_decode(0x72C0, packet[12:]), (0, len(packet)-12))
            private, total = struct.unpack_from('>BI', packet, 12)
            self.assertEqual((private, total), (0, 1))
            return struct.unpack_from('>HBII', packet, 17)

        self.assertEqual(counts(place.warehouse_snapshot(self.store.state)), (3021, 0, 3, 0))
        create = self.frame(VILLA_CREATE)
        packets = self.submit(VILLA_CREATE, create)
        rid = struct.unpack_from('>QQ', packets[0], 24)[1]
        self.assertEqual(counts(packets[-1]), (3021, 0, 2, 1))
        self.assertEqual(self.submit(VILLA_CREATE, create), [packets[0]])
        self.assertEqual(counts(place.warehouse_snapshot(self.reopen().state)), (3021, 0, 2, 1))
        row = replace(self.item, rid=rid, position=(88000., 318000., 23000.))
        moved = self.submit(VILLA_MOVE, self.frame(VILLA_MOVE, rows=(row,), version=1))
        self.assertEqual(counts(moved[-1]), (3021, 0, 2, 1))
        recycled = self.submit(VILLA_RECYCLE, self.frame(VILLA_RECYCLE, rows=(rid,), version=2))
        self.assertEqual(counts(recycled[-1]), (3021, 0, 3, 0))

    def test_failed_write_and_invalid_requests_leave_inventory_and_layout_intact(self):
        before = self.store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated furniture write failure')):
            self.submit(VILLA_CREATE, self.frame(VILLA_CREATE), auction.SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.furniture[3021], 3)
        self.assertEqual(self.store.state.villa_furniture, {})
        for row, version, error in (
            (replace(self.item, position=(76000., 317000., 23000.)), 0, place.INVALID_POSITION),
            (replace(self.item, position=(float('nan'), 317000., 23000.)), 0, place.INVALID_POSITION),
            (replace(self.item, parent=self.item.rid), 0, place.INVALID_PARENT),
            (self.item, 1, place.VERSION_MISMATCH),
        ):
            self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(row,), version=version), error)
            self.assertEqual(self.store.path.read_bytes(), before)

    def test_crafting_and_inventory_query_keep_existing_placement_counts(self):
        self.submit(VILLA_CREATE, self.frame(VILLA_CREATE))
        self.store.policies.update({tid: saves.ItemPolicy('normal', 9999) for tid in (550003, 550013, 182589)})
        draft = deepcopy(self.store.state)
        for slot, tid in enumerate((550003, 550013)):
            draft.items.append(NormalItem(tid, draft.next_guid, 4, slot))
            draft.next_guid += 1
        self.store._commit(draft)
        self.mall._restore = lambda: None
        self.mall.snapshot_packets = lambda: []
        self.mall.money = lambda: b'wallet'
        housing = HousingFurniture(self.mall, 'isolated-craft', lambda *args, **kw: None,
                                   is_sumeru=lambda: False)
        body = struct.pack('>IIIB', 1, 3021, 1, 0)
        token = 'furniture.craft.' + 'a'*64
        packets = housing._craft(body, token)
        delta, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x72C1]
        self.assertEqual(native_decode(0x72C1, delta[12:]), (0, len(delta)-12))
        self.assertEqual(struct.unpack_from('>HBII', delta, 17), (3021, 0, 3, 1))
        self.assertEqual(len(place.entities(self.store.state.villa_furniture)), 1)
        self.assertFalse(self.store.state.items)
        query = request(OWNED_REQUEST, bytes(1), actor=self.actor)
        full, = housing.handle_request(OWNED_REQUEST, query)
        self.assertEqual(struct.unpack_from('>B', full, 12), (0,))
        self.assertEqual(native_decode(0x72C0, full[12:]), (0, len(full)-12))
        rows = {row[0]: row for row in struct.iter_unpack('>HBII', full[17:])}
        self.assertEqual(rows[3021], (3021, 0, 3, 1))
        self.assertTrue(all(row[2:] == (0, 0) for tid, row in rows.items() if tid != 3021))
        saved = self.store.path.read_bytes()
        replay = housing._craft(body, token)
        self.assertIn(full, replay)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_parent_order_cycle_and_stale_session_are_enforced(self):
        parent = replace(self.item, rid=self.item.rid+1)
        child = replace(self.item, parent=parent.rid)
        reply = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(child, parent)))[0]
        child_id, parent_id = struct.unpack_from('>QQ', reply, 32)[0], struct.unpack_from('>QQ', reply, 48)[0]
        placed = place.entities(self.store.state.villa_furniture)
        self.assertEqual(placed[child_id].parent, parent_id)
        self.submit(VILLA_RECYCLE, self.frame(VILLA_RECYCLE, rows=(parent_id,), version=1), place.INVALID_PARENT)
        stale = self.reopen()
        draft = deepcopy(stale.state)
        draft.wallets['silver'] -= 1
        stale._commit(draft)
        self.submit(VILLA_RECYCLE, self.frame(VILLA_RECYCLE, rows=(child_id, parent_id), version=1), auction.SAVE_FAILED)
        self.assertEqual(stale.state.furniture[3021], 1)

    def test_parent_move_persists_child_and_grandchild_transforms_after_reload(self):
        half = 2**-.5
        parent = replace(self.item, rotation=(0., 0., half, half), color=bytes((3, 1, 2, 3)))
        child = replace(self.item, rid=parent.rid+1, parent=parent.rid,
                        position=(87100., 317000., 23000.), rotation=(1., 0., 0., 0.),
                        color=bytes((5, 6, 7, 8)))
        grandchild = replace(self.item, rid=parent.rid+2, parent=child.rid,
                             position=(87100., 317100., 23020.), rotation=(0., 1., 0., 0.),
                             color=bytes((9, 10, 11, 12)))
        created = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(parent, child, grandchild)))[0]
        ids = dict(struct.unpack_from('>QQ', created, 24+i*16) for i in range(3))
        moved = replace(parent, rid=ids[parent.rid], position=(87500., 317200., 23050.),
                        rotation=(0., 0., 1., 0.), color=bytes((4, 1, 2, 3)))
        request = self.frame(VILLA_MOVE, rows=(moved,), version=1)
        before = self.store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated parent move write failure')):
            self.submit(VILLA_MOVE, request, auction.SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(place.entities(self.store.state.villa_furniture)[ids[child.rid]].position, child.position)
        packets = self.submit(VILLA_MOVE, request)
        self.assertEqual(struct.unpack_from('>i', packets[1], 12), (3,))
        placed = place.entities(self.reopen().state.villa_furniture)
        self.assertEqual(placed[ids[parent.rid]].position, moved.position)
        self.assertEqual(placed[ids[child.rid]].position, (87500., 317300., 23050.))
        self.assertEqual(placed[ids[grandchild.rid]].position, (87400., 317300., 23070.))
        for rid, rotation in ((ids[child.rid], (half, half, 0., 0.)),
                              (ids[grandchild.rid], (-half, half, 0., 0.))):
            for actual, expected in zip(placed[rid].rotation, rotation):
                self.assertAlmostEqual(actual, expected, places=6)
        self.assertEqual(placed[ids[child.rid]].color, parent.color)
        self.assertEqual(placed[ids[grandchild.rid]].color, parent.color)
        self.assertEqual(placed[ids[child.rid]].parent, ids[parent.rid])
        self.assertEqual(placed[ids[grandchild.rid]].parent, ids[child.rid])
        saved = self.store.path.read_bytes()
        self.assertEqual(self.submit(VILLA_MOVE, request), [packets[0]])
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.submit(VILLA_RECYCLE, self.frame(VILLA_RECYCLE, rows=tuple(ids.values()), version=2))
        self.assertEqual(self.reopen().state.furniture[3021], 3)

    def test_parent_and_explicit_child_moves_apply_once_in_outbound_order(self):
        parent = self.item
        child = replace(self.item, rid=parent.rid+1, parent=parent.rid,
                        position=(87100., 317000., 23000.))
        grandchild = replace(self.item, rid=parent.rid+2, parent=child.rid,
                             position=(87100., 317100., 23000.))
        created = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(parent, child, grandchild)))[0]
        ids = dict(struct.unpack_from('>QQ', created, 24+i*16) for i in range(3))
        moved_parent = replace(parent, rid=ids[parent.rid], position=(87500., 317000., 23000.))
        moved_child = replace(child, rid=ids[child.rid], parent=ids[parent.rid],
                              position=(87600., 317300., 23000.))
        packets = self.submit(VILLA_MOVE, self.frame(VILLA_MOVE, rows=(moved_child, moved_parent), version=1))
        self.assertEqual(struct.unpack_from('>i', packets[1], 12), (3,))
        self.assertEqual(struct.unpack_from('>Q', packets[1], 16), (ids[parent.rid],))
        placed = place.entities(self.reopen().state.villa_furniture)
        self.assertEqual(placed[ids[child.rid]].position, moved_child.position)
        self.assertEqual(placed[ids[grandchild.rid]].position, (87600., 317400., 23000.))

    def test_parent_move_cannot_push_an_unselected_child_outside_the_land(self):
        attributes = catalog.lands()[catalog.local_lands()[self.land][2]]
        edge = int(attributes['iPosX'])+int(attributes['iLengthX'])
        parent = replace(self.item, position=(float(edge-300), 317000., 23000.))
        child = replace(parent, rid=parent.rid+1, parent=parent.rid,
                        position=(float(edge-100), 317000., 23000.))
        created = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(parent, child)))[0]
        ids = dict(struct.unpack_from('>QQ', created, 24+i*16) for i in range(2))
        before = self.store.path.read_bytes()
        moved = replace(parent, rid=ids[parent.rid], position=child.position)
        self.submit(VILLA_MOVE, self.frame(VILLA_MOVE, rows=(moved,), version=1), place.INVALID_POSITION)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.reopen().state.villa_furniture['version'], 1)

    def test_reparenting_a_parent_below_its_detached_child_preserves_the_other_subtree(self):
        parent = self.item
        child = replace(self.item, rid=parent.rid+1, parent=parent.rid,
                        position=(87100., 317000., 23000.))
        grandchild = replace(self.item, rid=parent.rid+2, parent=child.rid,
                             position=(87100., 317100., 23000.))
        created = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(parent, child, grandchild)))[0]
        ids = dict(struct.unpack_from('>QQ', created, 24+i*16) for i in range(3))
        moved_parent = replace(parent, rid=ids[parent.rid], parent=ids[child.rid],
                               position=(87600., 317000., 23000.))
        moved_child = replace(child, rid=ids[child.rid], parent=self.land,
                              position=(87500., 317000., 23000.))
        packets = self.submit(VILLA_MOVE, self.frame(VILLA_MOVE, rows=(moved_parent, moved_child), version=1))
        self.assertEqual(struct.unpack_from('>Q', packets[1], 16), (ids[child.rid],))
        placed = place.entities(self.reopen().state.villa_furniture)
        self.assertEqual(placed[ids[parent.rid]].parent, ids[child.rid])
        self.assertEqual(placed[ids[child.rid]].parent, self.land)
        self.assertEqual(placed[ids[grandchild.rid]].parent, ids[child.rid])
        self.assertEqual(placed[ids[grandchild.rid]].position, (87500., 317100., 23000.))

    def test_parent_move_combines_different_rotation_axes_in_the_saved_subtree(self):
        half = 2**-.5
        parent = replace(self.item, rotation=(0., 0., half, half))
        child = replace(self.item, rid=parent.rid+1, parent=parent.rid,
                        position=(87100., 317000., 23000.), rotation=(1., 0., 0., 0.))
        grandchild = replace(self.item, rid=parent.rid+2, parent=child.rid,
                             position=(87100., 317100., 23020.), rotation=(0., 1., 0., 0.))
        created = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(parent, child, grandchild)))[0]
        ids = dict(struct.unpack_from('>QQ', created, 24+i*16) for i in range(3))
        moved = replace(parent, rid=ids[parent.rid], position=(87500., 317200., 23050.),
                        rotation=(half, 0., 0., half))
        self.submit(VILLA_MOVE, self.frame(VILLA_MOVE, rows=(moved,), version=1))
        placed = place.entities(self.reopen().state.villa_furniture)
        self.assertEqual(placed[ids[child.rid]].position, (87500., 317200., 22950.))
        self.assertEqual(placed[ids[grandchild.rid]].position, (87600., 317180., 22950.))
        for rid, rotation in ((ids[child.rid], (.5, -.5, -.5, -.5)),
                              (ids[grandchild.rid], (.5, .5, .5, -.5))):
            for actual, expected in zip(placed[rid].rotation, rotation):
                self.assertAlmostEqual(actual, expected, places=6)

    def test_bag_source_round_trip_mixed_warehouse_replay_and_reload(self):
        self.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(183001, draft.next_guid, 2, 0, flags=1)]
        draft.next_guid += 1
        self.store._commit(draft)
        self.mall._restore = lambda: None
        from native_mall import Mall
        self.mall.snapshot_packets = lambda: Mall.snapshot_packets(self.mall)
        bag_row = replace(self.item, rid=self.item.rid+1, template=151, parent=self.item.rid)
        packet = self.frame(VILLA_CREATE, rows=(bag_row, self.item),
                            sources=(struct.pack('>BBH', 1, 2, 0), struct.pack('>BHBH', 2, 3021, 0, 1)))
        packets = self.submit(VILLA_CREATE, packet)
        ids = dict(struct.unpack_from('>QQ', packets[0], 24+i*16) for i in range(2))
        self.assertEqual(self.store.state.furniture, {3021: 2})
        self.assertEqual(self.store.state.items[0].count, 1)
        self.assertEqual(self.store.state.villa_furniture['bag_sources'], {str(ids[bag_row.rid]): [183001, 1]})
        self.assertIn(0x3e82, [int.from_bytes(p[4:8], 'big') for p in packets])
        raw = self.store.path.read_bytes()
        self.assertEqual(self.submit(VILLA_CREATE, packet), [packets[0]])
        self.assertEqual(self.store.path.read_bytes(), raw)
        self.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        fresh = saves.PurchaseStore(self.store.path, self.actor, self.store.policies, wall_clock=lambda: self.now[0])
        self.assertEqual(fresh.state.villa_furniture, self.store.state.villa_furniture)
        recycled = self.submit(VILLA_RECYCLE, self.frame(VILLA_RECYCLE, rows=tuple(ids.values()), version=1))
        self.assertEqual(self.store.state.furniture, {3021: 3})
        self.assertEqual([(i.template_id, i.count, i.flags) for i in self.store.state.items], [(183001, 2, 1)])
        self.assertNotIn('bag_sources', self.store.state.villa_furniture)
        self.assertIn(0x3e82, [int.from_bytes(p[4:8], 'big') for p in recycled])

    def test_bag_furniture_fengshui_round_trip_keeps_distinct_values(self):
        self.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = deepcopy(self.store.state)
        draft.items = [
            NormalItem(183001, draft.next_guid, 2, 0, flags=1, subtype=14,
                       villa_furniture={'fs_value': 70}),
            NormalItem(183001, draft.next_guid+1, 1, 1, flags=1, subtype=14,
                       villa_furniture={'fs_value': 90}),
        ]
        draft.next_guid += 2
        self.store._commit(draft)

        for item, expected in zip(draft.items, (70, 90)):
            wire = item_wire(item)[39:]
            cpu = CPU(wire)
            self.assertEqual(cpu.run(0x392b0e0), (0, len(wire)))
            self.assertEqual(cpu.read(OUTPUT+2, 1), 14)
            self.assertEqual(cpu.read(OUTPUT+24, 4), expected)

        self.mall._restore = lambda: None
        from native_mall import Mall
        self.mall.snapshot_packets = lambda: Mall.snapshot_packets(self.mall)
        rows = (replace(self.item, rid=self.item.rid+1, template=151, fengshui=70),
                replace(self.item, rid=self.item.rid+2, template=151, fengshui=90,
                        position=(88000., 318000., 23000.)))
        sources = (struct.pack('>BBH', 1, 2, 0), struct.pack('>BBH', 1, 2, 1))
        before = self.store.path.read_bytes()
        wrong = self.frame(VILLA_CREATE, rows=(replace(rows[0], fengshui=90), rows[1]), sources=sources)
        self.submit(VILLA_CREATE, wrong, place.WAREHOUSE_SHORTAGE)
        self.assertEqual(self.store.path.read_bytes(), before)
        create = self.frame(VILLA_CREATE, rows=rows, sources=sources)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('fengshui placement write failed')):
            self.submit(VILLA_CREATE, create, auction.SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.items, draft.items)
        reply = self.submit(VILLA_CREATE, create)[0]
        ids = [struct.unpack_from('>Q', reply, 32+i*16)[0] for i in range(2)]
        self.assertEqual(self.store.state.villa_furniture['bag_sources'],
                         {str(ids[0]): [183001, 1, 70], str(ids[1]): [183001, 1, 90]})
        self.assertEqual([(item.villa_furniture['fs_value'], item.count)
                          for item in self.store.state.items], [(70, 1)])

        reopened = saves.PurchaseStore(self.store.path, self.actor, self.store.policies,
                                       wall_clock=lambda: self.now[0])
        self.assertEqual(reopened.state.villa_furniture, self.store.state.villa_furniture)
        self.submit(VILLA_RECYCLE, self.frame(VILLA_RECYCLE, rows=tuple(ids), version=1))
        self.assertEqual(sorted((item.villa_furniture['fs_value'], item.count)
                                for item in self.store.state.items), [(70, 2), (90, 1)])

    def test_bag_invalid_sources_exhaustion_and_failed_commit_are_atomic(self):
        self.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(183001, draft.next_guid, 1, 0, flags=1)]
        draft.next_guid += 1
        self.store._commit(draft)
        row = replace(self.item, template=151)
        source = struct.pack('>BBH', 1, 2, 0)
        before = self.store.path.read_bytes()
        cases = (
            self.frame(VILLA_CREATE, rows=(row,), sources=(source,), unbound_only=1),
            self.frame(VILLA_CREATE, rows=(row,), sources=(struct.pack('>BBH', 1, 3, 0),)),
            self.frame(VILLA_CREATE, rows=(replace(row, template=152),), sources=(source,)),
            self.frame(VILLA_CREATE, rows=(replace(row, fengshui=1),), sources=(source,)),
            self.frame(VILLA_CREATE, rows=(row, replace(row, rid=row.rid+1)), sources=(source, source)),
        )
        for packet in cases:
            self.submit(VILLA_CREATE, packet, place.WAREHOUSE_SHORTAGE)
            self.assertEqual(self.store.path.read_bytes(), before)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('bag placement write failed')):
            self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(row,), sources=(source,)), auction.SAVE_FAILED)
        self.assertEqual(self.store.path.read_bytes(), before)
        from native_mall import Mall
        self.mall._restore = lambda: None
        self.mall.snapshot_packets = lambda: Mall.snapshot_packets(self.mall)
        reply = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(row,), sources=(source,)))[0]
        rid, = struct.unpack_from('>Q', reply, 32)
        valid = self.store.path.read_bytes()
        for sources in ({str(rid): [183002, 1]}, {str(rid): [183001, 256]},
                        {str(rid+1): [183001, 1]}, {}):
            with self.subTest(sources=sources):
                draft = deepcopy(self.store.state)
                draft.villa_furniture['bag_sources'] = sources
                with self.assertRaises(saves.PurchaseError):
                    self.store._commit(draft)
                self.assertEqual(self.store.path.read_bytes(), valid)

    def test_base_furniture_fs_is_not_consumed_as_subtype14_fengshui(self):
        from native_mall import Mall
        self.store.policies[183001] = saves.ItemPolicy('normal', 9999)
        self.mall._restore = lambda: None
        self.mall.snapshot_packets = lambda: Mall.snapshot_packets(self.mall)
        source = struct.pack('>BBH', 1, 2, 0)
        for subtype in (0, 14):
            with self.subTest(subtype=subtype):
                draft = deepcopy(self.store.state)
                draft.items = [NormalItem(183001, draft.next_guid, 1, 0, subtype=subtype,
                    furniture_fs=70, villa_furniture={'fs_value': 90} if subtype == 14 else None)]
                draft.next_guid += 1
                self.store._commit(draft)
                before = self.store.path.read_bytes()
                version = self.store.state.villa_furniture.get('version', 0)
                expected = 90 if subtype == 14 else 0
                for fengshui in (value for value in (0, 70, 90) if value != expected):
                    row = replace(self.item, template=151, fengshui=fengshui)
                    self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(row,), sources=(source,), version=version),
                                place.WAREHOUSE_SHORTAGE)
                    self.assertEqual(self.store.path.read_bytes(), before)
                    fresh = saves.PurchaseStore(self.store.path, self.actor, self.store.policies,
                                                wall_clock=lambda: self.now[0])
                    self.assertEqual(fresh.state.items, draft.items)
                row = replace(self.item, template=151, fengshui=expected)
                reply = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(row,),
                    sources=(source,), version=version))[0]
                rid, = struct.unpack_from('>Q', reply, 32)
                self.assertEqual(self.store.state.villa_furniture['bag_sources'],
                    {str(rid): [183001, 0, expected if subtype == 14 else None, 70]})
                fresh = saves.PurchaseStore(self.store.path, self.actor, self.store.policies,
                                            wall_clock=lambda: self.now[0])
                self.assertEqual(fresh.state.villa_furniture, self.store.state.villa_furniture)
                self.submit(VILLA_RECYCLE, self.frame(VILLA_RECYCLE, rows=(rid,), version=version+1))
                returned, = self.store.state.items
                self.assertEqual((returned.furniture_fs, returned.subtype, returned.villa_furniture),
                    (70, subtype, {'fs_value': 90} if subtype == 14 else None))

    def test_bag_recycle_full_bag_preserves_layout_then_retries(self):
        from native_mall import Mall
        self.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        self.store.policies[2002018] = saves.ItemPolicy('normal', 9999)
        self.mall._restore = lambda: None
        self.mall.snapshot_packets = lambda: Mall.snapshot_packets(self.mall)
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(183001, draft.next_guid, 1, 0, subtype=14,
                                  villa_furniture={'fs_value': 70})]
        draft.next_guid += 1
        self.store._commit(draft)
        row = replace(self.item, template=151, fengshui=70)
        packets = self.submit(VILLA_CREATE, self.frame(VILLA_CREATE, rows=(row,),
            sources=(struct.pack('>BBH', 1, 2, 0),)))
        rid = struct.unpack_from('>Q', packets[0], 32)[0]
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(2002018, draft.next_guid+i, 1, i) for i in range(draft.bag_slots)]
        draft.next_guid += draft.bag_slots
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        packet = self.frame(VILLA_RECYCLE, rows=(rid,), version=1)
        self.submit(VILLA_RECYCLE, packet, place.WAREHOUSE_SHORTAGE)
        self.assertEqual(self.store.path.read_bytes(), before)
        draft = deepcopy(self.store.state)
        draft.items.pop()
        self.store._commit(draft)
        reply = self.submit(VILLA_RECYCLE, packet)[0]
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==183001), 1)
        self.assertEqual([i.villa_furniture for i in self.store.state.items if i.template_id==183001],
                         [{'fs_value': 70}])
        before = self.store.path.read_bytes()
        self.assertEqual(self.submit(VILLA_RECYCLE, packet), [reply])
        self.assertEqual(self.store.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
