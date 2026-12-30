"""Freeze fixed8 normal/Chuanfeng behavior provenance from existing sources."""
from pathlib import Path
import hashlib,json,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_common_skills import material
from native_wudu_chuanfeng import original_mapping

EXPECTED={1107001:11060,1107002:11061,1107003:11062,1107004:11063,
          1107005:11061,1107006:11060,1107007:11062,1107008:11063}


def build():
    normal={sid:material()['rows'][sid]['behaviorID']for sid in EXPECTED}
    fast=original_mapping()
    if normal!=EXPECTED or set(fast)!=set(EXPECTED)or set(fast.values())!={171191,171192,171193,171194}:
        raise ValueError('Exact original fixed directional behavior mappings required')
    paths=['native_wudu_chuanfeng.py','native_shared_buff_resources.py','static/combat/shared_buff_resources.json',
        'static/learning/common_conditions.json','static/combat/basic_attack_motion_reader.py',
        'static/combat/gaibang_skill_lookup_native.json','static/combat/gaibang_behavior_lookup_native.json',
        'static/combat/gaibang_skill_lookup_native.txt','static/combat/gaibang_behavior_lookup_native.txt',
        'static/careers/WUDU_NATIVE_MOVEMENT_AUDIT.txt','static/careers/TAIBAI_DASH_FINDINGS.txt',
        'static/careers/read_all_career_motion.js']
    paths.extend(s['path']for s in material()['sources'])
    return dict(schema='fixed-eight-roll-behavior-resource-request-v1',read_only=True,
        behavior_ids=[11060,11061,11062,11063,171191,171192,171193,171194],
        normal_mapping={str(k):v for k,v in normal.items()},chuanfeng_mapping={str(k):v for k,v in fast.items()},
        requested_views=dict(usages=[32,1],strike_types=[0,1],filter=False),
        sources=[dict(path=p,sha256=hashlib.sha256((CORE/p).read_bytes()).hexdigest())for p in sorted(set(paths))],
        limits=dict(rpm_bytes=1048576,reader_bytes=983040,seconds=10,node_chain=128),
        policy='Cached exact8 behavior definitions only;all usages/strikes retained;no native getter/loader/script call or writes')


if __name__=='__main__':
    output=Path(__file__).with_name('roll_motion_request_20261103.json')
    output.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(output)
