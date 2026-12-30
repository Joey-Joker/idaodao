"""临时真实档验证背包来源基部风水的摆放、方案和跨角色返还。"""
from copy import deepcopy
from dataclasses import replace
import json
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_placement as placement
import housing_villa_protocol as transfer_wire
import native_purchase_store as saves
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE
from native_items import NormalItem
from native_mall import Mall
from static.mall import test_housing_villa_placement as placements
from static.mall import test_housing_villa_scheme_apply as schemes
from static.mall import test_housing_villa_transfer as transfers


class BagBaseFsPlacementTests(unittest.TestCase):
    def setUp(self):
        self.f = placements.VillaPlacementTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.store.policies[183001] = saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        self.f.store.policies[2002018] = saves.ItemPolicy('normal', 9999)
        self.f.mall._restore = lambda: None
        self.f.mall.snapshot_packets = lambda: Mall.snapshot_packets(self.f.mall)

    def test_signed_limits_move_reload_recycle_and_replay_keep_both_fields(self):
        f = self.f
        for base_fs in (-2**31, -1, 70, 2**31-1):
            for extension in (None, 0, 90):
                with self.subTest(base_fs=base_fs, extension=extension):
                    draft = deepcopy(f.store.state)
                    original = NormalItem(183001, draft.next_guid, 2, 0, flags=1,
                        subtype=14 if extension is not None else 0, furniture_fs=base_fs,
                        villa_furniture={'fs_value': extension} if extension is not None else None)
                    draft.items = [original]
                    draft.next_guid += 1
                    f.store._commit(draft)
                    version = draft.villa_furniture.get('version', 0)
                    row = replace(f.item, template=151, fengshui=extension or 0)
                    command = f.frame(VILLA_CREATE, rows=(row,), version=version,
                                      sources=(struct.pack('>BBH', 1, 2, 0),))
                    reply = f.submit(VILLA_CREATE, command)[0]
                    rid, = struct.unpack_from('>Q', reply, 32)
                    source = {str(rid): [183001, 1, extension, base_fs]}
                    self.assertEqual(f.store.state.villa_furniture['bag_sources'], source)
                    saved = f.store.path.read_bytes()
                    self.assertEqual(f.submit(VILLA_CREATE, command), [reply])
                    self.assertEqual(f.store.path.read_bytes(), saved)
                    moved = replace(row, rid=rid, position=(87500., 317100., 23000.))
                    f.submit(VILLA_MOVE, f.frame(VILLA_MOVE, rows=(moved,), version=version+1))
                    fresh = saves.PurchaseStore(f.store.path, f.actor, f.store.policies,
                                                wall_clock=lambda: f.now[0])
                    self.assertEqual(fresh.state.villa_furniture['bag_sources'], source)
                    self.assertEqual(placement.entities(fresh.state.villa_furniture)[rid], moved)
                    f.store = f.mall.store = f.housing.store = fresh
                    command = f.frame(VILLA_RECYCLE, rows=(rid,), version=version+2)
                    reply = f.submit(VILLA_RECYCLE, command)[0]
                    self.assertEqual(f.store.state.items, [original])
                    self.assertEqual(f.store.state.furniture, {3021: 3})
                    saved = f.store.path.read_bytes()
                    self.assertEqual(f.submit(VILLA_RECYCLE, command), [reply])
                    self.assertEqual(f.store.path.read_bytes(), saved)

    def test_full_bag_and_disk_failure_preserve_base_then_retry_without_merging(self):
        f = self.f
        draft = deepcopy(f.store.state)
        original = NormalItem(183001, draft.next_guid, 1, 0, flags=1, subtype=14,
                              furniture_fs=70, villa_furniture={'fs_value': 90})
        draft.items = [original]
        draft.next_guid += 1
        f.store._commit(draft)
        row = replace(f.item, template=151, fengshui=90)
        command = f.frame(VILLA_CREATE, rows=(row,), sources=(struct.pack('>BBH', 1, 2, 0),))
        before = f.store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('base-fs create disk full')):
            f.submit(VILLA_CREATE, command, auction.SAVE_FAILED)
        self.assertEqual(f.store.path.read_bytes(), before)
        self.assertEqual(f.store.state.items, [original])
        rid, = struct.unpack_from('>Q', f.submit(VILLA_CREATE, command)[0], 32)
        draft = deepcopy(f.store.state)
        draft.items = [NormalItem(183001, draft.next_guid+i, 1, i, flags=flags, subtype=subtype,
            furniture_fs=base, villa_furniture={'fs_value': ext} if ext is not None else None)
            for i, (flags, subtype, ext, base) in enumerate(((1,14,90,0), (0,14,90,70),
                                                           (1,14,70,70), (1,0,None,70)))]
        draft.items.extend(NormalItem(2002018, draft.next_guid+i, 1, i)
                           for i in range(4, draft.bag_slots))
        draft.next_guid += draft.bag_slots
        f.store._commit(draft)
        command = f.frame(VILLA_RECYCLE, rows=(rid,), version=1)
        before = f.store.path.read_bytes()
        f.submit(VILLA_RECYCLE, command, placement.WAREHOUSE_SHORTAGE)
        self.assertEqual(f.store.path.read_bytes(), before)
        self.assertEqual(f.store.state.items, draft.items)
        draft = deepcopy(f.store.state)
        draft.items.pop()
        f.store._commit(draft)
        before = f.store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('base-fs recycle disk full')):
            f.submit(VILLA_RECYCLE, command, auction.SAVE_FAILED)
        self.assertEqual(f.store.path.read_bytes(), before)
        self.assertEqual(f.store.state.items, draft.items)
        reply = f.submit(VILLA_RECYCLE, command)[0]
        self.assertEqual(f.store.state.items[:-1], draft.items)
        returned = f.store.state.items[-1]
        self.assertEqual(replace(returned, guid=original.guid, position=0), original)
        self.assertEqual(len(f.store.state.items), draft.bag_slots)
        before = f.store.path.read_bytes()
        self.assertEqual(f.submit(VILLA_RECYCLE, command), [reply])
        self.assertEqual(f.store.path.read_bytes(), before)

    def test_invalid_four_field_sources_reject_without_rewriting(self):
        f = self.f
        draft = deepcopy(f.store.state)
        draft.items = [NormalItem(183001, draft.next_guid, 1, 0, subtype=14,
                                  furniture_fs=70, villa_furniture={'fs_value': 90})]
        draft.next_guid += 1
        f.store._commit(draft)
        reply = f.submit(VILLA_CREATE, f.frame(VILLA_CREATE,
            rows=(replace(f.item, template=151, fengshui=90),), sources=(struct.pack('>BBH',1,2,0),)))[0]
        rid, = struct.unpack_from('>Q', reply, 32)
        before = f.store.path.read_bytes()
        bad = (None, {}, [], [183001], [183001,0,None], [True,0,90,70],
            [183001,True,90,70], [183001,256,90,70], [183001,0,True,70],
            [183001,0,256,70], [183001,0,90,True], [183001,0,90,0],
            [183001,0,90,-2**31-1], [183001,0,90,2**31], [183001,0,90,1.5],
            [183001,0,90,70,1], [183001,0,None,70], [183001,0,70,70])
        for source in bad:
            with self.subTest(source=source):
                draft = deepcopy(f.store.state)
                draft.villa_furniture['bag_sources'][str(rid)] = source
                with self.assertRaises(saves.PurchaseError):
                    f.store._commit(draft)
                self.assertEqual(f.store.path.read_bytes(), before)
                document = json.loads(before)
                document['villa_furniture']['bag_sources'][str(rid)] = source
                corrupt = json.dumps(document).encode()
                f.store.path.write_bytes(corrupt)
                with self.assertRaises(saves.PurchaseError):
                    saves.PurchaseStore(f.store.path, f.actor, f.store.policies)
                self.assertEqual(f.store.path.read_bytes(), corrupt)
                f.store.path.write_bytes(before)

    def test_schema274_two_and_three_field_sources_load_then_upgrade_on_commit(self):
        f = self.f
        for extension in (None, 0, 90):
            with self.subTest(extension=extension):
                draft = deepcopy(f.store.state)
                row = replace(f.item, template=151, fengshui=extension or 0)
                from housing_placement_protocol import pack_create_entity
                source = [183001, 1] + ([] if extension is None else [extension])
                draft.villa_furniture = dict(land=f.land, version=1, receipts={},
                    entities=[pack_create_entity(row).hex()], bag_sources={str(row.rid):source})
                f.store._commit(draft)
                document = json.loads(f.store.path.read_bytes())
                document['version'] = 274
                old = json.dumps(document).encode()
                f.store.path.write_bytes(old)
                fresh = saves.PurchaseStore(f.store.path, f.actor, f.store.policies,
                                            wall_clock=lambda: f.now[0])
                self.assertEqual(fresh.state.villa_furniture['bag_sources'], {str(row.rid):source})
                self.assertEqual(f.store.path.read_bytes(), old)
                f.store = f.mall.store = f.housing.store = fresh
                f.submit(VILLA_RECYCLE, f.frame(VILLA_RECYCLE, rows=(row.rid,), version=1))
                self.assertEqual(json.loads(f.store.path.read_bytes())['version'], saves.VERSION)
                returned = f.store.state.items[-1]
                self.assertEqual((returned.furniture_fs, returned.subtype, returned.villa_furniture),
                    (0, 14 if extension is not None else 0,
                     {'fs_value':extension} if extension is not None else None))
                draft = deepcopy(f.store.state)
                draft.items = []
                f.store._commit(draft)

    def test_delivery_boundary_rejects_invalid_base_before_changing_draft(self):
        f = self.f
        for base in (True, None, 1.5, -2**31-1, 2**31):
            with self.subTest(base=base):
                draft = deepcopy(f.store.state)
                before = deepcopy(draft)
                with self.assertRaises(saves.PurchaseError):
                    f.store._deliver(draft, saves.Offer('invalid-base',183001,1,'points',0),
                                     1, furniture_fs=base)
                self.assertEqual(draft, before)
        f.store.policies[200] = saves.ItemPolicy('equipment', 1, 1000)
        draft = deepcopy(f.store.state)
        before = deepcopy(draft)
        with self.assertRaises(saves.PurchaseError):
            f.store._deliver(draft, saves.Offer('equipment-base',200,1,'points',0),
                             1, furniture_fs=70)
        self.assertEqual(draft, before)


class BagBaseFsSchemeTests(unittest.TestCase):
    def setUp(self):
        self.f = schemes.VillaSchemeApplyTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.bag_schemes(bases=(-2**31, 2**31-1))

    def test_saved_schemes_full_bag_exchange_reload_reuse_and_replay_keep_base(self):
        f = self.f
        f.fill_bag()
        before_schemes = deepcopy(f.store.state.villa_schemes)
        for pid, expected, returned in ((1,[183001,1,70,-2**31],(0,90,2**31-1)),
                                        (2,[183001,0,90,2**31-1],(1,70,-2**31))):
            f.submit(f.command(pid=pid))
            self.assertEqual(list(f.store.state.villa_furniture['bag_sources'].values()), [expected])
            item, = [i for i in f.store.state.items if i.template_id == 183001]
            self.assertEqual((item.flags,item.villa_furniture['fs_value'],item.furniture_fs), returned)
            fresh = saves.PurchaseStore(f.store.path, f.store.actor, f.store.policies,
                                        wall_clock=lambda: f.fixture.now[0])
            self.assertEqual(fresh.state.villa_schemes['slots'], before_schemes['slots'])
            self.assertEqual(fresh.state.villa_schemes, f.store.state.villa_schemes)
            self.assertEqual(fresh.state.villa_furniture, f.store.state.villa_furniture)
            before = f.store.path.read_bytes()
            f.submit(f.command(pid=pid))
            self.assertEqual(f.store.path.read_bytes(), before)
            items = deepcopy(f.store.state.items)
            f.submit(f.command(pid=pid,rotation=1))
            self.assertEqual(f.store.state.items, items)

    def test_wrong_base_shortage_and_disk_failure_are_atomic_then_retry(self):
        f = self.f
        correct = deepcopy(f.store.state)
        for base in (0,70,2**31-1):
            draft = deepcopy(correct)
            item, = [i for i in draft.items if i.template_id == 183001]
            draft.items = [replace(item, furniture_fs=base)]
            f.store._commit(draft)
            before = f.store.path.read_bytes()
            f.submit(f.command(), auction.SAVE_FAILED)
            self.assertEqual(f.store.path.read_bytes(), before)
            self.assertEqual(f.store.state.items, draft.items)
        f.store._commit(correct)
        before = f.store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('base-fs scheme disk full')):
            f.submit(f.command(), auction.SAVE_FAILED)
        self.assertEqual(f.store.path.read_bytes(), before)
        self.assertEqual(f.store.state, correct)
        f.submit(f.command())
        self.assertEqual(list(f.store.state.villa_furniture['bag_sources'].values()),
                         [[183001,1,70,-2**31]])

    def test_empty_scheme_return_full_bag_and_write_failure_retry_keeps_base(self):
        f = self.f
        draft = deepcopy(f.store.state)
        draft.items = []
        draft.villa_schemes['slots']['2'] = deepcopy(draft.villa_schemes['slots']['0'])
        draft.villa_schemes['slots']['2']['layout']['entities'] = []
        draft.villa_schemes['slots']['2']['layout'].pop('bag_sources')
        f.store._commit(draft)
        f.fill_bag()
        before = f.store.path.read_bytes()
        f.submit(f.command(pid=3), auction.SAVE_FAILED)
        self.assertEqual(f.store.path.read_bytes(), before)
        draft = deepcopy(f.store.state)
        draft.items.pop()
        f.store._commit(draft)
        before = f.store.path.read_bytes()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('base-fs empty scheme disk full')):
            f.submit(f.command(pid=3), auction.SAVE_FAILED)
        self.assertEqual(f.store.path.read_bytes(), before)
        self.assertEqual(f.store.state, draft)
        f.submit(f.command(pid=3))
        self.assertFalse(placement.entities(f.store.state.villa_furniture))
        returned, = [i for i in f.store.state.items if i.template_id == 183001]
        self.assertEqual((returned.flags,returned.villa_furniture,returned.furniture_fs),
                         (0,{'fs_value':90},2**31-1))


class BagBaseFsTransferTests(unittest.TestCase):
    def setUp(self):
        self.f = transfers.VillaTransferTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.bag_layouts(bases=(-2**31, 2**31-1))

    def test_sale_with_either_full_bag_is_atomic_then_returns_each_base(self):
        f = self.f
        paths = (f.left.store.path, f.right.store.path, f.root/auction.WORLD_FILE)
        for mall in (f.left,f.right):
            with self.subTest(actor=mall.actor):
                draft = deepcopy(mall.store.state)
                draft.items = [NormalItem(2002018,draft.next_guid+i,1,i)
                               for i in range(draft.bag_slots)]
                draft.next_guid += draft.bag_slots
                mall.store._commit(draft)
                before = [p.read_bytes() for p in paths]
                f.assert_result(f.call(f.right,transfer_wire.TRANSFER_BUY,struct.pack('>Q',f.land)),
                                transfer_wire.TRANSFER_BUY_REPLY,f.land,auction.SAVE_FAILED)
                self.assertEqual([p.read_bytes() for p in paths],before)
                self.assertFalse((f.root/saves._FAMILY_JOURNAL).exists())
                self.assertEqual(mall.store.state.items,draft.items)
                draft = deepcopy(mall.store.state)
                draft.items = []
                mall.store._commit(draft)
        f.right._restore.assert_not_called()
        f.assert_result(f.call(f.right,transfer_wire.TRANSFER_BUY,struct.pack('>Q',f.land)),
                        transfer_wire.TRANSFER_BUY_REPLY,f.land)
        self.assertEqual([i.furniture_fs for i in f.left.store.state.items],[-2**31])
        self.assertEqual([i.furniture_fs for i in f.right.store.state.items],[2**31-1])

    def test_durable_sale_journal_recovers_each_base_and_replays_without_duplication(self):
        f = self.f
        original_write = saves._replace_purchase_bytes
        live = saves.PurchaseStore(f.left.store.path, f.left.actor, f.left.store.policies,
                                   wall_clock=lambda: f.now[0])
        def fail_seller(path, raw):
            if path == f.left.store.path:
                raise OSError('base-fs sale after durable commit')
            return original_write(path, raw)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=fail_seller):
            f.assert_result(f.call(f.right, transfer_wire.TRANSFER_BUY, struct.pack('>Q',f.land)),
                            transfer_wire.TRANSFER_BUY_REPLY, f.land)
            self.assertTrue((f.root/saves._FAMILY_JOURNAL).exists())
            self.assertEqual(live.state.items, f.left.store.state.items)
        self.assertEqual(auction.world_state(f.right.store)['lots'][str(f.land)][0], f.right.actor)
        self.assertFalse((f.root/saves._FAMILY_JOURNAL).exists())
        for mall, flags, extension, base in ((f.left,1,70,-2**31),(f.right,0,90,2**31-1)):
            item, = mall.store.state.items
            self.assertEqual((item.template_id,item.count,item.flags,item.subtype,
                              item.villa_furniture,item.furniture_fs),
                             (183001,1,flags,14,{'fs_value':extension},base))
            self.assertEqual(mall.store.state.villa_furniture,{})
            fresh = saves.PurchaseStore(mall.store.path,mall.actor,mall.store.policies,
                                        wall_clock=lambda:f.now[0])
            self.assertEqual(fresh.state.items,mall.store.state.items)
        paths = (f.left.store.path,f.right.store.path,f.root/auction.WORLD_FILE)
        saved = [p.read_bytes() for p in paths]
        f.call(f.right,transfer_wire.TRANSFER_BUY,struct.pack('>Q',f.land))
        self.assertEqual([p.read_bytes() for p in paths],saved)
        f.right._restore.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
