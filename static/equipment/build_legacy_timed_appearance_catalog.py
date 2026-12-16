"""从原174件外装资源生成物理穿戴目录，不创建衣柜ID。"""
from pathlib import Path
import hashlib,json,struct,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from equipment_attributes import fixed_fields

SOURCE=ROOT/'static/items/5b00143d8eca450397f2b83cc80e09be_timed_equipment_use_texts.json'
data=json.loads(SOURCE.read_bytes());items={}
for key,row in data['items'].items():
    if data['use_texts'][key]['szTypeTips']!='外装':continue
    raw=bytes.fromhex(row['raw_hex'])
    assert row['outside_avatar']==0 and row['equip_type']==0 and row['expire_type']==3
    assert not any(row[k]for k in('property1','property2','property3','set_id','expire_type2','expire_duration2','count_limit_id','preprocess','extra_effect_type'))
    assert not any(raw[0x2f0:0x3c8])
    assert all(struct.unpack_from('<f'if f['name'].startswith('f')else'<i',raw,f['offset'])[0]==0 for f in fixed_fields())
    assert row['vectors']['positions'] and all(16<=slot<=50 for slot in row['vectors']['positions'])
    target=dict(row);target.pop('strings');target.pop('vectors');target['legacy_appearance']=True
    target.update(template_id=row['id'],name=row['strings']['name'],level_min=row['min_level'],level_max=row['max_level'],
        avatars={name:value for name,value in row['strings'].items()if name.startswith('avatar_')},
        use_condition=row['strings']['use_condition'],use_condition_fail_tip=row['strings']['use_condition_fail_tip'],
        preprocess_type=row['preprocess'],positions=row['vectors']['positions'],allowed_slots=row['vectors']['positions'],allowed_containers=[1,8])
    for field in('martial_art_demand','job_demand','sex_demand','equip_careers','condition_types'):
        target[field]=row['vectors'][field]
    items[key]=target
assert len(items)==174
out=dict(schema='original-legacy-appearance-resources',version=1,source=str(SOURCE.relative_to(ROOT)).replace('\\','/'),
    source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),items=items)
(ROOT/'static/equipment/legacy_timed_appearances.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('compiled',len(items),'original physical appearances')
