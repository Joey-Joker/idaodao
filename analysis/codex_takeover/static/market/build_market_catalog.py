from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
SOURCE=ROOT/'static/feature_resources/runtime_20261030_162425/items.jsonl'
events=[json.loads(l).get('payload',{}) for l in SOURCE.read_text(encoding='utf-8').splitlines()]
done=[e for e in events if e.get('kind')=='npc_shop_done'];tables=[e for e in events if e.get('kind')=='npc_shop_table']
rows=[r for e in events if e.get('kind')=='npc_shop_batch' for r in e['rows']]
if len(done)!=1 or len(tables)!=1 or len(rows)!=done[0]['filtered_count'] or any(e.get('kind')=='npc_shop_error' for e in events):raise ValueError('incomplete market snapshot')
if tables[0]['stride']!=0x2a0 or len({r['shelf_id'] for r in rows})!=len(rows):raise ValueError('market source identity')
meta=json.loads((HERE/'market_shop_metadata.json').read_text(encoding='utf-8'))
items=json.loads((ROOT/'static/mall/item_catalog.json').read_text(encoding='utf-8'))['items']
shops={k:{'shop_id':int(k),'attributes':v,'shelf_ids':[]} for k,v in meta['shops'].items()}
shelves={}
for r in rows:
    item=items.get(str(r['item_id']))
    blockers=[k for k in ('show_condition','buy_condition','time_limit_condition','confirm_condition') if r[k] not in ('',0)]
    shelves[str(r['shelf_id'])]={'shelf_id':r['shelf_id'],'item_id':r['item_id'],'item_name':item['name'] if item else None,
        'quantity_per_unit':r['pack_num'],'shop_ids':r['shop_ids'],'costs':r['costs'],'source':r,'condition_blockers':blockers}
    for shop in r['shop_ids']:
        if str(shop) in shops:shops[str(shop)]['shelf_ids'].append(r['shelf_id'])
for shop in shops.values():shop['shelf_ids'].sort(key=lambda sid:(shelves[str(sid)]['source']['sort_order'],sid))
doc={'schema':'tianya-original-market','version':1,'source':{'snapshot':str(SOURCE),'sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
     'metadata_sha256':meta['source_sha256'],'total_shelves':tables[0]['total_count'],'selected_shelves':len(rows)},'shops':shops,'shelves':shelves}
(HERE/'market_catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
print('market catalog:',len(shops),'shops,',len(shelves),'shelves')
