"""购买条件独立验证；只读原始清单和 Lua，不执行任何 Lua 或写角色档。"""

from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import struct
import unittest

from mall_purchase_conditions import classify_condition, decode_condition, evaluate_condition


ROOT = Path(__file__).resolve().parent
MALL = ROOT / 'static/mall'


class PurchaseConditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.products = {r['id']: r for r in json.loads((MALL / 'catalog.json').read_bytes())['products']}
        cls.inventory = json.loads((MALL / 'condition_inventory.json').read_bytes())
        audit = json.loads((MALL / 'purchase_audit_six_agents_store255_final_20261126.json').read_bytes())
        cls.targets = [cls.products[r['id']] for r in audit['product_details']
                       if r.get('reason') == 'scripted_or_unknown_condition']
        cls.vip = cls.products[11581]['buy_condition']
        cls.seal = cls.products[1976]['buy_condition']

    def test_inventory_and_baseline_are_exact(self):
        self.assertEqual(Counter(p['buy_condition'] for p in self.products.values()),
                         self.inventory['condition_counts'])
        self.assertEqual(len(self.targets), 149)
        self.assertEqual(Counter(classify_condition(p['buy_condition']) for p in self.targets),
                         {'native_vip_and_level': 142, 'minimum_level': 2,
                          'last_alliance_rank_and_merit': 4, 'seal_and_maximum_level': 1})
        self.assertTrue(all(p['off_sell'] == 1 for p in self.targets))

    def test_all_149_have_precise_missing_state_or_pass(self):
        counts = Counter(evaluate_condition(p['buy_condition'], level=200) for p in self.targets)
        self.assertEqual(counts, {'native_vip_0_required': 142, 'seal_after_10_30_required': 1,
                                  'last_alliance_rank_required': 4, None: 2})
        self.assertEqual(Counter(evaluate_condition(p['buy_condition']) for p in self.targets),
                         {'native_vip_0_required': 142, 'seal_after_10_30_required': 1,
                          'actor_level_required': 6})

    def test_all_pure_level_forms_at_the_boundary(self):
        count = 0
        for condition, rows in self.inventory['condition_counts'].items():
            rule = decode_condition(condition)
            if rule is None or rule['kind'] != 'minimum_level':
                continue
            count += rows
            threshold = rule['minimum_level']
            with self.subTest(condition=condition):
                self.assertEqual(evaluate_condition(condition), 'actor_level_required')
                self.assertEqual(evaluate_condition(condition, level=threshold - 1), 'actor_level_too_low')
                self.assertIsNone(evaluate_condition(condition, level=threshold))
                self.assertIsNone(evaluate_condition(condition, level=threshold + 1))
        self.assertGreaterEqual(count, 6)
        for commodity in (10690, 10691):
            self.assertEqual(decode_condition(self.products[commodity]['buy_condition']),
                             {'kind': 'minimum_level', 'minimum_level': 146})

    def test_vip_uses_exact_native_predicate_and_short_circuit(self):
        for product in self.targets:
            condition = product['buy_condition']
            if classify_condition(condition) != 'native_vip_and_level':
                continue
            with self.subTest(commodity=product['id']):
                self.assertEqual(evaluate_condition(condition, level=40), 'native_vip_0_required')
                self.assertEqual(evaluate_condition(condition, context={'native_vip_0': False}),
                                 'native_vip_0_not_active')
                self.assertEqual(evaluate_condition(condition, context={'native_vip_0': True}),
                                 'actor_level_required')
                self.assertEqual(evaluate_condition(condition, level=40, context={'native_vip_0': True}),
                                 'actor_level_too_low')
                self.assertIsNone(evaluate_condition(condition, level=41, context={'native_vip_0': True}))
        for unrelated in ({'vip_active': True}, {'membership_grade': 100}, {'consume': 99999999},
                          {'native_vip_0': None}, {'seal_after_10_30': True}):
            with self.subTest(unrelated=unrelated):
                self.assertEqual(evaluate_condition(self.vip, level=200, context=unrelated),
                                 'native_vip_0_required')

    def test_existing_return_level_whitespace_and_semicolon_contract(self):
        for text in ('return CheckActorMinLevel( 140 );',
                     'return CheckActorMinLevel(\t140\r\n) ; \n',
                     '\r\nreturn\tCheckActorMinLevel(140);',
                     'return CheckActorMinLevel(140)'):
            with self.subTest(text=text):
                self.assertEqual(decode_condition(text), {'kind': 'minimum_level', 'minimum_level': 140})
                self.assertEqual(evaluate_condition(text, level=139), 'actor_level_too_low')
                self.assertIsNone(evaluate_condition(text, level=140))
        self.assertIsNone(evaluate_condition('return CheckActorMinLevel(0);', level=0))
        for suffix in (';', ' return true', ' os.execute("bad")'):
            self.assertEqual(evaluate_condition('return CheckActorMinLevel( 140 );' + suffix, level=200),
                             'scripted_or_unknown_condition')

    def test_seal_needs_predicate_and_excludes_105(self):
        self.assertEqual(decode_condition(self.seal), {'kind': 'seal_and_maximum_level',
            'seal_args': (10, 30), 'maximum_level_exclusive': 105})
        self.assertEqual(evaluate_condition(self.seal, level=104), 'seal_after_10_30_required')
        self.assertEqual(evaluate_condition(self.seal, context={'seal_after_10_30': False}),
                         'seal_condition_not_met')
        self.assertEqual(evaluate_condition(self.seal, context={'seal_after_10_30': True}),
                         'actor_level_required')
        self.assertIsNone(evaluate_condition(self.seal, level=104, context={'seal_after_10_30': True}))
        for level in (105, 106, 200):
            self.assertEqual(evaluate_condition(self.seal, level=level, context={'seal_after_10_30': True}),
                             'actor_level_too_high')
        for unrelated in ({'seal_after': True}, {'seal_stage': 10, 'server_days': 30}):
            self.assertEqual(evaluate_condition(self.seal, level=104, context=unrelated),
                             'seal_after_10_30_required')

    def test_four_alliance_conditions_exhaustive_boundaries(self):
        bounds = {10665: (6, 3), 10664: (3, None), 10663: (7, None), 10662: (7, None)}
        for commodity, (upper, lower) in bounds.items():
            condition = self.products[commodity]['buy_condition']
            self.assertEqual(evaluate_condition(condition, level=145), 'actor_level_too_low')
            self.assertEqual(evaluate_condition(condition, level=146), 'last_alliance_rank_required')
            for rank in range(-1, 10):
                state = {'last_alliance_rank': rank}
                matches = rank <= upper and (lower is None or rank > lower)
                self.assertEqual(evaluate_condition(condition, level=146, context=state),
                                 'last_merit_required' if matches else 'last_alliance_rank_mismatch')
                for merit in (-1, 0, 119999, 120000, 120001):
                    state['last_merit'] = merit
                    expected = ('last_alliance_rank_mismatch' if not matches else
                                'last_merit_too_low' if merit < 120000 else None)
                    with self.subTest(commodity=commodity, rank=rank, merit=merit):
                        self.assertEqual(evaluate_condition(condition, level=146, context=state), expected)

    def test_boolean_and_numeric_state_never_uses_python_truthiness(self):
        for value in (0, 1, 'false', 'true', [], {}):
            self.assertEqual(evaluate_condition(self.vip, level=41, context={'native_vip_0': value}),
                             'native_vip_0_invalid')
            self.assertEqual(evaluate_condition(self.seal, level=104, context={'seal_after_10_30': value}),
                             'seal_after_10_30_invalid')
        for value in (True, False, 146.0, '146'):
            self.assertEqual(evaluate_condition(self.products[10690]['buy_condition'], level=value),
                             'actor_level_invalid')
        for value in (True, 1.0, '1'):
            self.assertEqual(evaluate_condition(self.products[10664]['buy_condition'], level=146,
                context={'last_alliance_rank': value, 'last_merit': 120000}), 'last_alliance_rank_invalid')
        for value in (True, 120000.0, '120000'):
            self.assertEqual(evaluate_condition(self.products[10664]['buy_condition'], level=146,
                context={'last_alliance_rank': 1, 'last_merit': value}), 'last_merit_invalid')

    def test_unknowns_and_appended_lua_do_not_pass(self):
        originals = [self.vip, self.seal, self.products[10664]['buy_condition'],
                     self.products[10690]['buy_condition']]
        unknowns = [None, False, 0, {}, 'return true', 'return false',
                    'return LuaCheckActorVip(1)and CheckActorMinLevel(41)',
                    'return LuaCheckActorVip(0)or CheckActorMinLevel(41)',
                    self.seal.replace('(10,30)', '(10,29)'),
                    self.products[10664]['buy_condition'].replace('<= 3', '< 3'),
                    'os.execute("bad")', 'loadstring("return true")()']
        for condition in originals:
            unknowns.extend((condition + ' or true', condition + '; return true',
                             condition + ' -- arbitrary suffix',
                             condition.replace('return true', 'return os.execute("bad")')))
        for condition in unknowns:
            # The VIP script has no literal return true to replace.
            if condition in originals:
                continue
            with self.subTest(condition=condition):
                self.assertIsNone(classify_condition(condition))
                self.assertEqual(evaluate_condition(condition, level=200, context={
                    'native_vip_0': True, 'seal_after_10_30': True,
                    'last_alliance_rank': 1, 'last_merit': 120000}), 'scripted_or_unknown_condition')

    def test_existing_special_conditions_are_left_to_quote(self):
        for condition in self.inventory['condition_counts']:
            if 'ActorGenderIsMatching' in condition or 'IsAchvComplete' in condition:
                self.assertIsNone(classify_condition(condition))

    def test_whitespace_empty_and_no_mutation(self):
        for text in ('', ' ', '\r\n\t'):
            self.assertEqual(classify_condition(text), 'empty')
            self.assertIsNone(evaluate_condition(text))
        for condition in (self.vip, self.seal, self.products[10690]['buy_condition']):
            self.assertEqual(classify_condition(condition + '\r\n'), classify_condition(condition))
            self.assertEqual(classify_condition(condition.replace(' then ', '\nthen\t')),
                             classify_condition(condition))
        state = {'native_vip_0': True, 'seal_after_10_30': True,
                 'last_alliance_rank': 4, 'last_merit': 120000}
        before = copy.deepcopy(state)
        for p in self.targets:
            evaluate_condition(p['buy_condition'], level=104, context=state)
        self.assertEqual(state, before)
        rule = decode_condition(self.vip)
        rule['minimum_level'] = 0
        self.assertEqual(decode_condition(self.vip)['minimum_level'], 41)

    def test_local_original_function_evidence(self):
        text = (ROOT / 'static/companions/common_scripts/Common_164135335.lua').read_text(encoding='utf-8')
        self.assertIn('function CheckActorMinLevel(level)\n    if qs.GetMainplayerLevel() >= level then', text)
        self.assertIn('function LuaCheckActorVip(type)\n    if qs.CheckActorVip(type) then', text)
        self.assertIn('function SealIsNowAfterDay( ... )\n    return true\nend', text)

    def test_native_vip_static_source_identity(self):
        # 注册表来自当前原 EXE；代码来自历史解密捕获，二者的来源不混用。
        raw = (ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063')
        self.assertEqual(raw[0x518c9c8:0x518c9c8 + 14], b'CheckActorVip\0')
        self.assertEqual(struct.unpack_from('<QQ', raw, 0x4f258d0), (0x558e1c8, 0x2171ff0))
        dump = ROOT.parent / 'protect/out/client_text_nr2.bin'
        mapping = dump.with_suffix('.map.json').read_bytes()
        self.assertEqual(hashlib.sha256(mapping).hexdigest(),
                         'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638')
        regions = json.loads(mapping)['regions']
        evidence = (
            (0x2171ff0, 0xf6, '438f22d585ed43f1387e9676dec196006baa19dbfa05903512673340ccdd65d6'),
            (0x20cb230, 0xb3, '177d941e4f7672b5f42653690d3aa0263e95c6a2b89f793e50b0f7f456ba2002'),
            (0x3a59b00, 0xd8, '11b2324aa5217adf4ffb83c2491150672828525fa4a9049162348f49d117dc02'),
            (0x3a59d60, 0x108, '0340c08101350c62cffb8ce9f262632b7ac5add5da1a66105fd4d460049b5046'),
            (0x3a5a050, 0x11d, '44737577bc10a1be150a7171cb7f4a592fbed898ee28963638832193e16345b8'),
            (0x1d178fd, 0x81, '3bb61d1c8320344e216e135d4856423e1de1267b22dea405ec603463694b10f0'),
        )
        with dump.open('rb') as stream:
            for address, size, digest in evidence:
                region = next(r for r in regions
                              if r['va'] <= address and address + size <= r['va'] + r['size'])
                stream.seek(region['off'] + address - region['va'])
                with self.subTest(address=hex(address)):
                    self.assertEqual(hashlib.sha256(stream.read(size)).hexdigest(), digest)


if __name__ == '__main__':
    unittest.main(verbosity=2)
