"""Retained-data evidence for an explicitly offline similar-box policy.

No original RandomBox membership or probability is asserted. Writes only this
analysis report, never runtime catalogs, game memory, or player saves.
"""
import hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
resource=ROOT/'static/gifts/item_gift_rows.json'
rows=json.loads(resource.read_text(encoding='utf-8'))['items']
snapshot=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
events=[json.loads(line).get('payload',{}) for line in snapshot.read_text(encoding='utf-8').splitlines()]
bindings={r['id']:r['binding'] for e in events if e.get('kind')=='gift_item_binding_rows' for r in e['rows']}
items=json.loads((ROOT/'static/mall/item_catalog.json').read_text(encoding='utf-8'))['items']
fashion=json.loads((ROOT/'static/mall/fashion_resources/fashion_catalog.json').read_text(encoding='utf-8'))

def evidence(tid):
    row=rows[str(tid)]
    result={k:row[k] for k in ('id','name','min_level','max_level','sex','careers','use_num','condition','other_effect','explain')}
    result['source_binding']=bindings.get(tid)
    fixed=re.fullmatch(r'\s*AddGoods\((\d+),\s*(\d+)\)\s*;?\s*',row['other_effect'])
    if fixed:
        reward=int(fixed[1]);result['fixed_target']={'resource':items.get(str(reward)),
          'count':int(fixed[2]),'normal_binding':bindings.get(reward),
          'fashions':[fashion['fashions'][str(f)] for f in fashion['by_item'].get(str(reward),[])]}
    return result

pure=[r for r in rows.values() if re.fullmatch(r'\s*LuaActorUseRandomBox\(\d+\)\s*;?\s*',r['other_effect'])]
doc={'schema':'tianya-similar-random-family-analysis','version':1,
 'source':str(resource),'source_sha256':hashlib.sha256(resource.read_bytes()).hexdigest(),
 'binding_snapshot':str(snapshot),'binding_snapshot_sha256':hashlib.sha256(snapshot.read_bytes()).hexdigest(),
 'boundary':'Original RandomBox9974 membership/probabilities are absent. User-authorized offline equal-choice design must remain separate from these resource observations.',
 'pure_random_box_count':len(pure),
 'candidate_family':{'source':evidence(1001558),'children_mount_pair':[evidence(1001554),evidence(1001555)],
   'adjacent_non_mount_boxes':[evidence(1001556),evidence(1001557)],
   'inference':'Source name contains 羽 and nearby two mount targets are 羽惊雪/羽踏云; a similar two-mount offline rule is plausible but not an original-pool edge.',
   'counterevidence':'The same adjacent ID block also contains ordinary 流彩霓虹扣 and 高级流彩霓虹扣 boxes. Excluding them cannot be justified as original pool recovery.',
   'offline_design_option':'If root enables the approved similar-policy scope, explicitly define exactly one of 1001554/1001555 each 50%; call this a new offline two-mount rule, not original odds.'},
 'approved_precedent':{'source':evidence(2220165),'children':[evidence(2220166),evidence(2220167)],
   'note':'The parent established these two choices from explicit user approval; raw source description is also empty.'},
 'exclusions':[
   {'source_ids':[1001547,1001548,1001550,1001551],
    'reason':'Nearby random scripts describe dyeing, not mounts. ID adjacency cannot transfer mount rewards.'},
   {'source_ids':[2220162,2220163],
    'reason':'Nearby random boxes are 琅纹 categories; do not inherit 丹砂/朱华 mount pool.'},
   {'source_ids':[1801419],
    'reason':'陌上簪花礼 combines ItemGiftDropReward1010 and RandomBox30288; omitting one effect would lose guaranteed/additional rewards.'},
   {'source_ids':[1002335,1002336,1002345,1002371,1002422,1002710],
    'reason':'Near other mount pairs but original text specifies pages/money/mixed rewards or unknown surprise; not a similar two-mount family.'},
   {'source_ids':[2490960],
    'reason':'Original action is ItemUseSelectMultiReward with IDs1902157/1902158; choice box semantics must remain separate from random draws.'}
 ],
 'conclusion':'Only 1001558 is a close candidate matching the approved two-mount design in this bounded scan. No additional original two-mount pool was established.'}
out=Path(__file__).with_suffix('.json')
out.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
print('pure_random_boxes',len(pure));print(out)
