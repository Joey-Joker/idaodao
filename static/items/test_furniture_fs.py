"""普通物品基础风水独立于subtype14扩展；仅临时存档和离线解码。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

from gm_core import sorted_bag
from native_bag_sort import quote
from native_inventory_transfer import BagTransfers
import native_inventory_store as legacy
from native_items import Inventory, NormalItem, item_wire
from native_purchase_store import ItemPolicy, Offer, PurchaseError, PurchaseStore
from static.items.test_native_bag_sort import command, role
from static.items.test_special_bag_operations import move
from static.mall.emulate_empty_actor import CPU, OUTPUT


class FurnitureFsTests(unittest.TestCase):
    def test_original_decoder_keeps_base_and_subtype14_extension_independent(self):
        for subtype in (0, 14):
            for value in (-2**31, 0, 70, 90, 2**31-1):
                with self.subTest(subtype=subtype, value=value):
                    item = NormalItem(183001, 77, 2, 0, subtype=subtype, furniture_fs=value,
                        villa_furniture={'fs_value': 90} if subtype == 14 else None)
                    wire = item_wire(item)[39:]
                    cpu = CPU(wire)
                    self.assertEqual(cpu.run(0x392b0e0), (0, 28 if subtype == 14 else 24))
                    self.assertEqual(cpu.read(OUTPUT+16, 4), value & 0xffffffff)
                    self.assertEqual(cpu.read(OUTPUT+2, 1), subtype)
                    if subtype == 14:
                        self.assertEqual(cpu.read(OUTPUT+24, 4), 90)
        deed = NormalItem(574101, 88, 1, 0, subtype=2, furniture_fs=70, house_deed=
            dict(house_tid=1007, fs_level=3, created_at=1000, forbid_seconds=0))
        wire = item_wire(deed)[39:]
        cpu = CPU(wire)
        self.assertEqual(cpu.run(0x392b0e0), (0, len(wire)))
        self.assertEqual((cpu.read(OUTPUT+16, 4), cpu.read(OUTPUT+11, 4), cpu.read(OUTPUT+15, 1)),
                         (70, 1007, 3))

    def test_save_reload_and_zero_value_reward_do_not_merge_nonzero_base(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'purchase.json'
            policies = {183001: ItemPolicy('normal', 9999)}
            original = NormalItem(183001, 77, 2, 0, furniture_fs=70)
            store = PurchaseStore(path, 11, policies, initial_items=[original], initial_wallets={'points': 0})
            store._commit(deepcopy(store.state))
            self.assertEqual(PurchaseStore(path, 11, policies).state.items, [original])
            self.assertTrue(store.purchase(Offer('ordinary-furniture', 183001, 1, 'points', 0), 1, 'grant-base-zero'))
            self.assertEqual(Counter({item.furniture_fs: item.count for item in store.state.items}),
                             {0: 1, 70: 2})
            self.assertEqual(PurchaseStore(path, 11, policies).state.items, store.state.items)
            document = json.loads(path.read_bytes())
            self.assertEqual([row.get('furniture_fs', 0) for row in document['items']], [70, 0])
            self.assertNotIn('furniture_fs', document['items'][1])
            before = path.read_bytes()
            for value in (True, 1.5, -2**31-1, 2**31):
                draft = deepcopy(store.state)
                draft.items[0] = replace(draft.items[0], furniture_fs=value)
                with self.assertRaises(PurchaseError):
                    store._commit(draft)
                self.assertEqual(path.read_bytes(), before)
                with self.assertRaises(ValueError):
                    item_wire(draft.items[0])

    def test_split_swap_and_both_sort_paths_preserve_base_identity(self):
        first = NormalItem(183001, 100, 2, 0, furniture_fs=70)
        second = NormalItem(183001, 200, 1, 1, furniture_fs=90)
        bag = Inventory([first, second])
        transfers = BagTransfers(bag, bag_slots=32, stack_limits={183001: 9999})
        before = deepcopy(bag.items)
        transfers.handle_request(0x3e80, move(0, 1, 1))
        self.assertFalse(transfers.last_result['accepted'])
        self.assertEqual(bag.items, before)
        transfers.handle_request(0x3e80, move(0, 2, 1))
        self.assertTrue(transfers.last_result['accepted'])
        transfers.handle_request(0x3e80, move(0, 1, 1))
        self.assertTrue(transfers.last_result['accepted'])
        self.assertEqual({slot: (item.furniture_fs, item.count) for (_, slot), item in bag.items.items()},
                         {0: (90, 1), 1: (70, 1), 2: (70, 1)})
        state = role([first, second])
        state['stack_limits'] = {183001: 9999}
        plan = quote(state, {}, command([dict(source_slot=0, destination_slot=1, count=1)]), 1)
        self.assertEqual(plan['error'], -117007)
        self.assertNotIn('bag_replacement', plan)
        state = role([first, replace(second, furniture_fs=70)])
        state['stack_limits'] = {183001: 9999}
        plan = quote(state, {}, command([dict(source_slot=0, destination_slot=1, count=2)]), 1)
        self.assertEqual([(item.furniture_fs, item.count) for item in plan['bag_replacement']], [(70, 3)])
        sorted_items = sorted_bag(list(bag.items.values()), {183001: ItemPolicy('normal', 9999)})
        self.assertEqual(Counter({item.furniture_fs: item.count for item in sorted_items}), {70: 2, 90: 1})

    def test_legacy_zero_field_is_omitted_and_nonzero_is_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'legacy.json'
            item = NormalItem(2220250, 100, 2, 0)
            powers = {0: (100, 280), 1: (250, 500)}
            legacy.save_state(path, 11, [item], powers, {}, wall_now=1000., mono_now=100.)
            self.assertNotIn('furniture_fs', json.loads(path.read_bytes())['items'][0])
            self.assertEqual(legacy.load_state(path, 11, wall_now=1000., mono_now=100.).items, [item])
            before = path.read_bytes()
            with self.assertRaises(legacy.SaveError):
                legacy.save_state(path, 11, [replace(item, furniture_fs=70)], powers, {},
                                  wall_now=1000., mono_now=100.)
            self.assertEqual(path.read_bytes(), before)

    def test_schema258_defaults_missing_base_to_zero_without_rewriting(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'purchase.json'
            policies = {183001: ItemPolicy('normal', 9999)}
            item = NormalItem(183001, 77, 2, 0)
            store = PurchaseStore(path, 11, policies, initial_items=[item])
            store._commit(deepcopy(store.state))
            document = json.loads(path.read_bytes())
            self.assertNotIn('furniture_fs', document['items'][0])
            document['version'] = 258
            path.write_text(json.dumps(document), encoding='utf8')
            before = path.read_bytes()
            self.assertEqual(PurchaseStore(path, 11, policies).state.items, [item])
            self.assertEqual(path.read_bytes(), before)
            document['items'][0]['furniture_fs'] = 70
            path.write_text(json.dumps(document), encoding='utf8')
            with self.assertRaisesRegex(PurchaseError, 'schema259'):
                PurchaseStore(path, 11, policies)


if __name__ == '__main__':
    unittest.main()
