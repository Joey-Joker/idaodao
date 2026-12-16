"""仅从七期神池原奖励递归提取纯AddGoods礼包的装备目标。"""
from pathlib import Path
import hashlib,json,sys

OUT=Path(__file__).resolve().parent
HERE=OUT.parents[1]
sys.path.insert(0,str(HERE))
from gift_catalog import parse_fixed

def build(include_shop=False):
    files=(OUT/'runtime_catalog.json',HERE/'static/gifts/item_gift_rows.json',HERE/'static/mall/item_catalog.json')
    lottery=json.loads(files[0].read_text(encoding='utf8'))
    rows=json.loads(files[1].read_text(encoding='utf8'))['items']
    items=json.loads(files[2].read_text(encoding='utf8'))['items']
    roots={item for reward in lottery['rewards'].values()for item in reward['nRewardParam1Array']}
    if include_shop:
        files=(*files,OUT/'shop_catalog.json')
        shop=json.loads(files[-1].read_text(encoding='utf8'))
        roots.update(row['item_id']for row in shop['shelves'].values())
    pending=set(roots);seen=set();boxes={};targets=set();other=[]
    while pending:
        tid=pending.pop()
        if tid in seen:continue
        seen.add(tid)
        if items[str(tid)]['kind']!='normal' or str(tid)not in rows:continue
        row=rows[str(tid)]
        try:grants=parse_fixed(row['other_effect'])
        except ValueError:
            if row['other_effect']:other.append(dict(id=tid,name=row['name'],script=row['other_effect']))
            continue
        boxes[str(tid)]=dict(source_id=tid,name=row['name'],script=row['other_effect'],grants=grants)
        for grant in grants:
            target=items[str(grant['template_id'])]
            if target['kind']=='equipment':targets.add(grant['template_id'])
            elif target['kind']=='normal':pending.add(grant['template_id'])
            else:raise ValueError('Unknown original fixed reward target kind')
    if (len(boxes),len(targets))!=((83,128)if include_shop else(69,93)):
        raise ValueError('Seven-season fixed-gift read scope changed')
    return dict(schema='tianya-fitting-reward-use-binding-request-v1',
        sources=[dict(path=str(p.relative_to(HERE)),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in files],
        root_item_ids=sorted(roots),source_boxes=boxes,equipment_target_ids=sorted(targets),
        separate_conditional_scripts=other)

if __name__=='__main__':
    result=build();out=OUT/'reward_use_request.json'
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(out,'boxes',len(result['source_boxes']),'equipment',len(result['equipment_target_ids']))
