from copy import deepcopy
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_state import ensure
from identity_craft_catalog import catalog as craft_catalog
from native_achievements import Achievements, initial_packets
from native_identity import Identity
from native_items import EquipmentItem, NormalItem, build_update, response
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, State


class CraftAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.state.identity['history'] = {
            'id_' + f'{index:064x}': dict(
                operation=operation,
                command={'recipe_id': recipe_id},
                response=['00000000'])
            for index, (operation, recipe_id) in enumerate((
                ('craft_manufacture', 13007),
                ('craft_manufacture', 16000),
                ('craft_craft', 13007),
                ('craft_manufacture', 65535),
            ), 1)
        }

    def test_only_committed_equipment_manufacture_receipts_restore_progress(self):
        requirements = catalog()['requirements']
        conditions = Conditions(self.state, dict(career=5, level=130))

        self.assertEqual(conditions.value(requirements['21084']), 1)
        self.assertTrue(conditions.eligible(catalog()['definitions']['21067'], 0))
        self.assertIn(21084, conditions.ready(0))
        self.assertEqual(self.state.achievements.get('counters', {}), {})

    def test_committed_states_share_recipe_classification_without_caching_progress(self):
        from identity_craft_catalog import CraftCatalog

        req = catalog()['requirements']['21084']
        role = dict(career=5, level=130)
        recipes = CraftCatalog(craft_catalog().data)
        empty = deepcopy(self.state)
        empty.identity['history'].clear()
        with patch('identity_craft_catalog.catalog', return_value=recipes) as source:
            with patch.object(recipes, 'supported_recipe_ids', wraps=recipes.supported_recipe_ids) as scan:
                self.assertEqual(Conditions(empty, role).value(req), 0)
                source.assert_not_called()
                self.assertEqual(Conditions(self.state, role).value(req), 1)
                after = deepcopy(self.state)
                after.identity['history']['id_' + f'{5:064x}'] = deepcopy(
                    next(iter(self.state.identity['history'].values())))
                self.assertEqual(Conditions(after, role).value(req), 2)
                scan.assert_called_once_with()

    def test_supported_recipes_have_unambiguous_product_kinds(self):
        recipes = craft_catalog()
        for recipe_id in recipes.supported_recipe_ids():
            kinds = {recipes.data['item_refs'][str(product['template_id'])]['kind']
                     for product in recipes.products(recipe_id)}
            self.assertEqual(len(kinds), 1, recipe_id)

    def test_highest_grade_and_related_quality_conditions_match_original_catalog(self):
        from native_equipment_catalog import catalog as equipment_catalog

        achievements = catalog()
        highest = [row for row in achievements['requirements'].values()
                   if row['eAchvReqType'] == 128]
        self.assertEqual([(row['dwAchvReqId'], row['strDesc']) for row in highest],
                         [(823, '产出最高品质装备')])
        self.assertEqual([(row['dwAchvId'], row['strAchvName'])
                          for row in achievements['definitions'].values()
                          if any(requirement_id == 823 for requirement_id, _ in row['terms'])],
                         [(738, '神器天降')])

        wear_colors = [row for row in achievements['requirements'].values()
                       if row['eAchvReqType'] == 62]
        wear_quality = [row for row in achievements['requirements'].values()
                        if row['eAchvReqType'] == 63]
        referenced = {requirement_id for row in achievements['definitions'].values()
                      for requirement_id, _ in row['terms']}
        self.assertEqual((len(wear_colors), sum(row['dwAchvReqId'] in referenced for row in wear_colors)),
                         (15, 14))
        self.assertEqual((len(wear_quality), sum(row['dwAchvReqId'] in referenced for row in wear_quality)),
                         (14, 0))

        equipment = equipment_catalog()
        highest_quality = {int(key) for key, row in equipment._items.items()
                           if equipment.quality(int(key)) == 5}
        recipes = craft_catalog()
        recipe_products = {int(template_id)
                           for recipe in recipes.data['recipes'].values()
                           for template_id in recipe['raw']['nProductId'].split(';') if template_id}
        self.assertEqual(len(highest_quality), 492)
        self.assertFalse(highest_quality & recipe_products)

    def test_history_floor_preserves_a_higher_committed_counter(self):
        ensure(self.state)['counters']['21084'] = 7
        self.assertEqual(Conditions(self.state, dict(career=5, level=130)).value(
            catalog()['requirements']['21084']), 7)

    def test_restored_progress_is_sent_in_initial_and_incremental_sync(self):
        role = dict(career=5, level=130, model='00000000')
        initial = next(packet for packet in initial_packets(self.state, role, now=1000)
                       if int.from_bytes(packet[4:8], 'big') == 0x1d6b)
        completed_count = int.from_bytes(initial[20:24], 'big')
        offset = 24 + completed_count * 8
        level_count = int.from_bytes(initial[offset:offset + 4], 'big', signed=True)
        offset += 4 + level_count * 12
        requirement_count = int.from_bytes(initial[offset:offset + 4], 'big')
        offset += 4
        initial_values = {}
        for _ in range(requirement_count):
            requirement_id = int.from_bytes(initial[offset:offset + 4], 'big')
            wide = int.from_bytes(initial[offset + 4:offset + 8], 'big')
            width = 8 if wide else 4
            initial_values[requirement_id] = int.from_bytes(initial[offset + 8:offset + 8 + width], 'big')
            offset += 8 + width

        self.assertEqual(initial_values[21084], 1)
        store = SimpleNamespace(actor=123, state=self.state, wall_clock=lambda: 1000,
                                assert_current_save=lambda: None)
        coordinator = SimpleNamespace(
            scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            active=[None, None, SimpleNamespace(store=store)],
            role=role,
            profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(
                shop=SimpleNamespace(completed_achievements=lambda: {})))
        packets = Achievements(coordinator, lambda *args, **kwargs: None).sync(force=True)

        values = {}
        refreshed = set()
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid == 0x1d6c:
                requirement_id = int.from_bytes(packet[12:16], 'big')
                width = 8 if int.from_bytes(packet[16:20], 'big') else 4
                values[requirement_id] = int.from_bytes(packet[20:20 + width], 'big')
            elif mid == 0x1d79:
                count = int.from_bytes(packet[12:16], 'big', signed=True)
                refreshed.update(int.from_bytes(packet[16 + index * 4:20 + index * 4], 'big')
                                 for index in range(count))

        self.assertEqual(values[21084], 1)
        self.assertIn(21084, refreshed)


class CraftAchievementTransactionTests(unittest.TestCase):
    actor = 281475032260659

    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='achievement-craft-')
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'role.json'
        store = PurchaseStore(self.path, self.actor, self.policies,
                              wall_clock=lambda: 1000, mono_clock=lambda: 100)
        self.mall = SimpleNamespace(
            actor=self.actor, store=store, _restore=lambda: None,
            money=lambda: response(99, bytes(4)),
            snapshot_packets=lambda: [build_update(self.mall.store.state.items)])
        self.role = dict(career=5, level=130, model='00000000')
        coordinator = SimpleNamespace(
            active=[None, None, self.mall], role=self.role, scene_ready=True,
            session_nonce='craft-achievement-test')
        from native_weekly_calendar import WeeklyCalendar
        coordinator.calendar = SimpleNamespace(weekly=WeeklyCalendar(
            self.mall, self.role, 'a' * 32, lambda *args, **kwargs: None,
            clock=lambda: 1000))
        self.rng = SimpleNamespace(randrange=Mock(return_value=0))
        self.identity = Identity(coordinator, lambda *args, **kwargs: None,
                                 clock=lambda: 1000, rng=self.rng)

    def seed(self, recipe_id, count):
        recipes = craft_catalog()
        recipe = recipes.recipe(recipe_id)
        proposed = deepcopy(self.mall.store.state)
        proposed.items = []
        for material in recipes.material_requirements(recipe_id):
            tid, amount = material['template_id'], material['amount']
            if recipes.data['item_refs'][str(tid)]['kind'] == 'equipment':
                for _ in range(amount * count):
                    slot = len(proposed.items)
                    proposed.items.append(EquipmentItem(tid, 200 + slot, slot, 1800, flags=1))
            else:
                slot = len(proposed.items)
                proposed.items.append(NormalItem(tid, 200 + slot, amount * count, slot, flags=1))
        proposed.identity['craft']['skills'][str(recipe['skill_type'])]['level'] = recipe['required_skill_level']
        proposed.wallets['silver'] = 1000 + int(recipe['raw']['nMoneyCost']) * count
        ensure(proposed)['login_days'] = 1
        self.mall.store._commit(proposed)

    def request(self, recipe_id, flow, *, use_bound=1):
        materials = craft_catalog().material_requirements(recipe_id)
        body = struct.pack('>ii', recipe_id, len(materials))
        for material in materials:
            item = next(item for item in self.mall.store.state.items
                        if item.template_id == material['template_id'])
            body += struct.pack('>iii', 1, item.position, material['amount'])
        body += struct.pack('>ii', 0, use_bound)
        return struct.pack('>IIQQI', 28 + len(body), 0x45cf, flow, self.actor, 0x45cf) + body

    def manufacture(self, raw):
        packets = self.identity.handle_request(0x45cf, raw)
        ack = next(packet for packet in packets
                   if int.from_bytes(packet[4:8], 'big') == 0x45d0)
        self.assertEqual(ack[-4:], bytes(4))

    def value(self, state):
        return Conditions(state, self.role).value(catalog()['requirements']['21084'])

    def reload(self):
        store = PurchaseStore(self.path, self.actor, self.policies,
                              wall_clock=lambda: 1000, mono_clock=lambda: 100)
        self.mall.store = store
        return store.state

    def test_legacy_receipts_plus_new_manufacture_survive_replay_and_reload(self):
        self.seed(13007, 3)
        for flow in (1, 2):
            self.manufacture(self.request(13007, flow))
        history = deepcopy(self.mall.store.state.identity['history'])
        proposed = deepcopy(self.mall.store.state)
        proposed.achievements['counters'].pop('21084')
        self.mall.store._commit(proposed)
        self.assertEqual(self.value(self.reload()), 2)

        raw = self.request(13007, 3)
        self.manufacture(raw)
        state = self.mall.store.state
        self.assertEqual(self.value(state), 3)
        self.assertTrue(Conditions(state, self.role).eligible(
            catalog()['definitions']['21067'], 0))
        self.assertEqual(len(state.identity['history']), 3)
        for token, receipt in history.items():
            self.assertEqual(state.identity['history'][token], receipt)
        self.assertEqual(sum(type(item) is EquipmentItem and item.template_id == 6014116
                             for item in state.items), 3)
        saved = self.path.read_bytes()
        self.manufacture(raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(self.reload()), 3)
        self.manufacture(raw)
        self.assertEqual(self.path.read_bytes(), saved)
        legacy = deepcopy(self.mall.store.state)
        legacy.achievements['counters'].pop('21084', None)
        self.assertEqual(self.value(legacy), 3)

    def test_successful_highest_available_craft_does_not_count_as_highest_grade(self):
        from native_equipment_catalog import catalog as equipment_catalog

        recipe_id = 11700
        recipe = craft_catalog().recipe(recipe_id)
        product = craft_catalog().products(recipe_id)[0]
        self.assertEqual(product['template_id'], 6010018)
        self.assertEqual(equipment_catalog().quality(product['template_id']), 4)
        self.seed(recipe_id, 1)

        requirement = catalog()['requirements']['823']
        raw = self.request(recipe_id, 801)
        self.manufacture(raw)
        state = self.mall.store.state
        self.assertEqual(self.value(state), 1)
        self.assertNotIn('823', state.achievements['counters'])
        self.assertFalse(Conditions(state, self.role).eligible(catalog()['definitions']['738'], 0))
        self.assertEqual(sum(type(item) is EquipmentItem and item.template_id == product['template_id']
                             for item in state.items), 1)
        self.assertEqual(Conditions(state, self.role).value(requirement), None)

        saved = self.path.read_bytes()
        self.manufacture(raw)
        self.assertEqual(self.path.read_bytes(), saved)
        cold = self.reload()
        self.assertEqual(self.value(cold), 1)
        self.assertNotIn('823', cold.achievements['counters'])
        self.assertFalse(Conditions(cold, self.role).eligible(catalog()['definitions']['738'], 0))

    def test_rejected_and_failed_manufacture_leave_no_receipt_or_progress(self):
        self.seed(13007, 2)
        self.manufacture(self.request(13007, 1))
        before = deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        rejected = self.identity.handle_request(0x45cf, self.request(13007, 2, use_bound=0))
        ack = next(packet for packet in rejected
                   if int.from_bytes(packet[4:8], 'big') == 0x45d0)
        self.assertNotEqual(ack[-4:], bytes(4))
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        raw = self.request(13007, 3)
        with patch('native_purchase_store.os.replace', side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):
                self.identity.handle_request(0x45cf, raw)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(self.reload()), 1)
        self.manufacture(raw)
        self.assertEqual(self.value(self.mall.store.state), 2)
        self.assertEqual(len(self.mall.store.state.identity['history']), 2)
        saved = self.path.read_bytes()
        self.manufacture(raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(self.reload()), 2)

    def test_manufactured_affix_types_survive_inventory_removal_reload_and_claim(self):
        from achievement_protocol import BATCH_COMPLETE_REQ
        from native_achievements import handle_completion

        recipe_id = 13009
        draws = ((0, '益气'), (250_000, '益气'), (304_100, '养髓'), (608_200, '纳敏'),
                 (912_300, '开碑'), (1_064_300, '倒海'), (1_216_300, '盾拒'), (1_270_400, '项王'),
                 (1_324_500, '武圣'), (1_378_600, '子房'), (1_432_700, '诸葛'))
        self.seed(recipe_id, len(draws))
        requirement = catalog()['requirements']['822']
        self.assertIsNone(Conditions(self.reload(), self.role).value(requirement))
        seen = set()
        for flow, (ticket, name) in enumerate(draws, 1):
            tickets = dict(first_probability=0, first_candidate=ticket, first_addition=0,
                           second_probability=999, second_candidate=0, second_addition=0)
            raw = self.request(recipe_id, flow)
            with patch('identity_craft_affixes.random_tickets', return_value=tickets):
                if flow == 3:
                    saved = self.path.read_bytes()
                    with patch('native_purchase_store.os.replace', side_effect=OSError('disk unavailable')):
                        with self.assertRaises(OSError):
                            self.manufacture(raw)
                    self.assertEqual(self.path.read_bytes(), saved)
                    self.assertEqual(Conditions(self.reload(), self.role).value(requirement), len(seen))
                self.manufacture(raw)
            seen.add(name)
            self.assertEqual(self.mall.store.state.identity['craft']['affix_types'], sorted(seen))
            self.assertEqual(Conditions(self.mall.store.state, self.role).value(requirement), len(seen))

        inventory_cleared = deepcopy(self.mall.store.state)
        inventory_cleared.items.clear()
        self.mall.store._commit(inventory_cleared)
        cold = self.reload()
        self.assertEqual(Conditions(cold, self.role).value(requirement), 10)
        values, ready = {}, set()
        initial_packets(cold, self.role, now=1000, condition_values=values, ready_conditions=ready)
        self.assertEqual(values[822], 10)
        self.assertIn(822, ready)
        saved = self.path.read_bytes()
        self.manufacture(raw)
        self.assertEqual(self.path.read_bytes(), saved)

        ids = (735, 736, 737)
        mid = BATCH_COMPLETE_REQ
        body = struct.pack('>4I', len(ids), *ids)
        request = struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, self.actor, mid) + body
        role = dict(self.role, actor_id=self.actor)
        replies = handle_completion(self.mall, role, lambda *_args, **_kwargs: None, mid, request)
        self.assertEqual(list(struct.iter_unpack('>IiI', replies[0][16:16 + 12 * len(ids)])),
                         [(achievement_id, 0, 1000) for achievement_id in ids])
        self.assertEqual(self.reload().achievements['completed'], {str(aid): 1000 for aid in ids})

    def test_both_weighted_normal_outputs_remain_excluded_from_history_floor(self):
        self.seed(16000, 2)
        for flow, ticket, product in ((1, 0, 520051), (2, 70, 9002038)):
            with self.subTest(ticket=ticket, product=product):
                self.rng.randrange.return_value = ticket
                self.manufacture(self.request(16000, flow))
                self.assertEqual(self.value(self.mall.store.state), 0)
                self.assertEqual(sum(item.count for item in self.mall.store.state.items
                                     if item.template_id == product), 1)
        state = self.reload()
        self.assertEqual(len(state.identity['history']), 2)
        self.assertEqual(self.value(state), 0)
        self.assertNotIn('21084', state.achievements['counters'])


if __name__ == '__main__':
    unittest.main()
