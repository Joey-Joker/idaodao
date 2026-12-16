"""只读交叉审查本轮 ASCII 空白补丁，不运行交易或二进制测试。"""
import ast
from collections import Counter
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import sys
from types import ModuleType
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
PREFIX = ROOT / 'static/mall/phase10_house_review_conditions_20261127'
FILES = ('mall_purchase_conditions.py',
         'static/mall/phase10_conditions_20261127.before.py',
         'static/mall/phase10_conditions_20261127.diff',
         'static/mall/phase10_conditions_20261127_test.py',
         'verify_mall_purchase_conditions_20261126.py',
         'native_mall_catalog.py', 'native_mall.py',
         'static/mall/catalog.json',
         'static/mall/purchase_audit_six_agents_store255_final_20261126.json')


class TraceContext(dict):
    def __init__(self, values):
        super().__init__(values)
        self.reads = []

    def get(self, key, default=None):
        self.reads.append(key)
        return super().get(key, default)


def main():
    raw = {name: (ROOT / name).read_bytes() for name in FILES}
    hashes_before = {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}
    current_source = raw[FILES[0]].decode('utf-8')
    prior_source = raw[FILES[1]].decode('utf-8')
    old_line = next(line for line in prior_source.splitlines() if line.startswith('_LEVEL_RETURN ='))
    new_line = old_line[:-1] + ', re.ASCII)'
    expected = prior_source.replace(old_line, new_line, 1).replace(
        r"text = re.sub(r'\s+', ' ', condition.strip())",
        r"text = re.sub(r'\s+', ' ', condition, flags=re.ASCII).strip(' ')", 1)
    assert current_source == expected, '当前生产差异超出指定两行'
    current_tree, prior_tree = ast.parse(current_source), ast.parse(prior_source)
    evaluator = lambda tree: next(node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == 'evaluate_condition')
    assert ast.dump(evaluator(current_tree)) == ast.dump(evaluator(prior_tree))
    previous = ModuleType('review_conditions_before')
    current = ModuleType('review_conditions_after')
    exec(compile(prior_source, FILES[1], 'exec'), previous.__dict__)
    exec(compile(current_source, FILES[0], 'exec'), current.__dict__)

    from static.mall.phase10_conditions_20261127_test import ConditionWhitespaceTests, OTHER_WHITESPACE
    from verify_mall_purchase_conditions_20261126 import PurchaseConditionTests
    from native_mall_catalog import MallCatalog, CatalogError
    loader = unittest.TestLoader()
    selected = [name for name in loader.getTestCaseNames(ConditionWhitespaceTests)
                if name != 'test_malformed_script_rejects_single_and_mixed_carts_without_temp_save_changes']
    suite = unittest.TestSuite(ConditionWhitespaceTests(name) for name in selected)
    suite.addTest(PurchaseConditionTests('test_vip_uses_exact_native_predicate_and_short_circuit'))
    test_ids = [test.id() for test in suite]
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    Path(str(PREFIX) + '.log').write_text(output.getvalue(), encoding='utf-8')
    assert result.wasSuccessful(), output.getvalue()

    targets = ConditionWhitespaceTests.targets
    conditions = tuple(dict.fromkeys(p['buy_condition'] for p in targets))
    seeds = (*conditions, '', 'return CheckActorMinLevel(0);', 'return CheckActorMinLevel( 140 );')
    characters = tuple(dict.fromkeys([*(chr(i) for i in range(256)), *OTHER_WHITESPACE]))
    corpus = set(seeds)
    for seed in seeds:
        for character in characters:
            corpus.update((character + seed, seed + character, seed.replace(' ', character, 1)))
        for suffix in (';return true', ' or true', ' -- x', '\x00'):
            corpus.add(seed + suffix)
    for character in characters:
        corpus.update((f'return CheckActorMinLevel({character}41)',
                       f'return CheckActorMinLevel(41{character})',
                       f'return CheckActorMinLevel(41){character};'))
    narrowed = []
    for text in corpus:
        old, new = previous.decode_condition(text), current.decode_condition(text)
        if new is not None:
            assert new == old, ('新增接受或规则变化', repr(text), old, new)
        elif old is not None:
            assert any(char in text for char in OTHER_WHITESPACE), repr(text)
            narrowed.append(text)

    contexts = [{}, {'native_vip_0': False}, {'native_vip_0': True}, {'native_vip_0': 1},
                {'seal_after_10_30': False}, {'seal_after_10_30': True}, {'seal_after_10_30': 1}]
    contexts += [dict(last_alliance_rank=rank, last_merit=merit)
                 for rank in (False, -1, 0, 1, 3, 4, 6, 7, 8)
                 for merit in (False, 119999, 120000)]
    contexts += [dict(native_vip_0=True, seal_after_10_30=True,
                      last_alliance_rank=4, last_merit=120000)]
    traces = 0
    for text in conditions:
        for level in (None, False, '146', 40, 41, 104, 105, 145, 146, 200):
            for values in contexts:
                old_context, new_context = TraceContext(values), TraceContext(values)
                old = previous.evaluate_condition(text, level=level, context=old_context)
                new = current.evaluate_condition(text, level=level, context=new_context)
                assert (old, old_context.reads) == (new, new_context.reads), (text, level, values)
                assert old_context == new_context == values
                traces += 1

    catalog = MallCatalog()
    off_sell_checks = []
    for product in targets:
        text = product['buy_condition']
        rule = current.decode_condition(text)
        assert rule == previous.decode_condition(text)
        assert product['off_sell'] == 1
        level = 104 if rule['kind'] == 'seal_and_maximum_level' else 200
        context = dict(native_vip_0=True, seal_after_10_30=True,
                       last_alliance_rank=(rule.get('minimum_rank_exclusive') or 0) + 1,
                       last_merit=120000)
        assert current.evaluate_condition(text, level=level, context=context) is None
        row = dict(commodity_id=product['id'], count=1, price=product['price'], price_type=product['currency_id'])
        try:
            catalog.quote(row, now=1795250000, level=level, purchase_context=context)
        except CatalogError as error:
            assert str(error) == 'off_sell', (product['id'], str(error))
        else:
            raise AssertionError(('原下架商品被报价', product['id']))
        off_sell_checks.append(product['id'])
    hashes_after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
    assert hashes_before == hashes_after, '审查输入发生并行漂移'
    report = dict(schema='phase10-house-review-conditions-v1',
        checked_at=datetime.now().astimezone().isoformat(), findings=[], result='no_material_findings',
        exact_two_line_patch=True, evaluator_ast_unchanged=True,
        read_only_tests=dict(tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                             skipped=len(result.skipped), test_ids=test_ids),
        differential_corpus=dict(cases=len(corpus), new_acceptances=0, old_acceptances_now_rejected=len(narrowed),
            narrowed_examples=[repr(text) for text in sorted(narrowed)[:8]],
            scope='定向有限字符/注入位置集，不宣称穷举全部脚本；范围不扩大的判断另由两行源码结构支持'),
        short_circuit_comparisons=traces,
        original_149=dict(count=len(targets), kinds=dict(Counter(current.classify_condition(p['buy_condition']) for p in targets)),
            missing_state=dict(Counter(str(current.evaluate_condition(p['buy_condition'], level=200)) for p in targets)),
            qualified_but_still_off_sell=len(off_sell_checks), product_ids=off_sell_checks),
        source_hashes_before=hashes_before, source_hashes_after=hashes_after, inputs_unchanged=True,
        production_writes=False, role_or_transaction_writes=False, pe_or_decrypted_image_read=False,
        full_suite_or_audit_run=False,
        command='E:/Python315/python.exe -B -X utf8 static/mall/phase10_house_review_conditions_20261127_check.py')
    Path(str(PREFIX) + '.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('result', 'findings', 'exact_two_line_patch',
        'evaluator_ast_unchanged', 'read_only_tests', 'differential_corpus', 'short_circuit_comparisons',
        'inputs_unchanged')}, ensure_ascii=False, indent=2))
    print(json.dumps(dict(original_149=report['original_149']['kinds'],
        missing_state=report['original_149']['missing_state'],
        qualified_but_still_off_sell=len(off_sell_checks)), ensure_ascii=False))


if __name__ == '__main__':
    main()
