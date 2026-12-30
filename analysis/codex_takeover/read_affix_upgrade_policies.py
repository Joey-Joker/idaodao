"""只读原词缀升级472个后续模板的绑定、时效、使用配额策略。"""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as original
from read_langwen_exchange_policies import capture

HERE=Path(__file__).resolve().parent
CLOSURE=HERE/'static/affix/affix_upgrade_closure_20261112.json'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    out=HERE/'static/affix'/(args.session+'_upgrade_item_policies.json')
    if out.exists():raise FileExistsError('Retained upgrade policy capture already exists')
    request=dict(item_ids=list(map(int,json.loads(CLOSURE.read_bytes())['extra_ids'])))
    paths=[Path(__file__),HERE/'read_langwen_exchange_policies.py',Path(original.__file__),CLOSURE]
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    result=types.FunctionType(original.run.__code__,namespace)(args.session);result['schema']='owned-affix-upgrade-item-policies-v1'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print('read_only',result['read_only'],'policies',len(result['item_policies']),'missing',result['missing_items'],'bytes',result['bytes_read'])
