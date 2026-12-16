"""原等级家具制作、库存和操作收据使用临时真实存档验证。"""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import housing_furniture as crafting
import housing_villa_catalog as catalog
import native_purchase_store as saves
from native_items import NormalItem
from static.mall import test_housing_villa_placement as fixtures
from static.mall.test_housing_placement_protocol import native_decode, request


RECIPES = {int(tid): row for tid, row in json.loads(
    Path(__file__).with_name('villa_level_craft_original_recipes_20261202.json').read_bytes())['recipes'].items()}


class VillaLevelCraftTests(unittest.TestCase):
    def setUp(self):
        self.base = fixtures.VillaPlacementTests('test_create_move_recycle_replay_and_reload_preserve_stock')
        self.addCleanup(self.base.doCleanups)
        self.base.setUp()
        self.store = self.base.store
        self.materials = {tid for recipe in RECIPES.values() for tid, _ in recipe['materials']}
        self.materials.update((550003, 550004, 550013, 550014, 182589))
        self.policies = {tid: saves.ItemPolicy('normal', 9999, allowed_flags=(0, 1)) for tid in self.materials}
        self.store.policies.update(self.policies)
        self.mall = self.base.mall
        self.mall._restore = lambda: None
        self.mall.snapshot_packets = lambda: []
        self.mall.money = lambda: b'wallet'
        self.housing = crafting.HousingFurniture(self.mall, 'level-craft-isolated', lambda *a, **kw: None,
                                                 is_sumeru=lambda: False)

    def seed(self, tids, *, supplies=(), silver=10_000, bound_silver=0):
        state = deepcopy(self.store.state)
        state.furniture = {tid: 0 for tid in tids}
        state.wallets.update(silver=silver, bound_silver=bound_silver)
        state.items = []
        for slot, (tid, count, flags) in enumerate(supplies):
            state.items.append(NormalItem(tid, state.next_guid, count, slot, flags=flags))
            state.next_guid += 1
        self.store._commit(state)

    def reopen(self):
        return saves.PurchaseStore(self.store.path, self.store.actor, self.policies,
                                   wall_clock=lambda: self.base.now[0])

    def frame(self, rows, unbound_only=0):
        count = len(rows)
        body = struct.pack('>I', count)
        body += b''.join(struct.pack('>I', tid) for tid, _ in rows)
        body += b''.join(struct.pack('>I', amount) for _, amount in rows) + bytes((unbound_only,))
        self.assertEqual(native_decode(crafting.CRAFT_REQUEST, body), (0, len(body)))
        return request(crafting.CRAFT_REQUEST, body, actor=self.store.actor)

    def submit(self, packet, *, error=0, housing=None):
        packets = (housing or self.housing).handle_request(crafting.CRAFT_REQUEST, packet)
        self.assertIsNotNone(packets, '已解锁的原等级家具制作请求被跳过')
        result, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x727A]
        self.assertEqual(struct.unpack_from('>i', result, 12), (error,))
        for p in packets:
            mid = int.from_bytes(p[4:8], 'big')
            if mid in (0x727A, 0x72C0, 0x72C1):
                self.assertEqual(native_decode(mid, p[12:]), (0, len(p)-12))
        return packets

    def amounts(self):
        result = Counter()
        for item in self.store.state.items:
            result[item.template_id, item.flags] += item.count
        return result

    def test_all_175_original_level_recipes_charge_exact_resources(self):
        self.assertEqual(set(RECIPES), set(catalog.level_materials()))
        materials = Counter()
        fee = 0
        for row in RECIPES.values():
            materials.update(dict(row['materials']))
            fee += row['fee']
        self.seed(RECIPES, supplies=[(tid, amount, 0) for tid, amount in materials.items()], silver=fee)
        packet = self.frame([(tid, 1) for tid in RECIPES], 1)
        self.submit(packet)
        self.assertEqual(self.store.state.furniture, {tid: 1 for tid in RECIPES})
        self.assertFalse(self.store.state.items)
        self.assertEqual(self.store.state.wallets['silver'], 0)
        fresh = self.reopen()
        self.assertEqual(fresh.state.furniture, self.store.state.furniture)
        receipt, = fresh.state.receipts.values()
        self.assertEqual(receipt, {'lines': [], 'furniture_craft': [[tid, 1] for tid in RECIPES], 'unbound_only': True})
        self.assertEqual(fresh._receipt_lines(receipt), [])
        self.assertTrue(all(tid not in self.store.policies for tid in RECIPES))

    def test_wall_without_materials_has_real_craft_receipt_and_replay(self):
        self.seed((801,), silver=240)
        packet = self.frame([(801, 2)])
        self.submit(packet)
        self.assertEqual(self.store.state.furniture, {801: 2})
        self.assertEqual(self.store.state.wallets['silver'], 0)
        self.assertFalse(self.store.state.items)
        saved = self.store.path.read_bytes()
        self.submit(packet)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_normal_craft_uses_bound_silver_and_bound_materials_first(self):
        supplies = [(tid, count, flags) for tid in (550001, 550011) for count, flags in ((2, 1), (3, 0))]
        self.seed((815,), supplies=supplies, silver=1000, bound_silver=500)
        self.submit(self.frame([(815, 1)]))
        self.assertEqual(self.store.state.wallets['bound_silver'], 0)
        self.assertEqual(self.store.state.wallets['silver'], 300)
        self.assertEqual(self.amounts(), Counter({(550001, 0): 2, (550011, 0): 2}))
        self.assertEqual(self.store.state.furniture, {815: 1})

    def test_unbound_only_rejects_bound_fee_and_materials_without_partial_debit(self):
        bound = [(tid, 3, 1) for tid in (550001, 550011)]
        self.seed((815,), supplies=bound, silver=0, bound_silver=10_000)
        packet = self.frame([(815, 1)], 1)
        before = self.store.path.read_bytes()
        self.submit(packet, error=-1)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.seed((815,), supplies=bound, silver=1200, bound_silver=10_000)
        before = self.store.path.read_bytes()
        self.submit(packet, error=-1)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.seed((815,), supplies=bound+[(tid, 3, 0) for tid in (550001, 550011)],
                  silver=1200, bound_silver=10_000)
        self.submit(packet)
        self.assertEqual(self.store.state.wallets['silver'], 0)
        self.assertEqual(self.store.state.wallets['bound_silver'], 10_000)
        self.assertEqual(self.amounts(), Counter({(550001, 1): 3, (550011, 1): 3}))

    def test_lock_count_duplicate_and_unsupported_rows_are_atomic(self):
        self.seed((801, 815), supplies=[(tid, 12, 0) for tid in (550001, 550011)])
        before = self.store.path.read_bytes()
        for rows in ([(951, 1)], [(815, 0)], [(815, 65536)], [(815, 1), (815, 1)],
                     [(801, 1), (802, 1)], [(801, 1), (501, 1)], [(815, 1), (65535, 1)]):
            with self.subTest(rows=rows):
                self.submit(self.frame(rows), error=-1)
                self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state.furniture, {801: 0, 815: 0})

    def test_save_failure_retry_reload_and_replay_preserve_money_and_stock(self):
        self.seed((801, 815), supplies=[(tid, 6, 0) for tid in (550001, 550011)], silver=2520)
        packet = self.frame([(815, 2), (801, 1)])
        before = self.store.path.read_bytes()
        state = deepcopy(self.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated craft save failure')):
            self.submit(packet, error=-1)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.state, state)
        self.submit(packet)
        self.assertEqual(self.store.state.furniture, {815: 2, 801: 1})
        self.assertFalse(self.store.state.items)
        self.assertEqual(self.store.state.wallets['silver'], 0)
        fresh = self.reopen()
        self.assertEqual(fresh.state.furniture, self.store.state.furniture)
        self.mall.store = fresh
        housing = crafting.HousingFurniture(self.mall, 'level-craft-isolated', lambda *a, **kw: None,
                                            is_sumeru=lambda: False)
        saved = fresh.path.read_bytes()
        self.submit(packet, housing=housing)
        self.assertEqual(fresh.path.read_bytes(), saved)

    def test_level_and_existing_blueprint_recipes_share_one_transaction(self):
        self.seed((815, 3021), supplies=[(tid, amount, 0) for tid, amount in
                  ((550001, 3), (550011, 3), (550003, 4), (550013, 4))], silver=4200)
        self.submit(self.frame([(3021, 1), (815, 1)]))
        self.assertEqual(self.store.state.furniture, {815: 1, 3021: 1})
        self.assertFalse(self.store.state.items)
        self.assertEqual(self.reopen().state.wallets['silver'], 0)

    def test_level_book_and_rare_recipes_keep_vitality_and_replay_semantics(self):
        from vitality_state import initialize

        materials = Counter()
        for supplies in (RECIPES[815]['materials'], crafting.book_recipes()[506][1],
                         crafting.rare_recipes()[151][1]):
            materials.update(dict(supplies))
        fee = RECIPES[815]['fee'] + crafting.book_recipes()[506][0]
        self.seed((815, 506, 151), supplies=[(tid, amount, 0) for tid, amount in materials.items()], silver=fee)
        state = deepcopy(self.store.state)
        state.identity['vitality'] = initialize(5, 150, self.base.now[0], current=120,
                                                restore_sec=0, restore_count=0)
        self.store._commit(state)
        packet = self.frame([(151, 1), (815, 1), (506, 1)])
        replies = self.submit(packet)
        self.assertEqual(self.store.state.identity['vitality']['current'], 0)
        self.assertEqual(self.store.state.furniture, {151: 1, 815: 1, 506: 1})
        self.assertFalse(self.store.state.items)
        self.assertEqual(self.store.state.wallets['silver'], 0)
        saved = self.store.path.read_bytes()
        replay = self.submit(packet)
        from vitality_protocol import CHANGE
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == CHANGE for p in replies))
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == CHANGE for p in replay))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.reopen().state.identity['vitality']['current'], 0)

    def test_preexisting_schema273_unlocks_and_item_receipts_migrate_without_grants(self):
        self.seed((801, 3021), supplies=[(tid, 4, 0) for tid in (550003, 550013)], silver=3000)
        packet = self.frame([(3021, 1)])
        self.submit(packet)
        receipt, = self.store.state.receipts.values()
        self.assertEqual(receipt['lines'][0]['template_id'], 182589)
        document = json.loads(self.store.path.read_bytes())
        document['version'] = 273
        self.store.path.write_bytes(json.dumps(document).encode('utf-8'))
        fresh = self.reopen()
        self.assertEqual(fresh.state.furniture, {801: 0, 3021: 1})
        self.assertEqual(fresh.state.receipts, self.store.state.receipts)
        fresh._commit(deepcopy(fresh.state))
        self.assertEqual(json.loads(fresh.path.read_bytes())['version'], saves.VERSION)
        self.assertEqual(fresh.state.furniture, {801: 0, 3021: 1})

    def test_crafted_door_placement_recycle_and_reload_conserve_resources(self):
        from housing_placement_protocol import VILLA_CREATE, VILLA_RECYCLE
        from housing_villa_placement import entities

        self.seed((815,), supplies=[(tid, 3, 0) for tid in (550001, 550011)], silver=1200)
        self.submit(self.frame([(815, 1)]))
        self.base.item = replace(self.base.item, template=815)
        replies = self.base.submit(VILLA_CREATE, self.base.frame(VILLA_CREATE))
        rid, = struct.unpack_from('>Q', replies[0], 32)
        self.assertEqual(self.store.state.furniture, {815: 0})
        self.assertEqual(entities(self.store.state.villa_furniture)[rid].template, 815)
        self.assertEqual(self.reopen().state.furniture, {815: 0})
        self.base.submit(VILLA_RECYCLE, self.base.frame(VILLA_RECYCLE, rows=(rid,), version=1))
        fresh = self.reopen()
        self.assertEqual(fresh.state.furniture, {815: 1})
        self.assertFalse(entities(fresh.state.villa_furniture))
        self.assertFalse(fresh.state.items)
        self.assertEqual(fresh.state.wallets['silver'], 0)

    def test_parallel_identical_requests_commit_only_once(self):
        self.seed((801,), silver=120)
        packet = self.frame([(801, 1)])
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.housing.handle_request(crafting.CRAFT_REQUEST, packet), range(2)))
        for packets in results:
            self.assertIsNotNone(packets)
            result, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x727A]
            self.assertEqual(struct.unpack_from('>i', result, 12), (0,))
        self.assertEqual(self.store.state.furniture, {801: 1})
        self.assertEqual(len(self.store.state.receipts), 1)
        self.assertEqual(self.reopen().state.wallets['silver'], 0)

    def test_craft_receipts_do_not_create_purchase_history_or_bypass_limits(self):
        self.seed((801,), silver=140)
        self.submit(self.frame([(801, 1)]))
        offer = saves.Offer('level-craft-test.material', 550001, 1, 'silver', 10, purchase_limit=1)
        self.assertTrue(self.store.purchase(offer, 1, 'level-craft-test.purchase'))
        self.assertFalse(self.store.purchase(offer, 1, 'level-craft-test.purchase'))
        with self.assertRaisesRegex(saves.PurchaseError, 'Purchase limit exceeded'):
            self.store.purchase(offer, 1, 'level-craft-test.exceeded')
        fresh = self.reopen()
        self.assertEqual(fresh.state.wallets['silver'], 10)
        self.assertEqual([line['product_id'] for receipt in fresh.state.receipts.values()
                          for line in fresh._receipt_lines(receipt)], ['level-craft-test.material'])

    def test_invalid_operation_receipts_cannot_be_saved(self):
        self.seed((801,))
        before = self.store.path.read_bytes()
        token = 'furniture.craft.' + 'a' * 64
        for receipt in ({'lines': [], 'furniture_craft': [], 'unbound_only': False},
                        {'lines': [], 'furniture_craft': [[801, 0]], 'unbound_only': False},
                        {'lines': [], 'furniture_craft': [[801, 65536]], 'unbound_only': False},
                        {'lines': [], 'furniture_craft': [[True, 1]], 'unbound_only': False},
                        {'lines': [], 'furniture_craft': [[802, 1]], 'unbound_only': False},
                        {'lines': [], 'furniture_craft': [[801, 1], [801, 1]], 'unbound_only': False},
                        {'lines': [], 'furniture_craft': [[801, 1]], 'unbound_only': 1}):
            with self.subTest(receipt=receipt):
                state = deepcopy(self.store.state)
                state.receipts[token] = receipt
                with self.assertRaises(saves.PurchaseError):
                    self.store._commit(state)
                self.assertEqual(self.store.path.read_bytes(), before)
        state = deepcopy(self.store.state)
        state.receipts['unrelated.request'] = {'lines': [], 'furniture_craft': [[801, 1]], 'unbound_only': False}
        with self.assertRaises(saves.PurchaseError):
            self.store._commit(state)
        self.assertEqual(self.store.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
