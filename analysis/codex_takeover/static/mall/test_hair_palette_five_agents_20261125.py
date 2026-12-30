"""临时角色上的绘板收藏、染发材料、卸下、分解与存档一致性。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fashion_protocol import build_set_wire
from achievement_catalog import catalog as achievement_catalog
from achievement_progress import Conditions, charm
from achievement_protocol import COMPLETE_REQ
from native_achievements import Achievements, initial_packets
from native_fashion import Fashion
from native_gifts import Gifts
from native_hair_palette import (DECOMPOSE, DECOMPOSE_RESULT, FIRST_ITEM, UNMOUNT,
                                 UNMOUNT_RESULT, apply_gift_rules, boards, dye_colors,
                                 item_palettes, snapshot)
from native_items import build_update, response
from native_purchase_store import ItemPolicy, Offer, PurchaseStore
from role_fashion_projection import project_role_fashion

ACTOR = 0x10000034fa033
HAIR = 5150
MOUNT_ITEM, UNMOUNT_ITEM, REWARD_ITEM = 3000508, 3000523, 3000509
PALETTE_ITEMS = (3000778, 3000783, 3000790, 3000791, 3000797)


def packet(mid, body, tick):
    return struct.pack('>IIIIQI', len(body) + 28, mid, 0, tick, ACTOR, mid) + body


def mount_request(state, rid, tick=200):
    channels = []
    for color in sorted(boards()[state.fashion_palettes[rid]][:2]):
        hue, saturation, lightness = dye_colors()[color]
        channels.extend((hue, saturation[0], lightness[0]))
    dye = bytes([4]) + struct.pack('>Q10B21sQi', rid, 0, 0, 50, 50, *channels, bytes(21), 0, 0)
    body = struct.pack('>BiiiBB', 5, 1, HAIR, 0, 0, 1) + dye + struct.pack('>i', tick)
    return packet(0x48a, body, tick), dye


def achievement_view(packets):
    completed, values, ready = {}, {}, set()
    for raw in packets:
        mid = int.from_bytes(raw[4:8], 'big')
        if mid == 0x1d6b:
            count, = struct.unpack_from('>I', raw, 20)
            completed.update(struct.unpack_from('>II', raw, 24 + 8 * i) for i in range(count))
            offset = 24 + 8 * count
            count, = struct.unpack_from('>i', raw, offset)
            offset += 4 + 12 * count
            count, = struct.unpack_from('>I', raw, offset)
            offset += 4
        elif mid == 0x1d6c:
            count, offset = 1, 12
        elif mid == 0x1d79:
            count, = struct.unpack_from('>i', raw, 12)
            ready.update(struct.unpack_from(f'>{count}I', raw, 16))
            continue
        else:
            continue
        for _ in range(count):
            rid, wide = struct.unpack_from('>Ii', raw, offset)
            values[rid], = struct.unpack_from('>Q' if wide else '>I', raw, offset + 8)
            offset += 16 if wide else 12
    return completed, values, ready


class HairPaletteTransactionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = {'items': {}, 'unsupported': {}}
        apply_gift_rules(catalog)
        cls.gift_catalog = {'items': {str(item): catalog['items'][str(item)]
                                      for item in (FIRST_ITEM, *PALETTE_ITEMS)},
                            'unsupported': {}}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='hair_palette_five_agents_20261125_')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'temporary_role.json'
        self.wall = 1795053600
        self.policies = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                         for tid in (FIRST_ITEM, *PALETTE_ITEMS, MOUNT_ITEM, UNMOUNT_ITEM,
                                     REWARD_ITEM, 3000510)}
        self.store = PurchaseStore(self.path, ACTOR, self.policies, initial_wallets={'points': 1000},
                                   wall_clock=lambda: self.wall)
        ids = [0] * 35
        ids[17] = HAIR
        self.store.state.fashion_owned = {HAIR: 0}
        self.store.state.fashion_sets = {1: build_set_wire(ids).hex()}
        self.store.state.fashion_active = 1
        self.store._commit(self.store.state)
        self.events = []
        self.connect()
        self.seed(FIRST_ITEM, 2)

    def connect(self):
        effect = SimpleNamespace(powers=deepcopy(self.store.state.powers), ready_at={})
        bag = SimpleNamespace(items={}, effect_handler=effect)
        items = SimpleNamespace(bag=bag, actor=ACTOR, equipment=list(self.store.state.equipped))

        def restore():
            bag.items = {(item.container, item.position): item for item in self.store.state.items}

        restore()
        self.mall = SimpleNamespace(store=self.store, actor=ACTOR, items=items, _restore=restore,
                                    snapshot_packets=lambda: [build_update(self.store.state.items)],
                                    money=lambda: response(0x6f5, b''))
        role = {'actor_id': ACTOR, 'name': '临时绘板角色', 'career': 5, 'level': 150, 'model': bytes(4).hex()}
        emit = lambda event, **data: self.events.append((event, data))
        self.fashion = Fashion(self.mall, role, emit)
        self.gifts = Gifts(self.mall, role, 'hair-palette-five-agents', emit, catalog=self.gift_catalog)

    def reload(self):
        self.store = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.wall)
        self.connect()

    def seed(self, template, count, *, bound=1, expire_time=0):
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer(f'hair.fixture.{template}', template, count, 'points', 0, bound), 1)
        if expire_time:
            proposed.items = [replace(item, expire_time=expire_time)
                              if item.template_id == template and item.flags == bound else item
                              for item in proposed.items]
        self.store._commit(proposed)
        self.mall._restore()

    def stock(self, template):
        return sum(item.count for item in self.store.state.items if item.template_id == template)

    def gift_request(self, tick=100, template=FIRST_ITEM):
        source = next(item for item in self.store.state.items if item.template_id == template)
        return packet(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, 0, 0, 0, tick), tick)

    def apply(self, raw):
        mid = int.from_bytes(raw[4:8], 'big')
        if mid == 0x3e80:
            replies = self.gifts.handle_request(mid, raw)
            ack = next(reply for reply in replies if int.from_bytes(reply[4:8], 'big') == 0x3e81)
            return struct.unpack_from('>i', ack, 13)[0]
        replies = self.fashion.handle_request(mid, raw)
        ack_mid = {0x48a: 0x48b, UNMOUNT: UNMOUNT_RESULT, DECOMPOSE: DECOMPOSE_RESULT,
                   COMPLETE_REQ: 0x1d6e}[mid]
        ack = next(reply for reply in replies if int.from_bytes(reply[4:8], 'big') == ack_mid)
        return struct.unpack_from('>i', ack, 16 if mid == COMPLETE_REQ else 12)[0]

    def redeem(self):
        self.assertEqual(self.apply(self.gift_request()), 0)
        rid, = self.store.state.fashion_palettes
        return rid

    def legacy_palettes(self, *, copies=1, counter=None):
        rid = self.redeem()
        board = self.store.state.fashion_palettes[rid]
        catalog = achievement_catalog()
        requirement = next(row for row in catalog['requirements'].values()
                           if row['eAchvReqType'] == 460 and row['iAchvReqParam1'] == board)
        achievement = next(row for row in catalog['definitions'].values()
                           if row['terms'] == ((requirement['dwAchvReqId'], 1),))
        unrelated = next(row for row in catalog['definitions'].values()
                         if row['terms'] and all(catalog['requirements'][str(req)]['eAchvReqType'] != 460
                                                 for req, target in row['terms']))
        other_requirement = next(row for row in catalog['requirements'].values()
                                 if row['eAchvReqType'] == 460 and row['iAchvReqParam1'] != board)
        legacy = deepcopy(self.store.state)
        for _ in range(copies - 1):
            duplicate = self.store.allocate_guid(legacy, self.store.inventory_guids(legacy))
            legacy.fashion_palettes[duplicate] = board
        key = str(requirement['dwAchvReqId'])
        if counter is None:
            legacy.achievements['counters'].pop(key)
        else:
            legacy.achievements['counters'][key] = counter
        legacy.achievements['counters'][str(other_requirement['dwAchvReqId'])] = 7
        legacy.achievements['completed'][str(unrelated['dwAchvId'])] = self.wall - 60
        legacy.achievements['login_days'] = 1
        # 直接构造旧档，避免正常提交提前补齐待迁移的条件计数。
        self.path.write_bytes(self.store._serialize(legacy))
        self.reload()
        return tuple(self.store.state.fashion_palettes), requirement, achievement

    def unchanged(self):
        return self.path.read_bytes(), deepcopy(self.store.state), dict(self.mall.items.bag.items)

    def assert_unchanged(self, before):
        self.assertEqual(self.path.read_bytes(), before[0])
        self.assertEqual(self.store.state, before[1])
        self.assertEqual(self.mall.items.bag.items, before[2])

    def test_expired_mount_material_is_not_usable_after_reload(self):
        rid = self.redeem()
        self.seed(MOUNT_ITEM, 10, expire_time=self.wall - 1)
        self.reload()
        raw, _ = mount_request(self.store.state, rid)
        before = self.unchanged()
        self.assertEqual(self.apply(raw), -120008)
        self.assert_unchanged(before)

    def test_mount_skips_expired_bound_stack_and_spends_live_unbound_stack(self):
        rid = self.redeem()
        self.seed(MOUNT_ITEM, 30, expire_time=self.wall - 1)
        self.seed(MOUNT_ITEM, 20, bound=0)
        self.reload()
        raw, dye = mount_request(self.store.state, rid)
        self.assertEqual(self.apply(raw), 0)
        self.reload()
        stacks = {(item.flags, item.expire_time): item.count for item in self.store.state.items
                  if item.template_id == MOUNT_ITEM}
        self.assertEqual(stacks, {(1, self.wall - 1): 30, (0, 0): 10})
        self.assertEqual(project_role_fashion(self.store.state)['equip_dyes'], [(33, 1, dye)])

    def test_collection_write_failure_retry_and_replay_after_reload(self):
        raw = self.gift_request()
        before = self.unchanged()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('hair isolated disk full')):
            self.assertEqual(self.apply(raw), -120008)
        self.assert_unchanged(before)
        self.assertEqual(self.apply(raw), 0)
        self.reload()
        self.assertEqual(self.stock(FIRST_ITEM), 1)
        self.assertEqual(len(self.store.state.fashion_palettes), 1)
        before = self.unchanged()
        self.assertEqual(self.apply(raw), 0)
        self.assert_unchanged(before)

    def test_mount_write_failure_retry_and_replay_after_reload(self):
        rid = self.redeem()
        self.seed(MOUNT_ITEM, 20)
        raw, dye = mount_request(self.store.state, rid)
        before = self.unchanged()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('hair isolated disk full')):
            self.assertEqual(self.apply(raw), -120008)
        self.assert_unchanged(before)
        self.assertEqual(self.apply(raw), 0)
        self.reload()
        self.assertEqual(self.stock(MOUNT_ITEM), 10)
        self.assertEqual(project_role_fashion(self.store.state)['equip_dyes'], [(33, 1, dye)])
        before = self.unchanged()
        self.assertEqual(self.apply(raw), 0)
        self.assert_unchanged(before)

    def test_unmount_write_failure_retry_and_replay_after_reload(self):
        rid = self.redeem()
        self.seed(MOUNT_ITEM, 10)
        self.seed(UNMOUNT_ITEM, 2)
        self.assertEqual(self.apply(mount_request(self.store.state, rid)[0]), 0)
        raw = packet(UNMOUNT, struct.pack('>Q', rid), 300)
        before = self.unchanged()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('hair isolated disk full')):
            self.assertEqual(self.apply(raw), -120008)
        self.assert_unchanged(before)
        self.assertEqual(self.apply(raw), 0)
        self.reload()
        self.assertEqual(self.stock(UNMOUNT_ITEM), 1)
        self.assertEqual(project_role_fashion(self.store.state)['equip_dyes'], [])
        before = self.unchanged()
        self.assertEqual(self.apply(raw), 0)
        self.assert_unchanged(before)

    def test_decompose_write_failure_retry_and_replay_after_reload(self):
        rid = self.redeem()
        raw = packet(DECOMPOSE, struct.pack('>iQ', 1, rid), 400)
        before = self.unchanged()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('hair isolated disk full')):
            self.assertEqual(self.apply(raw), -120008)
        self.assert_unchanged(before)
        self.assertEqual(self.apply(raw), 0)
        self.reload()
        self.assertEqual(self.stock(REWARD_ITEM), 6)
        self.assertEqual(self.store.state.fashion_palettes, {})
        before = self.unchanged()
        self.assertEqual(self.apply(raw), 0)
        self.assert_unchanged(before)

    def test_legacy_palette_decomposition_preserves_achievement_progress(self):
        (rid,), requirement, _ = self.legacy_palettes()
        key = str(requirement['dwAchvReqId'])
        self.assertNotIn(key, self.store.state.achievements['counters'])
        expected = deepcopy(self.store.state.achievements)
        expected['counters'][key] = 1
        condition = Conditions(self.store.state, dict(career=5, level=150))
        self.assertEqual(condition.value(requirement), 1)
        raw = packet(DECOMPOSE, struct.pack('>iQ', 1, rid), 400)
        self.assertEqual(self.apply(raw), 0)
        self.assertNotIn(rid, self.store.state.fashion_palettes)
        self.assertEqual(self.store.state.achievements, expected)

        self.reload()
        self.assertEqual(self.store.state.achievements, expected)
        condition = Conditions(self.store.state, dict(career=5, level=150))
        self.assertEqual(condition.value(requirement), 1)
        saved = self.unchanged()
        self.assertEqual(self.apply(raw), 0)
        self.assert_unchanged(saved)

    def test_palette_items_unlock_their_exact_type460_boards_after_cold_reload(self):
        requirements = achievement_catalog()['requirements']
        for tick, item in enumerate(PALETTE_ITEMS, 600):
            with self.subTest(item=item):
                self.seed(item, 1)
                raw = self.gift_request(tick=tick, template=item)
                previous = set(self.store.state.fashion_palettes)
                self.assertEqual(self.apply(raw), 0)
                rid, = set(self.store.state.fashion_palettes) - previous
                board = item_palettes()[item][0]
                self.assertEqual(self.store.state.fashion_palettes[rid], board)
                requirement = next(row for row in requirements.values()
                                   if row['eAchvReqType'] == 460
                                   and row['iAchvReqParam1'] == board)
                self.assertEqual(Conditions(self.store.state, self.fashion.role).value(requirement), 1)
                self.reload()
                self.assertEqual(self.store.state.fashion_palettes[rid], board)
                self.assertEqual(Conditions(self.store.state, self.fashion.role).value(requirement), 1)
                saved = self.unchanged()
                self.assertEqual(self.apply(raw), 0)
                self.assert_unchanged(saved)

    def test_legacy_palette_decompose_failure_retry_and_replay_preserve_migration(self):
        ids, requirement, _ = self.legacy_palettes(copies=2, counter=0)
        key = str(requirement['dwAchvReqId'])
        expected = deepcopy(self.store.state.achievements)
        expected['counters'][key] = 1
        raw = packet(DECOMPOSE, struct.pack('>i2Q', 2, *ids), 400)
        before = self.unchanged()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('hair isolated disk full')):
            self.assertEqual(self.apply(raw), -120008)
        self.assert_unchanged(before)
        self.reload()
        self.assert_unchanged(before)
        self.assertEqual(self.store.state.achievements['counters'][key], 0)
        self.assertEqual(self.apply(raw), 0)
        self.assertEqual(self.store.state.achievements, expected)
        self.assertEqual(self.store.state.fashion_palettes, {})
        self.assertEqual(self.stock(REWARD_ITEM), 12)
        saved = self.unchanged()
        self.assertEqual(self.apply(raw), 0)
        self.assert_unchanged(saved)
        self.reload()
        self.assertEqual(self.store.state.achievements, expected)
        self.assertEqual(self.apply(raw), 0)
        self.assert_unchanged(saved)

    def test_legacy_duplicate_palette_decomposition_records_one_historical_floor(self):
        ids, requirement, _ = self.legacy_palettes(copies=2)
        key = str(requirement['dwAchvReqId'])
        for tick, rid in enumerate(ids, 400):
            with self.subTest(rid=rid):
                self.assertEqual(self.apply(packet(DECOMPOSE, struct.pack('>iQ', 1, rid), tick)), 0)
                self.reload()
                self.assertEqual(self.store.state.achievements['counters'][key], 1)
                self.assertEqual(Conditions(self.store.state, self.fashion.role).value(requirement), 1)
        self.assertEqual(self.store.state.fashion_palettes, {})
        self.assertEqual(self.stock(REWARD_ITEM), 12)

    def test_legacy_palette_decomposition_keeps_existing_positive_counter(self):
        ids, requirement, _ = self.legacy_palettes(copies=2, counter=4)
        expected = deepcopy(self.store.state.achievements)
        raw = packet(DECOMPOSE, struct.pack('>i2Q', 2, *ids), 400)
        self.assertEqual(self.apply(raw), 0)
        self.reload()
        self.assertEqual(self.store.state.achievements, expected)
        self.assertEqual(Conditions(self.store.state, self.fashion.role).value(requirement), 4)
        self.assertEqual(self.store.state.fashion_palettes, {})
        saved = self.unchanged()
        self.assertEqual(self.apply(raw), 0)
        self.assert_unchanged(saved)

    def test_legacy_palette_sync_ready_claim_and_cold_reload(self):
        (rid,), requirement, achievement = self.legacy_palettes()
        req, aid = requirement['dwAchvReqId'], achievement['dwAchvId']
        attributes = {row['iAchvReqParam1']: 0 for row in achievement_catalog()['requirements'].values()
                      if row['eAchvReqType'] == 291}
        coordinator = SimpleNamespace(
            active=(None, None, self.mall), role=self.fashion.role, scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            profile={'_ratings': {'gongli': 0, 'zhanli': 0}, 'fight': attributes},
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda: {})))
        sync = Achievements(coordinator, self.fashion.emit)
        before = self.unchanged()
        completed, values, ready = achievement_view(initial_packets(
            self.store.state, self.fashion.role, now=self.wall))
        self.assertNotIn(aid, completed)
        self.assertEqual(values[req], 1)
        self.assertIn(req, ready)
        _, values, ready = achievement_view(sync.sync(force=True))
        self.assertEqual(values[req], 1)
        self.assertIn(req, ready)
        self.assert_unchanged(before)
        self.assertNotIn(str(req), self.store.state.achievements['counters'])

        self.assertEqual(self.apply(packet(DECOMPOSE, struct.pack('>iQ', 1, rid), 400)), 0)
        _, changes, _ = achievement_view(sync.sync(force=True))
        self.assertNotIn(req, changes)
        self.assertEqual(sync.values[req], 1)
        self.assertIn(req, sync.ready)
        self.reload()
        coordinator.active = (None, None, self.mall)
        completed, values, ready = achievement_view(initial_packets(
            self.store.state, self.fashion.role, now=self.wall))
        self.assertNotIn(aid, completed)
        self.assertEqual(values[req], 1)
        self.assertIn(req, ready)

        claim = packet(COMPLETE_REQ, struct.pack('>I', aid), 500)
        before = self.unchanged()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('hair isolated disk full')):
            self.assertEqual(self.apply(claim), -120008)
        self.assert_unchanged(before)
        self.assertIn(req, Conditions(self.store.state, self.fashion.role).ready(self.wall))
        previous_charm = charm(self.store.state)
        self.assertEqual(self.apply(claim), 0)
        self.assertEqual(self.store.state.achievements['completed'][str(aid)], self.wall)
        self.assertEqual(charm(self.store.state) - previous_charm, 70)
        sync.sync(force=True)
        self.assertEqual(sync.values[req], 1)
        self.assertNotIn(req, sync.ready)
        self.reload()
        completed, values, ready = achievement_view(initial_packets(
            self.store.state, self.fashion.role, now=self.wall))
        self.assertEqual(completed[aid], self.wall)
        self.assertEqual(values[req], 1)
        self.assertNotIn(req, ready)
        self.assertEqual(charm(self.store.state), previous_charm + 70)
        saved = self.unchanged()
        self.assertEqual(self.apply(claim), 0)
        self.assert_unchanged(saved)

    def test_stale_mount_unmount_and_decompose_requests_and_receipts_are_rejected(self):
        rid = self.redeem()
        self.seed(MOUNT_ITEM, 20)
        self.seed(UNMOUNT_ITEM, 2)
        mount, _ = mount_request(self.store.state, rid)
        self.assertEqual(self.apply(mount), 0)
        unmount = packet(UNMOUNT, struct.pack('>Q', rid), 300)
        self.assertEqual(self.apply(unmount), 0)
        decompose = packet(DECOMPOSE, struct.pack('>iQ', 1, rid), 400)
        self.assertEqual(self.apply(decompose), 0)
        external = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.wall)
        proposed = deepcopy(external.state)
        proposed.wallets['points'] -= 100
        external._commit(proposed)
        before = self.unchanged()
        for raw in (mount, unmount, decompose):
            with self.subTest(mid=int.from_bytes(raw[4:8], 'big')):
                self.assertEqual(self.apply(raw), -120008)
                self.assert_unchanged(before)
        self.reload()
        self.assertEqual(self.store.state.wallets['points'], 900)
        self.assertEqual(self.stock(REWARD_ITEM), 6)

    def test_unmount_expired_material_rejects_without_clearing_hair(self):
        rid = self.redeem()
        self.seed(MOUNT_ITEM, 10)
        self.seed(UNMOUNT_ITEM, 1, expire_time=self.wall - 1)
        self.assertEqual(self.apply(mount_request(self.store.state, rid)[0]), 0)
        self.reload()
        before = self.unchanged()
        self.assertEqual(self.apply(packet(UNMOUNT, struct.pack('>Q', rid), 300)), -120008)
        self.assert_unchanged(before)
        self.assertIn(rid, self.store.state.fashion_palettes)


if __name__ == '__main__':
    unittest.main()
