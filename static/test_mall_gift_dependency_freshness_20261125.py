"""隔离核查生产礼包 resolver、实际读取的依赖和原始哈希校验。"""
from contextlib import ExitStack
from functools import wraps
import hashlib
import importlib
import json
from pathlib import Path
import sys
import tempfile
import time
import traceback
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

STAGES = {
    'gift_offline_rules': 'apply_offline_rules',
    'gift_guaranteed_rules': 'apply_guaranteed_rules',
    'gift_career_rules': 'apply_career_rules',
    'gift_simple_rules': 'apply_simple_rules',
    'gift_fitting_rules': 'apply_fitting_rules',
    'gift_gender_rules': 'apply_gender_rules',
    'gift_equipment_rules': 'apply_equipment_rules',
    'gift_weighted_rules': 'apply_weighted_rules',
    'gift_pity_rules': 'apply_pity_rules',
    'gift_generic_rules': 'apply_rules',
    'gift_cached_random_rules': 'apply_cached_rules',
    'gift_welfare_rules': 'apply_welfare_rules',
    'gift_daily_rules': 'apply_daily_rules',
    'gift_reusable_rules': 'apply_reusable_rules',
    'gift_nonrepeat_rules': 'apply_nonrepeat_rules',
    'gift_xinfa_trade_rules': 'apply_xinfa_trade_rules',
}


def collect_audit():
    modules = {name: importlib.import_module(name) for name in STAGES}
    for name in ('gift_catalog', 'gift_decoded_cached_rules', 'gift_reward_roots',
                 'native_gifts', 'select_gift_catalog'):
        modules[name] = importlib.import_module(name)
    decoded = modules['gift_decoded_cached_rules']
    cached = modules['gift_cached_random_rules']
    roots = modules['gift_reward_roots']
    fitting = modules['gift_fitting_rules']
    fixed = json.loads((ROOT/'static/gifts/fixed_gift_catalog.json').read_bytes())
    resolvers, stages, dependencies = [], [], {}
    readers = set(modules) | {'mall_promotions'}
    original_bytes, original_text = Path.read_bytes, Path.read_text

    def record(path, caller, raw):
        module = caller.f_globals['__name__']
        if module not in readers:
            return
        name = Path(path).resolve().relative_to(ROOT).as_posix()
        entry = dependencies.setdefault(name, dict(readers=set(), digests=set()))
        entry['readers'].add(module+'.'+caller.f_code.co_name)
        entry['digests'].add(hashlib.sha256(raw).hexdigest())

    def read_bytes(path):
        raw = original_bytes(path)
        record(path, sys._getframe(1), raw)
        return raw

    def read_text(path, *args, **kwargs):
        result = original_text(path, *args, **kwargs)
        record(path, sys._getframe(1), original_bytes(path))
        return result

    def observe(name, function):
        @wraps(function)
        def call(doc):
            entry = dict(resolver=name, before_items=len(doc['items']))
            stages.append(entry)
            try:
                result = function(doc)
            except Exception as error:
                entry.update(status='failed', exception=type(error).__name__, message=str(error))
                raise
            entry.update(status='passed', after_items=len(doc['items']))
            return result
        return call

    fresh = (modules['gift_generic_rules'].rules, modules['gift_weighted_rules'].load_treasure_rules,
             modules['gift_nonrepeat_rules'].load_rules, modules['gift_xinfa_trade_rules'].trade_rules,
             fitting.rules, modules['native_gifts'].runtime_catalog)
    checks = [
        ('gift_decoded_cached_rules.load_pools', decoded.load_pools),
        ('gift_decoded_cached_rules.load_shenjian_pool', decoded.load_shenjian_pool),
        ('gift_decoded_cached_rules.load_first_purchase_pool', decoded.load_first_purchase_pool),
        ('gift_reward_roots.consumer_rewards', roots.consumer_rewards),
        ('gift_fitting_rules.rules', lambda: fitting.rules(fixed['source_sha256'])),
        ('gift_generic_rules.rules', modules['gift_generic_rules'].rules),
        ('gift_weighted_rules.load_treasure_rules', modules['gift_weighted_rules'].load_treasure_rules),
        ('gift_nonrepeat_rules.load_rules', modules['gift_nonrepeat_rules'].load_rules),
        ('gift_xinfa_trade_rules.trade_rules', modules['gift_xinfa_trade_rules'].trade_rules),
        ('select_gift_catalog.load_catalog', modules['select_gift_catalog'].load_catalog),
        ('gift_career_rules.apply_career_rules',
         lambda: modules['gift_career_rules'].apply_career_rules(dict(items={}, unsupported={}))),
        ('gift_catalog.load_catalog', modules['gift_catalog'].load_catalog),
        ('native_gifts.runtime_catalog', modules['native_gifts'].runtime_catalog),
    ]
    with ExitStack() as stack:
        stack.enter_context(patch.object(Path, 'read_bytes', read_bytes))
        stack.enter_context(patch.object(Path, 'read_text', read_text))
        for name, attribute in STAGES.items():
            module = modules[name]
            stack.enter_context(patch.object(module, attribute, observe(name+'.'+attribute, getattr(module, attribute))))
        for name, resolve in checks:
            for function in fresh:
                function.cache_clear()
            entry = dict(resolver=name)
            begin = time.monotonic()
            try:
                value = resolve()
            except Exception as error:
                entry.update(status='failed', exception=type(error).__name__, message=str(error),
                             traceback=traceback.format_exc())
            else:
                entry['status'] = 'passed'
                if isinstance(value, dict):
                    entry['result_keys'] = len(value)
                    if 'items' in value:
                        entry['item_count'] = len(value['items'])
                    if 'unsupported' in value:
                        entry['unsupported_count'] = len(value['unsupported'])
            entry['seconds'] = round(time.monotonic()-begin, 3)
            resolvers.append(entry)

    locks = []

    def file_lock(owner, path, expected, enforcement='runtime'):
        actual = hashlib.sha256(original_bytes(path)).hexdigest()
        locks.append(dict(owner=owner, path=Path(path).resolve().relative_to(ROOT).as_posix(),
                          expected_sha256=expected, actual_sha256=actual, matches=actual == expected,
                          enforcement=enforcement))

    for path, expected, owner in (
        (decoded.SOURCE, decoded.SOURCE_SHA256, 'gift_decoded_cached_rules.load_pools'),
        (decoded.SHENJIAN_SOURCE, decoded.SHENJIAN_SHA256, 'gift_decoded_cached_rules.load_shenjian_pool'),
        (decoded.FIRST_PURCHASE_SOURCE, decoded.FIRST_PURCHASE_SHA256, 'gift_decoded_cached_rules.load_first_purchase_pool'),
        (roots.SOURCE, roots.SOURCE_SHA256, 'gift_reward_roots.consumer_rewards'),
        (cached.FIRST_PURCHASE_POLICY_SOURCE, cached.FIRST_PURCHASE_POLICY_SHA256, 'gift_cached_random_rules.apply_cached_rules'),
        (ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl', fixed['source_sha256'], 'gift_fitting_rules.rules'),
    ):
        file_lock(owner, path, expected)
    career = json.loads(original_bytes(ROOT/'static/gifts/timed_career_gift_catalog_20261112.json'))
    for name, expected in career['sources'].items():
        file_lock('gift_career_rules.apply_career_rules', ROOT/name, expected)
    promotions = json.loads(original_bytes(ROOT/'static/mall/commodity_promotions_20261112.json'))
    file_lock('mall_promotions.load_promotions', ROOT/'static/mall/catalog.json', promotions['catalog_sha256'])
    guaranteed = json.loads(original_bytes(ROOT/'static/gifts/guaranteed_gift_catalog.json'))
    for source in guaranteed['sources']:
        file_lock('gift_guaranteed_rules.apply_guaranteed_rules', Path(source['path']), source['sha256'], 'provenance_only')
    policies = json.loads(original_bytes(fitting.CAPTURE))['item_policies']
    raw_mismatches = [key for key, policy in policies.items()
                      if hashlib.sha256(bytes.fromhex(policy['raw_hex'])).hexdigest() != policy['raw_sha256']]
    direct = [dict(path=name, readers=sorted(entry['readers']), observed_sha256=sorted(entry['digests']),
                   stable_during_probe=len(entry['digests']) == 1)
              for name, entry in sorted(dependencies.items())]
    failures = [entry for entry in [*resolvers, *stages] if entry['status'] == 'failed']
    return dict(schema='mall-gift-dependency-freshness-v1', audit_date='2026-11-25',
                scope='礼包生产resolver、gift规则合并入口及其实际读取的直接依赖；不扫描全库。',
                resolvers=resolvers, rule_stages=stages, direct_dependencies=direct, hash_locks=locks,
                fitting_raw_policies=dict(checked=len(policies), mismatched_ids=raw_mismatches),
                confirmed_runtime_failures=failures, production_changes=[], audit_hash_updates=[],
                parent_changes_required=[], old_current_comparison=None,
                comparison_note='仅在真实生产resolver出现哈希异常后才比较旧版与当前源码；本次未触发异常，不更新哈希。')


class GiftDependencyFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = collect_audit()

    def test_real_resolvers_and_every_gift_stage(self):
        self.assertEqual(self.audit['confirmed_runtime_failures'], [])
        passed = {entry['resolver'] for entry in self.audit['rule_stages'] if entry['status'] == 'passed'}
        self.assertEqual(passed, {name+'.'+attribute for name, attribute in STAGES.items()})
        self.assertEqual(len(self.audit['resolvers']), 13)

    def test_declared_file_and_raw_policy_digests(self):
        for entry in self.audit['hash_locks']:
            with self.subTest(path=entry['path'], owner=entry['owner']):
                self.assertTrue(entry['matches'], entry)
        self.assertEqual(self.audit['fitting_raw_policies']['mismatched_ids'], [])
        self.assertGreater(self.audit['fitting_raw_policies']['checked'], 0)

    def test_direct_dependencies_stayed_stable(self):
        self.assertTrue(self.audit['direct_dependencies'])
        for entry in self.audit['direct_dependencies']:
            with self.subTest(path=entry['path']):
                self.assertTrue(entry['stable_during_probe'], entry)

    def test_hash_guards_still_reject_mismatches(self):
        import gift_career_rules as career
        import gift_decoded_cached_rules as decoded
        import gift_fitting_rules as fitting
        import gift_reward_roots as roots

        for attribute, resolver in (('SOURCE_SHA256', decoded.load_pools),
                                    ('SHENJIAN_SHA256', decoded.load_shenjian_pool),
                                    ('FIRST_PURCHASE_SHA256', decoded.load_first_purchase_pool)):
            with self.subTest(resolver=resolver.__name__), patch.object(decoded, attribute, '0'*64):
                with self.assertRaisesRegex(ValueError, 'evidence changed'):
                    resolver()
        with patch.object(roots, 'SOURCE_SHA256', '0'*64):
            with self.assertRaisesRegex(ValueError, 'evidence changed'):
                roots.consumer_rewards()
        with self.assertRaisesRegex(ValueError, '神池礼包原物品快照不一致'):
            fitting.rules('0'*64)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'static/gifts').mkdir(parents=True)
            doc = dict(schema='tianya-career-gifts', version=1, items={})
            (root/'static/gifts/career_gift_catalog.json').write_text(json.dumps(doc), encoding='utf8')
            doc['sources'] = {'probe_source.json': '0'*64}
            (root/'probe_source.json').write_text('{}', encoding='utf8')
            (root/'static/gifts/timed_career_gift_catalog_20261112.json').write_text(json.dumps(doc), encoding='utf8')
            with patch.object(career, 'ROOT', root):
                with self.assertRaisesRegex(ValueError, 'Timed career gift resource changed: probe_source.json'):
                    career.apply_career_rules(dict(items={}, unsupported={}))


if __name__ == '__main__':
    unittest.main()
