"""独立核对旧、新规范化输出；只提取函数，不启动服务或导入游戏运行时。"""
from pathlib import Path
import ast
import hashlib
import itertools
import json
import math
import random

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BEFORE = HERE.parent / 'native_player_combat_transfer.before.py'
AFTER = ROOT / 'native_player_combat_transfer.py'


def load(path):
    tree = ast.parse(path.read_text(encoding='utf8'))
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_plain')
    namespace = {'math': math}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['_plain']


def main():
    output = HERE / 'result.json'
    if output.exists():
        raise FileExistsError('保留已有验证结果')
    source_before = AFTER.read_bytes()
    old, new = load(BEFORE), load(AFTER)
    rng = random.Random(20261117)
    alphabet = "a1,'\"\\()\n"
    keys = set(range(-1000, 1001))
    keys.update((-10**100, 10**100, 10**100 + 1))
    keys.update(''.join(chars) for n in range(5) for chars in itertools.product(alphabet, repeat=n))
    keys.update(('真武', '\x00', '\x7f', '\ud800', '\U0001f600', 'a\r\t\b', '\u2028', '\u200d'))
    keys.update(''.join(chr(rng.randrange(0x110000)) for _ in range(rng.randrange(12))) for _ in range(1000))
    key_list = list(keys)
    # 同类型键在实际字典中唯一；每个前缀均必须终止在旧三元组的值开始处。
    triples = [(type(k).__name__, k, (i, {'nested': [1, True, None, b'abc']})) for i, k in enumerate(key_list)]
    prefixes = [repr(item[:2])[:-1] + ', ' for item in triples]
    assert len(set(prefixes)) == len(prefixes)
    assert all(repr(item).startswith(prefix) for item, prefix in zip(triples, prefixes))
    ordered = sorted(prefixes)
    assert all(not right.startswith(left) for left, right in zip(ordered, ordered[1:]))
    assert sorted(triples, key=repr) == sorted(triples, key=lambda item: repr(item[:2])[:-1] + ', ')
    assert old(dict((k, v) for _, k, v in triples)) == new(dict((k, v) for _, k, v in triples))
    scalars = [None, True, False, -11, 0, 100, .5, -0., 1e300, b'\xff\x00', '文字', "'\\\""]

    def value(depth):
        if depth == 0 or rng.randrange(4) == 0:
            return rng.choice(scalars)
        kind = rng.randrange(3)
        if kind == 0:
            return {k: value(depth-1) for k in rng.sample(key_list, rng.randrange(10))}
        values = [value(depth-1) for _ in range(rng.randrange(10))]
        return values if kind == 1 else tuple(values)

    count = 600
    for _ in range(count):
        item = value(4)
        left, right = old(item), new(item)
        assert left == right and repr(left) == repr(right)
        assert hashlib.sha256(repr(left).encode('utf8')).digest() == hashlib.sha256(repr(right).encode('utf8')).digest()

    class IntChild(int):
        pass
    class StrChild(str):
        pass
    invalid = [float('nan'), float('inf'), float('-inf'), object(), {True: 1}, {1.: 1}, {None: 1},
               {b'a': 1}, {('a',): 1}, {IntChild(1): 1}, {StrChild('a'): 1}, IntChild(1), StrChild('a'),
               {1: {'deep': [float('nan')]}}, {1: {'deep': [object()]}}, {1: set()}, 1j]
    errors = []
    for item in invalid:
        outcomes = []
        for fn in old, new:
            try:
                fn(item)
            except Exception as exc:
                outcomes.append((type(exc).__name__, str(exc)))
            else:
                raise AssertionError('非法值被接受')
        assert outcomes[0] == outcomes[1]
        errors.append(outcomes[0])
    mutable = {'root': {'nested': ['original']}}
    before_mutation = hashlib.sha256(repr(new(mutable)).encode('utf8')).hexdigest()
    mutable['root']['nested'][0] = 'changed'
    after_mutation = hashlib.sha256(repr(new(mutable)).encode('utf8')).hexdigest()
    assert before_mutation != after_mutation
    assert source_before == AFTER.read_bytes(), '验证期间生产来源改变'
    result = dict(successful=True, key_count=len(keys), random_nested_values=count,
                  invalid_cases=len(invalid), invalid_errors=errors, mutation_changes_signature=True,
                  original_sha256=hashlib.sha256(BEFORE.read_bytes()).hexdigest(),
                  candidate_sha256=hashlib.sha256(AFTER.read_bytes()).hexdigest(),
                  scope='AST提取实际旧/新_plain；纯函数等价和非法边界，无Coordinator/客户端性能结论')
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({k: result[k] for k in ('successful', 'key_count', 'random_nested_values', 'invalid_cases')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
