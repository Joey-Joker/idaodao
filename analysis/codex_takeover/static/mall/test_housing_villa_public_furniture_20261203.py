"""公摊家具按摆放者结算；原协议、跨角色持久事务和方案均使用临时档。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from housing_placement_protocol import (EntityCreate, MERGE_ROW, MOVE_ROW,
    VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE, pack_create_entity)
import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_placement as place
import housing_villa_scheme_apply as apply
import housing_villa_schemes as schemes
import housing_villa_shared_water as shared
import housing_villa_scale as scale
import housing_villa_status as status
import native_purchase_store as saves
from native_items import NormalItem
from role_appearance_store import store_path
from static.mall import test_housing_villa_public_water as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


class VillaPublicFurnitureTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPublicWaterTests();self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa, self.travel = self.base.housing, self.base.villa, self.base.travel
        self.home, self.land, self.public = self.base.home, self.base.land, self.base.public
        self.housing.mall = SimpleNamespace(_restore=Mock(), snapshot_packets=Mock(return_value=[]))
        a = catalog.lands()[catalog.local_areas()[self.public][2]]
        self.row = EntityCreate(0x7500000000012345, 3021, place.floor_rid(self.public),
            (int(a['iPosX'])+800., int(a['iPosY'])+200., 50117.75),
            (0., 0., 0., 1.), 0, 10, 0, 0, 0, bytes(4))

    def saved(self):
        return self.base.world().get('shared_water', {}).get(str(self.public), {})

    def version(self):
        saved = self.base.world().get('shared_water', {}).get(str(self.public))
        return shared.layout(self.base.world(), self.public,
            shared.eligible(self.base.world(), self.store.actor)[self.public])['version'] if saved else 0

    def partner(self):
        housing, villa, travel = self.base.partner()
        housing.mall = SimpleNamespace(_restore=Mock(), snapshot_packets=Mock(return_value=[]))
        return housing, villa, travel

    def frame(self, mid=VILLA_CREATE, *, rows=None, housing=None, version=None, operation=7,
              sources=None, merged=(), lands=None):
        housing = self.housing if housing is None else housing
        rows = (self.row,) if rows is None else rows
        body = struct.pack('>ii', operation, len(rows))
        if mid == VILLA_CREATE:
            body += b''.join(pack_create_entity(row) for row in rows)
            body += (b''.join(struct.pack('>BHBH', 2, catalog.furniture_material(row.template), 0, 1) for row in rows)
                     if sources is None else b''.join(sources))
        elif mid == VILLA_MOVE:
            body += b''.join(MOVE_ROW.pack(row.rid, *row.position, *row.rotation, row.parent,
                row.mask, row.scale, row.attach_index, row.mirror, row.color) for row in rows)
        else:
            body += b''.join(struct.pack('>Q', rid) for rid in rows)
        body += struct.pack('>i', len(merged))+b''.join(MERGE_ROW.pack(*entry) for entry in merged)
        if mid == VILLA_CREATE:
            body += bytes(2)
        lands = ((self.public, self.version() if version is None else version),) if lands is None else lands
        body += bytes((len(lands),))+b''.join(struct.pack('>Qi', *entry) for entry in lands)
        self.assertEqual(native_decode(mid, body), (0, len(body)))
        return request(mid, body, actor=housing.store.actor)

    def submit(self, mid=VILLA_CREATE, packet=None, *, housing=None, error=0, **kw):
        housing = self.housing if housing is None else housing
        packet = self.frame(mid, housing=housing, **kw) if packet is None else packet
        packets = place.edit_land(housing, mid, packet)
        self.assertEqual(struct.unpack_from('>ii', packets[0], 12)[1], error, [p.hex() for p in packets[:2]])
        for p in packets:
            op = int.from_bytes(p[4:8], 'big')
            if op in (VILLA_CREATE+1, VILLA_MOVE+1, VILLA_RECYCLE+1, 0x7211, 0x7212, 0x7213, 0x7303, 0x72C0):
                self.assertEqual(native_decode(op, p[12:]), (0, len(p)-12), hex(op))
        return packets

    def create(self, *, housing=None, row=None, **kw):
        packets = self.submit(housing=housing, rows=(self.row if row is None else row,), **kw)
        rid = struct.unpack_from('>QQ', packets[0], 24)[1]
        return place.entities(self.saved())[rid], packets

    def test_public_placement_debits_actor_and_world_preserves_private_owner_layout(self):
        owner_before = self.owner.path.read_bytes()
        private = deepcopy(self.store.state.villa_furniture)
        row, packets = self.create()
        self.assertEqual(self.store.state.furniture[3021], 2)
        self.assertEqual(self.owner.path.read_bytes(), owner_before)
        self.assertEqual(self.store.state.villa_furniture, private)
        self.assertEqual(self.saved()['contributors'], {str(row.rid): self.store.actor})
        self.assertEqual(row.parent, self.public)
        self.assertEqual(row.rid >> 48, 0x7D00)
        counts = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x72C0][0]
        self.assertEqual(struct.unpack_from('>HBII', counts, 17), (3021, 0, 2, 1))
        self.assertEqual(place.entities(self.saved())[row.rid], row)

    def test_ack_replay_survives_later_edit_and_does_not_charge_or_notify_twice(self):
        _, observer, travel = self.partner()
        packet = self.frame();row, packets = self.create(packet=packet)
        observer.poll(travel)
        moved = replace(row, position=(row.position[0]+20, *row.position[1:]))
        self.submit(VILLA_MOVE, rows=(moved,), operation=8)
        observer.poll(travel);before = self.base.snapshot()
        self.assertEqual(self.submit(packet=packet), [packets[0]])
        self.assertEqual(self.base.snapshot(), before);self.assertEqual(observer.edits, [])

    def test_partner_can_move_and_recycle_other_contribution_to_original_provider(self):
        row, _ = self.create()
        partner, observer, travel = self.partner()
        moved = replace(row, position=(row.position[0]+100, *row.position[1:]))
        self.submit(VILLA_MOVE, rows=(moved,), housing=partner)
        self.assertEqual(self.saved()['contributors'][str(row.rid)], self.store.actor)
        self.submit(VILLA_RECYCLE, rows=(row.rid,), housing=partner)
        self.assertEqual((self.store.state.furniture[3021], self.owner.state.furniture[3021]), (3, 2))
        self.assertFalse(place.entities(self.saved()));self.assertEqual(self.saved()['contributors'], {})

    def test_one_recycle_returns_two_providers_with_one_world_version(self):
        first, _ = self.create()
        partner, _, _ = self.partner()
        second, _ = self.create(housing=partner, row=replace(self.row, rid=self.row.rid+1))
        self.assertEqual((self.store.state.furniture[3021], self.owner.state.furniture[3021]), (2, 1))
        self.submit(VILLA_RECYCLE, rows=(first.rid, second.rid))
        self.assertEqual((self.store.state.furniture[3021], self.owner.state.furniture[3021]), (3, 2))
        self.assertEqual(self.saved()['version'], 3)

    def test_fengshui_bag_source_returns_original_item_flags_and_both_fs_fields(self):
        item_tid, template = 183001, 151
        for source in (self.store, self.owner):
            source.policies[item_tid] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = deepcopy(self.store.state)
        item = NormalItem(item_tid, draft.next_guid, 1, 0, flags=1, subtype=14,
                          villa_furniture={'fs_value': 90}, furniture_fs=70)
        draft.next_guid += 1;draft.items.append(item);self.store._commit(draft)
        row, _ = self.create(row=replace(self.row, template=template, fengshui=90), sources=(struct.pack('>BBH', 1, 2, 0),))
        self.assertEqual(self.saved()['bag_sources'][str(row.rid)], [item_tid, 1, 90, 70])
        self.assertNotIn(item, self.store.state.items)
        partner, _, _ = self.partner()
        self.submit(VILLA_RECYCLE, rows=(row.rid,), housing=partner)
        returned, = [i for i in self.store.state.items if i.template_id == item_tid]
        self.assertEqual((returned.flags, returned.subtype, returned.villa_furniture, returned.furniture_fs),
                         (1, 14, {'fs_value': 90}, 70))
        self.assertFalse(any(i.template_id == item_tid for i in self.owner.state.items))

    def test_recycle_full_provider_warehouse_rejects_without_any_partial_refund(self):
        row, _ = self.create();partner, _, _ = self.partner()
        from housing_furniture import MAX_COUNT
        draft = deepcopy(self.store.state);draft.furniture[3021] = MAX_COUNT;self.store._commit(draft)
        before = self.base.snapshot()
        self.submit(VILLA_RECYCLE, rows=(row.rid,), housing=partner, error=place.WAREHOUSE_SHORTAGE)
        self.assertEqual(self.base.snapshot(), before)

    def test_precommit_failure_preserves_actor_world_and_observer(self):
        _, observer, _ = self.partner();before = self.base.snapshot()
        original = saves._replace_purchase_bytes
        def fail(path, data):
            if path.name == saves._FAMILY_JOURNAL:
                raise OSError('public furniture isolated precommit')
            return original(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.snapshot(), before);self.assertEqual(observer.edits, [])

    def test_durable_world_failure_recovers_stock_and_ack_once(self):
        original = saves._replace_purchase_bytes;packet = self.frame()
        def fail(path, data):
            if path.name == auction.WORLD_FILE:
                raise OSError('public furniture isolated world save')
            return original(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            packets = self.submit(packet=packet)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(fresh.state.furniture[3021], 2)
        self.assertEqual(len(place.entities(self.saved())), 1)
        before = self.base.snapshot();self.assertEqual(self.submit(packet=packet), [packets[0]])
        self.assertEqual(self.base.snapshot(), before)

    def test_concurrent_different_packets_at_same_version_only_consume_once(self):
        packets = [self.frame(operation=op, version=0) for op in (7, 8)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda p: place.edit_land(self.housing, VILLA_CREATE, p), packets))
        self.assertEqual(sorted(struct.unpack_from('>i', p[0], 16)[0] for p in results), [-1, 0])
        self.assertEqual(self.store.state.furniture[3021], 2);self.assertEqual(self.saved()['version'], 1)

    def test_reload_native_snapshot_contains_public_floor_entities_and_original_contributor(self):
        row, _ = self.create();before = self.base.snapshot()
        self.villa.loaded(None);self.assertEqual(self.villa.poll(self.travel), [])
        packets = self.villa.poll(self.travel)
        self.assertIn(row.rid, self.villa.entities)
        self.assertIn(place.floor_rid(self.public), self.villa.entities)
        for p in packets:
            if int.from_bytes(p[4:8], 'big') == 0x7211:
                self.assertEqual(native_decode(0x7211, p[12:]), (0, len(p)-12))
        self.assertEqual(self.base.snapshot(), before)

    def test_revocation_cleans_visible_public_and_same_holders_reactivation_preserves_sources(self):
        row, _ = self.create();saved = self.saved()
        self.base.union(False);packets = self.villa.poll(self.travel)
        self.assertTrue(packets);self.assertNotIn(row.rid, self.villa.entities)
        self.assertEqual(self.saved(), saved)
        self.submit(VILLA_RECYCLE, rows=(row.rid,), version=saved['version'], error=place.NOT_LOADED)
        self.base.union(True);self.villa.poll(self.travel);self.villa.poll(self.travel)
        self.assertEqual(self.saved(), saved);self.assertIn(row.rid, self.villa.entities)

    def test_changed_holder_preserves_furniture_and_refund_to_departed_provider(self):
        partner, _, _ = self.partner();row, _ = self.create(housing=partner)
        buyer_actor = self.owner.actor+100
        buyer = saves.PurchaseStore(store_path(self.store.path.parent, buyer_actor), buyer_actor, {})
        buyer._commit(deepcopy(buyer.state))
        world = self.base.world();world['lots'][str(self.land)][0] = buyer_actor
        world['formal_unions'][0]['members'] = [self.store.actor, buyer_actor]
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        self.villa.loaded(None);self.villa.poll(self.travel);self.villa.poll(self.travel)
        self.assertIn(row.rid, self.villa.entities)
        self.submit(VILLA_RECYCLE, rows=(row.rid,))
        self.assertEqual(self.owner.state.furniture[3021], 2)
        self.assertFalse(place.entities(self.saved()))
        self.assertEqual(self.saved()['holders'][1], [self.land, buyer_actor])

    def test_terrain_edit_keeps_furniture_sources_ids_and_never_reuses_its_counter(self):
        row, _ = self.create();saved = self.saved()
        self.base.submit(self.base.frame([(self.public, ((3, 0, 0, 1),), 1, self.version())]))
        current = self.saved()
        self.assertEqual(current['entities'], saved['entities'])
        self.assertEqual(current['contributors'], saved['contributors'])
        self.assertGreater(current['water']['borders'][0][1], row.rid)
        self.submit(VILLA_RECYCLE, rows=(row.rid,))
        self.assertTrue(self.saved()['water'])

    def test_status_and_scale_resolve_public_entity_without_using_current_private_layout(self):
        tid = 3021
        draft = deepcopy(self.store.state);draft.furniture[catalog.furniture_material(tid)] = 1;self.store._commit(draft)
        row, _ = self.create(row=replace(self.row, template=tid))
        partner, _, _ = self.partner()
        value = int(catalog.furniture()[tid]['fScaleMin'])
        frame = request(scale.REQUEST, scale.ROW.pack(9, self.version(), row.rid, value, 0), actor=partner.store.actor)
        packets = place.edit_land(partner, scale.REQUEST, frame)
        self.assertEqual(struct.unpack_from('>iii', packets[0], 12), (9, 2, 0))
        frame = request(status.REQUEST, status.ROW.pack(10, 2, row.rid, row.rid, b'RGBA', 12, 1), actor=partner.store.actor)
        packets = place.edit_land(partner, status.REQUEST, frame)
        self.assertEqual(struct.unpack_from('>iii', packets[0], 12), (10, 3, 0))
        self.assertEqual(place.entities(self.saved())[row.rid].color, b'RGBA')
        self.assertEqual(self.saved()['contributors'][str(row.rid)], self.store.actor)

    def test_pure_merge_updates_private_and_public_in_one_atomic_edit(self):
        row, _ = self.create()
        private = next(iter(place.entities(self.owner.state.villa_furniture).values()))
        merged = ((row.rid, row.template, 0., 0., 0., 1.), (private.rid, private.template, 0., 0., 0., 1.))
        packets = self.submit(VILLA_MOVE, rows=(), merged=merged,
            lands=((self.public, self.version()), (self.land, self.owner.state.villa_furniture['version'])))
        self.assertEqual(self.saved()['merged'], [list(merged[0])])
        self.assertEqual(self.owner.state.villa_furniture['merged'], [list(merged[1])])
        self.assertEqual(self.saved()['version'], 2)

    def test_invalid_contributor_or_namespace_rejected_by_world_validation(self):
        row, _ = self.create()
        for mutate in (lambda saved: saved['contributors'].clear(),
                       lambda saved: saved['contributors'].update({str(row.rid): 0}),
                       lambda saved: saved.update(next_guid=1)):
            world = self.base.world();mutate(world['shared_water'][str(self.public)])
            with self.assertRaises(saves.PurchaseError):
                auction.encode_world(world)

    def test_full_observer_queue_rejects_public_create_before_deducting_material(self):
        _, observer, _ = self.partner()
        from native_raid_team import MAX_OUTBOX
        observer.edits = [b'full']*MAX_OUTBOX;before = self.base.snapshot()
        self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.snapshot(), before)
        self.assertEqual(len(observer.edits), MAX_OUTBOX)

    def test_bag_full_at_original_provider_rolls_back_other_provider_refund(self):
        for source in (self.store, self.owner):
            source.policies[183001] = saves.ItemPolicy('normal', 9999)
            source.policies[2002018] = saves.ItemPolicy('normal', 1)
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(183001, draft.next_guid, 1, 0)];draft.next_guid += 1;self.store._commit(draft)
        first, _ = self.create(row=replace(self.row, template=151), sources=(struct.pack('>BBH', 1, 2, 0),))
        partner, _, _ = self.partner();second, _ = self.create(housing=partner, row=replace(self.row, rid=self.row.rid+1))
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(2002018, draft.next_guid+i, 1, i) for i in range(draft.bag_slots)]
        draft.next_guid += draft.bag_slots;self.store._commit(draft)
        before = self.base.snapshot()
        self.submit(VILLA_RECYCLE, rows=(first.rid, second.rid), housing=partner, error=place.WAREHOUSE_SHORTAGE)
        self.assertEqual(self.base.snapshot(), before)

    def test_parent_child_from_two_providers_moves_and_must_recycle_together(self):
        parent, _ = self.create();partner, _, _ = self.partner()
        child, _ = self.create(housing=partner, row=replace(self.row, rid=self.row.rid+1, parent=parent.rid))
        before = self.base.snapshot()
        self.submit(VILLA_RECYCLE, rows=(parent.rid,), error=place.INVALID_PARENT)
        self.assertEqual(self.base.snapshot(), before)
        moved = replace(parent, position=(parent.position[0]+100, *parent.position[1:]))
        self.submit(VILLA_MOVE, rows=(moved,))
        current = place.entities(self.saved())
        self.assertAlmostEqual(current[child.rid].position[0], child.position[0]+100)
        self.submit(VILLA_RECYCLE, rows=(parent.rid, child.rid), housing=partner)
        self.assertEqual((self.store.state.furniture[3021], self.owner.state.furniture[3021]), (3, 2))

    def test_variant_material_is_deducted_and_returned_as_base_to_same_contributor(self):
        draft = deepcopy(self.store.state);draft.furniture[801] = 1;self.store._commit(draft)
        row, _ = self.create(row=replace(self.row, template=808, mask=3))
        self.assertEqual(self.saved()['warehouse_sources'], {str(row.rid): 801})
        partner, _, _ = self.partner();self.submit(VILLA_RECYCLE, rows=(row.rid,), housing=partner)
        self.assertEqual(self.store.state.furniture[801], 1)
        self.assertNotIn(808, self.store.state.furniture);self.assertNotIn(801, self.owner.state.furniture)

    def test_schema276_read_only_and_next_material_save_upgrades_to277(self):
        document = json.loads(self.store.path.read_bytes());document['version'] = 276
        original = json.dumps(document, ensure_ascii=False).encode();self.store.path.write_bytes(original)
        fresh = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(self.store.path.read_bytes(), original)
        self.store = fresh;self.housing.store = fresh;self.base.store = fresh
        self.create()
        self.assertEqual(json.loads(fresh.path.read_bytes())['version'], saves.VERSION)
        self.assertGreaterEqual(saves.VERSION, 277)

    def test_scene_repairs_legacy_private_rid_conflicting_with_persisted_public_furniture(self):
        row, _ = self.create()
        _, observer, travel = self.partner()
        draft = deepcopy(self.store.state)
        private = replace(row, parent=self.home, position=(87000., 317000., 50118.25))
        draft.villa_furniture = dict(land=self.home, version=1, entities=[pack_create_entity(private).hex()], receipts={})
        self.store._commit(draft)
        self.villa.loaded(None);self.villa.poll(self.travel);self.villa.poll(self.travel)
        repaired, = place.entities(self.store.state.villa_furniture).values()
        self.assertNotEqual(repaired.rid, row.rid)
        self.assertEqual(place.entities(self.saved())[row.rid].position, row.position)
        self.assertIn(repaired.rid, self.villa.entities)
        self.assertIn(row.rid, self.villa.entities)
        observer.poll(travel)
        self.assertEqual(observer.entities[row.rid].position, row.position)


class VillaPublicFurnitureSchemeTests(unittest.TestCase):
    def setUp(self):
        self.base = VillaPublicFurnitureTests();self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.store, self.owner = self.base.store, self.base.owner
        self.housing, self.villa = self.base.housing, self.base.villa
        self.home, self.land, self.public = self.base.home, self.base.land, self.base.public
        draft = deepcopy(self.store.state);draft.travel['instance']['id'] = self.home;self.store._commit(draft)
        self.villa.loaded(None);self.villa.poll(self.base.travel);self.villa.poll(self.base.travel)
        self.lands = (self.home, self.land)

    def save(self, index=0):
        description = b'public furniture\0'
        client = struct.pack('>II', 0, len(description))+description+struct.pack('>ii', 1795840000, 0)
        packet = request(schemes.SAVE, struct.pack('>iii2Q', 0, index, 2, *self.lands)+client, actor=self.store.actor)
        result = schemes.handle(self.housing, schemes.SAVE, packet)
        self.assertEqual(struct.unpack_from('>i', result[0], 12)[0], 0)
        return deepcopy(self.store.state.villa_schemes['slots'][str(index)])

    def command(self, rotation=0, pid=1):
        access = b'local\0'
        return request(apply.APPLY, struct.pack('>iQi2QI', 0, pid, 2, *self.lands, len(access))+access+
                       struct.pack('>i', rotation), actor=self.store.actor)

    def submit(self, packet=None, error=0):
        packets = apply.handle(self.housing, self.command() if packet is None else packet)
        self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], error, [p.hex() for p in packets[:2]])
        for p in packets:
            mid = int.from_bytes(p[4:8], 'big')
            if mid in (0x7211, 0x7212, 0x7213, 0x7303, 0x72C0):
                self.assertEqual(native_decode(mid, p[12:]), (0, len(p)-12))
        return packets

    def test_save_freezes_public_furniture_sources_and_detail_counts(self):
        row, _ = self.base.create();record = self.save()
        public = record['public_terrain'][str(self.public)]
        self.assertEqual(public['entities'], self.base.saved()['entities'])
        self.assertEqual(public['contributors'], {str(row.rid): self.store.actor})
        self.assertNotIn('receipts', public);self.assertNotIn('next_guid', public)
        self.assertEqual(public['surface_z'], self.villa.surfaces[self.public])
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        packet = schemes.detail(self.store.actor, 1, record)
        cpu = CPU(packet[12:]);cpu.reg.update(rdx=schemes.DETAIL_REPLY, r8=STREAM)
        self.assertEqual(cpu.run(0x3BAC610), (0, len(packet)-12))
        # 原详情最后的模板/数量汇总必须包括私地和公摊两件3021。
        self.assertTrue(packet.endswith(struct.pack('>iHH', 1, 3021, 2)))
        self.base.submit(VILLA_RECYCLE, rows=(row.rid,))
        self.assertEqual(self.store.state.villa_schemes['slots']['0'], record)
        reopened = saves.PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(reopened.state.villa_schemes['slots']['0'], record)

    def test_apply_public_furniture_charges_applying_actor_and_refunds_original_member(self):
        partner, _, _ = self.base.partner();row, _ = self.base.create(housing=partner)
        self.save();before_counter = self.base.saved()['next_guid']
        self.submit()
        self.assertEqual((self.store.state.furniture[3021], self.owner.state.furniture[3021]), (2, 2))
        restored, = place.entities(self.base.saved()).values()
        self.assertNotEqual(restored.rid, row.rid);self.assertEqual(restored.position, row.position)
        self.assertEqual(self.base.saved()['contributors'], {str(restored.rid): self.store.actor})
        self.assertGreater(self.base.saved()['next_guid'], before_counter)

    def test_actor_shortage_does_not_refund_other_member_or_change_any_layout(self):
        partner, _, _ = self.base.partner();self.base.create(housing=partner);self.save()
        draft = deepcopy(self.store.state);draft.furniture[3021] = 0;self.store._commit(draft)
        before = self.base.base.snapshot();self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(), before)

    def test_empty_public_scheme_recycles_later_furniture_to_its_provider(self):
        self.save();partner, _, _ = self.base.partner();self.base.create(housing=partner)
        counter = self.base.saved()['next_guid'];self.submit()
        self.assertFalse(place.entities(self.base.saved()))
        self.assertEqual((self.owner.state.furniture[3021], self.store.state.furniture[3021]), (2, 3))
        self.assertEqual(self.base.saved()['next_guid'], counter)

    def test_private_to_public_uses_same_actor_net_material_without_transient_shortage(self):
        row, _ = self.base.create();self.save()
        self.base.submit(VILLA_RECYCLE, rows=(row.rid,))
        draft = deepcopy(self.store.state);draft.furniture[3021] = 0
        attributes = catalog.lands()[catalog.local_lands()[self.home][2]]
        private = replace(row, parent=self.home, position=(int(attributes['iPosX'])+800., int(attributes['iPosY'])+800., 50118.25))
        draft.villa_furniture = dict(land=self.home, version=1, entities=[pack_create_entity(private).hex()], receipts={})
        self.store._commit(draft)
        self.submit()
        self.assertEqual(self.store.state.furniture[3021], 0)
        self.assertFalse(place.entities(self.store.state.villa_furniture))
        self.assertEqual(len(place.entities(self.base.saved())), 1)

    def test_public_to_private_uses_refund_in_same_atomic_material_settlement(self):
        row = replace(self.base.row, parent=self.home, position=(87000., 317000., 50118.25))
        draft = deepcopy(self.store.state);draft.furniture[3021] = 0
        draft.villa_furniture = dict(land=self.home, version=1, entities=[pack_create_entity(row).hex()], receipts={})
        self.store._commit(draft);self.save()
        draft = deepcopy(self.store.state);draft.villa_furniture = {};draft.furniture[3021] = 1;self.store._commit(draft)
        self.base.create();self.assertEqual(self.store.state.furniture[3021], 0)
        self.submit()
        self.assertEqual(self.store.state.furniture[3021], 0)
        self.assertEqual(len(place.entities(self.store.state.villa_furniture)), 1)
        self.assertFalse(place.entities(self.base.saved()))

    def test_same_actor_reuse_works_at_warehouse_capacity_and_replay_is_ack_only(self):
        self.base.create();self.save()
        from housing_furniture import MAX_COUNT
        draft = deepcopy(self.store.state);draft.furniture[3021] = MAX_COUNT;self.store._commit(draft)
        command = self.command();packets = self.submit(command)
        self.assertEqual(self.store.state.furniture[3021], MAX_COUNT)
        before = self.base.base.snapshot();self.assertEqual(self.submit(command), [packets[0]])
        self.assertEqual(self.base.base.snapshot(), before)

    def test_half_turn_rotates_public_furniture_status_and_merge_with_fresh_ids(self):
        row, _ = self.base.create(merged=((self.base.row.rid, 3021, 0., 0., 0., 1.),))
        packet = request(status.REQUEST, status.ROW.pack(9, self.base.version(), row.rid, row.rid, b'RGBA', 11, 1), actor=self.store.actor)
        self.assertEqual(struct.unpack_from('>i', place.edit_land(self.housing, status.REQUEST, packet)[0], 20)[0], 0)
        self.save();self.submit(self.command(2))
        restored, = place.entities(self.base.saved()).values()
        a = catalog.lands()[33]
        self.assertAlmostEqual(restored.position[0], 2*int(a['iPosX'])+int(a['iLengthX'])-row.position[0])
        self.assertEqual(restored.color, b'RGBA')
        self.assertEqual(self.base.saved()['statuses'], [[restored.rid, 11, 1]])
        self.assertEqual(self.base.saved()['merged'], [[restored.rid, 3021, 0., 0., 0., 1.]])

    def test_observer_queue_full_rejects_before_any_world_or_material_change(self):
        self.base.create();self.save();_, observer, _ = self.base.partner()
        from native_raid_team import MAX_OUTBOX
        observer.edits = [b'full']*MAX_OUTBOX
        before = self.base.base.snapshot();self.submit(error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(), before);self.assertEqual(len(observer.edits), MAX_OUTBOX)

    def test_durable_refund_role_failure_recovers_every_account_and_replay(self):
        partner, _, _ = self.base.partner();self.base.create(housing=partner);self.save()
        command = self.command();original = saves._replace_purchase_bytes
        def fail(path, data):
            if path == self.owner.path:
                raise OSError('public furniture scheme isolated refund role save')
            return original(path, data)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail):
            packets = self.submit(command)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        fresh = saves.PurchaseStore(self.owner.path, self.owner.actor, self.owner.policies)
        self.assertEqual(fresh.state.furniture[3021], 2)
        self.assertEqual(self.store.state.furniture[3021], 2)
        before = self.base.base.snapshot();self.assertEqual(self.submit(command), [packets[0]])
        self.assertEqual(self.base.base.snapshot(), before)

    def test_two_provider_fengshui_scheme_refunds_old_and_charges_new_bag_source(self):
        for source in (self.store, self.owner):
            source.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            draft = deepcopy(source.state)
            draft.items = [NormalItem(183001, draft.next_guid, 1, 0, flags=1, subtype=14,
                villa_furniture={'fs_value': 90}, furniture_fs=70)]
            draft.next_guid += 1;source._commit(draft)
        partner, _, _ = self.base.partner()
        old, _ = self.base.create(housing=partner, row=replace(self.base.row, template=151, fengshui=90),
            sources=(struct.pack('>BBH', 1, 2, 0),))
        self.save();self.submit()
        current = self.base.saved();new, = place.entities(current).values()
        self.assertEqual(current['contributors'], {str(new.rid): self.store.actor})
        self.assertEqual(current['bag_sources'][str(new.rid)], [183001, 1, 90, 70])
        self.assertFalse(any(i.template_id == 183001 for i in self.store.state.items))
        returned, = [i for i in self.owner.state.items if i.template_id == 183001]
        self.assertEqual((returned.flags, returned.villa_furniture, returned.furniture_fs), (1, {'fs_value': 90}, 70))
        self.housing.mall._restore.assert_called()

    def change_target(self, *, measured=True):
        target, public = 0x7300000000000002, 0x7300000000000022
        world = self.base.base.world();world['lots'][str(target)] = world['lots'].pop(str(self.home))
        saves._replace_purchase_bytes(self.store.path.parent/auction.WORLD_FILE, auction.encode_world(world))
        draft = deepcopy(self.store.state);draft.travel['instance']['id'] = target;self.store._commit(draft)
        self.home, self.public = target, public;self.lands = (target, self.land)
        self.base.home, self.base.public = target, public
        self.base.base.home, self.base.base.public = target, public
        points = [dict(key=str(rid), ok=True, physical_z=z) for rid, z in ((target, 50123.), (self.land, 50117.375))]
        if measured:
            points.append(dict(key=str(public), ok=True, physical_z=50144.5))
        self.base.travel.terrain.take.return_value = {'points': points}
        self.villa.loaded(None);self.villa.poll(self.base.travel);self.villa.poll(self.base.travel)

    def test_quarter_turn_maps_public_furniture_and_measured_height_without_spending_old_inactive_material(self):
        self.base.create();self.save();old_public = self.public;old = self.base.saved()
        self.change_target();command = self.command(1);self.submit(command)
        row, = place.entities(self.base.saved()).values()
        self.assertEqual(row.parent, self.public);self.assertEqual(row.position[2], 50144.5)
        self.assertEqual(row.rid >> 48, 0x7D01)
        self.assertEqual(self.base.base.world()['shared_water'][str(old_public)], old)
        # 原有私地规则按旋转后的目标业主结算：本角色同时补一件私地和一件公摊家具。
        self.assertEqual(self.store.state.furniture[3021], 0)
        version = self.base.saved()['version']
        self.villa.surfaces[self.public] += 10
        self.submit(command)
        self.assertEqual(self.base.saved()['version'], version+1)
        row, = place.entities(self.base.saved()).values()
        self.assertEqual(row.position[2], 50154.5)
        self.assertEqual(self.store.state.furniture[3021], 0)

    def test_cross_area_public_furniture_requires_measured_height_before_debit(self):
        self.base.create();self.save();self.change_target(measured=False)
        before = self.base.base.snapshot();self.submit(self.command(1), error=auction.SAVE_FAILED)
        self.assertEqual(self.base.base.snapshot(), before)

    def test_public_parent_zero_is_preserved_by_scheme_application_and_scene_reload(self):
        self.base.create(row=replace(self.base.row, parent=0));self.save();self.submit()
        row, = place.entities(self.base.saved()).values()
        self.assertEqual(row.parent, 0)
        self.villa.loaded(None);self.villa.poll(self.base.travel);self.villa.poll(self.base.travel)
        self.assertEqual(self.villa.entities[row.rid].parent, 0)
        self.assertEqual(self.store.state.furniture[3021], 2)

    def test_private_parent_zero_remains_legal_when_restoring_complete_common_scheme(self):
        self.base.create(row=replace(self.base.row, parent=0))
        draft = deepcopy(self.store.state)
        row = replace(self.base.row, rid=self.base.row.rid+1, parent=0, position=(87000.,317000.,50118.25))
        draft.villa_furniture = dict(land=self.home, version=1, entities=[pack_create_entity(row).hex()], receipts={})
        draft.furniture[3021] -= 1;self.store._commit(draft)
        self.save();self.submit()
        private, = place.entities(self.store.state.villa_furniture).values()
        public, = place.entities(self.base.saved()).values()
        self.assertEqual((private.parent, public.parent), (0, 0))
        self.assertEqual(self.store.state.furniture[3021], 1)


if __name__ == '__main__':
    unittest.main()
