"""Canonical resource-only NPC shop catalog; never invent live stock or prices."""
from pathlib import Path
import argparse,hashlib,json,xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
SHOPS=(3013,3014,3015,3023,3024,3025,3026)
CURRENCY_MAPPING={1:{'money_sync_index':0,'label':'银两','label_key':'QS_MONEY_YIN_LIANG'},
                  2:{'money_sync_index':1,'label':'碎银','label_key':'QS_MONEY_SHUI_YIN'},
                  3:{'money_sync_index':2,'label':'绑定点券','label_key':'QS_MONEY_BANGDING_DIANQUAN'}}

def build(events_path):
 events_path=Path(events_path).resolve();events=[json.loads(line).get('payload',{}) for line in events_path.read_text('utf8').splitlines()]
 errors=[event for event in events if event.get('kind')=='npc_shop_error']
 if errors:raise ValueError('failed runtime resource read: '+str(errors))
 tables=[e for e in events if e.get('kind')=='npc_shop_table'];done=[e for e in events if e.get('kind')=='npc_shop_done']
 if len(tables)!=1 or len(done)!=1 or tables[0]['stride']!=0x2a0:raise ValueError('incomplete or incompatible resource snapshot')
 rows=[row for event in events if event.get('kind')=='npc_shop_batch' for row in event['rows']]
 if len(rows)!=done[0]['filtered_count'] or tables[0]['total_count']!=done[0]['total_count']:raise ValueError('source row count mismatch')
 if len({row['shelf_id'] for row in rows})!=len(rows):raise ValueError('duplicate source shelf ID')
 item_path=HERE.parent/'mall/item_catalog.json';items=json.loads(item_path.read_text('utf8'))['items']
 enums=json.loads((HERE/'shop_cost_enums.json').read_text('utf8'))
 shop_path=HERE.parent/'mall/Data_Table_ShopTable_ShopTable.xml'
 root=ET.fromstring(shop_path.read_bytes().replace(b'[XlsProp]',b'XlsProp'))
 metadata={int(e.attrib['dwShopID']):dict(e.attrib) for e in root.iter('mShops') if 'dwShopID' in e.attrib}
 shelves={};shops={str(shop):{'shop_id':shop,'attributes':metadata[shop],'shelf_ids':[]} for shop in SHOPS}
 for row in rows:
  if str(row['item_id']) not in items:raise ValueError('unknown source item ID')
  if row['pack_num']<1 or len(row['costs'])!=3:raise ValueError('source package/cost shape')
  components=[]
  for cost in row['costs']:
   symbol=enums.get(str(cost['money_type']))
   if symbol is None:raise ValueError('unknown original ShopCostResType')
   components.append(dict(cost,money_type_symbol=symbol['symbol'],balance=CURRENCY_MAPPING.get(cost['money_type'])))
  conditions={k:row[k] for k in ('show_condition','buy_condition','time_limit_condition','confirm_condition')}
  blockers=[k for k,v in conditions.items() if v not in ('',0)]
  # Null is unknown, distinct from the original empty-string condition.
  item=items[str(row['item_id'])]
  shelf={'shelf_id':row['shelf_id'],'item_id':row['item_id'],'item_name':item['name'],'source_name':row['name'],
         'item_kind':item['kind'],'quantity_per_unit':row['pack_num'],'shop_ids':row['shop_ids'],
         'costs':components,'condition_blockers':blockers,'source':row}
  shelves[str(row['shelf_id'])]=shelf
  for shop in SHOPS:
   if shop in row['shop_ids']:shops[str(shop)]['shelf_ids'].append(row['shelf_id'])
 for shop in shops.values():
  shop['shelf_ids'].sort(key=lambda sid:(shelves[str(sid)]['source']['sort_order'],sid))
  shop['count']=len(shop['shelf_ids'])
 return {'schema':'tianya-original-npc-shop-catalog','version':1,
         'source':{'snapshot':str(events_path.relative_to(HERE)),'snapshot_sha256':hashlib.sha256(events_path.read_bytes()).hexdigest(),
                   'total_native_shelves':tables[0]['total_count'],'filtered_shelves':len(rows),'stride':0x2a0,
                   'shop_metadata_file':shop_path.name,'shop_metadata_sha256':hashlib.sha256(shop_path.read_bytes()).hexdigest(),
                   'item_catalog_sha256':hashlib.sha256(item_path.read_bytes()).hexdigest()},
         'currency_enums':enums,'currency_mapping':CURRENCY_MAPPING,'shops':shops,'shelves':shelves,
         'currency_mapping_evidence':'NpcShopPanel2B6CA29 type-1 ->32E5AD0/32E61A0 ->component8 balance10/18/20; cache2F94DB9 and label1E46C70/1E47210.',
         'limitations':['Only ShopCostResType1/2/3 are mapped to money_sync0/1/2. Slot2 is the existing bound-points wallet.',
                        'Source stock/refill flags and counts are retained verbatim. Native wire stockMode is not synthesized.',
                        'Resource base costs are original values; no inferred discounts, stock replenishment, suit pricing or condition execution.']}

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('events',type=Path);args=parser.parse_args()
 result=build(args.events)
 path=HERE/'npc_shop_catalog.json';path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps({'output':str(path),'source':result['source'],'counts':{k:v['count'] for k,v in result['shops'].items()},
                   'condition_blocked_shelves':[int(k) for k,v in result['shelves'].items() if v['condition_blockers']]},ensure_ascii=False))

if __name__=='__main__':main()
