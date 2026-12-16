"""Read retained snapshots only; identify equipment-box evidence and gaps.

Does not modify gameplay catalogs or saves. Candidate counts are analysis,
not automatic eligibility to execute the original missing server Lua.
"""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from gift_catalog import parse_fixed

snapshot=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
events=[json.loads(x).get('payload',{}) for x in snapshot.read_text(encoding='utf-8').splitlines()]
bindings={r['id']:r['binding'] for e in events if e.get('kind')=='gift_item_binding_rows' for r in e['rows']}
rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_text(encoding='utf-8'))['items']
items=json.loads((ROOT/'static/mall/item_catalog.json').read_text(encoding='utf-8'))['items']
fashion=json.loads((ROOT/'static/mall/fashion_resources/fashion_catalog.json').read_text(encoding='utf-8'))
candidates=[];narrow=[];literal=0;forced=0
for row in rows.values():
    try:grants=parse_fixed(row['other_effect'])
    except ValueError:continue
    if not any(items.get(str(g['template_id']),{}).get('kind')=='equipment' for g in grants):continue
    literal+=1
    all_bound=all(g['bound'] is True or g['bound'] is None and bindings.get(row['id']) in (1,2) for g in grants)
    if all_bound:forced+=1
    common=(row['use_num']==1 and not any(row[k] for k in ('condition','other_batch_effect','client_effect',
      'skill','quest','preprocess','gift_drop_ctrl','reward_id','use_rewards','multi_select','choose_num',
      'cost_item','cost_item_id','cost_item_counts')) and row['sex']==[1,2,3] and row['careers']==[-1]
      and row['extra_type'] in (0,1) and (row['extra_type']==0 or row['extra_param'] in {g['template_id'] for g in grants}))
    if all_bound and common:
        candidates.append({'source_id':row['id'],'name':row['name'],'source_binding':bindings.get(row['id']),
          'script':row['other_effect'],'has_explicit_true_for_all':all(g['bound'] is True for g in grants),
          'grants':grants})
    if row['id'] in (2220166,2220167):
        narrow.append({'source_id':row['id'],'source_name':row['name'],'source_binding':bindings[row['id']],
          'script':row['other_effect'],'explain':row['explain'],'min_level':row['min_level'],
          'max_level':row['max_level'],'targets':[{'template_id':g['template_id'],'count':g['count'],
            'resource':items[str(g['template_id'])],'target_binding':None,
            'bound_override_from_source_explanation':True,
            'fashions':[fashion['fashions'][str(fid)] for fid in fashion['by_item'].get(str(g['template_id']),[])]} for g in grants]})
doc={'source':str(snapshot),'source_sha256':hashlib.sha256(snapshot.read_bytes()).hexdigest(),
 'scope':'retained files only; no runtime attach or save edits',
 'field_evidence':'static/mall/fashion_resources/item_fields.json: enumBinding offset152 (0x98), registration0x4b4e07d',
 'native_target_binding_available':False,
 'limitations':['Compact whole-equipment snapshot omitted enumBinding. Five purchased clothing rows have raw_words, not these mounts.',
 'Source-binding inheritance is the existing offline policy, not recovered AddGoods server execution.',
 'General candidate list requires per-effect/item-extension/time-limited behavior review; not an enabled runtime catalog.'],
 'counts':{'literal_equipment_boxes':literal,'all_bound_by_existing_policy':forced,
   'common_fixed_gates_and_all_bound':len(candidates),'all_rewards_explicit_true_after_common_gates':sum(r['has_explicit_true_for_all'] for r in candidates)},
 'narrow_source_explanation_supported':narrow,'analysis_candidates':candidates}
out=Path(__file__).with_suffix('.json')
out.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(doc['counts']));print(out)
