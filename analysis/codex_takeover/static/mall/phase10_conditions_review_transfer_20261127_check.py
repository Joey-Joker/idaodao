"""只读比较转职方向表达式、历史屏障和目标丹药表；不调用提交。"""
import ast
from datetime import datetime
import difflib
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
PREFIX = ROOT / 'static/mall/phase10_conditions_review_transfer_20261127'
FILES = (
    'career_transfer_store.py', 'career_transfer_rules.py',
    'static/mall/career_transfer_original_tables_20261119.json',
    'static/mall/phase10_career_transfer_20261127.patch',
    'static/mall/phase10_career_transfer_20261127_store.before.py',
)


def main():
    raw = {name: (ROOT / name).read_bytes() for name in FILES}
    before = {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}
    texts = {name: data.decode('utf-8-sig').replace('\r\n', '\n')
             for name, data in raw.items()}
    expected_patch = ''.join(difflib.unified_diff(
        texts[FILES[4]].splitlines(True), texts[FILES[0]].splitlines(True),
        fromfile='career_transfer_store.py.before', tofile='career_transfer_store.py'))
    assert expected_patch == texts[FILES[3]], '当前store与指定patch/前置快照不一致'
    store_tree = ast.parse(texts[FILES[0]])
    rules_tree = ast.parse(texts[FILES[1]])
    store_fn = next(n for n in store_tree.body
                    if isinstance(n, ast.FunctionDef) and n.name == 'prepare_and_commit')
    rules_fn = next(n for n in rules_tree.body
                    if isinstance(n, ast.FunctionDef) and n.name == 'confirmation_issue')
    store_nodes, rule_nodes = list(ast.walk(store_fn)), list(ast.walk(rules_fn))

    def assignment(nodes, name):
        return next(n for n in nodes if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))

    def expression(node):
        return compile(ast.Expression(node), '<source-review>', 'eval')

    store_returning_node = assignment(store_nodes, 'returning')
    rule_origin_node = assignment(rule_nodes, 'origin')
    rule_returning_node = assignment(rule_nodes, 'returning')
    store_returning = expression(store_returning_node.value)
    rule_origin = expression(rule_origin_node.value)
    rule_returning = expression(rule_returning_node.value)
    store_guard_node = next(n for n in store_nodes if isinstance(n, ast.If)
        and ast.unparse(n.test).startswith("prior and (prior['pending']"))
    rule_guard_node = next(n for n in rule_nodes if isinstance(n, ast.If)
        and ast.unparse(n.test).startswith("prior and (prior['pending']"))
    store_guard = expression(store_guard_node.test)
    rule_guard = expression(rule_guard_node.test)
    pill_guard_node = next(n for n in store_nodes if isinstance(n, ast.If)
        and ast.unparse(n.test).startswith('pill.template_id !='))
    pill_guard = expression(pill_guard_node.test)
    tables = json.loads(raw[FILES[2]])['basic']['rows'][0]
    careers = tables['TargetCareersArray']
    forward = dict(zip(careers, tables['ForwardItemIdsArray'], strict=True))
    backward = dict(zip(careers, tables['BackwardItemIdsArray'], strict=True))
    globals_ = {'__builtins__': {'bool': bool}}
    directions = pills = guards = 0
    for current in careers:
        role = dict(career=current)
        histories = [{}] + [dict(before=dict(career=origin),
            after=dict(career=current), pending=False, returning=returned)
            for origin in careers if origin != current for returned in (False, True)]
        for target in careers:
            if target == current:
                continue
            for prior in histories:
                scope = dict(prior=prior, role=role, before=dict(career=current),
                             target=target, target_career=target)
                from_store = eval(store_returning, globals_, scope)
                scope['origin'] = eval(rule_origin, globals_, scope)
                from_rules = eval(rule_returning, globals_, scope)
                assert from_store == from_rules, (current, target, prior)
                directions += 1
                scope.update(returning=from_store, forward=forward[target], backward=backward[target])
                for template in (forward[target], backward[target]):
                    scope['pill'] = SimpleNamespace(template_id=template)
                    store_accepts = not eval(pill_guard, globals_, scope)
                    rules_accepts = template == (backward[target] if from_rules else forward[target])
                    assert store_accepts == rules_accepts, (current, target, prior, template)
                    pills += 1
            for after in careers:
                for pending in (False, True):
                    prior = dict(after=dict(career=after), pending=pending)
                    scope = dict(prior=prior, role=role, before=dict(career=current))
                    assert bool(eval(store_guard, globals_, scope)) == bool(
                        eval(rule_guard, globals_, scope)), (current, after, pending)
                    guards += 1
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
    assert before == after, '审查输入在窗口内变化'
    result = dict(schema='phase10-conditions-transfer-cross-review-v1',
        checked_at=datetime.now().astimezone().isoformat(),
        command='E:/Python315/python.exe -B -X utf8 static/mall/phase10_conditions_review_transfer_20261127_check.py',
        result='no_material_findings', findings=[], patch_matches_snapshot_and_current=True,
        direction_combinations=directions, pill_combinations=pills, history_guard_combinations=guards,
        target_careers=careers, forward_by_target=forward, backward_by_target=backward,
        source_lines=dict(store_returning=store_returning_node.lineno,
            rules_origin=rule_origin_node.lineno, rules_returning=rule_returning_node.lineno,
            store_pill_guard=pill_guard_node.lineno, store_history_guard=store_guard_node.lineno,
            rules_history_guard=rule_guard_node.lineno),
        source_hashes_before=before, source_hashes_after=after, inputs_unchanged=True,
        production_writes=False, transaction_calls=False, full_suite_run=False,
        scope='仅本轮方向/目标丹药diff；内存中求值从AST提取的原表达式，不调用prepare_and_commit')
    Path(str(PREFIX) + '.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
