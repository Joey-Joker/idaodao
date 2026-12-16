"""宠物道具/随身商店所有者一致性；真实双Store与独立临时角色档。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog as achievements
from achievement_progress import Conditions
import identity_hunting_pet_catalog as pets_catalog
import identity_pet_item_protocol as item_wire
from identity_pet_management_protocol import info_sync
from native_identity_pets import adoption_record, _follow_terms
from native_items import NormalItem
from money_protocol import build_money_sync
import native_pet_shop as portable
from native_pet_shop_sales import ACTIVITY
import native_purchase_store as purchase
from npc_protocol import (build_npc_shop_buy_response, build_npc_shop_open_response,
                          build_npc_shop_sold_list, decode_npc_shop_buy_request)
from static import test_achievement_pet_propagation_owner_20261128 as fixture


class PetItemsOwnerTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.PropagationOwnerTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.host, self.pets, self.mall = self.case.host, self.case.pets, self.case.mall
        self.host.role = dict(career=5, level=130)
        self.host._publish_predicates = Mock()
        self.store, self.path, self.actor = self.case.store, self.case.path, self.case.actor
        self.mall.money_template = build_money_sync(self.actor, (0,) * 38)
        self.shop = portable.PortableShop(self.host)
        self.rid = self.case.parents[0]
        self.sequence = 200
        self.case.policies.update({tid: purchase.ItemPolicy('normal', 999, allowed_flags=(0, 1))
                                   for tid in (30105002, 30105003, 30102001)})
        self.store.policies.update(self.case.policies)
        proposed = deepcopy(self.store.state)
        proposed.wallets.update(bound_silver=5000, bound_points=0, score=0)
        proposed.items = [NormalItem(tid, 73333331 + index, 2, index, flags=1)
                          for index, tid in enumerate((30105002, 30105003))]
        row = proposed.identity['activities']['pets']['owned'][str(self.rid)]
        row.update(birth_time=self.case.now - 2592000, frozen_time=self.case.now)
        row['vitality'].update(current=0, last_update=self.case.now, next_restore=2**32 - 1)
        self.store._commit(proposed)

    def request(self, mid, body):
        self.sequence += 1
        return struct.pack('>IIQQI', 28 + len(body), mid, self.sequence, self.actor, mid) + body

    def item_request(self, tag):
        tid = 30105002 if tag == 10 else 30105003
        body = struct.pack('>BQi', tag, self.rid, tid)
        if tag == 10:
            body += struct.pack('>i', 1)
        return self.request(0x48db, body)

    def use_item(self, tag):
        raw = self.item_request(tag)
        packets = self.pets.handle_request(0x48db, raw)
        self.assertIn(item_wire.reply(tag, self.rid), packets, self.case.events)
        command = item_wire.decode_request(0x48db, raw, self.actor)
        self.assertIn(self.host.tx.token(command['action'], raw), self.host.state['history'])
        return raw

    def start_due_follow(self):
        raw = self.request(0x48db, b'\x04' + struct.pack(
            '>iQiiiQ', 1, self.rid, 0, 90011, 0, self.actor))
        self.pets.handle_request(0x48db, raw)
        self.assertTrue(self.pets.state['following'])
        self.case.now += _follow_terms()[0]

    def enable_shop(self):
        proposed = deepcopy(self.store.state)
        pet = adoption_record(pets_catalog.row(30101251), 3, 'isolated-portable-shop', self.case.now)
        self.assertIn(dict(skill_id=10061, max_level=1), pet['common_skills'])
        pet['status_mask'] |= 1
        key = str(pet['rid'])
        state = proposed.identity['activities']['pets']
        state['owned'][key], state['origins'][key] = pet, dict(test=True)
        self.shop_rid = pet['rid']
        self.store._commit(proposed)
        raw = self.request(0x37de, struct.pack('>BQI', 1, 0, portable.SHOP_ID))
        packets = self.shop.handle_request(0x37de, raw)
        self.assertEqual(struct.unpack_from('>i', packets[0], 25)[0], 0)
        self.assertEqual(self.shop.opened, self.pets._scope())
        return raw

    def external_commit(self, *, revoke_shop=False):
        requirement = achievements()['requirements']['784']
        self.assertEqual(Conditions(self.mall.store.state, self.host.role).value(requirement), 0)
        current = self.case.load_store()
        proposed = deepcopy(current.state)
        row = proposed.identity['activities']['pets']['owned'][str(self.rid)]
        resource = pets_catalog.row(row['type_id'])['original']
        age = int(resource['iLifeTime']) * int(resource['iAdultPercent']) // 100
        row.update(name='最新已提交宠物', birth_time=self.case.now - age,
                   frozen_time=self.case.now, status_mask=row['status_mask'] & ~32)
        proposed.identity['activities']['pets']['following'] = {}
        if revoke_shop:
            proposed.identity['activities']['pets']['owned'][str(self.shop_rid)]['status_mask'] &= ~1
        proposed.wallets['silver'] += 17
        current._commit(proposed)
        self.assertEqual(current.state.achievements['counters']['784'], 1)
        self.assertEqual(Conditions(current.state, self.host.role).value(requirement), 1)
        self.assertNotEqual(current.persisted_sha256, self.mall.store.persisted_sha256)
        return current

    def sell_item(self):
        proposed = deepcopy(self.store.state)
        item = NormalItem(30102001, 73333400, 1, 2, flags=1)
        proposed.items.append(item)
        self.store._commit(proposed)
        raw = self.request(0x37de, struct.pack('>BQIIB', 3, 0, 2, item.position, 0))
        packets = self.shop.handle_request(0x37de, raw)
        self.assertEqual(struct.unpack_from('>i', packets[0], 29)[0], 0)
        self.assertEqual(len(self.store.state.identity['activities'][ACTIVITY]), 1)
        return item

    def assert_readonly(self, handle, mid, raw, expected=None):
        store = self.mall.store
        before, saved = deepcopy(store.state), self.path.read_bytes()
        with (patch.object(store, '_commit', side_effect=AssertionError('readonly commit')),
              patch.object(self.host.tx, 'commit', side_effect=AssertionError('readonly transaction')),
              patch.object(purchase.legacy, 'atomic_replace', side_effect=AssertionError('readonly write')),
              patch.object(self.pets, '_advance', side_effect=AssertionError('readonly follow')),
              patch.object(self.mall, '_restore', side_effect=AssertionError('readonly restore')),
              patch.object(self.host, '_publish_predicates', side_effect=AssertionError('readonly publish'))):
            packets = handle(mid, raw)
            if expected is not None:
                self.assertEqual(packets, expected)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])
        return packets

    def test_food_and_life_current_receipts_replay_without_follow_or_progress_changes(self):
        for tag in (10, 11):
            with self.subTest(tag=tag):
                raw = self.use_item(tag)
                if tag == 10:
                    self.start_due_follow()
                row = self.pets.state['owned'][str(self.rid)]
                expected = [item_wire.reply(tag, self.rid), info_sync(row), *self.mall.snapshot_packets()]
                self.assert_readonly(self.pets.handle_request, 0x48db, raw, expected)

    def test_food_and_life_old_receipts_reject_after_other_store_commits_achievement(self):
        requests = [(tag, self.use_item(tag)) for tag in (10, 11)]
        current = self.external_commit()
        latest = deepcopy(current.state)
        for tag, raw in requests:
            with self.subTest(tag=tag):
                self.assert_readonly(self.pets.handle_request, 0x48db, raw,
                                     [item_wire.reply(tag, self.rid, error=-120008)])
        self.assertEqual(self.case.load_store().state, latest)

    def test_reloaded_item_receipt_synchronizes_latest_pet_and_preserves_achievement(self):
        raw = self.use_item(11)
        current = self.external_commit()
        self.mall.store = self.case.load_store()
        expected = [item_wire.reply(11, self.rid),
                    info_sync(self.pets.state['owned'][str(self.rid)]), *self.mall.snapshot_packets()]
        self.assert_readonly(self.pets.handle_request, 0x48db, raw, expected)
        self.assertEqual(self.mall.store.state, current.state)

    def test_item_receipt_read_failure_returns_existing_failure_and_bug_propagates(self):
        raw = self.use_item(10)
        with patch.object(self.store, 'assert_current_save', side_effect=OSError('item read failure')):
            self.assert_readonly(self.pets.handle_request, 0x48db, raw,
                                 [item_wire.reply(10, self.rid, error=-120008)])
        with patch.object(self.store, 'assert_current_save', side_effect=RuntimeError('unexpected bug')):
            with self.assertRaisesRegex(RuntimeError, 'unexpected bug'):
                self.assert_readonly(self.pets.handle_request, 0x48db, raw)

    def test_stale_shop_open_rejects_old_capability_after_new_achievement(self):
        raw = self.enable_shop()
        current = self.external_commit(revoke_shop=True)
        self.assert_readonly(self.shop.handle_request, 0x37de, raw,
            [build_npc_shop_open_response(0, portable.SHOP_ID, error=-1, allow_global=True)])
        self.assertIsNone(self.shop.opened)
        self.assertEqual(self.case.load_store().state, current.state)

    def test_stale_buyback_queries_reject_without_publishing_old_list(self):
        self.enable_shop()
        self.sell_item()
        current = self.external_commit()
        for mid in (0x37e1, 0x37e3):
            with self.subTest(mid=hex(mid)):
                raw = self.request(mid, b'\x00')
                self.assert_readonly(self.shop.handle_request, mid, raw, [])
        self.assertEqual(self.case.load_store().state, current.state)

    def test_current_shop_open_and_buyback_queries_are_readonly(self):
        raw = self.enable_shop()
        item = self.sell_item()
        self.assert_readonly(self.shop.handle_request, 0x37de, raw)
        for mid in (0x37e1, 0x37e3):
            with self.subTest(mid=hex(mid)):
                raw = self.request(mid, b'\x00')
                self.assert_readonly(self.shop.handle_request, mid, raw,
                                     [build_npc_shop_sold_list([item], details=mid == 0x37e3)])

    def test_shop_purchase_receipt_replays_current_snapshot_and_rejects_old_store(self):
        self.enable_shop()
        raw = self.request(0x37de, struct.pack('>BQIiI', 2, 0, portable.SHOP_ID, 3003, 1))
        reply = build_npc_shop_buy_response(0, portable.SHOP_ID, 3003, 1, stock=0,
                                            error=0, allow_global=True)
        self.assertEqual(self.shop.handle_request(0x37de, raw), [reply])
        self.assertEqual(self.store.state.wallets['bound_silver'], 4500)
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == 30102001), 1)
        request = decode_npc_shop_buy_request(raw, self.actor, allow_global=True)
        self.assertEqual(self.host.state['history'][
            self.host.tx.token('pet_shop_purchase', raw)]['command'], request)
        self.assert_readonly(self.shop.handle_request, 0x37de, raw,
                             [reply, *self.mall.snapshot_packets(), self.mall.money()])
        current = self.external_commit()
        packets = self.assert_readonly(self.shop.handle_request, 0x37de, raw)
        self.assertEqual(packets[0], build_npc_shop_buy_response(
            0, portable.SHOP_ID, 3003, 1, stock=0, error=-1, allow_global=True))
        self.assertEqual(len(packets), 2)
        self.mall.store = self.case.load_store()
        self.assert_readonly(self.shop.handle_request, 0x37de, raw,
                             [reply, *self.mall.snapshot_packets(), self.mall.money()])
        self.assertEqual(self.mall.store.state, current.state)

    def test_shop_query_read_failure_uses_existing_failure_boundaries(self):
        raw = self.enable_shop()
        with patch.object(self.store, 'assert_current_save', side_effect=OSError('shop read failure')):
            for mid in (0x37e1, 0x37e3):
                self.assert_readonly(self.shop.handle_request, mid, self.request(mid, b'\x00'), [])
            self.assert_readonly(self.shop.handle_request, 0x37de, raw,
                [build_npc_shop_open_response(0, portable.SHOP_ID, error=-1, allow_global=True)])

    def test_shop_query_unexpected_failure_is_not_swallowed(self):
        raw = self.enable_shop()
        with patch.object(self.store, 'assert_current_save', side_effect=RuntimeError('unexpected bug')):
            for mid in (0x37e1, 0x37e3, 0x37de):
                with self.subTest(mid=hex(mid)):
                    request = raw if mid == 0x37de else self.request(mid, b'\x00')
                    with self.assertRaisesRegex(RuntimeError, 'unexpected bug'):
                        self.assert_readonly(self.shop.handle_request, mid, request)


if __name__ == '__main__':
    unittest.main()
