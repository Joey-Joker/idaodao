"""Join all original fish products to retained normal rows and binding enums."""
from pathlib import Path
import hashlib,json,os,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from identity_fishing_catalog import Catalog
SOURCE=HERE.parent/'feature_resources/runtime_20261030_150404/items.jsonl'

def main():
    cat=Catalog();fish=cat.rows('Data.Table.Fish.FishTable','nFishId');wanted={int(r['nItemId'])for r in fish.values()};bindings={}
    with SOURCE.open(encoding='utf-8')as stream:
        for line in stream:
            r=json.loads(line).get('payload',{})
            if r.get('kind')!='gift_item_binding_rows':continue
            for row in r['rows']:
                tid=row['id']
                if tid not in wanted:continue
                if tid in bindings and bindings[tid]!=row['binding']:raise ValueError('Conflicting original fish binding')
                bindings[tid]=row['binding']
    if set(bindings)!=wanted:raise ValueError('Incomplete original fish binding coverage')
    mall_path=HERE.parent/'mall/item_catalog.json';mall=json.loads(mall_path.read_text(encoding='utf-8'))['items'];rows={}
    for tid in sorted(wanted):
        source=mall[str(tid)]
        if source['kind']!='normal'or source['source_table']!=0x230 or bindings[tid]not in(0,1,2):raise ValueError('Unsupported original fish product')
        rows[str(tid)]=dict(source,binding=bindings[tid],acquisition_flags=int(bindings[tid]==2))
    doc=dict(schema='original-fishing-products',version=1,items=rows,
             binding_source=dict(file=str(SOURCE.relative_to(HERE.parent)),sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),kind='gift_item_binding_rows'),
             item_source=dict(file=str(mall_path.relative_to(HERE.parent)),sha256=hashlib.sha256(mall_path.read_bytes()).hexdigest()),
             native='Original BIND_NONE0/BIND_USE1/BIND_GET2 enum4B5DB98..4B5DC02; GET-bound acquisitions set instance bit1; iWeight is independent normal+14.')
    path=HERE/'fishing_products_catalog.json';tmp=path.with_suffix('.json.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,path)
    print(json.dumps(dict(products=len(rows),get_bound=sum(r['binding']==2 for r in rows.values()),unbound=sum(r['binding']==0 for r in rows.values()))))
if __name__=='__main__':main()
