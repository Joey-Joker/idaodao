"""Canonical exact FashionTable item-template -> native wardrobe ID mappings."""
from pathlib import Path
import sys,json,hashlib,collections
HERE=Path(__file__).resolve().parent
def build(path):
 path=Path(path);rows=[];expected=None;completed=None
 for line in path.read_text(encoding='utf8').splitlines():
  p=json.loads(line).get('payload',{})
  if p.get('kind')=='fashion_catalog_batch':rows.extend(p['rows'])
  elif p.get('kind')=='fashion_catalog_table':expected=p['count']
  elif p.get('kind')=='fashion_catalog_done':completed=p['count']
 if not rows:raise ValueError('No original fashion resource rows')
 if expected!=len(rows) or completed!=len(rows):raise ValueError('Incomplete original fashion resource capture')
 ids=[r['fashion_id'] for r in rows]
 if len(set(ids))!=len(ids):raise ValueError('Duplicate native fashion IDs')
 by_item=collections.defaultdict(list)
 for r in rows:
  if r['item_id']>0:by_item[str(r['item_id'])].append(r['fashion_id'])
 doc={'schema':'tianya-original-fashion-catalog','version':1,'source':str(path.resolve()),
      'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
      'evidence':'world+790 FashionTable vector78/80, stride130 confirmed BC5507/BC553D; fields4AB0FEC..4AB304A; EquipmentTable world+298, stride6E8, positions vector+2A8 (4B521C2); selected wardrobe set indexes (position-16) confirmed 22AFA20',
      'notes':['nFashionID and nItemID are distinct original identifier domains.',
               'Multiple fashion IDs for one item must be resolved from native policy, not selected arbitrarily.',
               'allowed_set_slots retains every original equipment position in 16..50, subtracting 16 for the 35-element wardrobe array; a null list is unresolved and must not be accepted.'],
      'by_item':dict(by_item),'fashions':{str(r['fashion_id']):r for r in rows}}
 (HERE/'fashion_catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
 selected={str(t):[doc['fashions'][str(i)] for i in by_item.get(str(t),[])] for t in range(8109958,8109963)}
 (HERE/'yingxue_fashion.json').write_text(json.dumps(selected,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps({'rows':len(rows),'item_templates':len(by_item),'ambiguous_items':sum(len(v)>1 for v in by_item.values()),'missing_equipment':sum(r.get('equipment_resource_found') is not True for r in rows),'invalid_positions':sum(r.get('equipment_positions') is None for r in rows),'selected':{k:[{'fashion_id':r['fashion_id'],'allowed_set_slots':r.get('allowed_set_slots')} for r in v] for k,v in selected.items()}},ensure_ascii=False))
if __name__=='__main__':build(sys.argv[1])
