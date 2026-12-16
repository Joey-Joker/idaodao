"""分批只读词缀洗练及后续产物的原物品政策；每批480模板。"""
from pathlib import Path
import argparse, hashlib, json, types
import read_entry_buff_conditions as original
from read_langwen_exchange_policies import capture

HERE = Path(__file__).resolve().parent
SCOPE = HERE/'static/affix/affix_refine_scope_20261112.json'

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    parser.add_argument('--batch', required=True, type=int, choices=range(4))
    args = parser.parse_args()
    out = HERE/'static/affix'/(args.session+f'_refine_policies_batch{args.batch}.json')
    if out.exists():
        raise FileExistsError('Retained refine policy capture already exists')
    request = dict(item_ids=list(map(int, json.loads(SCOPE.read_bytes())['policy_batches'][args.batch])))
    paths = [Path(__file__), HERE/'read_langwen_exchange_policies.py', Path(original.__file__), SCOPE]
    namespace = dict(original.run.__globals__)
    namespace.update(load_request=lambda: request, capture=capture,
                     source_hashes=lambda request: {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    result = types.FunctionType(original.run.__code__, namespace)(args.session)
    result['schema'] = 'owned-affix-refine-item-policies-v1'
    result['batch'] = args.batch
    with out.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print('read_only', result['read_only'], 'policies', len(result['item_policies']),
          'missing', result['missing_items'], 'bytes', result['bytes_read'])
