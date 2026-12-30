"""购买条件 ASCII 空白边界、原149条和临时档拒购回归。"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mall_purchase_conditions import decode_condition, evaluate_condition

ASCII_WHITESPACE = ' \t\r\n\f\v'
OTHER_WHITESPACE = tuple(chr(c) for c in (
    *range(0x1c, 0x20), 0x85, 0xa0, 0x1680, *range(0x2000, 0x200b),
    0x2028, 0x2029, 0x202f, 0x205f, 0x3000,
))


class ConditionWhitespaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.products = {p['id']: p for p in json.loads(
            (ROOT / 'static/mall/catalog.json').read_bytes())['products']}
        baseline = json.loads((ROOT / 'static/mall/'
            'purchase_audit_six_agents_store255_final_20261126.json').read_bytes())
        cls.targets = [cls.products[p['id']] for p in baseline['product_details']
                       if p.get('reason') == 'scripted_or_unknown_condition']
        cls.conditions = tuple(dict.fromkeys(p['buy_condition'] for p in cls.targets))

    def test_non_lua_whitespace_is_not_an_empty_condition(self):
        for separator in OTHER_WHITESPACE:
            for text in (separator, ' ' + separator + '\r\n'):
                with self.subTest(text=repr(text)):
                    self.assertIsNone(decode_condition(text))
                    self.assertEqual(evaluate_condition(text), 'scripted_or_unknown_condition')

    def test_non_lua_whitespace_cannot_wrap_supported_scripts(self):
        for condition in self.conditions:
            for separator in OTHER_WHITESPACE:
                for text in (separator + condition, condition + separator):
                    with self.subTest(text=repr(text)):
                        self.assertIsNone(decode_condition(text))

    def test_non_lua_whitespace_cannot_separate_tokens_or_numeric_arguments(self):
        for separator in OTHER_WHITESPACE:
            for condition in self.conditions:
                changed = condition.replace(' ', separator, 1)
                with self.subTest(text=repr(changed)):
                    self.assertIsNone(decode_condition(changed))
            for text in (f'return CheckActorMinLevel({separator}41)',
                         f'return CheckActorMinLevel(41{separator})',
                         f'return CheckActorMinLevel(41){separator};'):
                with self.subTest(text=repr(text)):
                    self.assertIsNone(decode_condition(text))
                    self.assertEqual(evaluate_condition(text, level=200),
                                     'scripted_or_unknown_condition')

    def test_six_ascii_whitespace_characters_preserve_supported_rules(self):
        for separator in ASCII_WHITESPACE:
            self.assertEqual(decode_condition(separator), {'kind': 'empty'})
            for condition in self.conditions:
                changed = separator + condition.replace(' ', separator) + separator
                with self.subTest(text=repr(changed)):
                    self.assertEqual(decode_condition(changed), decode_condition(condition))
            self.assertEqual(decode_condition(f'return{separator}CheckActorMinLevel('
                f'{separator}41{separator}){separator};'),
                {'kind': 'minimum_level', 'minimum_level': 41})

    def test_original_149_classification_missing_sources_and_sale_flags(self):
        self.assertEqual(len(self.targets), 149)
        self.assertTrue(all(p['off_sell'] == 1 for p in self.targets))
        self.assertEqual(Counter(decode_condition(p['buy_condition'])['kind']
            for p in self.targets), {'native_vip_and_level': 142, 'minimum_level': 2,
                'last_alliance_rank_and_merit': 4, 'seal_and_maximum_level': 1})
        self.assertEqual(Counter(evaluate_condition(p['buy_condition'], level=200)
            for p in self.targets), {'native_vip_0_required': 142,
                'last_alliance_rank_required': 4, 'seal_after_10_30_required': 1, None: 2})

    def test_alliance_short_circuit_and_integer_boundaries(self):
        for commodity, upper, lower in ((10665, 6, 3), (10664, 3, None),
                                        (10663, 7, None), (10662, 7, None)):
            condition = self.products[commodity]['buy_condition']
            context = Mock()
            self.assertEqual(evaluate_condition(condition, level=145, context=context),
                             'actor_level_too_low')
            context.get.assert_not_called()
            for rank in range(1, 9):
                for merit in (119999, 120000):
                    context.reset_mock()
                    values = dict(last_alliance_rank=rank, last_merit=merit)
                    context.get.side_effect = values.__getitem__
                    matches = rank <= upper and (lower is None or rank > lower)
                    expected = ('last_alliance_rank_mismatch' if not matches else
                                'last_merit_too_low' if merit < 120000 else None)
                    with self.subTest(commodity=commodity, rank=rank, merit=merit):
                        self.assertEqual(evaluate_condition(condition, level=146,
                            context=context), expected)
                        self.assertEqual(context.mock_calls, [call.get('last_alliance_rank')]
                            + ([call.get('last_merit')] if matches else []))

    def test_seal_metadata_never_substitutes_for_the_missing_predicate(self):
        condition = self.products[1976]['buy_condition']
        for status in (0, 1, 2):
            metadata = dict(seal_stage=10, status=status, synchronized=True,
                            relieve_date=1561975200, server_days=3000)
            before = deepcopy(metadata)
            self.assertEqual(evaluate_condition(condition, level=104, context=metadata),
                             'seal_after_10_30_required')
            self.assertEqual(metadata, before)
        for level in (104, 105):
            self.assertEqual(evaluate_condition(condition, level=level,
                context={'seal_after_10_30': False}), 'seal_condition_not_met')
            self.assertEqual(evaluate_condition(condition, level=level,
                context={'seal_after_10_30': True}),
                None if level == 104 else 'actor_level_too_high')

    def test_malformed_script_rejects_single_and_mixed_carts_without_temp_save_changes(self):
        from native_mall_catalog import MallCatalog
        from static import test_native_mall as fixtures

        fixture = fixtures.MallTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        fixture.catalog = MallCatalog()
        mall = fixture.attach(wallets=dict(points=100000, bound_points=100000, score=0))
        mall.role = {'level': 200}
        mall.store.wall_clock = lambda: 1795120000
        mall.persist()
        before_state = deepcopy(mall.store.state)
        before_bytes = mall.store.path.read_bytes()
        base = fixture.catalog.products[80]
        tick = 500
        for condition in ('return\u00a0CheckActorMinLevel(41)', '\u00a0',
                          'return CheckActorMinLevel(\u200341)',
                          'return CheckActorMinLevel(41)\x1c'):
            for cart in ([(80, 1, base['price'], base['currency_id'])],
                         [(256, 1, 6800, 0), (80, 1, base['price'], base['currency_id'])]):
                tick += 1
                with self.subTest(condition=repr(condition), mixed=len(cart) == 2), patch.dict(
                        fixture.catalog.products, {80: dict(base, buy_condition=condition)}):
                    replies = mall.handle_request(0x3a6b, fixtures.request(cart, tick=tick))
                    self.assertLess(fixture.error(replies), 0)
                    self.assertEqual(fixture.events[-1][1]['reason'],
                                     'scripted_or_unknown_condition')
                    self.assertEqual(mall.store.state, before_state)
                    self.assertEqual(mall.store.path.read_bytes(), before_bytes)


if __name__ == '__main__':
    unittest.main(verbosity=2)
