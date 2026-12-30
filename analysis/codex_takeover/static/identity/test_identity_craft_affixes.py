"""Crafted affixes, pet-luck tiers, native item updates, and durable grants."""
import copy
import random
import struct
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import identity_craft_affixes as affixes
import identity_craft_catalog as craft_catalog
import identity_craft_protocol as craft_wire
import identity_crafting
import equipment_attributes
from identity_state import default_progress
from identity_transaction import IdentityTransaction
from native_items import EquipmentItem, NormalItem, build_update, equipment_union, item_wire
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseError, PurchaseStore, row
from pet_passive import max_effect

ACTOR = 281475032260659


class CraftAffixPolicyTests(unittest.TestCase):
    def test_all_affix_equipment_recipes_resolve_original_group_and_local_roll(self):
        catalog = craft_catalog.catalog()
        groups, _, items = affixes._resources()
        self.assertEqual((affixes.generation_group_id(2, 3), affixes.generation_group_id(7, 3),
                          affixes.generation_group_id(13, 1)), (41, 47, 12))
        branches = 0
        rng = random.Random(17)
        for raw_id in catalog.data['recipes']:
            recipe = catalog.recipe(int(raw_id))
            if recipe['raw'].get('bAffix') != 'TRUE':
                continue
            for product in catalog.products(int(raw_id)):
                item = items.get(str(product['template_id']))
                if item is None or item['kind'] != 'equipment':
                    continue
                branches += 1
                self.assertIn(affixes.generation_group_id(recipe['skill_type'],
                    recipe['required_skill_level']), groups, raw_id)
                tickets = affixes.random_tickets(recipe['skill_type'], recipe['required_skill_level'],
                                                product['template_id'], rng)
                result = affixes.roll(recipe['skill_type'], recipe['required_skill_level'],
                                      product['template_id'], 10, tickets)
                self.assertLessEqual(len(result['affixes']), 2, raw_id)
        self.assertEqual(branches, 1729)

    def test_pet_luck_levels_use_selected_tiers_and_ten_point_cap(self):
        self.assertEqual([affixes.GOOD_LUCK_EFFECT_BONUS[value]
                          for value in (500, 1000, 2000, 3000, 4000)], [5, 10, 20, 30, 40])
        self.assertEqual([affixes.luck_bonus_percentage_points(value)
                          for value in (500, 1000, 2000, 3000, 4000)], [5, 10, 10, 10, 10])
        pets = SimpleNamespace(identity={'activities': {'pets': {'owned': {
            '1': {'status_mask': 1, 'common_skills': [{'skill_id': 10095}]},
            '2': {'status_mask': 0, 'common_skills': [{'skill_id': 10095}]},
        }}}})
        effect = max_effect(pets, 'PST_DOUBLE_AFFIX_PRODUCE')
        self.assertEqual(effect, 4000)
        self.assertEqual(affixes.luck_bonus_percentage_points(effect), 10)

    def test_bonus_changes_second_affix_threshold_by_percentage_points(self):
        tickets = affixes.random_tickets(7, 3, 6106003, random.Random(11))
        tickets['first_probability'] = 0
        tickets['second_probability'] = 1
        baseline = affixes.roll(7, 3, 6106003, 0, tickets)
        five_points = affixes.roll(7, 3, 6106003, 5, tickets)
        ten_points = affixes.roll(7, 3, 6106003, 10, tickets)
        self.assertEqual((baseline['base_second_probability'], baseline['effective_second_probability']), (1, 1))
        self.assertEqual(len(baseline['affixes']), 1)
        self.assertEqual((five_points['base_second_probability'], five_points['effective_second_probability']), (1, 51))
        self.assertEqual(len(five_points['affixes']), 2)
        self.assertEqual(ten_points['effective_second_probability'], 101)
        for bonus, ticket, expected in ((5, 50, 2), (5, 51, 1), (10, 100, 2), (10, 101, 1)):
            boundary = dict(tickets, second_probability=ticket)
            self.assertEqual(len(affixes.roll(7, 3, 6106003, bonus, boundary)['affixes']), expected)

    def test_native_equipment_wire_contains_affixes_and_shifts_extensions(self):
        item = EquipmentItem(6106003, 101, 5, 2000, container=8,
                             affixes=(1120, 1223), affix_additions=(7001011, 7001011))
        union = equipment_union(item)
        self.assertEqual(union[17], 2)
        self.assertEqual(struct.unpack_from('>II', union, 18), item.affixes)
        self.assertEqual(struct.unpack_from('>I', union, 26)[0], 0)
        self.assertEqual(union[35], 0)
        self.assertEqual(len(item_wire(item)), 39 + 36 + 8)
        update = build_update([item])
        self.assertIn(struct.pack('>II', *item.affixes), update)
        self.assertEqual(row(item)['affixes'], [1120, 1223])

    def test_crafted_additional_attribute_enters_equipped_role_sources(self):
        item = EquipmentItem(6106003, 101, 5, 2000, container=8,
                             affixes=(1120,), affix_additions=(7001011,))
        sources = equipment_attributes.sources([replace(item, container=8, position=5)], 5, 80,
                                               active_container=8)
        source = next(value for value in sources if ':craft_affix1:7001011' in value['source_key'])
        self.assertEqual(source['primary'], [4, 0, 0, 0, 0, 0])


class CraftedEquipmentTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'role.json'
        self.material = NormalItem(530231, 101, 1, 0)
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
                                   initial_items=[self.material], initial_wallets={'silver': 100000},
                                   wall_clock=lambda: 1000, mono_clock=lambda: 100)
        self.store._commit(self.store.state)
        self.mall = SimpleNamespace(store=self.store, _restore=lambda: None)
        self.tx = IdentityTransaction(self.mall, 'craft-affix-test', schedule=())

    def quote_and_plan(self, *, bonus=10):
        state = identity_crafting.initial_state()
        state['skills']['7'].update(level=3, recipes=[7007])
        command = {'action': 'manufacture', 'mid': 0x45CF, 'recipe_id': 7007,
                   'materials': [{'bag_type': 1, 'bag_slot': 0, 'item_num': 1}],
                   'catalyst_type': 0, 'use_bound': 0}
        original = craft_catalog.catalog()
        tickets = affixes.random_tickets(7, 3, 6106003, random.Random(11))
        tickets.update(first_probability=0, second_probability=0)
        quote = identity_crafting.quote_craft(
            state, command,
            [{'container': 2, 'slot': 0, 'template_id': 530231, 'amount': 1,
              'uid': 101, 'flags': 0}],
            ticket=0, currencies={0: 100000}, catalog_data=original,
            affix_tickets=tickets, luck_bonus_percentage_points=bonus)
        next_identity = copy.deepcopy(self.store.state.identity)
        next_identity['craft'] = identity_crafting.apply_quote(state, quote)
        grant = quote['grants'][0]
        plan = {'expected_identity': copy.deepcopy(self.store.state.identity), 'identity': next_identity,
                'costs': {'silver': 100000}, 'consumes': quote['consumes'],
                'grants': [{'template_id': grant['template_id'], 'amount': grant['amount'], 'flags': 0,
                            'affixes': grant['affixes'], 'affix_additions': grant['affix_additions'],
                            'affix_reset_id': grant['affix_reset_id']}],
                'response': [craft_wire.manufacture_result(7007)]}
        return command, plan, quote

    def test_manufacture_commits_visible_affixes_and_cold_reload(self):
        command, plan, quote = self.quote_and_plan()
        self.assertEqual(len(quote['grants'][0]['affixes']), 2)
        response, committed = self.tx.commit('craft_manufacture', command, b'craft-affix-request', plan, 1000)
        self.assertTrue(committed)
        self.assertEqual(response, plan['response'])
        self.assertEqual(self.store.state.wallets['silver'], 0)
        item = next(value for value in self.store.state.items if value.template_id == 6106003)
        self.assertEqual(item.affixes, tuple(quote['grants'][0]['affixes']))
        self.assertEqual(item.affix_additions, tuple(quote['grants'][0]['affix_additions']))
        packet = build_update([item])
        self.assertIn(struct.pack('>II', *item.affixes), packet)
        sources = equipment_attributes.sources([replace(item, container=8, position=5)], 5, 80,
                                               active_container=8)
        affix_sources = [source for source in sources if ':craft_affix' in source['source_key']]
        self.assertEqual(len(affix_sources), len(item.affix_additions),
                         [source['source_key'] for source in sources])
        from career_profiles import load_profiles
        from native_growth_profile import apply_sources
        base = load_profiles(80, career_id=5)[5]
        plain = equipment_attributes.sources([replace(item, container=8, position=5,
            affixes=(), affix_additions=())], 5, 80, active_container=8)
        before = apply_sources(base, plain)
        after = apply_sources(base, sources)
        self.assertNotEqual(after['fight'], before['fight'])
        reloaded = PurchaseStore(self.path, ACTOR, self.policies,
                                 wall_clock=lambda: 1000, mono_clock=lambda: 100)
        self.assertEqual(reloaded.state.items, self.store.state.items)
        saved = self.path.read_bytes()
        replay, committed = self.tx.commit('craft_manufacture', command, b'craft-affix-request', plan, 1001)
        self.assertFalse(committed)
        self.assertEqual(replay, response)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_failed_durable_write_rolls_back_cost_material_and_equipment(self):
        command, plan, _ = self.quote_and_plan()
        old_state = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):
                self.tx.commit('craft_manufacture', command, b'craft-affix-write-failure', plan, 1000)
        self.assertEqual(self.store.state, old_state)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertTrue(self.tx.commit('craft_manufacture', command, b'craft-affix-write-failure', plan, 1000)[1])

    def test_native_identity_manufacture_reads_pet_luck_before_rolling(self):
        state = identity_crafting.initial_state()
        state['skills']['7'].update(level=3, recipes=[7007])
        self.store.state.identity['craft'] = state
        self.store._commit(self.store.state)
        from native_identity import Identity
        engine = Identity.__new__(Identity)
        engine.mall = self.mall
        engine.tx = self.tx
        draws = iter((0, 0, 0, 1, 0, 1, 0))
        engine.rng = SimpleNamespace(randrange=lambda _: next(draws))
        engine._ready = lambda: None
        engine._inventory = lambda **_: [{'container': 2, 'slot': item.position,
            'template_id': item.template_id, 'amount': item.count, 'uid': item.guid, 'flags': item.flags}
            for item in self.store.state.items]
        engine._plan = lambda new, **kwargs: {'expected_identity': copy.deepcopy(engine.state),
            'identity': new, **kwargs}
        engine._commit = lambda operation, command, inner, plan: self.tx.commit(
            operation, command, inner, plan, 1000)[0]
        engine.craft_packets = lambda: []
        command = {'action': 'manufacture', 'mid': 0x45CF, 'recipe_id': 7007,
                   'materials': [{'bag_type': 1, 'bag_slot': 0, 'item_num': 1}],
                   'catalyst_type': 0, 'use_bound': 0}
        with patch('pet_passive.max_effect', return_value=500):
            engine._craft(command, b'native-identity-luck-request')
        item = next(value for value in self.store.state.items if value.template_id == 6106003)
        self.assertEqual(len(item.affixes), 2)


if __name__ == '__main__':
    unittest.main()
