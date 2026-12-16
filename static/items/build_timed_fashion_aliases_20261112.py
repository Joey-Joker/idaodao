"""同名只生成候选；完整原模型/条件/属性及标量比较后才生成兼容映射。"""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[2]
CAPTURE=ROOT/'static/items/4785e646c95644e48e49d9b92c9f21f8_timed_fashion_equivalence.json'
CANDIDATES=ROOT/'static/items/timed_fashion_alias_candidates_20261112.json'
FASHION=ROOT/'static/mall/fashion_resources/fashion_catalog.json'
FIELDS=ROOT/'static/items/item_resource_fields.json'
ENUMS=ROOT/'static/mall/fashion_resources/item_fields.json'
data=json.loads(CAPTURE.read_bytes());candidates=json.loads(CANDIDATES.read_bytes())['items'];fashion=json.loads(FASHION.read_bytes())
fields=json.loads(FIELDS.read_bytes());enums=json.loads(ENUMS.read_bytes());mapping={int(k):v['candidates'][0]['item_id']for k,v in candidates.items()}
rows={}
for key,candidate in candidates.items():
    assert len(candidate['candidates'])==1
    target=candidate['candidates'][0];canonical=str(target['item_id']);a=data['items'][key];b=data['items'][canonical]
    assert len(target['fashion_ids'])==1 and fashion['by_item'][canonical]==target['fashion_ids']
    assert a['expire_type']==3 and a['expire_duration']>0 and b['expire_type']==b['expire_duration']==0
    assert not any(a[k]or b[k]for k in('expire_type2','expire_duration2'))
    for field in('vectors','property1','property2','property3','set_id','equip_type','equip_ext_type','type_param','ext_param_type','durability','min_level','max_level','binding','outside_avatar','preprocess','extra_effect_type','fy_replace_id'):
        assert a[field]==b[field],(key,field)
    for field in('avatar_b','avatar_c','avatar_d','avatar_z'):assert a['strings'][field]==b['strings'][field],(key,field)
    x=data['equivalence_fields'][key];y=data['equivalence_fields'][canonical]
    for field in('categories','spells','decorators','properties','conditions'):assert x[field]==y[field],(key,field)
    raw_a=bytes.fromhex(a['raw_hex']);raw_b=bytes.fromhex(b['raw_hex']);differences=[]
    for field in fields:
        if field['size']>4:continue
        off=field['offset'];size=field['size'];left=int.from_bytes(raw_a[off:off+size],'little',signed=True);right=int.from_bytes(raw_b[off:off+size],'little',signed=True)
        if left==right:continue
        name=field['name'];differences.append(dict(field=name,old=left,canonical=right))
        if name=='nExpireDuration':continue
        if name=='bPitchAble':assert int(key)in(4017108,4017109,4017111) and(left,right)==(0,1)
        elif name in('nSellItem','nMaleItemId','nFmaleItemId','nLoliItemId'):assert int(key)in(6000392,6000393) and mapping[left]==right
        else:raise ValueError((key,name,left,right))
    for field in enums:
        name=field['name'];off=field['offset']
        if field['kind']!='compound'or not(name.startswith('enum')or name.startswith('e'))or name.endswith('Array')or int(field['registration'],16)>=0x4b5b000:continue
        if name=='enumExpireType':continue
        assert raw_a[off:off+4]==raw_b[off:off+4],(key,name)
    positions=a['vectors']['positions'];kind='mount'if positions==[29]else'tack'if positions==[30]else'appearance'
    rows[key]=dict(template_id=int(key),canonical_template=target['item_id'],fashion_id=target['fashion_ids'][0],name=a['strings']['name'],
        kind=kind,positions=positions,duration=a['expire_duration'],raw_sha256=a['raw_sha256'],canonical_raw_sha256=b['raw_sha256'],scalar_differences=differences)
assert len(rows)==197
out=dict(schema='verified-timed-fashion-compatibility-v1',version=1,policy='原资源功能字段等价且原衣柜ID唯一的离线兼容映射；未取得原服务端转换函数，不按名称单独授予收藏',
    sources={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in(CAPTURE,CANDIDATES,FASHION,FIELDS,ENUMS)},items=rows)
(ROOT/'static/mall/timed_fashion_aliases.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('verified aliases',len(rows))
