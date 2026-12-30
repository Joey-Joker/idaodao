"""Rebuild self-choice catalog and bounded mall coverage from retained evidence."""
from pathlib import Path
import argparse, collections, hashlib, json, sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from select_gift_catalog import build_catalog

def read(path):return json.loads(path.read_text(encoding='utf8'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def coverage(rows,products,fixed,equal,select):
    direct={i['template_id'] for product in products for i in product['items']}
    reachable=set(direct);queue=list(direct)
    combined={**fixed,**equal,**select}
    while queue:
        key=str(queue.pop());rule=combined.get(key)
        if not rule:continue
        grants=rule.get('grants',[])+[g for choice in rule.get('random_choices',[]) for g in choice]
        grants += [g for choice in rule.get('choices',[]) for g in choice['grants']]
        for grant in grants:
            tid=grant['template_id']
            if tid not in reachable:reachable.add(tid);queue.append(tid)
    choices={k:r for k,r in rows.items() if r['other_effect'].strip().rstrip(';').strip()=='ItemUseSelectMultiReward()'}
    def scope(ids):
        found=[dict(id=r['id'],name=r['name'],supported=k in select) for k,r in choices.items() if r['id'] in ids]
        return dict(template_count=len(ids),choice_count=len(found),supported=sum(r['supported'] for r in found),items=found)
    return dict(boundary='All original mall rows including historical/off-sale products, not a claim of present purchasability. Reachability follows only enabled fixed/equal/select rules.',
                direct=scope(direct),reachable=scope(reachable),products=len(products))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--resources',type=Path)
    args=parser.parse_args()
    resource=args.resources or next(iter(sorted(HERE.glob('choice_bag_resources_*.json'),reverse=True)),None)
    if resource is None:raise ValueError('no retained choice resources')
    rowpath=HERE/'item_gift_rows.json';itempath=ROOT/'static/mall/item_catalog.json'
    snapshot=read(resource)
    if snapshot.get('source_sha256')!=digest(rowpath):raise ValueError('source item rows digest mismatch')
    rows=read(rowpath)['items'];items=read(itempath)['items']
    doc=build_catalog(rows,items,snapshot)
    doc['sources']=[dict(path=str(p.resolve()),sha256=digest(p)) for p in (resource,rowpath,itempath)]
    doc['counts']=dict(candidates=len(doc['items'])+len(doc['unsupported']),supported=len(doc['items']),
        unsupported=len(doc['unsupported']),reasons=dict(collections.Counter(r['reason'] for r in doc['unsupported'].values())))
    fixed=read(HERE/'fixed_gift_catalog.json')['items'];equal=read(HERE/'offline_equal_catalog.json')['rules']
    mall=read(ROOT/'static/mall/catalog.json')['products']
    report=coverage(rows,mall,fixed,equal,doc['items'])
    report.update(counts=doc['counts'],unsupported=doc['unsupported'],sources=doc['sources'])
    (HERE/'select_gift_catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    (HERE/'select_gift_coverage.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(counts=doc['counts'],direct={k:v for k,v in report['direct'].items() if k!='items'},
        reachable={k:v for k,v in report['reachable'].items() if k!='items'},target=doc['items'].get('45110005')),ensure_ascii=False))

if __name__=='__main__':main()
