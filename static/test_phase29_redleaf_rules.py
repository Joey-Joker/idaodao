"""红叶秘匣原分支、本地149端点、绑定与使用门槛。"""
from collections import Counter
import copy
import importlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from family_league_rewards import VICTORY_GIFT_MODE
from gift_catalog import load_catalog, reward_grants
from gift_weighted_rules import draw_weighted

BOX = 1300045
ACTOR = 281475032260659
MATERIALS = (1080901, 1080902, 1080903)
CHAPTERS = (901, 902, 903)
ROWS_PATH = ROOT / 'static/gifts/item_gift_rows.json'
ITEMS_PATH = ROOT / 'static/mall/item_catalog.json'
POLICY_PATHS = tuple(ROOT / 'static/mall/general_item_resources_20261112' / name
                     for name in ('all_item_policies_39654.json', 'normal_item_policy_rows.json'))
LIFETIME = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
            'expire_cron', 'expire_cron2', 'expire_cron_bytes', 'expire_cron2_bytes',
            'count_limit_id')


class RedleafRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builder = importlib.import_module('gift_shenbing_redleaf_rules')
        cls.original = json.loads(ROWS_PATH.read_bytes())['items'][str(BOX)]
        items = json.loads(ITEMS_PATH.read_bytes())['items']
        cls.items = {str(tid): items[str(tid)] for tid in (BOX, *MATERIALS)}
        cls.policies = {}
        for path in POLICY_PATHS:
            policies = json.loads(path.read_bytes())
            cls.policies[path] = {str(tid): policies[str(tid)] for tid in (BOX, *MATERIALS)}
        cls.money_limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
        cls.catalog = dict(items={'999999999': dict(marker='keep')},
                           unsupported={str(BOX): dict(reason='pending'),
                                        '999999998': dict(reason='unrelated')})
        cls.builder.apply_rules(cls.catalog)
        cls.rule = cls.catalog['items'][str(BOX)]

    def build_fixture(self, *, row=None, policies=None):
        encode = lambda value: json.dumps(value, ensure_ascii=False).encode('utf-8')
        documents = {ROWS_PATH: encode(dict(items={str(BOX): self.original if row is None else row})),
                     ITEMS_PATH: encode(dict(items=self.items))}
        for path, rows in (self.policies if policies is None else policies).items():
            documents[path] = encode(rows)
        read_bytes = Path.read_bytes

        def read(path):
            return documents[path] if path in documents else read_bytes(path)

        catalog = dict(items={}, unsupported={str(BOX): dict(reason='pending')})
        with patch.object(Path, 'read_bytes', new=read):
            self.builder.apply_rules(catalog)
        return catalog

    def test_builder_only_replaces_redleaf_and_preserves_unrelated_catalog_entries(self):
        self.assertEqual(set(self.catalog['items']), {str(BOX), '999999999'})
        self.assertEqual(self.catalog['items']['999999999'], dict(marker='keep'))
        self.assertEqual(self.catalog['unsupported'], {'999999998': dict(reason='unrelated')})
        self.assertEqual(self.rule['id'], BOX)
        self.assertEqual(self.rule['mode'], VICTORY_GIFT_MODE)
        self.assertEqual(self.rule['mode'], 'native_league_victory')

    def test_full_catalog_exposes_the_same_redleaf_rule(self):
        catalog = load_catalog()
        self.assertNotIn(str(BOX), catalog['unsupported'])
        self.assertEqual(catalog['items'][str(BOX)], self.rule)

    def test_unmodified_in_memory_fixture_matches_the_actual_resource_rule(self):
        self.assertEqual(self.build_fixture()['items'][str(BOX)], self.rule)

    def test_source_metadata_original_script_and_gates_are_preserved(self):
        self.assertEqual(self.rule['name'], self.original['name'])
        self.assertEqual(self.rule['script'], self.original['other_effect'])
        self.assertEqual((self.rule['min_level'], self.rule['max_level'],
                          self.rule['cooldown_ms'], self.rule['batch_max'], self.rule['binding']),
                         (80, 0, 200, 1, 2))
        self.assertEqual((self.original['min_level'], self.original['max_level'],
                          self.original['cooldown'], self.original['batch_max'],
                          self.original['active_open']), (80, 0, 200, 1, 0))

    def test_three_original_material_and_full_chapter_soul_branches_are_exact(self):
        entries = [tuple(map(int, values)) for values in
                   re.findall(r'\{(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)\}', self.original['other_effect'])]
        self.assertEqual(entries, [(9, 1080901, 1, 50, 25, 901),
                                   (9, 1080902, 51, 100, 25, 902),
                                   (9, 1080903, 101, 150, 25, 903)])
        self.assertIn('LuaRandomInt(149)+1', self.original['other_effect'])
        self.assertIn('LuaGetShenbingLv(a[i][1],a[i][6])==16', self.original['other_effect'])
        self.assertIn('LuaAddActorMoney(13,a[i][5],true)', self.original['other_effect'])
        self.assertEqual(self.rule['league_victory_chapters'],
                         {tid: (9, chapter, 25) for tid, chapter in zip(MATERIALS, CHAPTERS)})
        self.assertEqual(self.rule['grants'], [])
        self.assertEqual(reward_grants(self.rule),
                         [dict(template_id=tid, count=1, bound=None, binding=0) for tid in MATERIALS])

    def test_all_149_local_endpoints_preserve_fifty_fifty_forty_nine_weights(self):
        draw, = self.rule['weighted_draws']
        self.assertEqual(draw['total_weight'], 149)
        self.assertIs(draw['batch_scaled'], False)
        self.assertEqual([choice['weight'] for choice in draw['choices']], [50, 50, 49])
        before = copy.deepcopy(self.rule)
        observed = Counter()
        for ticket in range(149):
            with self.subTest(ticket=ticket):
                random = Mock(return_value=ticket)
                progress = {'1164': 3}
                planned, results = draw_weighted(self.rule, 1, progress, random)
                (grant, multiplier), = planned
                expected = MATERIALS[0 if ticket < 50 else 1 if ticket < 100 else 2]
                self.assertEqual((grant['template_id'], grant['count'], multiplier), (expected, 1, 1))
                self.assertEqual(results[0]['reward_id'], expected)
                self.assertEqual(random.call_args_list, [call(149)])
                self.assertEqual(progress, {'1164': 3})
                observed[grant['template_id']] += 1
        self.assertEqual(observed, Counter({1080901: 50, 1080902: 50, 1080903: 49}))
        self.assertEqual(self.rule, before)

    def test_source_binding_and_complete_policy_lifetime_are_known(self):
        for path, rows in self.policies.items():
            for tid in (BOX, *MATERIALS):
                with self.subTest(path=path.name, item=tid):
                    row = rows[str(tid)]
                    self.assertEqual(row['binding'], 2 if tid == BOX else 0)
                    for field in LIFETIME:
                        if field.endswith('_bytes') and path.name == 'normal_item_policy_rows.json':
                            continue
                        self.assertIn(field, row)
                        self.assertFalse(row[field], field)
                    self.assertEqual((row['cron_cycle'], row['cron_cycle2']), (1, 1))

    def test_money_thirteen_original_cap_is_ten_million_and_conditional(self):
        self.assertEqual([row['level'] for row in self.money_limits], list(range(1, 201)))
        caps = {struct.unpack_from('<q', bytes.fromhex(row['raw_hex']), 0xb8)[0]
                for row in self.money_limits}
        self.assertEqual(caps, {10000000})
        self.assertEqual(self.rule['wallet_capacity_checks'],
                         [dict(currency='shenbing_soul', required=0, maximum=10000000,
                               min_level=1, max_level=200)])

    def test_builder_rejects_original_script_reward_range_and_completion_drift(self):
        original = self.original['other_effect']
        changes = (original.replace('1080901', '1080904'),
                   original.replace('1,50,25,901', '1,49,25,901'),
                   original.replace('LuaRandomInt(149)', 'LuaRandomInt(150)'),
                   original.replace('==16', '>=16'),
                   original.replace('25,903', '26,903'),
                   original + ';AddGoods(1080901,1)')
        for script in changes:
            with self.subTest(script=script):
                self.assertNotEqual(script, original)
                row = dict(self.original, other_effect=script)
                with self.assertRaises(ValueError):
                    self.build_fixture(row=row)

    def test_builder_rejects_original_use_limit_drift(self):
        for field, value in (('min_level', 79), ('max_level', 140), ('cooldown', 0),
                             ('batch_max', 2), ('active_open', 1)):
            with self.subTest(field=field):
                row = dict(self.original, **{field: value})
                with self.assertRaises(ValueError):
                    self.build_fixture(row=row)

    def test_builder_rejects_source_or_reward_binding_drift(self):
        for tid in (BOX, *MATERIALS):
            with self.subTest(item=tid):
                policies = copy.deepcopy(self.policies)
                for rows in policies.values():
                    rows[str(tid)]['binding'] = 0 if tid == BOX else 2
                with self.assertRaises(ValueError):
                    self.build_fixture(policies=policies)

    def test_builder_rejects_each_lifetime_or_count_limit_on_source_and_rewards(self):
        for tid in (BOX, *MATERIALS):
            for field in LIFETIME:
                with self.subTest(item=tid, field=field):
                    policies = copy.deepcopy(self.policies)
                    for rows in policies.values():
                        if field in rows[str(tid)]:
                            rows[str(tid)][field] = [1] if field in ('expire_cron', 'expire_cron2') else 1
                    with self.assertRaises(ValueError):
                        self.build_fixture(policies=policies)


class RedleafNativeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        builder = importlib.import_module('gift_shenbing_redleaf_rules')
        cls.rules = dict(items={}, unsupported={})
        builder.apply_rules(cls.rules)
        cls.catalog = MallCatalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = 100.
        self.index = 0

    def attach(self, *, level=80, chapter=None, chapter_level=0, soul=0):
        from native_gifts import Gifts
        from native_items import NormalItem
        from native_mall import Mall
        from native_purchase_store import PurchaseStore
        self.index += 1
        owner = NS(actor=ACTOR, save_path=self.root / f'case-{self.index}.json',
                   bag=NS(items={(2, 7): NormalItem(BOX, 5, 2, 7, flags=0)},
                          effect_handler=NS(powers={0: (280, 280), 1: (500, 500)},
                                            ready_at={}, clock=lambda: self.now)),
                   transfers=NS(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=level, model='00000001')

        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: 1795838400., **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = Mall(owner, 'phase29-redleaf', lambda *a, **kw: None,
                        catalog=self.catalog, role=role)
        gifts = Gifts(mall, role, 'phase29-redleaf', lambda *a, **kw: None,
                      catalog=self.rules, clock=lambda: self.now)
        proposed = copy.deepcopy(mall.store.state)
        if soul:
            proposed.wallets['shenbing_soul'] = soul
        if chapter is not None:
            proposed.shenbing['rows'][9] = dict(level=16, zhuhun=1,
                zhiliao={chapter: dict(level=chapter_level, timestamp=0)})
        mall.store._commit(proposed)
        return mall, gifts

    def assert_rejected_unchanged(self, mall, gifts, packet):
        from static.test_native_select_gifts import error
        before = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        bag = copy.deepcopy(mall.items.bag.items)
        gifts.randbelow = lambda n: self.fail('门槛拒绝不得抽取')
        self.assertLess(error(gifts.handle_request(0x3e80, packet)), 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.items.bag.items, bag)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_each_material_inherits_source_binding_two_at_level_eighty(self):
        from native_purchase_store import PurchaseStore
        from static.test_native_select_gifts import error, request
        for ticket, material in zip((0, 50, 100), MATERIALS):
            with self.subTest(material=material):
                mall, gifts = self.attach()
                gifts.randbelow = Mock(return_value=ticket)
                self.assertEqual(error(gifts.handle_request(0x3e80, request(indices=(), amounts=()))), 0)
                received, = [item for item in mall.store.state.items if item.template_id == material]
                self.assertEqual((received.count, received.flags), (1, 1))
                self.assertEqual(mall.store.state.wallets.get('shenbing_soul', 0), 0)
                restored = PurchaseStore(mall.store.path, ACTOR, self.catalog.policies,
                                         wall_clock=lambda: 1795838400.)
                self.assertCountEqual(restored.state.items, mall.store.state.items)

    def test_only_selected_chapter_at_exact_sixteen_converts_to_twenty_five_soul(self):
        from static.test_native_select_gifts import error, request
        for ticket, material, chapter in zip((49, 99, 148), MATERIALS, CHAPTERS):
            for chapter_level in (15, 16, 17):
                with self.subTest(chapter=chapter, level=chapter_level):
                    mall, gifts = self.attach(chapter=chapter, chapter_level=chapter_level)
                    before = copy.deepcopy(mall.store.state.shenbing)
                    gifts.randbelow = Mock(return_value=ticket)
                    self.assertEqual(error(gifts.handle_request(0x3e80, request(indices=(), amounts=()))), 0)
                    count = sum(item.count for item in mall.store.state.items if item.template_id == material)
                    self.assertEqual(count, 0 if chapter_level == 16 else 1)
                    self.assertEqual(mall.store.state.wallets.get('shenbing_soul', 0),
                                     25 if chapter_level == 16 else 0)
                    self.assertEqual(mall.store.state.shenbing, before)

    def test_full_other_chapter_does_not_convert_the_selected_material(self):
        from static.test_native_select_gifts import error, request
        mall, gifts = self.attach(chapter=902, chapter_level=16)
        gifts.randbelow = Mock(return_value=0)
        self.assertEqual(error(gifts.handle_request(0x3e80, request(indices=(), amounts=()))), 0)
        self.assertEqual(sum(item.count for item in mall.store.state.items if item.template_id == 1080901), 1)
        self.assertEqual(mall.store.state.wallets.get('shenbing_soul', 0), 0)

    def test_soul_conversion_accepts_exact_original_capacity(self):
        from native_purchase_store import PurchaseStore
        from static.test_native_select_gifts import error, request
        mall, gifts = self.attach(chapter=901, chapter_level=16, soul=9999975)
        gifts.randbelow = Mock(return_value=0)
        self.assertEqual(error(gifts.handle_request(0x3e80, request(indices=(), amounts=()))), 0)
        self.assertEqual(mall.store.state.wallets['shenbing_soul'], 10000000)
        self.assertFalse(any(item.template_id in MATERIALS for item in mall.store.state.items))
        self.assertEqual(sum(item.count for item in mall.store.state.items if item.template_id == BOX), 1)
        restored = PurchaseStore(mall.store.path, ACTOR, self.catalog.policies,
                                 wall_clock=lambda: 1795838400.)
        self.assertEqual(restored.state.wallets['shenbing_soul'], 10000000)

    def test_soul_conversion_one_over_cap_preserves_source_receipts_and_saved_state(self):
        from static.test_native_select_gifts import error, request
        mall, gifts = self.attach(chapter=903, chapter_level=16, soul=9999976)
        before = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        bag = copy.deepcopy(mall.items.bag.items)
        gifts.randbelow = Mock(return_value=148)
        self.assertLess(error(gifts.handle_request(0x3e80, request(indices=(), amounts=()))), 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.items.bag.items, bag)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_material_branch_can_open_at_full_soul_capacity(self):
        from static.test_native_select_gifts import error, request
        mall, gifts = self.attach(chapter=901, chapter_level=15, soul=10000000)
        gifts.randbelow = Mock(return_value=0)
        self.assertEqual(error(gifts.handle_request(0x3e80, request(indices=(), amounts=()))), 0)
        self.assertEqual(mall.store.state.wallets['shenbing_soul'], 10000000)
        material, = [item for item in mall.store.state.items if item.template_id == 1080901]
        self.assertEqual((material.count, material.flags), (1, 1))

    def test_level_seventy_nine_and_batch_two_are_rejected_before_drawing(self):
        from static.test_native_select_gifts import request
        for level, batch in ((79, 1), (80, 2)):
            with self.subTest(level=level, batch=batch):
                mall, gifts = self.attach(level=level)
                self.assert_rejected_unchanged(mall, gifts, request(batch=batch, indices=(), amounts=()))

    def test_two_hundred_millisecond_cooldown_is_enforced(self):
        from static.test_native_select_gifts import error, request
        mall, gifts = self.attach()
        gifts.randbelow = Mock(return_value=0)
        self.assertEqual(error(gifts.handle_request(0x3e80, request(indices=(), amounts=()))), 0)
        self.assertAlmostEqual(gifts.ready_at[BOX], 100.2)
        self.now = 100.199
        self.assert_rejected_unchanged(mall, gifts, request(tick=2, indices=(), amounts=()))
        self.now = 100.2
        gifts.randbelow = Mock(return_value=148)
        self.assertEqual(error(gifts.handle_request(0x3e80, request(tick=3, indices=(), amounts=()))), 0)


if __name__ == '__main__':
    unittest.main()
