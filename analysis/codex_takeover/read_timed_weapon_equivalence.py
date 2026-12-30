"""60件限时武器/背饰与原衣柜候选的只读比较，不启用映射。"""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as guard
import read_timed_equipment_resources as equipment
from read_timed_fashion_equivalence import capture
HERE=Path(__file__).resolve().parent
SCOPE=HERE/'static/items/timed_weapon_alias_candidates_20261112.json'
FASHION=HERE/'static/mall/fashion_resources/fashion_catalog.json'

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    candidates=json.loads(SCOPE.read_bytes())['items'];fashion=json.loads(FASHION.read_bytes())
    if len(candidates)!=60 or any(len(r['candidates'])!=1 for r in candidates.values()):raise ValueError('Original 60 name-candidate scope changed')
    wanted={int(k)for k in candidates}|{r['candidates'][0]['item_id']for r in candidates.values()}
    if not len(wanted)==120:raise ValueError('Original timed/canonical comparison bounds')
    for row in candidates.values():
        c=row['candidates'][0]
        if fashion['by_item'].get(str(c['item_id']))!=c['fashion_ids']:raise ValueError('Original wardrobe candidate changed')
    request=dict(item_ids=sorted(wanted));paths=[Path(__file__),HERE/'read_timed_fashion_equivalence.py',Path(guard.__file__),Path(equipment.__file__),SCOPE,FASHION,equipment.CATALOG]
    namespace=dict(guard.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    out=HERE/'static/items'/(args.session+'_timed_weapon_equivalence.json')
    if out.exists():raise FileExistsError('Owned fashion comparison already exists')
    result=types.FunctionType(guard.run.__code__,namespace)(args.session);result['schema']='owned-timed-weapon-equivalence-v1'
    with out.open('x',encoding='utf-8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(read_only=result['read_only'],stable=result['stable'],items=len(result['items']),bytes=result['bytes_read']),ensure_ascii=False))
