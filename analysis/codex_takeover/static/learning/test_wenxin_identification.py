"""普通鉴定的概率、原表章节、批次事务及回执验证；只写临时角色档。"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from math import sqrt
from pathlib import Path
from random import Random
import tempfile
import unittest
from unittest.mock import patch

from native_items import NormalItem
from original_bag_layout import ORDINARY_SLOTS
from static.learning import test_wenxin_items as fixture
from wenxin_identification import (RATE_BANDS, RATE_WEIGHTS, TECHNIQUE_TIERS,
                                   TECHNIQUE_WEIGHTS, draw, techniques)
from wenxin_item import catalog, encode_item, item_rows, realm_rows


class OrdinaryIdentificationTests(unittest.TestCase):
    wenxin_fixture = fixture.WenxinItemTests.wenxin_fixture
    identify_request = fixture.WenxinItemTests.identify_request
    identify_result = fixture.WenxinItemTests.identify_result
    decompose_request = fixture.WenxinItemTests.decompose_request
    result_code = fixture.WenxinItemTests.result_code

    def test_approved_probabilities_cover_original_domains_and_decrease_per_value(self):
        self.assertEqual(RATE_WEIGHTS, (5000, 3000, 1500, 450, 50))
        self.assertEqual(TECHNIQUE_WEIGHTS, (7500, 1500, 700, 250, 50))
        self.assertEqual(TECHNIQUE_TIERS, (None, 'WENXIN_TEJI_QUALITY_NONE',
            'WENXIN_TEJI_QUALITY_ZI', 'WENXIN_TEJI_QUALITY_JIN', 'WENXIN_TEJI_QUALITY_CHENG'))
        self.assertEqual(sum(RATE_WEIGHTS), 10_000)
        self.assertEqual(sum(TECHNIQUE_WEIGHTS), 10_000)
        expected = {
            'ITEM_QUALITY_2': ((5, 8), (9, 11), (12, 13), (14, 14), (15, 15)),
            'ITEM_QUALITY_3': ((16, 20), (21, 24), (25, 27), (28, 29), (30, 30)),
            'ITEM_QUALITY_4': ((31, 35), (36, 39), (40, 42), (43, 44), (45, 45)),
            'ITEM_QUALITY_5': ((46, 50), (51, 54), (55, 57), (58, 59), (60, 60)),
            'ITEM_QUALITY_6': ((61, 74), (75, 86), (87, 94), (95, 99), (100, 100)),
        }
        self.assertEqual(RATE_BANDS, expected)
        for quality, bands in RATE_BANDS.items():
            values = [value for lo, hi in bands for value in range(lo, hi + 1)]
            low, high = catalog()[2][quality]
            self.assertEqual(values, list(range(low, high + 1)))
            probabilities = [Fraction(weight, 10_000 * (hi - lo + 1))
                             for (lo, hi), weight in zip(bands, RATE_WEIGHTS)
                             for _ in range(lo, hi + 1)]
            self.assertEqual(sum(probabilities), 1)
            self.assertTrue(all(a >= b for a, b in zip(probabilities, probabilities[1:])))

    def test_all_45_outputs_support_every_attribute_band_and_technique_tier(self):
        rng = Random(20261205)
        original_choices = rng.choices
        for row in item_rows():
            template, realm = int(row['item_id']), int(row['xilian_pos'])
            bands = RATE_BANDS[row['quality']]
            original = next(r for r in realm_rows() if int(r['id']) == realm)
            for band in bands:
                for tier in TECHNIQUE_TIERS:
                    def choose(population, weights=None, *, k=1):
                        if population is bands:
                            return [band]
                        if population is TECHNIQUE_TIERS:
                            return [tier]
                        return original_choices(population, weights=weights, k=k)
                    with patch.object(rng, 'choices', side_effect=choose) as choices:
                        ext = draw(template, rng)
                    encode_item(template, ext)
                    self.assertTrue(band[0] <= ext['attr_rate'] <= band[1])
                    if tier is None:
                        self.assertEqual(ext['teji_id'], 0)
                    else:
                        eligible = {tid for tid, attr in techniques()[realm, tier] if attr in ext['attr_ids']}
                        self.assertIn(ext['teji_id'], eligible)
                    for call, slot in zip(choices.call_args_list[:2], (1, 3)):
                        self.assertEqual(call.args[0], tuple(int(v) for v in original[f'slot{slot}_attr_id'].split(';') if v))
                        self.assertEqual(call.kwargs['weights'], tuple(int(v) for v in original[f'slot{slot}_attr_prob'].split(';') if v))
                        self.assertEqual(call.kwargs['k'], 2)

    def test_seeded_draws_follow_weights_uniform_bands_and_independent_tiers(self):
        template = 4080403
        rng = Random(20261205)
        samples = 60_000
        bands = RATE_BANDS['ITEM_QUALITY_3']
        tier_of = {tid: tier for (realm, tier), rows in techniques().items()
                   if realm == 4 for tid, _ in rows}
        tier_of[0] = None
        rates, tiers, joint = Counter(), Counter(), Counter()
        chapters = [Counter() for _ in range(4)]
        for _ in range(samples):
            ext = draw(template, rng)
            rate, tier = ext['attr_rate'], tier_of[ext['teji_id']]
            rates[rate] += 1
            tiers[tier] += 1
            band = next(n for n, (lo, hi) in enumerate(bands) if lo <= rate <= hi)
            joint[band, tier] += 1
            for counts, attr in zip(chapters, ext['attr_ids']):
                counts[attr] += 1
        def check_count(actual, probability):
            expected = samples * probability
            self.assertLessEqual(abs(actual - expected), 6 * sqrt(expected * (1 - probability)) + 5)
        for band, ((lo, hi), weight) in enumerate(zip(bands, RATE_WEIGHTS)):
            for rate in range(lo, hi + 1):
                check_count(rates[rate], weight / 10_000 / (hi - lo + 1))
            for tier, tier_weight in zip(TECHNIQUE_TIERS, TECHNIQUE_WEIGHTS):
                check_count(joint[band, tier], weight * tier_weight / 100_000_000)
        for tier, weight in zip(TECHNIQUE_TIERS, TECHNIQUE_WEIGHTS):
            check_count(tiers[tier], weight / 10_000)
        original = next(row for row in realm_rows() if row['id'] == '4')
        for slot, counts in enumerate(chapters, 1):
            ids = tuple(int(v) for v in original[f'slot{slot}_attr_id'].split(';') if v)
            weights = tuple(int(v) for v in original[f'slot{slot}_attr_prob'].split(';') if v)
            for attr, weight in zip(ids, weights):
                check_count(counts[attr], weight / sum(weights))

    def test_mixed_ordinary_and_fixed_batch_preserves_only_fixed_history(self):
        wallet = dict(points=0, bound_points=0, score=0, silver=20_000_000, bound_silver=50)
        with tempfile.TemporaryDirectory() as folder:
            for reverse in (False, True):
                path = Path(folder) / f'mixed-{reverse}.json'
                materials = [NormalItem(33350403, 120, 3, 0), NormalItem(33350116, 121, 2, 1, flags=1)]
                mall, system = self.wenxin_fixture(path, materials, wallets=wallet)
                rows = [(0, 4, 3), (1, 1, 2)]
                if reverse:
                    rows.reverse()
                request = self.identify_request(rows)
                error, guids = self.identify_result(system.handle_request(0x1b3d, request))
                self.assertEqual((error, len(set(guids))), (0, 5))
                state = mall.store.state
                self.assertEqual(state.wallets, dict(wallet, silver=13_820_000))
                self.assertEqual(Counter(i.template_id for i in state.items), {4080403: 3, 4080106: 2})
                history = state.cultivation['fusion']['fixed_identify_seen']
                self.assertEqual(set(history), {'33350116'})
                self.assertEqual(len(history['33350116']), 2)
                for item in state.items:
                    self.assertEqual(item.flags, int(item.template_id == 4080106))
                    encode_item(item.template_id, item.wenxin)
                saved = mall.store.path.read_bytes()
                with patch('native_fusion.SystemRandom', side_effect=AssertionError('Replay drew again')):
                    self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)), (0, guids))
                self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_invalid_ordinary_requests_never_draw_charge_or_write(self):
        material = NormalItem(33350403, 120, 2, 0)
        wallet = dict(points=0, bound_points=0, score=0, silver=60_000, bound_silver=1_000_000_000)
        fillers = [NormalItem(33350031, 121 + n, 1, n) for n in range(1, ORDINARY_SLOTS)]
        trials = (
            ('realm', [material], 200, [(0, 5, 1)], -7822714),
            ('missing-count', [material], 200, [(0, 4, 3)], -7822714),
            ('duplicate-slot', [material], 200, [(0, 4, 1), (0, 4, 1)], -7822711),
            ('quantity-zero', [material], 200, [(0, 4, 0)], -7822711),
            ('silver', [material], 200, [(0, 4, 2)], -7822708),
            ('level', [material], 134, [(0, 4, 1)], -7822706),
            ('space', [material, *fillers], 200, [(0, 4, 1)], -7822725),
        )
        with tempfile.TemporaryDirectory() as folder:
            with patch('native_fusion.SystemRandom', side_effect=AssertionError('Invalid request drew attributes')):
                for label, items, level, rows, code in trials:
                    with self.subTest(label=label):
                        path = Path(folder) / f'{label}.json'
                        mall, system = self.wenxin_fixture(path, items, level=level, wallets=wallet)
                        before = deepcopy(mall.store.state)
                        self.assertEqual(self.identify_result(system.handle_request(0x1b3d, self.identify_request(rows))), (code, ()))
                        self.assertEqual(system.handle_request(0x1b3d, self.identify_request([(0, 4, 1)], actor=fixture.ACTOR + 1)), [])
                        self.assertEqual(mall.store.state, before)
                        self.assertFalse(mall.store.path.exists())

    def test_failed_save_rolls_back_and_replay_filters_decomposed_results(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'ordinary.json'
            mall, system = self.wenxin_fixture(path, [NormalItem(33350403, 120, 2, 0)],
                wallets=dict(points=0, bound_points=0, score=0, silver=1_000_000, bound_silver=0))
            mall.persist()
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            request = self.identify_request([(0, 4, 2)])
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('write failed')):
                self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)), (-7822708, ()))
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            error, guids = self.identify_result(system.handle_request(0x1b3d, request))
            self.assertEqual((error, len(guids)), (0, 2))
            item = next(item for item in mall.store.state.items if item.guid == guids[0])
            self.assertEqual(self.result_code(system.handle_request(0x1b3f, self.decompose_request([item.position], sequence=2))), 0)
            saved = mall.store.path.read_bytes()
            with patch('native_fusion.SystemRandom', side_effect=AssertionError('Replay drew again')):
                mall, system = self.wenxin_fixture(path, [])
                self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)), (0, guids[1:]))
            self.assertEqual(mall.store.path.read_bytes(), saved)
