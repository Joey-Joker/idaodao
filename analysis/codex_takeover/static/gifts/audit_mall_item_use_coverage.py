"""Bounded known-use coverage, not a claim that every material is usable."""
from collections import Counter
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from gift_catalog import load_catalog
from native_bag_expansion import catalog as bag_catalog

def main():
    rowpath=ROOT/'static/gifts/item_gift_rows.json'
    productpath=ROOT/'static/mall/catalog.json'
    itempath=ROOT/'static/mall/item_catalog.json'
    rows=json.loads(rowpath.read_text(encoding='utf8'))['items']
    products=json.loads(productpath.read_text(encoding='utf8'))['products']
    items=json.loads(itempath.read_text(encoding='utf8'))['items']
    gifts=load_catalog();bags=bag_catalog()
    direct={i['template_id']for p in products for i in p['items']}
    output=[]
    for tid in sorted(direct):
        key=str(tid);item=items.get(key,{});row=rows.get(key)
        result=dict(id=tid,name=item.get('name'),kind=item.get('kind'))
        if key in bags:
            b=bags[key];result.update(status='installed_bag'if b['supported']else'bag_rule_pending',capacity=b['capacity'])
            if not b['supported']:result['reason']=b['reason']
        elif key in gifts['items']:
            r=gifts['items'][key];result.update(status='box_supported',mode=r.get('mode','native_fixed'),min_level=r['min_level'])
        elif row is not None and any(row.get(f)for f in ('other_effect','skill','quest','reward_id','use_rewards','gift_drop_ctrl','preprocess','client_effect','extra_type')):
            result.update(status='other_gameplay_handler_or_pending',script=row['other_effect'],
                          gift_rejection=gifts['unsupported'].get(key,{}).get('reason'))
        else:
            result['status']='no_supported_box_action_in_this_audit'
        output.append(result)
    doc=dict(schema='tianya-mall-known-item-use-coverage-v1',counts=dict(Counter(r['status']for r in output)),
        product_rows=len(products),direct_templates=len(direct),items=output,
        sources=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in(rowpath,productpath,itempath)],
        boundaries=[
            'Original mall rows include historical and off-sale products; no claim all products can currently be bought.',
            'Only gift and installed-bag handlers are audited here. Equipment, materials, fashion, identity tools and other consumers have separate handlers.',
            'A material without a box-use action is not classified as a defect.',
            'other_gameplay_handler_or_pending is a review candidate, not proof that right-click is broken.',
            'No source save or game state was edited by this audit.'
        ])
    dest=ROOT/'static/gifts/mall_known_item_use_coverage.json'
    dest.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in doc.items()if k not in('items','sources')},ensure_ascii=False))
if __name__=='__main__':main()
